"""Bounded source-path witnesses for the Java preflight. Inputs are Spoon nodes."""
from dataclasses import dataclass, field, replace
import re


def children(node, role=None):
    return [n for n in node.get("children", ()) if role is None or n["role"] == role]


def walk(node):
    yield node
    for child in children(node):
        yield from walk(child)


def short(expr):
    return re.sub(r"(?:[a-z]\w*\.){2,}(?=[A-Z])", "", expr)


@dataclass(frozen=True)
class Value:
    text: str = "?"
    facts: tuple = ()


def merge(*groups):
    return tuple(dict.fromkeys(item for group in groups for item in group))


def fact(kind, node, detail):
    return (kind, node["line"], short(detail))


@dataclass
class Frame:
    env: dict = field(default_factory=dict)
    guards: tuple = ()
    end: str = ""
    value: Value = Value()


class Paths:
    def __init__(self, methods, owner):
        self.methods = methods
        self.owner = owner

    def binding(self, call):
        matches = [m for m in self.methods if m["name"] == call["name"]
                   and len(m["parameters"]) == call["arity"]]
        return matches[0] if len(matches) == 1 else None

    def eval(self, n, frame, depth):
        k = n["kind"]
        expr = short(n.get("expr", "?"))
        if k in {"VariableRead", "FieldRead"} and n.get("name") in frame.env:
            return [frame.env[n["name"]]]
        parts = [((), ())]
        for c in children(n):
            if c["role"] in {"COMMENT", "TYPE"}:
                continue
            vals = self.eval(c, frame, depth)
            parts = [(args + ((v,) if c["role"] == "ARGUMENT" else ()), merge(deps, v.facts))
                     for args, deps in parts for v in vals]
        results = []
        for args, deps in parts:
            if k == "Invocation":
                if n["receiver"] in {"", "this"}:
                    method = self.binding(n)
                    if method and depth < 2:
                        before = len(results)
                        for result in self.execute(method, args, depth + 1):
                            if result.end == "Return":
                                edge = fact("helper", n, method["name"])
                                results.append(Value(result.value.text, merge((edge,), result.value.facts)))
                        if len(results) > before:
                            continue
                    item = fact("unknown", n, n["name"] + " (helper depth or binding)")
                else:
                    item = fact("call", n, short(n["expr"]))
                deps = merge(deps, (item,))
            elif k == "BinaryOperator" and len(children(n)) == 2:
                left, right = children(n)
                value = frame.env.get(left.get("name"))
                if right.get("expr") == "null" and value and value.text == "null" and " == " in expr:
                    expr = "true"
            results.append(Value(expr, deps))
        return results

    def statements(self, nodes, frames, depth):
        for n in nodes:
            frames = [out for frame in frames for out in
                      ([frame] if frame.end else self.step(n, frame, depth))]
            if len(frames) > 10000:
                raise ValueError("path budget exceeded")
        return frames

    def step(self, n, f, depth):
        k = n["kind"]
        if k == "Block":
            return self.statements(children(n, "STATEMENT"), [f], depth)
        if k in {"LocalVariable", "Assignment"}:
            name = n.get("name") if k == "LocalVariable" else children(n, "ASSIGNED")[0].get("name")
            rhs = children(n, "DEFAULT_EXPRESSION" if k == "LocalVariable" else "ASSIGNMENT")
            if rhs and name:
                binding = fact("bind", n, name + " = " + short(rhs[0].get("expr", "?")))
                return [replace(f, env={**f.env, name: Value(v.text, merge(v.facts, f.guards, (binding,)))})
                        for v in self.eval(rhs[0], f, depth)]
        if k in {"Return", "Throw"}:
            expr = children(n, "EXPRESSION")
            values = self.eval(expr[0], f, depth) if expr else [Value("void")]
            return [replace(f, end=k, value=Value(v.text, merge(f.guards, v.facts,
                            (fact(k.lower(), n, expr[0].get("expr", "") if expr else "void"),))))
                    for v in values]
        if k == "If":
            cond = children(n, "CONDITION")[0]
            outcomes = []
            for v in self.eval(cond, f, depth):
                branches = []
                for role, polarity in [("THEN", "true"), ("ELSE", "false")]:
                    if v.text in {"true", "false"} and v.text != polarity:
                        continue
                    guards = merge(f.guards, v.facts, (fact("guard", cond, polarity + " " + cond["expr"]),))
                    branches.append(self.statements(children(n, role), [replace(f, guards=guards)], depth))
                both_continue = len(branches) == 2 and all(all(not x.end for x in b) for b in branches)
                for b in branches:
                    for x in b:
                        if both_continue:
                            # Bypassing a conditional assignment preserves the old value
                            # under the opposite polarity.
                            assigned = {a["name"] for a in walk(n) if a["kind"] == "VariableWrite"}
                            env = dict(x.env)
                            for name in assigned & env.keys():
                                val = env[name]
                                env[name] = Value(val.text, merge(val.facts, x.guards))
                            x = replace(x, guards=f.guards, env=env)
                        outcomes.append(x)
            return outcomes
        if k == "Switch":
            selector = children(n, "EXPRESSION")[0]
            value = self.eval(selector, f, depth)[0]
            cases = children(n, "CASE")
            matched = [c for c in cases if any(a.get("expr") == value.text or
                       short(a.get("expr", "")) == value.text for a in children(c, "EXPRESSION"))]
            if len(matched) != 1:
                return [replace(f, end="Unknown")]
            case = matched[0]
            guard = fact("guard", n, selector["expr"] + " = " + value.text.split(".")[-1])
            body = children(case, "STATEMENT")
            if not body or body[-1]["kind"] != "Break":
                return [replace(f, end="Unknown")]
            return self.statements(body[:-1], [replace(f, guards=merge(f.guards, value.facts, (guard,)))], depth)
        if k == "ForEach":
            iterable = children(n, "EXPRESSION")[0]
            var = children(n, "FOREACH_VARIABLE")[0]["name"]
            outcomes = [f]
            for v in self.eval(iterable, f, depth):
                guard = fact("iteration", n, var + " in " + iterable["expr"])
                inner = replace(f, guards=merge(f.guards, v.facts, (guard,)), env={**f.env, var: v})
                outcomes.extend(x for x in self.statements(children(n, "BODY"), [inner], depth) if x.end)
            return outcomes
        if k not in {"LocalVariable", "Assignment", "Invocation", "Comment"}:
            return [replace(f, end="Unknown")]
        return [f]

    def execute(self, method, args, depth=0):
        frame = Frame(dict(zip(method["parameters"], args, strict=True)))
        return self.step(method["body"], frame, depth)
