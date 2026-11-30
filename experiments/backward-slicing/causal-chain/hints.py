"""Render one bounded slice into the frozen v3 observation format."""


from difflib import SequenceMatcher


def compact_contexts(paths):
    """Reuse contiguous context lines from the first path with the same outcome."""
    first_by_outcome = {}
    for number, path in enumerate(paths, 1):
        rows = path.get("context", [])
        if not rows or not path["outcome"]:
            continue
        if path["outcome"] not in first_by_outcome:
            first_by_outcome[path["outcome"]] = (number, rows)
            continue
        first, source = first_by_outcome[path["outcome"]]
        compact = []
        end = 0
        for start, index, size in SequenceMatcher(None, source, rows, autojunk=False).get_matching_blocks():
            if size < 2:
                continue
            anchor = rows[index].split("  ", 1)[0]
            compact.extend(rows[end:index])
            compact.append(f"{anchor}  shared with path {first}, context {start + 1}–{start + size}")
            end = index + size
        path["context"] = compact + rows[end:]


def hint(record, declaration):
    obs = record["observation"]
    cut = declaration.split("  ", 1)[0].rsplit(":", 1)[0] if declaration else None

    def located(row, label, expression=None):
        file, line, column = row["at"].rsplit(":", 2)
        at = f"L{line}:{column}" if file == cut else row["at"]
        text = row["text"] if expression is None else expression
        return f"{at}  {label} {text}"

    invocation = record["invocation"]
    observation = None
    if obs["channel"] != "entry":
        observation = f"{obs['at']}  {obs['read']}"
        for guard in obs["conditions"]:
            observation += "  [" + located(guard, "test guard") + "]"
    result = dict(observation=observation, invocation=(
        f"{invocation['at']}  {invocation['call']}" if invocation else None),
        method=declaration, paths=[])
    labels = {"throw": "throws", "return": "returns", "state": "reads state",
              "propagate": "may propagate", "helper": "enters", "bind": "value",
              "input": "input", "test_argument": "test argument", "input_origin": "input origin",
              "selection": "selected expression",
              "input_context": "prior call on test argument (effect unknown)",
              "initial": "initialized by", "catch": "catches", "call": "reads"}
    for path in record["paths"]:
        rows = [record["facts"][str(i)] for i in path["steps"]]
        conditions, context, outcome = [], [], None
        for index, row in enumerate(rows):
            kind, code = row["kind"], row["text"]
            if kind == "guard":
                conditions.append(located(row, "requires"))
                continue
            if index == 0 and not path.get("partial") and kind in {"return", "throw", "state", "propagate"}:
                outcome = located(row, labels[kind])
            elif kind == "call" and any(
                other["kind"] in {"bind", "return", "guard", "propagate", "throw"}
                and other["at"].rsplit(":", 1)[0] == row["at"].rsplit(":", 1)[0]
                and code in other["text"] for other in rows
            ):
                continue
            else:
                context.append(located(row, labels.get(kind, kind)))
        for index in path["on_path"]:
            row = record["facts"][str(index)]
            context.append(located(row, "on path", row["text"]))
        view = dict(conditions=list(dict.fromkeys(conditions)), outcome=outcome)
        if context:
            view["context"] = list(dict.fromkeys(context))
        if view not in result["paths"]:
            result["paths"].append(view)
    compact_contexts(result["paths"])
    unknowns = [located(row, "unknown") for row in record["unknowns"]]
    if obs.get("projection") and not any("observed accessor or conversion semantics" in row for row in unknowns):
        unknowns.append(f"{obs['at']}  unknown mapping from the CUT return through the observed accessor or conversion")
    if unknowns:
        result["unknowns"] = unknowns
    return result
