"""Bind observations to exact calls, then select and render reachable exit evidence."""
import ast
import builtins
from collections import defaultdict
from pathlib import PurePosixPath
import re
from dataclasses import asdict, dataclass, field

from chain import because, interleave, Dependency, Fact, Frame, Node, Value, merge


@dataclass
class Query:
    observation: Node
    invocation: Node | None
    channel: str
    expected: str = ""
    exception: str = ""
    guards: tuple = ()
    unknowns: list = field(default_factory=list)
    projection: str = ""
    state_field: Node | None = None
    match: str = "exact"
    direct_equality: bool = False


def compatible(message, expected):
    if message is None or not expected:
        return True
    # Literal fragments from the constructor; placeholders may have any value.
    pieces = re.split(r"%s|\{\*\}", message)
    return re.fullmatch(".*?".join(re.escape(s) for s in pieces), expected, re.S) is not None


def trace(engine, query):
    engine.start()
    call = query.invocation
    obs = query.observation
    record = dict(observation=dict(at=obs.at, read=obs.text, channel=query.channel,
                                   expected=query.expected, conditions=[asdict(x) for x in query.guards]),
                  invocation=dict(at=call.at, call=call.text) if call else None, paths=[], unknowns=[])
    issues = list(query.unknowns)
    table = {}
    if query.projection:
        record["observation"]["projection"] = query.projection
    if call:
        engine.exception_query = query.channel in {"type", "message"}
        method = engine.methods[call.key]
        env = {}
        for param, arg in zip(method.params, call.args):
            definition = arg.meta.get("definition")
            origin = arg.meta.get("input_origin")
            if definition:
                env[param] = Value(definition.text, (Fact("input", definition.at, arg.text + " = " + definition.text),))
            elif origin:
                # Coordinates tie test statements to this argument, not to a
                # particular mutation of its referent or result of a later read.
                setup = tuple(Fact("input_context", item.at, item.text) for item in arg.meta["input_context"])
                binding = Fact("test_argument", arg.at, arg.text + " is the argument here")
                source = Fact("input_origin", origin.at, arg.text + " = " + origin.text)
                env[param] = Value(arg.text, merge(
                    because(binding, (source,), relation="argument_origin"),
                    because(binding, setup, relation="prior_receiver_context")))
            else:
                env[param] = Value(arg.text)
        if len(call.args) != len(method.params):
            issues.append(Fact("unknown", call.at, "argument binding incomplete"))
        engine.stack.append(call.key)
        exits = engine.block(method.body, [Frame(env)])
        # Preserve disjoint exits before filling remaining places with other branch combinations.
        groups = {}
        for end in exits:
            exits_used = tuple(x.at for x in (end.value.facts if end.value else ())
                               if x.kind in {"return", "throw", "propagate"} and len(x.context) <= 1)
            groups.setdefault((end.end, exits_used), []).append(end)
        if query.expected and query.channel == "value":
            # Prioritize a construction that visibly carries the expected constant.
            # Accessor semantics can still be opaque, so other exits stay eligible.
            groups = dict(sorted(groups.items(), key=lambda item: not any(
                end.value and query.expected in end.value.text for end in item[1])))
        for end in interleave(groups.values()):
            val = end.value or Value("void")
            if end.end == "cut":
                issues.extend(x for x in val.facts if x.kind == "unknown")
                facts = merge(val.facts, end.guards, end.notes)
            elif query.channel == "state":
                if end.end not in {"", "return"}:
                    continue
                value = next(engine.evaluate(query.state_field, end))
                issues.extend(x for x in value.facts if x.kind == "unknown")
                if not any(x.kind == "bind" for x in value.facts):
                    issues.append(Fact("unknown", obs.at, "observed field has no established reaching write"))
                facts = merge(because(Fact("state", obs.at, query.state_field.text), value.facts),
                              end.notes)
            elif query.channel == "entry":
                facts = merge(end.guards, end.notes, val.facts)
            elif engine.exception_query:
                if end.end != "throw":
                    continue
                if query.exception and val.exception not in {query.exception, "external"}:
                    a, b = (getattr(builtins, t, None) for t in (val.exception, query.exception))
                    if isinstance(a, type) and isinstance(b, type):
                        if not issubclass(a, b):
                            continue
                    else:
                        issues.append(Fact("unknown", call.at, f"exception type relation · {val.exception} / {query.exception}"))
                if query.channel == "message" and val.message is not None and (
                    (query.match == "contains" and query.expected not in val.message)
                    or (query.match == "exact" and not compatible(val.message, query.expected))
                ):
                    continue
                facts = merge(val.facts, end.notes)
            elif end.end == "return":
                if query.direct_equality:
                    try:
                        observed = ast.literal_eval(val.text)
                        expected = ast.literal_eval(query.expected)
                    except (ValueError, SyntaxError):
                        pass
                    else:
                        if type(observed) is type(expected) and observed != expected:
                            continue
                facts = merge(val.facts, end.notes)
            else:
                continue
            issues.extend(x for x in facts if x.kind == "unknown")
            # Backward traversal starts only at the selected exit. Adjacent facts
            # in the view need not be related; the explicit edges give the reason.
            links = defaultdict(list)
            for x in facts:
                if isinstance(x, Dependency):
                    links[x.consumer].append(x)
            if query.channel == "entry" or end.end == "cut":
                seeds = [x for x in facts if x.kind in {"on_path", "call", "guard", "helper"} and not x.context]
            else:
                seeds = [x for x in facts if x.kind in {"return", "throw", "propagate", "state"} and not x.context][:1]
            def ident(x):
                return table.setdefault(x, len(table) + 1)
            steps, edges, seen = [], [], set()
            pending = list(reversed(seeds))
            while pending:
                item = pending.pop()
                if item in seen:
                    continue
                seen.add(item)
                steps.append(ident(item))
                for edge in links[item]:
                    edges.append([ident(item), edge.relation, ident(edge.source)])
                pending.extend(edge.source for edge in reversed(links[item]))
            consumed = {(x.at, x.text, x.context) for x in seen if x.kind == "call"}
            notes = [ident(x) for x in facts if x.kind == "on_path" and
                     (x.at, x.text.removeprefix("normal completion · "), x.context) not in consumed]
            path = dict(steps=steps, edges=edges, on_path=notes)
            if end.end == "cut":
                if not steps and not notes:
                    continue
                path["partial"] = True
            if path not in record["paths"]:
                if len(record["paths"]) == engine.limit:
                    issues.append(Fact("unknown", obs.at, f"observation path limit {engine.limit}; more alternatives exist"))
                    break
                record["paths"].append(path)
        issues.extend(engine.stops)
        if not record["paths"] and not issues:
            issues.append(Fact("unknown", call.at, "no supported exit connected to this observation"))
    shown = {i for path in record["paths"] for i in path["steps"] + path["on_path"]}
    record["facts"] = {str(i): asdict(x) for x, i in table.items() if i in shown}
    record["unknowns"] = [dict(kind=k, at=at, text=t) for k, at, t in dict.fromkeys(
        (x.kind, x.at, x.text) for x in issues)]
    return record


def render(report):
    lines = [f"# {report['case_id']}", ""]
    files = {row["at"].rsplit(":", 2)[0] for o in report["observations"]
             for row in [o["observation"], *o["facts"].values(), *o["unknowns"]]}
    names = {p: PurePosixPath(p).name for p in files}
    def location(at):
        path, line, col = at.rsplit(":", 2)
        name = names.get(path, path)
        return f"{name if list(names.values()).count(name) == 1 else path}:{line}:{col}"
    lines += [f"- `{p}`" for p in sorted(files)] + [""]
    labels = {"return": "返回", "guard": "条件", "throw": "抛出", "propagate": "传播",
              "bind": "取值", "call": "调用", "helper": "进入 CUT", "initial": "初始化",
              "input": "测试输入", "test_argument": "测试实参", "input_origin": "测试实参来源",
              "input_context": "实参接收者先前调用（效果未知）", "selection": "选中表达式",
              "state": "状态", "catch": "捕获", "on_path": "路径上"}
    previous = {}
    for o in report["observations"]:
        obs = o["observation"]
        lines.extend([f"## {obs['channel']} · {location(obs['at'])}", "", f"`{obs['read']}`", ""])
        for guard in obs["conditions"]:
            lines.append(f"- 测试条件 · {location(guard['at'])} · {guard['text']}")
        inv = o["invocation"]
        if inv:
            lines.append(f"- 本次调用 · {location(inv['at'])} · `{inv['call']}`")
        if obs.get("projection"):
            lines.append("- " + obs["projection"])
        for p in o["paths"]:
            ordered = [o["facts"][str(i)] for i in p["steps"] + p["on_path"]]
            # A statement already displays its nested call verbatim. The exact
            # subexpression spans and operand edges remain in the structured view.
            display = []
            for row in ordered:
                if row["kind"] == "call" and any(
                    other["kind"] in {"bind", "guard", "throw", "propagate", "return"}
                    and other["at"].rsplit(":", 1)[0] == row["at"].rsplit(":", 1)[0]
                    and row["text"] in other["text"] for other in ordered
                ):
                    continue
                display.append((row["kind"], row["at"], row["text"], tuple(row["context"])))
            shape = (inv["at"] if inv else None, tuple(display), bool(p.get("partial")))
            if shape in previous:
                lines.append(f"- 同一候选路径 P{previous[shape]}")
                continue
            num = len(previous) + 1
            previous[shape] = num
            lines.extend(["", f"**P{num}**" + ("（局部）" if p.get("partial") else ""), ""])
            # Give every new step a source coordinate. Reference earlier identical
            # steps by location only when they are part of this specific path.
            seen = {item for other in previous if other != shape for item in other[1]}
            shared = []
            for kind, at, text, ctx in display:
                if kind not in {"guard", "return", "throw", "propagate", "on_path"} and (kind, at, text, ctx) in seen:
                    shared.append(location(at))
                    continue
                lines.append(f"- {labels.get(kind, kind)} · {location(at)} · `{text}`")
            if shared:
                # The JSON retains the precise expression columns and edge order.
                refs = list(dict.fromkeys(at.rsplit(":", 1)[0] for at in shared))
                compact = {}
                for ref in refs:
                    file, number = ref.rsplit(":", 1)
                    compact.setdefault(file, []).append(number)
                lines.append("- 共用步骤 · " + " / ".join(file + " " + ", ".join(numbers)
                                                      for file, numbers in compact.items()))
        for issue in o["unknowns"]:
            lines.append(f"- Unknown · {location(issue['at'])} · {issue['text']}")
        lines.append("")
    return "\n".join(lines) + "\n"
