"""Compare module-level path constants before and after the D1 path refactor.

For every script in ``src/`` the module-level statements that define paths are
evaluated statically (imports of os/sys/pathlib/config/tessera, ``sys.path``
manipulations and assignments). This is done once on a pristine checkout of a
git revision (the pre-refactor code) and once on a copy of the working tree,
each in a fresh subprocess so that ``config`` / ``config_tessera`` are not
shared. Both trees are temporary copies and ``open`` is blocked during
evaluation: several scripts open (and truncate) ``run_log.txt`` in a
module-level assignment, and an earlier version of this tool truncated six
original run logs that way (restored from _frozen, see 06_refactor_note.md). Values that
are relative paths (cwd-relative scripts 00b and 02b) are resolved against the
repo root, which is where those scripts must be run from.

Usage (from the repo root)::

    PYTHONDONTWRITEBYTECODE=1 python tools/verify/path_table.py \
        --base-rev <rev> [--frost-out runs/R1_20261023] > table.md
"""
from __future__ import annotations

import argparse
import ast
import builtins
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ALLOWED_IMPORTS = {"os", "sys", "pathlib", "config", "tessera", "tessera.config_tessera"}


def _is_syspath_call(node: ast.stmt) -> bool:
    """Return True if ``node`` is an expression statement ``sys.path.insert/append(...)``."""
    if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)):
        return False
    f = node.value.func
    return (isinstance(f, ast.Attribute) and f.attr in {"insert", "append"}
            and isinstance(f.value, ast.Attribute) and f.value.attr == "path"
            and isinstance(f.value.value, ast.Name) and f.value.value.id == "sys")


def _pathlike(v: object) -> bool:
    """Heuristic: a Path, or a str that looks like a filesystem path."""
    if isinstance(v, Path):
        return True
    return isinstance(v, str) and ("/" in v) and not v.startswith(("http", "GOOGLE/", "COPERNICUS/"))


def evaluate_file(script: Path, tree_root: Path) -> dict[str, str]:
    """Statically evaluate path-defining module-level statements of one script.

    Parameters
    ----------
    script : Path
        Script file inside ``tree_root``.
    tree_root : Path
        Root of the code tree; relative path values are resolved against it.

    Returns
    -------
    dict[str, str]
        ``{name or name[key]: absolute path string with tree_root shown as <ROOT>}``.
    """
    src = script.read_text(encoding="utf-8")
    mod = ast.parse(src)
    def _blocked_open(*args: object, **kwargs: object) -> None:
        raise PermissionError("open() is blocked in path_table evaluation")

    safe_builtins = dict(vars(builtins), open=_blocked_open)
    ns: dict[str, object] = {"__file__": str(script), "__name__": "__pathtable__",
                             "__builtins__": safe_builtins}
    for node in mod.body:
        keep = False
        if isinstance(node, ast.Import):
            keep = all(a.name in ALLOWED_IMPORTS for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            keep = (node.module or "") in ALLOWED_IMPORTS or (node.module or "").startswith("tessera.config")
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            keep = True
        elif _is_syspath_call(node):
            keep = True
        if not keep:
            continue
        try:
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(script), "exec"), ns)
        except Exception:  # noqa: BLE001 - non-path assignments may fail; skip them
            pass

    out: dict[str, str] = {}

    def norm(v: object) -> str:
        p = Path(v)  # type: ignore[arg-type]
        if not p.is_absolute():
            p = tree_root / p
        s = str(p)
        return s.replace(str(tree_root), "<ROOT>", 1)

    for k, v in ns.items():
        if k.startswith("__"):
            continue
        if _pathlike(v):
            out[k] = norm(v)
        elif isinstance(v, dict):
            for kk, vv in v.items():
                if _pathlike(vv):
                    out[f"{k}[{kk}]"] = norm(vv)
    return out


def run_tree(tree_root: Path, env_extra: dict[str, str]) -> dict[str, dict[str, str]]:
    """Evaluate every script of a tree, one subprocess per script."""
    res: dict[str, dict[str, str]] = {}
    scripts = sorted(p for p in (tree_root / "src").rglob("*.py") if "__pycache__" not in p.parts)
    env = {k: v for k, v in os.environ.items() if k not in {"FROST_OUT", "FROST_ROOT"}}
    env.update(env_extra)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for s in scripts:
        rel = str(s.relative_to(tree_root))
        code = (f"import sys, json; sys.path.insert(0, {str(Path(__file__).parent)!r}); "
                f"import path_table as t; from pathlib import Path; "
                f"print(json.dumps(t.evaluate_file(Path({str(s)!r}), Path({str(tree_root)!r}))))")
        r = subprocess.run([sys.executable, "-B", "-c", code], cwd=tree_root, env=env,
                           capture_output=True, text=True)
        if r.returncode != 0:
            res[rel] = {"<error>": r.stderr.strip().splitlines()[-1] if r.stderr else "?"}
        else:
            res[rel] = json.loads(r.stdout.strip().splitlines()[-1])
    return res


def main() -> None:
    """Print a markdown before/after table of every path constant."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-rev", required=True, help="git revision of the pre-refactor code")
    ap.add_argument("--frost-out", default=None, help="also show values with this FROST_OUT")
    a = ap.parse_args()
    repo = Path.cwd().resolve()
    with tempfile.TemporaryDirectory() as td:
        old_root = Path(td) / "old"
        old_root.mkdir()
        arch = subprocess.run(["git", "archive", a.base_rev, "src", "config.py"],
                              cwd=repo, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(old_root)], input=arch, check=True)
        old = run_tree(old_root, {})
        new_root = Path(td) / "new"
        new_root.mkdir()
        subprocess.run(["cp", "-r", str(repo / "src"), str(repo / "config.py"), str(new_root)], check=True)
        new = run_tree(new_root, {})
        alt = run_tree(new_root, {"FROST_OUT": a.frost_out}) if a.frost_out else {}

    hdr = "| script | constant | original | refactored, FROST_OUT unset | equal |"
    if a.frost_out:
        hdr += f" with FROST_OUT={a.frost_out} |"
    print(hdr)
    print("|" + "---|" * (hdr.count("|") - 1))
    n_eq = n_ne = 0
    for rel in sorted(old):
        for name in sorted(old[rel]):
            o = old[rel][name]
            nv = new.get(rel, {}).get(name, "(missing)")
            eq = o == nv
            n_eq += eq
            n_ne += not eq
            row = f"| {rel} | `{name}` | `{o}` | `{nv}` | {'yes' if eq else '**NO**'} |"
            if a.frost_out:
                row += f" `{alt.get(rel, {}).get(name, '(missing)')}` |"
            print(row)
    print(f"\nTotal constants: {n_eq + n_ne}; equal: {n_eq}; different: {n_ne}")


if __name__ == "__main__":
    main()
