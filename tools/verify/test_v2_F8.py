#!/usr/bin/env python3
"""Unit check for v2-F8: L2-normalised vectors before d_mahal and the Euclidean scores.

Part A (TESSERA, synthetic): ``compute_tessera_scores`` (with ``compute_deltas`` and
        ``metric_scores``) is executed from the source of src/tessera/t02_validate.py at
        commit be9bdbe (before F8) and from the working tree, each with stub
        CONFIG/log/header/fail (the module itself is never imported). Every cosine score
        must be identical (max |diff| < 1e-12); the Euclidean scores must equal a
        reference computed on L2-normalised vectors; d_mahal must be finite.
Part B (AEF, static): the lines of src/04_validate_szif.py and src/05_robustness.py that
        call ``cosine_distance(`` are unchanged since be9bdbe (cosine invariance), and
        both scripts L2-normalise before forming the d_mahal change vectors.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F8.py
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import numpy as np
from sklearn.covariance import LedoitWolf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from common.embed_eval import cosine_distance, f10_scores, l2_normalise  # noqa: E402

BASE_REV = "be9bdbe"
BASE = [2019, 2020, 2021, 2022, 2023]
EV = 2024
FUNCS = ["euclidean_distance", "compute_deltas", "metric_scores", "compute_tessera_scores"]


def git_show(rev: str, rel: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{rel}"], check=True,
                          capture_output=True, text=True).stdout


def load_funcs(src: str) -> dict:
    """Exec the needed function defs of t02 with stub globals."""
    tree = ast.parse(src)
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in FUNCS]

    def fail(msg):
        raise AssertionError(msg)

    ns = dict(np=np, cosine_distance=cosine_distance, l2_normalise=l2_normalise, LedoitWolf=LedoitWolf,
              f10_scores=f10_scores,  # v2-F10: called by compute_tessera_scores since 9b5a2bf
              CONFIG={"orchard": "o"}, log=lambda *a: None, header=lambda *a: None, fail=fail)
    exec(compile(ast.Module(body=body, type_ignores=[]), "t02_validate.py", "exec"), ns)
    ns["DIST_FNS"] = {"cosine": cosine_distance, "euclidean": ns["euclidean_distance"]}
    return ns


def part_a() -> int:
    import pandas as pd
    rng = np.random.default_rng(42)
    n, dim = 400, 32
    scale = rng.uniform(4, 28, n)[:, None]                       # TESSERA-like norms
    mu = rng.normal(size=(n, dim))
    E = {y: scale * (mu + 0.3 * rng.normal(size=(n, dim))) for y in BASE + [EV]}
    meta = pd.DataFrame({"KULTURANAZ": ["o"] * n})
    old = load_funcs(git_show(BASE_REV, "src/tessera/t02_validate.py"))["compute_tessera_scores"](E, meta, BASE, EV)
    new = load_funcs((ROOT / "src/tessera/t02_validate.py").read_text(encoding="utf-8"))[
        "compute_tessera_scores"](E, meta, BASE, EV)
    diffs = []
    for k in ("d_raw", "z_parcel", "d_excess", "d_event_m", "z_m", "d_excess_m"):
        diffs.append(np.nanmax(np.abs(new["cosine"][k] - old["cosine"][k])))
    for y in BASE:
        diffs.append(np.max(np.abs(new["cosine"]["loo_d"][y] - old["cosine"]["loo_d"][y])))
        diffs.append(np.max(np.abs(new["cosine"]["m_d"][y] - old["cosine"]["m_d"][y])))
    mx = float(max(diffs))
    En = {y: l2_normalise(E[y]) for y in E}
    s5 = sum(En[y] for y in BASE)
    ref_raw = np.linalg.norm(En[EV] - s5 / 5, axis=1)
    ref_loo = {y: np.linalg.norm(En[y] - (s5 - En[y]) / 4, axis=1) for y in BASE}
    e_diff = max(np.max(np.abs(new["euclidean"]["d_raw"] - ref_raw)),
                 *[np.max(np.abs(new["euclidean"]["loo_d"][y] - ref_loo[y])) for y in BASE])
    e_changed = np.max(np.abs(new["euclidean"]["d_raw"] - old["euclidean"]["d_raw"]))
    ok = mx < 1e-12 and e_diff < 1e-12 and np.isfinite(new["d_mahal"]).all() and e_changed > 0
    print(f"Part A: cosine max |new - old| = {mx:.3e}; Euclidean vs normalised reference "
          f"{e_diff:.3e}; Euclidean changed vs old {e_changed:.3e}; d_mahal finite "
          f"{bool(np.isfinite(new['d_mahal']).all())} -> {'ok' if ok else 'FAIL'}")
    return int(not ok)


def part_b() -> int:
    fails = 0
    for rel in ("src/04_validate_szif.py", "src/05_robustness.py"):
        old = [ln.strip() for ln in git_show(BASE_REV, rel).splitlines() if "cosine_distance(" in ln]
        new = [ln.strip() for ln in (ROOT / rel).read_text(encoding="utf-8").splitlines()
               if "cosine_distance(" in ln]
        txt = (ROOT / rel).read_text(encoding="utf-8")
        ok = old == new and "l2_normalise(E[" in txt
        print(f"{'ok  ' if ok else 'FAIL'} {rel}: cosine lines unchanged ({len(new)}), "
              f"L2-normalised before d_mahal: {'l2_normalise(E[' in txt}")
        fails += int(not ok)
    return fails


def main() -> int:
    fails = part_a() + part_b()
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
