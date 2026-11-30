"""Static evidence for open/read, fixed line slices and namespace lookups in masked tests."""
from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, replace
import posixpath
import textwrap


@dataclass(frozen=True)
class Span:
    path: str
    start: int
    end: int
    dedented: bool = False


@dataclass(frozen=True)
class FixedCall:
    span: Span
    function: str
    call: ast.Call

    def fact(self, source: str) -> list | None:
        lines = source.splitlines()
        s = self.span
        if not 1 <= s.start <= s.end <= len(lines):
            return None
        snippet = "\n".join(lines[s.start - 1:s.end])
        try:
            body = ast.parse(textwrap.dedent(snippet) if s.dedented else snippet).body
            tree = ast.parse(source)
        except SyntaxError:
            return None
        if len(body) != 1 or not isinstance(body[0], ast.FunctionDef):
            return None
        target = body[0]
        if target.name != self.function or target.decorator_list:
            return None
        # Match the complete original AST, including indentation-sensitive literals.
        # A truncated function can still parse as valid Python.
        for node in ast.walk(tree):
            if (isinstance(node, ast.FunctionDef) and not node.decorator_list
                    and node.lineno == s.start + target.lineno - 1
                    and node.end_lineno == s.start + target.end_lineno - 1
                    and ast.dump(node) == ast.dump(target)):
                return [self.call.lineno, self.call.func.id, s.path, node.lineno, node.name, node.end_lineno]
        return None


class _Unsupported(ValueError):
    pass


def _bindings(tree):
    names = Counter()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            names[n.id] += 1
        elif isinstance(n, ast.MatchMapping) and n.rest:
            names[n.rest] += 1
        elif isinstance(n, ast.arg):
            names[n.arg] += 1
        elif isinstance(n, ast.alias):
            names[n.asname or n.name.split('.')[0]] += 1
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                            ast.MatchAs, ast.MatchStar)) and n.name:
            names[n.name] += 1
    return names


def _value(n, env, modules):
    """Interpret only the syntax of the source-string pipeline, never its Python code."""
    def val(node):
        return _value(node, env, modules)

    match n:
        case ast.Constant(value=v) if type(v) in (str, int):
            return v
        case ast.Name(id=name) if name in env:
            return env[name]
        case ast.Tuple(elts=items) if items and all(isinstance(x, ast.Constant) and type(x.value) is int for x in items):
            return tuple(x.value for x in items)
        case ast.BinOp(left=a, op=ast.Sub(), right=b):
            left, right = val(a), val(b)
            if type(left) is int and type(right) is int:
                return left - right
        case ast.BinOp(left=a, op=ast.Mult(), right=b):
            if val(a) == "\n" and type(count := val(b)) is int and 0 <= count <= 100_000:
                return "\n" * count
        case ast.BinOp(left=a, op=ast.Add(), right=b):
            left, right = val(a), val(b)
            if isinstance(left, str) and not left.removeprefix("from __future__ import annotations\n").strip("\n"):
                if isinstance(right, Span):
                    return right
                if isinstance(right, str) and not right.strip("\n"):
                    return left + right
        case ast.Call(func=ast.Attribute(value=ast.Call(func=ast.Name(id="open"), args=[path],
                keywords=[ast.keyword(arg="encoding", value=ast.Constant(value="utf-8"))]), attr="read"),
                args=[], keywords=[]):
            path = val(path)
            if isinstance(path, str) and path.endswith(".py") and not path.startswith(("/", "../")) and posixpath.normpath(path) == path:
                return ("read", path)
        case ast.Call(func=ast.Attribute(value=reader, attr="splitlines"), args=[], keywords=[]):
            origin = val(reader)
            if isinstance(origin, tuple) and origin[:1] == ("read",):
                return ("lines", origin[1])
        case ast.Subscript(value=base, slice=ast.Slice(lower=a, upper=b, step=None)):
            origin, lo, hi = val(base), val(a), val(b)
            if isinstance(origin, tuple) and origin[:1] == ("lines",) and type(lo) is int and type(hi) is int and 0 <= lo < hi:
                return ("slice", Span(origin[1], lo + 1, hi))
        case ast.Call(func=ast.Attribute(value=ast.Constant(value="\n"), attr="join"), args=[part], keywords=[]):
            result = val(part)
            if isinstance(result, tuple) and result[:1] == ("slice",):
                return result[1]
        case ast.Call(func=ast.Attribute(value=ast.Name(id="textwrap"), attr="dedent"), args=[part], keywords=[]) if "textwrap" in modules:
            result = val(part)
            if isinstance(result, Span):
                return replace(result, dedented=True)
        case ast.Call(func=ast.Attribute(value=ast.Attribute(value=ast.Name(id="os"), attr="path"),
                                         attr=op), args=args, keywords=[]) if "os" in modules:
            parts = [val(a) for a in args]
            if all(isinstance(v, str) for v in parts):
                if op == "dirname" and len(parts) == 1:
                    return posixpath.dirname(parts[0])
                if op == "join" and parts:
                    return posixpath.join(*parts)
                if op == "abspath" and len(parts) == 1:
                    return posixpath.normpath(parts[0])
    raise _Unsupported


def _run_to_lookup(fn, index, env, modules, namespace_args):
    """Follow straight-line assignments up to exec and its immediately following lookup."""
    namespaces = set(namespace_args)
    for stmt in fn.body[:index]:
        if isinstance(stmt, ast.Pass):
            continue
        if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
            raise _Unsupported
        target = stmt.targets[0]
        if isinstance(target, ast.Name) and isinstance(stmt.value, ast.Dict):
            namespaces.add(target.id)
            env.pop(target.id, None)
            continue
        value = _value(stmt.value, env, modules)
        if isinstance(target, ast.Tuple) and not (isinstance(value, tuple) and all(type(x) is int for x in value)):
            raise _Unsupported
        names = target.elts if isinstance(target, ast.Tuple) else [target]
        values = value if isinstance(target, ast.Tuple) and isinstance(value, tuple) else (value,)
        if len(names) != len(values) or not all(isinstance(name, ast.Name) for name in names):
            raise _Unsupported
        for name, item in zip(names, values):
            namespaces.discard(name.id)
            env[name.id] = item
    match fn.body[index]:
        case ast.Expr(value=ast.Call(func=ast.Name(id="exec"), args=[
                ast.Call(func=ast.Name(id="compile"), args=[code, filename, ast.Constant(value="exec")], keywords=[]),
                ast.Name(id=ns)], keywords=[])) if ns in namespaces:
            span = _value(code, env, modules)
            if isinstance(span, Span) and span.path == _value(filename, env, modules):
                return span, ns
    raise _Unsupported


def fixed_line_calls(text: str, test_path: str, symbol: str) -> list[FixedCall]:
    if "open" not in text or "exec" not in text:
        return []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    bindings = _bindings(tree)
    if any(bindings[n] for n in ("open", "exec", "compile", "__file__", "__builtins__", "*")):
        return []
    if any(isinstance(n, (ast.Global, ast.Nonlocal)) or isinstance(n, ast.Attribute)
           and (isinstance(n.ctx, (ast.Store, ast.Del)) or n.attr in {"chdir", "patch", "setattr"})
           for n in ast.walk(tree)):
        return []
    if any(isinstance(n, ast.Name) and n.id in {"globals", "locals", "setattr", "delattr", "__builtins__"}
           for n in ast.walk(tree)):
        return []
    if sum(isinstance(n, ast.Name) and n.id == "exec" for n in ast.walk(tree)) != 1:
        return []
    modules = {a.name for n in tree.body if isinstance(n, ast.Import)
               for a in n.names if not a.asname and bindings[a.name] == 1}
    env = {"__file__": test_path}
    functions = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef) and bindings[f.name] == 1}
    test = functions.get(symbol)
    if test is None:
        return []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            name = stmt.targets[0].id
            if bindings[name] == 1 and isinstance(stmt.value, ast.Constant):
                env[name] = stmt.value.value
    results = []
    for j, assignment in enumerate(test.body):
        if isinstance(assignment, (ast.Return, ast.Raise)):
            break
        if not isinstance(assignment, ast.Assign) or len(assignment.targets) != 1:
            continue
        bound = assignment.targets[0]
        if not isinstance(bound, ast.Name) or bindings[bound.id] != 1:
            continue
        fn, index, lookup, ns_args = test, j - 1, assignment.value, set()
        if isinstance(lookup, ast.Call) and isinstance(lookup.func, ast.Name) and lookup.func.id in functions:
            fn = functions[lookup.func.id]
            if (fn is test or fn.decorator_list or len(fn.body) < 2 or not isinstance(fn.body[-1], ast.Return)
                    or fn.args.posonlyargs or fn.args.vararg or fn.args.kwonlyargs or fn.args.kwarg
                    or lookup.keywords or len(fn.args.args) != len(lookup.args)):
                continue
            ns_args = {arg.arg for arg, actual in zip(fn.args.args, lookup.args) if isinstance(actual, ast.Dict)}
            index, lookup = len(fn.body) - 2, fn.body[-1].value
        if index < 0 or not isinstance(lookup, ast.Subscript) or not isinstance(lookup.value, ast.Name):
            continue
        if not isinstance(lookup.slice, ast.Constant) or not isinstance(lookup.slice.value, str):
            continue
        try:
            span, namespace = _run_to_lookup(fn, index, env.copy(), modules, ns_args)
        except _Unsupported:
            continue
        if lookup.value.id != namespace:
            continue
        # Only immediate test statements prove invocation here. A nested function,
        # comprehension, short-circuit branch or dead statement need not execute.
        for stmt in test.body[j + 1:]:
            if isinstance(stmt, ast.Pass):
                continue
            if not isinstance(stmt, (ast.Assert, ast.Expr, ast.Assign)):
                break
            value = stmt.test if isinstance(stmt, ast.Assert) else stmt.value
            if isinstance(value, ast.Compare):
                value = value.left
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == bound.id:
                results.append(FixedCall(span, lookup.slice.value, value))
    return results
