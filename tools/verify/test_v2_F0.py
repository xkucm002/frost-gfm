#!/usr/bin/env python3
"""Unit check for v2-F0: no run_log (or any other file) is opened at import time.

Static check only (CLAUDE.md: never import pipeline modules to inspect them).
For every ``src/**/*.py`` the module body is walked with ``ast``; statements inside
function / class definitions and inside ``if __name__ == "__main__":`` blocks are
skipped. Any remaining call to ``open(...)`` fails the check. For the seven scripts
that F0 touched, the check also asserts that ``_LOG`` is ``None`` at module level
and that ``main()`` declares ``global _LOG`` and opens ``run_log.txt``.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F0.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
F0_FILES = [
    "src/04_validate_szif.py", "src/05_robustness.py", "src/07_dose_response.py",
    "src/10_s2_validate.py", "src/tessera/t00_pilot.py", "src/tessera/t01_extract.py",
    "src/tessera/t02_validate.py",
]


def _is_main_guard(node: ast.stmt) -> bool:
    """True for ``if __name__ == "__main__":``."""
    return (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__")


def import_time_opens(tree: ast.Module) -> list[int]:
    """Line numbers of ``open(...)`` calls executed at import time."""
    hits: list[int] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            hits.append(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in tree.body:
        if not _is_main_guard(stmt):
            visit(stmt)
    return hits


def main_opens_log(tree: ast.Module) -> bool:
    """True if ``main`` has ``global _LOG`` and assigns ``_LOG = open(... run_log.txt ...)``."""
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            has_global = any(isinstance(n, ast.Global) and "_LOG" in n.names for n in ast.walk(node))
            has_open = any(
                isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_LOG" for t in n.targets)
                and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", "") == "open"
                and "run_log.txt" in ast.unparse(n.value)
                for n in ast.walk(node))
            return has_global and has_open
    return False


def module_log_is_none(tree: ast.Module) -> bool:
    """True if the module-level ``_LOG`` assignment is ``None``."""
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_LOG" for t in node.targets):
            return isinstance(node.value, ast.Constant) and node.value.value is None
    return False


def run() -> int:
    """Run all checks; return the number of failures."""
    failures = 0
    files = sorted((ROOT / "src").rglob("*.py"))
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        hits = import_time_opens(tree)
        rel = f.relative_to(ROOT).as_posix()
        if hits:
            failures += 1
            print(f"FAIL import-time open(): {rel} lines {hits}")
    for rel in F0_FILES:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        ok = module_log_is_none(tree) and main_opens_log(tree)
        print(f"{'ok  ' if ok else 'FAIL'} {rel}: _LOG=None at import, opened in main()")
        failures += 0 if ok else 1
    print(f"files scanned: {len(files)}; failures: {failures}")
    print("RESULT:", "PASS" if failures == 0 else "FAIL")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
