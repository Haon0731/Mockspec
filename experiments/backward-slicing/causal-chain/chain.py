"""Shared, bounded dependency traversal for the source-only experiment."""
from dataclasses import dataclass, field, replace
from itertools import islice
from collections import deque
import builtins


@dataclass
class Node:
    kind: str
    text: str
    at: str
    args: tuple = ()
    key: str | tuple = ""
    body: tuple = ()
    other: tuple = ()
    meta: dict = field(default_factory=dict)


@dataclass
class Method:
    key: str | tuple
    params: tuple
    body: tuple
    declaration: str | None = None


@dataclass(frozen=True)
class Fact:
    kind: str
    at: str
    text: str
    context: tuple = ()


@dataclass
class Value:
    text: str
    facts: tuple = ()
    exception: str = ""
    message: str | None = None


def merge(*sequences):
    return tuple(dict.fromkeys(item for seq in sequences for item in seq))


@dataclass(frozen=True)
class Dependency:
    consumer: Fact
    source: Fact
    relation: str
    kind = "edge"


def because(consumer, *groups, relation="reads"):
    """Connect a new consumer to the roots of each input dependency DAG."""
    edges = []
    for group in groups:
        covered = {x.source for x in group if isinstance(x, Dependency)}
        roots = [x for x in group if isinstance(x, Fact) and x not in covered
                 and x.kind not in {"on_path", "unknown"}]
        edges.extend(Dependency(consumer, src, relation) for src in roots if src != consumer)
    return merge((consumer,), *groups, edges)


@dataclass
class Frame:
    env: dict = field(default_factory=dict)
    guards: tuple = ()
    notes: tuple = ()
    writes: tuple = ()
    last_field_write: dict = field(default_factory=dict)
    end: str = ""
    value: Value | None = None
    in_java_try: bool = False


def interleave(streams):
    """Give different predecessor states a turn before expanding their second alternatives."""
    active = deque(iter(stream) for stream in streams)
    while active:
        stream = active.popleft()
        try:
            yield next(stream)
        except StopIteration:
            continue
        active.append(stream)


class Slicer:
    """Record dependencies at definitions, then traverse only a requested exit's evidence."""
    def __init__(self, methods, limit=4, language="python"):
        if not 1 <= limit <= 64:
            raise ValueError("path limit must be between 1 and 64")
        self.methods = methods
        self.limit = limit
        self.language = language

    def fact(self, kind, at, text):
        return Fact(kind, at, text, tuple(self.context))

    def start(self):
        self.work = 0
        self.stops = []
        self.stack = []
        self.context = []
        self.exception_query = False

    def stop(self, node, why):
        if why == "analysis work limit reached here" and any(s.text == why for s in self.stops):
            return
        issue = self.fact("unknown", node.at, why)
        if issue not in self.stops:
            self.stops.append(issue)

    def bounded(self, stream, node):
        # Bounds apply during expansion, including nested helpers and expression products.
        width = max(16, self.limit * 4)
        pool = list(islice(stream, width * 3 + 1))
        if len(pool) <= width:
            yield from pool
            return
        self.stop(node, "branch expansion limit reached here")
        groups = {}
        for item in pool[:width * 3]:
            if isinstance(item, Frame):
                shape = (item.end, item.value.text if item.value else tuple(v.text for v in item.env.values()))
            else:
                shape = None
            groups.setdefault(shape, []).append(item)
        yield from islice(interleave(groups.values()), width)

    def external_java_result(self, node):
        if self.language == "java" and node.kind == "call" and node.key not in self.methods:
            return (self.fact("unknown", node.at, "external result semantics unavailable · " + node.text),)
        return ()

    def evaluate(self, n, f):
        self.work += 1
        if self.work > 16000:
            self.stop(n, "analysis work limit reached here")
            return
        if n.kind == "read":
            yield f.env.get(n.key, Value(n.text))
            return
        if n.kind == "initial":
            yield Value(n.text, (self.fact("initial", n.at, n.text),))
            return
        if n.kind == "literal":
            yield Value(n.text)
            return
        if n.kind == "opaque":
            yield Value(n.text, (self.fact("unknown", n.at, n.text),))
            return
        if n.kind == "short":
            left, right = n.args
            for a in self.evaluate(left, f):
                if a.exception:
                    yield a
                    continue
                skip = "true" if n.key == "or" else "false"
                if a.text.lower() != ("false" if skip == "true" else "true"):
                    yield Value(skip, because(self.fact("guard", left.at, skip + " · " + left.text), a.facts))
                if a.text.lower() != skip:
                    for b in self.evaluate(right, f):
                        guard = self.fact("guard", left.at, ("false" if skip == "true" else "true") + " · " + left.text)
                        yield replace(b, facts=merge(because(guard, a.facts), b.facts))
            return
        if n.kind == "choice":
            condition, yes, no = n.args
            for test in self.evaluate(condition, f):
                if test.exception:
                    yield test
                    continue
                for label, arm in (("true", yes), ("false", no)):
                    if test.text.lower() in {"true", "false"} and test.text.lower() != label:
                        continue
                    guard = self.fact("guard", condition.at, label + " · " + condition.text)
                    for value in self.evaluate(arm, f):
                        selected = self.fact("selection", arm.at, arm.text)
                        yield replace(value, facts=merge(
                            because(selected, value.facts), because(guard, test.facts),
                            self.external_java_result(arm)))
            return
        def arguments(index, values):
            if index == len(n.args):
                yield values
                return
            for v in self.evaluate(n.args[index], f):
                if v.exception:
                    yield [v]
                else:
                    yield from arguments(index + 1, values + [v])
        for values in self.bounded(arguments(0, []), n):
            if values and values[-1].exception:
                yield values[-1]
                continue
            deps = merge(*(v.facts for v in values))
            detail = self.fact("call", n.at, n.text)
            if n.kind == "call" and n.key in self.methods:
                if n.key in self.stack or len(self.stack) >= 5:
                    yield Value(n.text, merge((self.fact("unknown", n.at, "recursive or deep helper · " + n.text),), deps))
                    continue
                method = self.methods[n.key]
                if len(method.params) != len(values):
                    yield Value(n.text, (self.fact("unknown", n.at, "argument binding · " + n.text),))
                    continue
                self.stack.append(n.key)
                self.context.append(n.at)
                try:
                    ends = list(self.block(method.body, [Frame(dict(zip(method.params, values)))]))
                finally:
                    self.stack.pop()
                    self.context.pop()
                for end in ends:
                    val = end.value or Value("void", end.guards)
                    if end.end == "cut":
                        for issue in val.facts:
                            if issue.kind == "unknown":
                                self.stop(n, issue.at + " · " + issue.text)
                        yield Value(n.text, merge((self.fact("helper", n.at, n.text),), val.facts, end.guards,
                                                  end.notes), "incomplete")
                        continue
                    yield replace(val, facts=merge(because(self.fact("helper", n.at, n.text), val.facts, relation="callee_exit"), end.notes))
                continue
            if n.kind == "call":
                dependencies = because(detail, *(v.facts for v in values), relation="operand")
                if n.meta.get("binding_gap"):
                    dependencies = merge((self.fact("unknown", n.at, n.meta["binding_gap"]),), dependencies)
                if (n.meta.get("external_receiver") and values and values[0].facts
                        and values[0].facts[0].kind == "test_argument"):
                    dependencies = merge(dependencies, (self.fact("unknown", n.at,
                        "external receiver state/result unresolved after visible calls · " + n.text),))
                if self.exception_query and self.language == "python":
                    yield Value(n.text, dependencies, "external")
                yield Value(n.text, dependencies)
                continue
            value = n.text
            if n.kind == "compare" and len(values) == 2:
                a, b = (v.text for v in values)
                nulls = {"None", "null"}
                if a in nulls and b in nulls:
                    value = str(n.key in {"==", "is"}).lower()
            if n.kind == "field":
                if n.key in f.env:
                    field = f.env[n.key]
                    deps = merge(deps, field.facts)
                    value = field.text
                for prior, roots in f.writes[f.last_field_write.get(n.key, 0):]:
                    if n.meta.get("root") in roots:
                        deps = merge(deps, (self.fact("unknown", prior.at, "external write to observed object unresolved · " + prior.text),))
            yield Value(value, deps)

    def block(self, nodes, frames):
        for n in nodes:
            def expand(f):
                if f.end:
                    yield f
                elif self.work >= 16000:
                    self.stop(n, "analysis work limit reached here")
                    yield replace(f, end="cut")
                else:
                    self.work += 1
                    yield from self.step(n, f)
            frames = list(self.bounded(interleave(expand(f) for f in frames), n))
        return frames

    def step(self, n, f):
        if n.kind == "gap":
            yield replace(f, end="cut", value=Value("", (self.fact("unknown", n.at, n.text),)))
            return
        if n.kind in {"try", "try_normal"}:
            normal_only = n.kind == "try_normal"
            if normal_only:
                self.stop(n, "Java catch dispatch and implicit exceptions unresolved; normal try body only")
            entry_frame = replace(f, in_java_try=True) if normal_only else f
            for branch in self.block(n.body, [entry_frame]):
                if branch.end != "throw":
                    yield replace(branch, in_java_try=f.in_java_try) if normal_only else branch
                    continue
                if normal_only:
                    continue
                typ = branch.value.exception
                handlers = n.meta["handlers"]
                for caught, alias, body in handlers:
                    raised_type = getattr(builtins, typ, None)
                    handler_type = getattr(builtins, caught, None)
                    known = isinstance(raised_type, type) and isinstance(handler_type, type)
                    if typ == caught or caught == "*" or (known and issubclass(raised_type, handler_type)):
                        env = dict(branch.env)
                        if alias:
                            env[alias] = replace(branch.value, exception="")
                        entry = replace(branch, end="", value=None, env=env,
                                        guards=merge((self.fact("catch", n.at, caught),), branch.value.facts, branch.guards))
                        for handled in self.block(body, [entry]):
                            yield handled if handled.end else replace(handled, guards=f.guards)
                        break
                    if not known:
                        # Without a resolved hierarchy an apparent mismatch cannot prove escape.
                        self.stop(n, "handler type relation unresolved · " + typ + " / " + caught)
                        break
                else:
                    yield branch
            return
        if n.kind in {"if", "loop", "switch"}:
            for v in self.evaluate(n.args[0], f):
                if v.exception:
                    yield replace(f, end="cut" if v.exception == "incomplete" else "throw", value=v)
                    continue
                if n.kind == "switch":
                    selected = [(label, body) for label, body in n.meta["cases"]
                                if label.rsplit(".", 1)[-1] == v.text.rsplit(".", 1)[-1]]
                    if len(selected) != 1:
                        yield replace(f, end="cut", value=Value("", (self.fact("unknown", n.at, "switch selection · " + n.text),)))
                        continue
                    arms = selected
                elif n.kind == "loop":
                    self.stop(n, "loop limited to zero or one iteration · " + n.text)
                    arms = [("one iteration", n.body), ("zero iterations", ())]
                else:
                    arms = [(label, body) for label, body in (("true", n.body), ("false", n.other))
                            if v.text.lower() not in {"true", "false"} or v.text.lower() == label]
                    # Give the incoming definition a representative before its optional replacement.
                    if not n.other and n.body and all(s.kind == "bind" for s in n.body):
                        arms.reverse()
                def arm(label, body):
                    guards = merge(because(self.fact("guard", n.at, label + " · " + n.text), v.facts), f.guards)
                    env = dict(f.env)
                    if n.key:
                        env[n.key] = Value(n.key, merge(guards, v.facts))
                    return self.block(body, [replace(f, guards=guards, env=env)])
                yield from interleave(arm(label, body) for label, body in arms)
            return
        if not n.args:
            yield f
            return
        expr = n.args[0]
        for v in self.evaluate(expr, f):
            if v.exception == "incomplete":
                yield replace(f, end="cut", value=v)
            elif v.exception or n.kind == "throw":
                typ = v.exception or n.meta.get("type", "unresolved")
                msg = v.message if v.exception else n.meta.get("message")
                kind = "propagate" if v.exception else "throw"
                detail = ("if " + v.text + " raises; type and message supplied at boundary"
                          if v.exception == "external" else n.text)
                fact = self.fact(kind, n.at, detail)
                val = Value(v.text, merge(because(fact, v.facts), because(fact, f.guards, relation="requires")), typ, msg)
                yield replace(f, end="throw", value=val)
            elif n.kind == "return":
                fact = self.fact("return", n.at, n.text)
                dependencies = merge(because(fact, v.facts), because(fact, f.guards, relation="requires"))
                if f.in_java_try:
                    dependencies = merge(dependencies, self.external_java_result(expr))
                yield replace(f, end="return", value=replace(v, facts=dependencies))
            elif n.kind == "bind":
                fact = self.fact("bind", n.at, n.text)
                assigned = Value(v.text, merge(because(fact, v.facts), because(fact, f.guards, relation="requires")))
                writes, notes = f.writes, f.notes
                if expr.kind == "call" and expr.key not in self.methods:
                    roots = tuple(a.key for a in expr.args if a.kind == "read")
                    writes += ((expr, roots),)
                    notes = merge(notes, (self.fact("on_path", expr.at, "normal completion · " + expr.text),))
                positions = {**f.last_field_write, n.key: len(writes)}
                yield replace(f, env={**f.env, n.key: assigned}, last_field_write=positions,
                              notes=notes, writes=writes)
            else:
                notes = merge(f.notes, (self.fact("on_path", n.at, "normal completion · " + n.text),)) if expr.kind == "call" else f.notes
                roots = tuple(a.key for a in expr.args if a.kind == "read")
                if expr.meta.get("root"):
                    roots += (expr.meta["root"],)
                writes = f.writes + ((expr, roots),) if roots and expr.kind == "call" else f.writes
                yield replace(f, notes=notes, writes=writes)

