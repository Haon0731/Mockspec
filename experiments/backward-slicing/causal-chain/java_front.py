"""Lower Spoon source nodes and bind JUnit observation operands."""
import json
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from chain import Fact, Method, Node
from observe import Query
from slice_paths import children, short, walk


def parse_units(sources, jdk, jar):
    here = Path(__file__).resolve().parent
    with TemporaryDirectory() as build:
        subprocess.run([jdk / "javac", "-cp", jar, "-d", build,
                        here.parent / "spoon-preflight/SliceAst.java", here / "LocatedAst.java"], check=True)
        units = []
        for source in sources:
            path = source.logical_path
            raw = subprocess.check_output([jdk / "java", "-cp", f"{build}:{jar}", "LocatedAst", Path(path).name],
                                          input=source.text.encode(), timeout=45)
            units.append((source, json.loads(raw)))
        return units


def first(n, role):
    return next(iter(children(n, role)), None)


def key(n):
    return n.get("decl") or n.get("name", "")


def expr_text(n):
    return short(n.get("expr", n.get("name", n["kind"])))


class Java:
    def __init__(self, units):
        self.units = units
        self.methods = {}
        self.counts = Counter((m["owner"], m["name"], len(m["parameters"]))
                              for _, methods in units[1:] for m in methods)
        for src, methods in units[1:]:
            self.src = src
            for m in methods:
                self.owner = m["owner"]
                signature = (self.owner, m["name"], len(m["parameters"]))
                if self.counts[signature] == 1:
                    line = src.start_line + m["line"] - 1
                    declaration = f"{src.logical_path}:{line}  {m['signature']}"
                    self.methods[signature] = Method(signature, m["parameters"], self.block(m["body"]), declaration)

    def node(self, kind, n, **kwargs):
        line = n["line"] + self.src.start_line - 1
        at = f"{self.src.logical_path}:{line}:{n.get('column', 1)}"
        return Node(kind, kwargs.pop("text", expr_text(n)), at, **kwargs)

    def signature(self, n):
        owners = (n.get("receiver"), n.get("owner"), n.get("declaringType"))
        visible = {o for o in owners if (o, n["name"], n["arity"]) in self.counts}
        if len(visible) == 1:
            return visible.pop(), n["name"], n["arity"]
        owner = n.get("owner") or n.get("declaringType")
        if not owner and n.get("receiver", "") in {"", "this"}:
            owner = self.owner
        return owner, n["name"], n["arity"]

    def expr(self, n):
        kind = n["kind"]
        if "initializer" in n:
            at = f"{self.src.logical_path}:{n['initializerLine']}:{n['initializerColumn']}"
            return Node("initial", short(n["initializer"]), at)
        if kind == "FieldRead" and first(n, "TARGET") and first(n, "TARGET")["kind"] == "VariableRead":
            target = first(n, "TARGET")
            return self.node("field", n, key=key(target) + "." + n["name"], args=(self.expr(target),),
                             meta={"root": key(target)})
        if kind in {"VariableRead", "FieldRead"}:
            return self.node("read", n, key=key(n))
        if kind == "Lambda":
            return self.node("literal", n)
        if kind == "Invocation":
            sig = self.signature(n)
            params = [self.expr(a) for a in children(n, "ARGUMENT")]
            meta = {}
            if self.counts[sig] > 1 or (not sig[0] and any(k[1:] == sig[1:] for k in self.counts)):
                meta["binding_gap"] = "unresolved receiver or overload · " + expr_text(n)
            target = first(n, "TARGET")
            if self.counts[sig] != 1 and target and target["kind"] != "TypeAccess":
                params.insert(0, self.expr(target))
                if target["kind"] == "VariableRead":
                    meta["external_receiver"] = key(target)
            return self.node("call", n, args=tuple(params), key=sig, meta=meta)
        if kind == "Conditional":
            condition, yes, no = (first(n, role) for role in ("CONDITION", "THEN", "ELSE"))
            if all(x is not None for x in (condition, yes, no)):
                return self.node("choice", n, args=tuple(self.expr(x) for x in (condition, yes, no)))
            return self.node("opaque", n, text="conditional operands unavailable · " + expr_text(n))
        operands = tuple(self.expr(c) for c in children(n) if "line" in c and c["role"] != "TYPE")
        if n.get("operator") in {"OR", "AND"}:
            return self.node("short", n, args=operands, key=n["operator"].lower())
        if n.get("operator") in {"EQ", "NE"}:
            return self.node("compare", n, args=operands, key="==" if n["operator"] == "EQ" else "!=")
        return self.node("expr" if operands else "literal", n, args=operands)

    def block(self, n):
        if n is None:
            return ()
        if n["kind"] == "Block":
            return tuple(item for s in children(n, "STATEMENT") for item in self.block(s))
        kind = n["kind"]
        if kind in {"LocalVariable", "Assignment"}:
            rhs = first(n, "DEFAULT_EXPRESSION" if kind == "LocalVariable" else "ASSIGNMENT")
            dest = n if kind == "LocalVariable" else first(n, "ASSIGNED")
            if not rhs:
                return ()
            return (self.node("bind", n, key=(key(first(dest, "TARGET")) + "." + dest["name"] if dest["kind"] == "FieldWrite" and first(dest, "TARGET") else key(dest)), text=expr_text(dest) + " = " + expr_text(rhs),
                              args=(self.expr(rhs),)),)
        if kind in {"Return", "Throw"}:
            rhs = first(n, "EXPRESSION")
            if rhs is None:
                return (self.node("return", n, args=(self.node("literal", n, text="void"),)),)
            meta = {}
            if kind == "Throw":
                arg = first(rhs, "ARGUMENT")
                meta["type"] = rhs.get("constructed", "unresolved")
                if arg:
                    if arg["kind"] == "Invocation" and arg["name"] == "format":
                        arg = first(arg, "ARGUMENT") or arg
                    if arg["kind"] == "Literal":
                        try:
                            meta["message"] = json.loads(arg["expr"])
                        except ValueError:
                            pass
                    elif arg.get("operator") == "PLUS":
                        prefix = first(arg, "LEFT_OPERAND")
                        if prefix and prefix["kind"] == "Literal" and prefix["expr"].startswith('"'):
                            meta["message"] = json.loads(prefix["expr"]) + "{*}"
            return (self.node(kind.lower(), n, text=expr_text(rhs), args=(self.expr(rhs),), meta=meta),)
        if kind in {"If", "ForEach"}:
            cond = first(n, "CONDITION" if kind == "If" else "EXPRESSION")
            body = first(n, "THEN" if kind == "If" else "BODY")
            return (self.node("if" if kind == "If" else "loop", cond, args=(self.expr(cond),),
                              key=key(first(n, "FOREACH_VARIABLE")) if kind == "ForEach" else "",
                              body=self.block(body), other=self.block(first(n, "ELSE"))),)
        if kind == "Try":
            body = first(n, "BODY")
            if not body or first(n, "FINALIZER") or first(n, "RESOURCE"):
                return (self.node("gap", n, text="try body, finally or resource cleanup unresolved"),)
            # Java handlers/implicit exception dispatch are explicitly outside
            # this subset; the normal body is still useful for value observers.
            return (self.node("try_normal", n, body=self.block(body)),)
        if kind == "Switch":
            cond = first(n, "EXPRESSION")
            cases = []
            for case in children(n, "CASE"):
                statements = children(case, "STATEMENT")
                if not statements or statements[-1]["kind"] != "Break":
                    return (self.node("gap", n, text="switch fallthrough unresolved"),)
                body = tuple(item for s in statements[:-1] for item in self.block(s))
                cases.extend((expr_text(label), body) for label in children(case, "EXPRESSION"))
            return (self.node("switch", cond, args=(self.expr(cond),), meta={"cases": cases}),)
        if kind == "Invocation":
            return (self.node("effect", n, args=(self.expr(n),)),)
        return (self.node("gap", n, text="unsupported control or write · " + kind),)

    def queries(self, selector):
        self.src, tests = self.units[0]
        matches = [t for t in tests if t["name"] == selector.split("#")[-1] and
                   ("#" not in selector or t["owner"] == selector.split("#")[0].split(".")[-1])]
        if len(matches) != 1:
            raise ValueError("test selector is absent or ambiguous")
        test = matches[0]
        self.owner = test["owner"]
        env, calls, queries = {}, [], []
        origins, literals = {}, {}
        fluent, setup = set(), {}

        def remember(assigned, rhs):
            origins[assigned] = self.node("origin", rhs)
            setup.pop(assigned, None)
            fluent.discard(assigned)
            receiver = first(rhs, "TARGET")
            if rhs["kind"] == "Invocation" and receiver and receiver["kind"] == "Invocation":
                fluent.add(assigned)

        def roots(n):
            if n["kind"] == "Invocation" and self.signature(n) in self.methods:
                call = self.expr(n)
                for arg in call.args:
                    if arg.kind != "read":
                        continue
                    if arg.key in literals:
                        arg.meta["definition"] = literals[arg.key]
                    elif arg.key in origins and (arg.key in fluent or arg.key in setup):
                        arg.meta["input_origin"] = origins[arg.key]
                        arg.meta["input_context"] = tuple(setup.get(arg.key, ()))
                calls.append(call)
                return [(call, "value", "")]
            if n["kind"] in {"VariableRead", "FieldRead"}:
                return env.get(key(n), [])
            if n["kind"] == "Lambda":
                return []
            if n["kind"] == "Invocation" and n["name"] == "assertThrows":
                args = children(n, "ARGUMENT")
                callback = next((a for a in args if a["kind"] == "Lambda"), None)
                if not callback:
                    return []
                typ = next((expr_text(a).removesuffix(".class").split(".")[-1] for a in args
                            if expr_text(a).endswith(".class")), "")
                return [(c, "type", typ) for child in children(callback)
                        for c, _, _ in roots(child)]
            return [root for c in children(n) for root in roots(c)]

        for stmt in children(test["body"], "STATEMENT"):
            if stmt["kind"] in {"If", "For", "ForEach", "Try", "While", "Switch"}:
                # A conditional test-side reassignment invalidates the straight-line binding.
                for n in walk(stmt):
                    if n["kind"] in {"VariableWrite", "FieldWrite"}:
                        env.pop(key(n), None)
                        literals.pop(key(n), None)
                        origins.pop(key(n), None)
                        setup.pop(key(n), None)
                        fluent.discard(key(n))
                continue
            n = first(stmt, "DEFAULT_EXPRESSION") if stmt["kind"] == "LocalVariable" else stmt
            if not n:
                continue
            refs = roots(n)
            if stmt["kind"] == "LocalVariable":
                env[key(stmt)] = refs
                remember(key(stmt), n)
                if n["kind"] == "Literal":
                    literals[key(stmt)] = self.node("bind", n, text=expr_text(n))
            if stmt["kind"] == "Assignment":
                assigned = key(first(stmt, "ASSIGNED"))
                rhs = first(stmt, "ASSIGNMENT")
                env[assigned] = roots(rhs)
                remember(assigned, rhs)
                literals.pop(assigned, None)
                if rhs["kind"] == "Literal":
                    literals[assigned] = self.node("bind", rhs)
            if n["kind"] != "Invocation":
                continue
            if n["name"] not in {"assertThrows", "assertEquals", "assertTrue", "assertFalse"}:
                receiver = first(n, "TARGET")
                if not refs and receiver and receiver["kind"] == "VariableRead" and key(receiver) in origins:
                    prior = setup.setdefault(key(receiver), [])
                    prior.append(self.node("input_context", n))
                    del prior[:-4]
                continue
            args = children(n, "ARGUMENT")
            actual = args[-1]
            refs = refs if n["name"] == "assertThrows" else roots(actual)
            unique = {c.at: (c, ch, t) for c, ch, t in refs}
            obs = self.node("observe", n, text=expr_text(n))
            expected = expr_text(args[-2]) if n["name"] == "assertEquals" else ""
            if expected.startswith('"') and expected.endswith('"'):
                expected = json.loads(expected)
            if not unique:
                state = []
                for access in walk(actual):
                    target = first(access, "TARGET")
                    if access["kind"] != "FieldRead" or not target or target["kind"] != "VariableRead":
                        continue
                    for prior in {c.at: c for c in calls}.values():
                        for param, arg in zip(self.methods[prior.key].params, prior.args):
                            if arg.kind == "read" and arg.key == key(target):
                                root = self.node("read", target, key=param)
                                field = self.node("field", access, key=param + "." + access["name"],
                                                  args=(root,), meta={"root": param})
                                state.append((prior, field))
                if len(state) == 1:
                    prior, field = state[0]
                    queries.append(Query(obs, prior, "state", expected, state_field=field))
                    continue
            if len(unique) != 1:
                reason = "multiple invocation origins" if unique else "state or alias has no established producing invocation"
                origin = next((origins.get(key(x)) for x in walk(actual) if x["kind"] == "VariableRead" and key(x) in origins), None)
                at = origin.at if origin else obs.at
                detail = reason + (" · " + origin.text if origin else "")
                queries.append(Query(obs, None, "value", expected, unknowns=[Fact("unknown", at, detail)]))
                continue
            call, channel, typ = next(iter(unique.values()))
            if channel == "type" and n["name"] != "assertThrows":
                channel = "message" if any(x.get("name") == "getMessage" for x in walk(actual)) else "value"
            projection = ""
            unknowns = []
            if channel == "value":
                for x in walk(actual):
                    if x["kind"] == "Invocation" and self.signature(x) not in self.methods and any(
                            root.at == call.at for root, _, _ in roots(x)):
                        access = self.node("access", x)
                        # Anchor at the observation; replacing just the expected
                        # operand may move the actual expression's column.
                        unknowns.append(Fact("unknown", obs.at, "observed accessor or conversion semantics unavailable · " + access.text))
                if unknowns:
                    projection = "测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。"
            queries.append(Query(obs, call, channel, typ if channel == "type" else expected, typ,
                                 unknowns=unknowns, projection=projection,
                                 direct_equality=n["name"] == "assertEquals" and not projection))
        if not queries:
            for c in {c.at: c for c in calls}.values():
                queries.append(Query(Node("absent", "test observation absent", c.at), c, "entry"))
        return queries

