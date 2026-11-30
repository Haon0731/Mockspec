"""Offline delivery of archived v3 hints. No slicing or generation."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

LIMIT = 1500  # UTF-8 bytes, decimal KB
TEMPLATE = """Use these candidates to locate dependency receivers and trace stub results through guards to the visible assertions. [matches] identifies observations under which the slice listed a path. Check compatibility with their expected values, call order and boundary notes. Guard assertions describe branch polarity. Use the original slot protocol. Verify interactions only when the visible test goal supports them.

{brief}"""
BASE_END = b"\n\nNavigation evidence:\nnull\n"


def location(row):
    """Return a compact label, line, column and the verbatim fact."""
    coord, text = row.split("  ", 1)
    # Coordinates in the method file use the L-prefixed shorthand.
    if re.fullmatch(r"L\d+(?::\d+)?", coord):
        line, _, col = coord[1:].partition(":")
        return "L" + line, int(line), int(col or 0), text
    match = re.fullmatch(r"(.+?):(\d+)(?::(\d+))?", coord)
    file, line, col = match.groups()
    return f"{Path(file).name}:{line}", int(line), int(col or 0), text


def ordered(rows):
    return sorted(set(rows), key=lambda row: (location(row)[1:3], row))


def middle(text, size):
    data = text.encode()
    if len(data) <= size:
        return text
    side = (size - 3) // 2
    return data[:side].decode(errors="ignore") + "..." + data[-side:].decode(errors="ignore")


def guard(row, width=None):
    label, _, _, fact = location(row)
    kind, sep, expr = fact.removeprefix("requires ").partition(" · ")
    if width:
        expr = middle(expr, width)
    if kind in ("true", "false") and sep:
        return f"`assert{kind.title()}({label}: {expr})`"
    if kind == "one iteration":
        return f"{label} loop (1 iter: `{expr}`)"
    return f"{label} `{fact}`"


def path_contexts(paths):
    expanded = []
    for path in paths:
        rows = []
        for fact in path.get("context", []):
            ref = re.fullmatch(r".+?  shared with path (\d+), context (\d+)–(\d+)", fact)
            if ref:
                n, a, b = map(int, ref.groups())
                if not (1 <= n <= len(expanded) and 1 <= a <= b <= len(expanded[n-1])):
                    raise ValueError(f"invalid v3 context reference: {fact}")
                rows.extend(expanded[n-1][a-1:b])
            else:
                rows.append(fact)
        expanded.append(rows)
        yield path, rows


def inputs(context, outcome):
    by_line = defaultdict(list)
    helpers = {location(r)[3][7:] for r in context if "  enters " in r}
    selected = {location(r)[0]: location(r)[3].removeprefix("selected expression ")
                for r in context if "  selected expression " in r}
    for row in context + ([outcome] if outcome else []):
        label, _, _, fact = location(row)
        if fact.startswith("selected expression "):
            by_line[(location(row)[1], label)].append(selected[label])
            continue
        kind, _, expr = fact.partition(" ")
        if kind == "value" and label in selected and "?" in expr:
            continue
        if kind not in {"reads", "value", "returns", "may"}:
            continue
        if kind == "may":
            expr = expr.removeprefix("propagate ")
        # Only value-producing calls/reads. Normal-completion events have no
        # established value edge. CUT helper bodies are already expanded.
        if expr.split(" = ")[-1] in helpers or (kind != "reads" and not re.search(r"[\w$>]\s*\(", expr)):
            continue
        if row == outcome and expr.startswith("new ") and not re.search(r"\.\w+\(", expr):
            continue
        if kind == "reads" and expr.startswith("state "):
            continue
        by_line[(location(row)[1], label)].append(expr)
    result = []
    for (_, label), exprs in sorted(by_line.items()):
        distinct = dict.fromkeys(exprs)
        outer = [e for e in distinct if not any(e != other and e in other for other in distinct)]
        result.append((label, ", ".join(f"`{e}`" for e in outer)))
    return result


def collect(report):
    if report["schema"] != "mock-spec.causal-chain/3":
        raise ValueError("expected v3 hints")
    groups = {}
    unknowns = []
    for obs in report["observations"]:
        unknowns.extend(obs.get("unknowns", []))
        if not all(obs[k] for k in ("observation", "invocation", "method")):
            continue
        observations, paths = groups.setdefault((obs["invocation"], obs["method"]), ({}, {}))
        _, line, _, expression = location(obs["observation"])
        observations.setdefault(line, []).append(expression)
        for path, context in path_contexts(obs["paths"]):
            guards = tuple(ordered(path["conditions"]))
            deps = tuple(inputs(context, path["outcome"]))
            if guards or deps:
                key = path["outcome"], guards, deps
                paths.setdefault(key, set()).add(line)
    return groups, list(dict.fromkeys(unknowns))


def boundary(rows, compact):
    grouped = defaultdict(list)
    for row in rows:
        if "  " not in row:
            grouped[row]
            continue
        label, _, _, fact = location(row)
        reason, _, expr = fact.removeprefix("unknown ").partition(" · ")
        if compact:
            reason = {
                "observed accessor or conversion semantics unavailable": "accessor/conversion unknown",
                "state or alias has no established producing invocation": "state producer unknown",
                "external receiver state/result unresolved after visible calls": "receiver state/result unknown",
                "external result semantics unavailable": "external result unknown",
                "branch expansion limit reached here": "branch limit",
            }.get(reason, reason)
        grouped[reason].append(label if compact or not expr else f"{label} `{expr}`")
    parts = []
    for reason, labels in grouped.items():
        locations = list(dict.fromkeys(labels))
        if compact:
            files = defaultdict(list)
            for label in locations:
                file, _, line = label.rpartition(":")
                files[file].append(line)
            locations = [(file + ":" if file else "") + ",".join(lines)
                         for file, lines in files.items()]
        parts.append((reason + " " + ", ".join(locations)).strip())
    return "; ".join(parts)


def short_input(at, code):
    # Under budget pressure keep the actual receiver/call names at their
    # coordinates. The full expressions remain in the supplied source.
    names = re.findall(r"[\w$]+(?:\.[\w$]+)*(?:<>)?(?:\([\w.$]*\)|(?=\())", code)
    return at + " " + ", ".join(dict.fromkeys(names)) if names else at + " " + code


def render_brief(report):
    groups, unknowns = collect(report)
    candidates = []
    for group, (_, paths) in groups.items():
        for key, lines in sorted(paths.items(), key=lambda item: -len(item[1])):
            candidates.append((group, key, sorted(lines)))
    if not candidates:
        return None

    def implicit(candidate):
        outcome = candidate[1][0]
        return bool(outcome and location(outcome)[3].startswith("may propagate"))

    has_explicit = any(p[1][0] and location(p[1][0])[3].startswith(("returns ", "throws ", "raises ")) for p in candidates)
    folded = [p for p in candidates if has_explicit and implicit(p)]
    candidates = [p for p in candidates if p not in folded]
    candidates.sort(key=implicit)

    def format_view(selected, compact, width=None):
        blocks = []
        for group, (observations, _) in groups.items():
            subset = [p for p in selected if p[0] == group]
            if not subset:
                continue
            for title, row in zip(("Target invocation", "Method"), group):
                label, _, _, expr = location(row)
                blocks.append(f"{title}: {label}" + (f" `{expr}`" if compact < 2 else ""))
            lines = sorted({n for _, _, matches in subset for n in matches})
            blocks.append("Observations: " + ", ".join(
                f"L{n}" + (" " + " / ".join(f"`{e}`" for e in dict.fromkeys(observations[n]))
                            if compact == 0 else "") for n in lines))
            for index, (_, (outcome, guards, deps), matches) in enumerate(subset, 1):
                label, _, _, expr = location(outcome) if outcome else ("", 0, 0, "unknown")
                blocks.extend([
                    f"Path {index} [matches " + ", ".join(f"L{n}" for n in matches) + "]:",
                    f"- Target Outcome: {label} `{expr}`",
                    "- Required Guards: " + (" -> ".join(guard(row, width) for row in guards) or "none recorded"),
                    "- Dependency Inputs: " + ("; ".join(
                        f"{at} {code}" if compact < 3 else middle(short_input(at, code), width) if width else short_input(at, code) for at, code in deps) or "none recorded"),
                ])
        notes = boundary(unknowns, compact > 0)
        if width:
            parts = notes.split("; ")
            kept = []
            for part in parts:
                if len(("; ".join([*kept, part])).encode()) > 240:
                    break
                kept.append(part)
            if len(kept) < len(parts):
                kept.append(f"{len(parts) - len(kept)} more boundary notes omitted")
            notes = "; ".join(kept)
        if folded:
            notes = f"{len(folded)} implicit propagation paths folded. " + notes
        if len(selected) < len(candidates):
            omitted = dict.fromkeys(location(key[0])[0] + " " + location(key[0])[3]
                                    for group, key, lines in candidates
                                    if key[0] and (group, key, lines) not in selected
                                    and not any(p[0] == group and p[1][0] == key[0] for p in selected))
            exits = " (" + (middle("; ".join(omitted), 160) if width else "; ".join(omitted)) + ")" if omitted else ""
            notes = f"{len(candidates)-len(selected)} candidate paths omitted for size{exits}. " + notes
        if width:
            notes = "Long expressions abbreviated. " + notes
        if compact == 3:
            notes = "Inputs abbreviated. " + notes
        blocks.append("Boundary: " + (notes or "none recorded"))
        return "\n".join(blocks)

    # Try complete views before removing paths. Keep complete guards and
    # outcomes, even under pressure. Prefer distinct exits in a partial view.
    def fits(view):
        return len(view.encode()) <= LIMIT

    for compact in range(4):
        view = format_view(candidates, compact)
        if fits(view):
            return view
    seen = set()
    first, rest = [], []
    for candidate in candidates:
        key = candidate[0], candidate[1][0]
        (rest if key in seen else first).append(candidate)
        seen.add(key)
    best = []
    best_view = None
    for compact in (1, 2, 3):
        selected = []
        for candidate in sorted(first + rest, key=implicit):
            if fits(format_view(selected + [candidate], compact)):
                selected.append(candidate)
        if selected:
            # Prefer coverage, then earlier archived candidates on ties.
            rank = [sum(not implicit(p) for p in selected), len(selected), *[-candidates.index(p) for p in selected]]
            if rank > best:
                best, best_view = rank, format_view(selected, compact)
    if best_view:
        return best_view
    priority = sorted(first + rest, key=implicit)
    for limit, counts in ((LIMIT, (2, 1)), (2000, (1,))):
        for count in counts:
            for width in (120, 72, 40, 20):
                view = format_view(priority[:count], 3, width)
                if len(view.encode()) <= limit:
                    return view

    # Pathological identifiers, observation lists or thousands of guards can
    # exceed even the single-path ceiling. Keep all fields and signal omissions.
    group, (outcome, guards, deps), matches = priority[0]
    target, method = (middle(location(row)[0], 100) for row in group)
    lines = middle(", ".join(f"L{n}" for n in matches), 80)
    at, _, _, expr = location(outcome) if outcome else ("", 0, 0, "unknown")
    return "\n".join([
        f"Target invocation: {target}", f"Method: {method}", f"Observations: {lines}",
        f"Path 1 [matches {lines}]:", f"- Target Outcome: {middle(at, 80)} `{middle(expr, 400)}`",
        "- Required Guards: " + (middle(" -> ".join(guard(g, 60) for g in guards), 380) or "none recorded"),
        "- Dependency Inputs: " + (middle("; ".join(short_input(k, v) for k, v in deps), 320) or "none recorded"),
        f"Boundary: showing 1 of {len(candidates) + len(folded)} paths; ... marks budget omissions. "
        + middle(boundary(unknowns, True), 200),
    ])


TASK_GUIDANCE = """## MockSpec causal brief

- **Scope**: Use this brief only to choose dependency objects and stub behavior for `mock_stub.txt`.
- **Authority**: Check each candidate against the visible test and sanitized source. [matches] links a candidate to an observation. Guard polarity describes a branch condition. Boundary records limits on the evidence.
- **Slot boundary**: Decide what belongs in `verify.txt` independently, using the visible test intent and source. A call, read, count, order, or omitted path in this brief is never sufficient grounds for an interaction assertion.

"""


def render_workspace_task(base, report):
    """Append guidance to a matching frozen dual-file TASK.md only when the existing gate opens."""
    language = report["language"]
    header = f"You are editing one {language.capitalize()} benchmark test case: {report['case_id']}."
    if language not in {"java", "python"} or base.splitlines()[:1] != [header.encode()]:
        raise ValueError("expected the matching frozen TASK.md")
    brief = render_brief(report)
    if brief is None:
        return base
    return base + b"\n\n" + TASK_GUIDANCE.encode() + brief.encode() + b"\n"


def render_prompt(base, report):
    payload = json.loads(base.split(b"\n\nInput:\n", 1)[1].rsplit(b"\n\nNavigation evidence:\n", 1)[0])
    if not base.endswith(BASE_END) or any(payload[k] != report[k] for k in ("case_id", "language")):
        raise ValueError("expected matching Base prompt with empty navigation evidence")
    brief = render_brief(report)
    if brief is None:
        return base
    return base[:-len(b"null\n")] + TEMPLATE.format(brief=brief).encode() + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("hints", type=Path)
    parser.add_argument("--workspace-task", action="store_true", help="render the frozen dual-file TASK.md")
    args = parser.parse_args()
    render = render_workspace_task if args.workspace_task else render_prompt
    sys.stdout.buffer.write(render(args.base.read_bytes(), json.loads(args.hints.read_bytes())))
