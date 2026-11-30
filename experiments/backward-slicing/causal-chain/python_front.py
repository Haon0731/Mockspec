"""Python AST lowering for the reviewed function and its visible test."""
import ast
from pathlib import PurePosixPath
from copy import deepcopy

from chain import Fact, Method, Node
from criteria import extract_criteria
from observe import Query
from python_paths import source_line
from python_loaders import loaded_calls, static_loader_sites


class Python:
    def __init__(self, test, cut):
        self.test = test
        self.cut = cut
        self.src = cut
        tree = ast.parse(cut.text)
        functions = [s for s in tree.body if isinstance(s, ast.FunctionDef)]
        self.names = {s.name for s in functions}
        self.members = {m.name for cls in tree.body if isinstance(cls, ast.ClassDef)
                        for m in cls.body if isinstance(m, ast.FunctionDef)}
        self.definitions = {s.name: s for s in functions if sum(f.name == s.name for f in functions) == 1}
        self.static = {f"{cls.name}.{s.name}": s for cls in tree.body if isinstance(cls, ast.ClassDef)
                       for s in cls.body if isinstance(s, ast.FunctionDef)
                       and len(s.decorator_list) == 1 and ast.unparse(s.decorator_list[0]) == "staticmethod"}
        self.methods = {}
        for key, s in (self.definitions | self.static).items():
            params = [a.arg for a in (*s.args.posonlyargs, *s.args.args)]
            if s.args.vararg:
                params.append(s.args.vararg.arg)
            params.extend(a.arg for a in s.args.kwonlyargs)
            if s.args.kwarg:
                params.append(s.args.kwarg.arg)
            line = cut.start_line + s.lineno - 1
            declaration = f"{cut.logical_path}:{line}  def {s.name}({ast.unparse(s.args)})"
            self.methods[key] = Method(key, params, self.block(s.body), declaration)
        self.src = test
        self.tree = ast.parse(test.text)
        self.imports = {}
        for imp in self.tree.body:
            if not isinstance(imp, ast.ImportFrom) or not imp.module or imp.level:
                continue
            path = PurePosixPath(cut.logical_path).with_suffix("").parts
            module = tuple(imp.module.split("."))
            if path[-len(module):] == module:
                self.imports.update({a.asname or a.name: a.name for a in imp.names if a.name in self.definitions})

    def node(self, kind, n, **kw):
        line = source_line({"start_line": self.src.start_line}, n)
        at = f"{self.src.logical_path}:{line}:{n.col_offset + 1}"
        return Node(kind, kw.pop("text", ast.unparse(n)), at, **kw)

    def expr(self, n):
        if isinstance(n, ast.Name):
            return self.node("read", n, key=n.id)
        if isinstance(n, ast.Call):
            args = [self.expr(a) for a in n.args] + [self.expr(k.value) for k in n.keywords]
            name = ast.unparse(n.func)
            meta = {}
            if isinstance(n.func, ast.Attribute):
                args.insert(0, self.expr(n.func.value))
                meta["root"] = ast.unparse(n.func.value)
                if n.func.attr in self.members:
                    meta["binding_gap"] = "dynamic dispatch to visible method unresolved · " + name
            if name in self.names and n.keywords:
                meta["binding_gap"] = "keyword argument binding unresolved · " + name
                name = ""
            return self.node("call", n, key=name, args=tuple(args), meta=meta)
        if isinstance(n, ast.Attribute):
            return self.node("field", n, key=ast.unparse(n), args=(self.expr(n.value),), meta={"root": ast.unparse(n.value)})
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            op = {ast.Is: "is", ast.IsNot: "is not", ast.Eq: "==", ast.NotEq: "!="}.get(type(n.ops[0]), "")
            return self.node("compare", n, key=op, args=(self.expr(n.left), self.expr(n.comparators[0])))
        if isinstance(n, ast.BoolOp):
            value = self.expr(n.values[-1])
            for operand in reversed(n.values[:-1]):
                value = self.node("short", n, key="and" if isinstance(n.op, ast.And) else "or",
                                  args=(self.expr(operand), value))
            return value
        if isinstance(n, (ast.Lambda, ast.ListComp, ast.GeneratorExp)):
            return self.node("opaque", n, text="deferred or comprehension expression · " + ast.unparse(n))
        return self.node("expr", n, args=tuple(self.expr(c) for c in ast.iter_child_nodes(n) if isinstance(c, ast.expr)))

    def block(self, stmts):
        result = []
        for s in stmts:
            if isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)):
                continue
            if isinstance(s, ast.If):
                expr = s.test
                named = expr.left if isinstance(expr, ast.Compare) else expr
                if isinstance(named, ast.NamedExpr) and isinstance(named.target, ast.Name):
                    result.append(self.node("bind", named, key=named.target.id, args=(self.expr(named.value),)))
                    # Evaluate the assigned value once; use its name in the condition.
                    expr = deepcopy(expr)
                    if isinstance(expr, ast.Compare):
                        expr.left = named.target
                    else:
                        expr = named.target
                result.append(self.node("if", s.test, args=(self.expr(expr),), body=self.block(s.body), other=self.block(s.orelse)))
            elif isinstance(s, ast.Try) and not s.finalbody and not s.orelse:
                handlers = [(ast.unparse(h.type) if h.type else "*", h.name, self.block(h.body)) for h in s.handlers]
                result.append(self.node("try", s, text="try / except", body=self.block(s.body), meta={"handlers": handlers}))
            elif isinstance(s, ast.For) and not s.orelse and isinstance(s.target, ast.Name):
                result.append(self.node("loop", s.iter, key=s.target.id, args=(self.expr(s.iter),), body=self.block(s.body)))
            elif isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], (ast.Name, ast.Attribute)):
                result.append(self.node("bind", s, key=ast.unparse(s.targets[0]), args=(self.expr(s.value),)))
            elif isinstance(s, ast.Return):
                arg = self.expr(s.value) if s.value else self.node("literal", s, text="None")
                result.append(self.node("return", s, args=(arg,)))
            elif isinstance(s, ast.Raise) and isinstance(s.exc, ast.Call):
                args = s.exc.args
                message = args[0].value if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) else None
                result.append(self.node("throw", s, args=(self.node("expr", s.exc, args=tuple(self.expr(a) for a in args)),),
                                        meta={"type": ast.unparse(s.exc.func), "message": message}))
            elif isinstance(s, ast.Expr):
                result.append(self.node("effect", s, args=(self.expr(s.value),)))
            else:
                result.append(self.node("gap", s, text="unsupported control or write · " + type(s).__name__))
        return tuple(result)

    def queries(self, selector):
        criteria = extract_criteria(self.test.text, "python", selector)
        if criteria["target_scope"]["status"] != "located":
            raise ValueError("selected Python test absent or ambiguous")
        explicit = {c["line"] for c in criteria["criteria"] if c["confidence"] == "explicit"}
        scope = criteria["target_scope"]["locations"][0]
        test = next(n for n in ast.walk(self.tree) if isinstance(n, ast.FunctionDef) and n.lineno == scope["start_line"])
        result, entries = [], {}

        sites = loaded_calls(self.tree, self.test, self.cut, test, self.definitions)
        sites.update(static_loader_sites(self.tree, self.test, self.cut, test, self.static))
        def roots(n, env):
            if isinstance(n, ast.Lambda):
                return []
            if isinstance(n, ast.Call):
                name = ast.unparse(n.func)
                key = self.imports.get(name) or sites.get((name, n.lineno))
                if key:
                    call = self.expr(n)
                    call.key = key
                    if key in self.static:
                        params = self.methods[key].params
                        if [kw.arg for kw in n.keywords] != list(params[len(n.args):]):
                            return []
                        call.args = tuple(self.expr(a) for a in n.args) + tuple(self.expr(kw.value) for kw in n.keywords)
                    entries[call.at] = call
                    return [(call, "value", "")]
            if isinstance(n, ast.Name):
                return env.get(n.id, [])
            return [r for child in ast.iter_child_nodes(n) for r in roots(child, env)]

        def add(s, refs, ch, expected, guards):
            obs = self.node("observe", s, text=ast.unparse(s.test) if isinstance(s, ast.Assert) else ast.unparse(s))
            unique = {c.at: (c, t) for c, _, t in refs}
            if len(unique) == 1:
                call, typ = next(iter(unique.values()))
                result.append(Query(obs, call, ch, expected, typ, guards))
            else:
                result.append(Query(obs, None, ch, expected, guards=guards,
                                    unknowns=[Fact("unknown", obs.at, "producing invocation not uniquely bound")]))

        def visit(stmts, env, guards):
            for s in stmts:
                if isinstance(s, ast.If):
                    cond = self.node("condition", s.test)
                    branches = []
                    for flag, body in (("true", s.body), ("false", s.orelse)):
                        local = dict(env)
                        visit(body, local, (*guards, Fact("guard", cond.at, flag + " · " + cond.text)))
                        branches.append(local)
                    for k in set(branches[0]) | set(branches[1]):
                        env[k] = branches[0].get(k, []) + branches[1].get(k, [])
                elif isinstance(s, ast.For):
                    # Inspect observations inside the loop; iterations may be empty.
                    local = dict(env)
                    for name in ast.walk(s.target):
                        if isinstance(name, ast.Name):
                            local.pop(name.id, None)
                    visit(s.body, local, guards)
                elif isinstance(s, ast.With) and s.lineno in explicit:
                    item = s.items[0]
                    ctx = item.context_expr
                    if not isinstance(ctx, ast.Call):
                        continue
                    typ = ast.unparse(ctx.args[0]) if ctx.args else ""
                    refs = [(c, "type", typ) for part in s.body for c, _, _ in roots(part, env)]
                    add(ctx, refs, "type", typ, guards)
                    if isinstance(item.optional_vars, ast.Name):
                        env[item.optional_vars.id] = refs
                elif isinstance(s, ast.Assert):
                    refs = roots(s.test, env)
                    msg = any(ch == "type" for _, ch, _ in refs)
                    expected = ""
                    if isinstance(s.test, ast.Compare):
                        a, b = s.test.left, s.test.comparators[0]
                        expected = ast.unparse(b if roots(a, env) else a)
                    state_origin = []
                    if not refs:
                        fields = [a for a in ast.walk(s.test) if isinstance(a, ast.Attribute)
                                  and isinstance(a.value, ast.Name)]
                        for a in fields:
                            for call in entries.values():
                                for param, arg in zip(self.methods[call.key].params, call.args):
                                    if arg.kind == "read" and arg.key == a.value.id:
                                        root = self.node("read", a.value, key=param)
                                        field = self.node("field", a, key=param + "." + a.attr,
                                                          args=(root,), meta={"root": param})
                                        state_origin.append((call, field))
                    if len(state_origin) == 1:
                        call, field = state_origin[0]
                        result.append(Query(self.node("observe", s), call, "state", expected,
                                            guards=guards, state_field=field))
                    else:
                        add(s, refs, "message" if msg else "value", expected, guards)
                        if isinstance(s.test, ast.Compare) and len(s.test.ops) == 1 and isinstance(s.test.ops[0], ast.Eq):
                            value = s.test.left if roots(s.test.left, env) else s.test.comparators[0]
                            result[-1].direct_equality = isinstance(value, (ast.Call, ast.Name)) and not msg
                        if msg and isinstance(s.test, ast.Compare) and isinstance(s.test.ops[0], (ast.NotIn, ast.Is, ast.IsNot)):
                            result[-1].match = "symbolic"
                        if msg and isinstance(s.test, ast.Compare) and isinstance(s.test.ops[0], (ast.Eq, ast.In)):
                            operand = s.test.left if not roots(s.test.left, env) else s.test.comparators[0]
                            if isinstance(operand, ast.Constant) and isinstance(operand.value, str):
                                result[-1].expected = operand.value
                                if isinstance(s.test.ops[0], ast.In):
                                    result[-1].match = "contains"
                            else:
                                result[-1].match = "symbolic"
                elif isinstance(s, ast.Assign):
                    refs = roots(s.value, env)
                    for target in s.targets:
                        if isinstance(target, ast.Name):
                            env[target.id] = refs
                else:
                    roots(s, env)
        visit(test.body, {}, ())
        covered = {int(q.observation.at.rsplit(":", 2)[1]) - self.src.start_line + 1 for q in result}
        for number in sorted(explicit - covered):
            item = next(n for n in ast.walk(test) if getattr(n, "lineno", 0) == number)
            obs = self.node("observe", item)
            result.append(Query(obs, None, "unresolved", unknowns=[Fact("unknown", obs.at, "unsupported observation binding")]))
        if not result:
            result.extend(Query(Node("absent", "test observation absent", c.at), c, "entry") for c in entries.values())
        return result

