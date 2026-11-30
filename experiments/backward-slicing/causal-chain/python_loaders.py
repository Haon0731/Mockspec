"""Resolve dynamic CUT entry calls from admitted test and source metadata."""
import ast
from copy import deepcopy
from types import SimpleNamespace

from fixed_line_loader import _bindings, _run_to_lookup, _Unsupported
from source_selection import _exec_source_span, _path_bindings, _string_value, python_dynamic_loader_evidence


def loaded_calls(tree, test, cut, selected, definitions):
    """Resolve loader-selected names at individual calls without executing test code."""
    names = set(definitions)
    counts = _bindings(tree)
    paths, _ = _path_bindings(tree, test.logical_path)
    paths = {k: v for k, v in paths.items() if counts[k] == 1}
    scope = [*tree.body, *selected.body]
    bindings = {}
    wrappers = {}
    imported = {alias.asname or alias.name for stmt in tree.body
                if isinstance(stmt, ast.ImportFrom) and stmt.module == "test_utils"
                for alias in stmt.names if alias.name == "load_function_from_source_ast"}
    def literal_target(value):
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in imported:
            if (counts[value.func.id] == 1 and len(value.args) >= 2
                    and _string_value(value.args[0], paths) == cut.logical_path
                    and isinstance(value.args[1], ast.Constant) and value.args[1].value in names):
                return value.args[1].value
        return None

    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or counts[fn.name] != 1 or fn.decorator_list:
            continue
        if not fn.body or not isinstance(fn.body[-1], ast.Return):
            continue
        if sum(isinstance(n, ast.Return) for n in ast.walk(fn)) != 1:
            continue
        local = {t.id: literal_target(stmt.value) for stmt in fn.body if isinstance(stmt, ast.Assign)
                 for t in stmt.targets if isinstance(t, ast.Name) and counts[t.id] == 1}
        value = fn.body[-1].value
        items = value.elts if isinstance(value, ast.Tuple) else [value]
        wrappers[fn.name] = [local.get(item.id) if isinstance(item, ast.Name) else literal_target(item)
                             for item in items]

    # Match file and source extent of inline exec. Empty masked branches have no effect.
    statements = [s for s in selected.body if not (isinstance(s, ast.If)
                  and all(isinstance(part, ast.Pass) for part in s.body + s.orelse))]
    body = SimpleNamespace(body=statements)
    exec_names = {}
    for index, stmt in enumerate(statements):
        if not isinstance(stmt, ast.Expr) or any(counts[k] for k in ("open", "exec", "compile")):
            continue
        try:
            span, ns = _run_to_lookup(body, index, paths.copy(), set(), set())
        except _Unsupported:
            continue
        if span.path == cut.logical_path and index + 1 < len(statements):
            exec_names[statements[index + 1].lineno] = (ns, span)

    for stmt in scope:
        if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
            continue
        target, value = stmt.targets[0], stmt.value
        targets = target.elts if isinstance(target, ast.Tuple) else [target]
        origins = [literal_target(value)]
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in wrappers:
            origins = wrappers[value.func.id]
        elif (isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name)
              and stmt.lineno in exec_names and value.value.id == exec_names[stmt.lineno][0]
              and isinstance(value.slice, ast.Constant)
              and value.slice.value in names and isinstance(target, ast.Name) and target.id == value.slice.value):
            span = exec_names[stmt.lineno][1]
            fn = definitions[target.id]
            if span.start <= fn.lineno <= fn.end_lineno <= span.end:
                origins = [target.id]
        for t, origin in zip(targets, origins):
            if isinstance(t, ast.Name) and origin and counts[t.id] == 1:
                bindings[t.id] = (origin, stmt.lineno)

    sites = {}
    for n in ast.walk(selected):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in bindings:
            origin, line = bindings[n.func.id]
            if line < n.lineno:
                sites[n.func.id, n.lineno] = origin
    sources = [dict(source_id=key, logical_path=src.logical_path, text=src.text)
               for key, src in (("test", test), ("mut", cut))]
    for row in python_dynamic_loader_evidence(sources):
        if row["status"] == "resolved" and row["function_key"] in names:
            for site in row["call_sites"]:
                if counts[site["name"]] == 1:
                    sites[site["name"], site["line"]] = row["function_key"]
    # A trusted symbol also identifies a same-named callable returned by a custom loader.
    symbol = getattr(cut, "symbol", None)
    dynamic = {fn.name for fn in tree.body if isinstance(fn, ast.FunctionDef)
               and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                       and n.func.id in imported | {"exec"} for n in ast.walk(fn))}
    if symbol in names and counts[symbol] == 1:
        for stmt in scope:
            if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                    and stmt.targets[0].id == symbol and isinstance(stmt.value, ast.Call)
                    and isinstance(stmt.value.func, ast.Name) and stmt.value.func.id in wrappers and stmt.value.func.id in dynamic):
                for n in ast.walk(selected):
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == symbol and n.lineno > stmt.lineno:
                        sites[symbol, n.lineno] = symbol
    return sites



def static_loader_sites(tree, test, cut, selected, static):
    """Validate a loader wrapping a fixed source slice in a staticmethod class."""
    counts = _bindings(tree)
    paths, _ = _path_bindings(tree, test.logical_path)
    loaders = {}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or not fn.body or counts[fn.name] != 1:
            continue
        match fn.body[-1]:
            case ast.Return(value=ast.Subscript(value=ast.Name(id=ns), slice=ast.Constant(value=str(owner)))):
                pass
            case _:
                continue
        copy = deepcopy(fn)
        reads = [n for n in ast.walk(copy) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "read_text" and isinstance(n.func.value, ast.Name)
                 and paths.get(n.func.value.id) == cut.logical_path and counts[n.func.value.id] == 1]
        if len(reads) != 1:
            continue
        wrapper = None
        for stmt in copy.body:
            if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                continue
            match stmt.value:
                case ast.Call(func=ast.Attribute(value=ast.Name(id="textwrap"), attr="dedent"), args=[expr]):
                    stmt.value = expr
                case ast.BinOp(left=ast.Constant(value=header), op=ast.Add(),
                               right=ast.Call(func=ast.Attribute(value=ast.Name(id="textwrap"), attr="indent"),
                                              args=[expr, ast.Constant(value="    ")])):
                    if header == f"class {owner}:\n    @staticmethod\n":
                        stmt.value = expr
                        wrapper = stmt.targets[0].id
        if wrapper is None or len(copy.body) < 2:
            continue
        match copy.body[-2]:
            case ast.Expr(value=ast.Call(func=ast.Name(id="exec"), args=[ast.Call(args=[code, _, _]), ast.Name(id=dest)]) as ex) if dest == ns:
                if not any(isinstance(n, ast.Name) and n.id == wrapper for n in ast.walk(code)):
                    continue
            case _:
                continue
        span = _exec_source_span(copy, ex, reads[0].lineno, len(cut.text.splitlines()))
        for key, method in static.items():
            if span == (method.lineno, method.end_lineno) and key.startswith(owner + "."):
                loaders[fn.name] = key
    sites = {}
    for stmt in selected.body:
        match stmt:
            case ast.Assign(targets=[ast.Name(id=var)], value=ast.Call(func=ast.Name(id=name))) if name in loaders and counts[var] == 1:
                key = loaders[name]
                for call in ast.walk(selected):
                    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                            and isinstance(call.func.value, ast.Name) and call.func.value.id == var
                            and call.func.attr == key.split(".")[1] and call.lineno > stmt.lineno):
                        sites[ast.unparse(call.func), call.lineno] = key
    return sites

