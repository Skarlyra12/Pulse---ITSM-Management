"""EP-01 static metrics for one implementation: python3 -I metrics.py <dfg.py> <test_dfg.py>."""

from __future__ import annotations

import ast
import json
import sys

BRANCHES = (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.BoolOp, ast.IfExp, ast.comprehension)


def code_lines(source):
    lines = [line.strip() for line in source.splitlines()]
    return sum(1 for line in lines if line and not line.startswith("#"))


def functions(tree):
    return [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]


def describe(path, tests=False):
    source = open(path, encoding="utf-8").read()
    tree = ast.parse(source)
    funcs = functions(tree)
    lengths = [f.end_lineno - f.lineno + 1 for f in funcs]
    complexity = [1 + sum(isinstance(n, BRANCHES) for n in ast.walk(f)) for f in funcs]
    params = [a for f in funcs for a in f.args.args + f.args.kwonlyargs if a.arg not in ("self", "cls")]
    result = {
        "code_lines": code_lines(source),
        "functions": len(funcs),
        "max_function_lines": max(lengths, default=0),
        "max_complexity": max(complexity, default=0),
        "docstrings": f"{sum(ast.get_docstring(f) is not None for f in funcs)}/{len(funcs)}",
    }
    if tests:
        result["test_methods"] = sum(f.name.startswith("test") for f in funcs)
        result["assertions"] = sum(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert")
            for n in ast.walk(tree)
        )
    else:
        result["annotated_params"] = f"{sum(a.annotation is not None for a in params)}/{len(params)}"
        result["annotated_returns"] = f"{sum(f.returns is not None for f in funcs)}/{len(funcs)}"
        result["third_party_imports"] = sorted(
            {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            | {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.level == 0}
            - set(sys.stdlib_module_names if hasattr(sys, "stdlib_module_names") else [])
            - {"__future__", "csv", "json", "sys", "datetime", "collections", "dataclasses", "typing",
               "argparse", "os", "pathlib", "io", "re", "enum", "functools", "itertools", "operator", "unittest",
               "tempfile", "contextlib", "textwrap", "math"}
        )
    return result


if __name__ == "__main__":
    print(json.dumps({"module": describe(sys.argv[1]), "tests": describe(sys.argv[2], tests=True)}, indent=1))
