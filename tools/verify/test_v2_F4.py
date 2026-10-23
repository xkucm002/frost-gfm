#!/usr/bin/env python3
"""Unit check for v2-F4: decision rule under both readings, label, A1 fallback.

Part A: ``agg_eval.decision_rule_conditions`` truth table (point vs CI-lower-bound
        reading, NaN -> False) on hand-made values.
Part B (static): no "PRE-DECLARED"/"pre-declared" string is left in src/; 12, 13, t04
        and t05 log ``agg_eval.DECISION_RULE_LABEL``; 13 and t05 write
        MAIN_decision_rule.csv (not MAIN_verdict.csv); the A1 levels in 13 and t05 are
        [(Y, OKRES_KOD, KULTURANAZ), (Y, OKRES_KOD), (Y)] (``ast.literal_eval``).
Part C (synthetic): ``controls.select_stratification_level`` with too few eligible
        (Y, OKRES_KOD, KULTURANAZ) strata falls back to (Y, OKRES_KOD), not to
        (Y, KULTURANAZ).

Only side-effect-free common modules are loaded (see test_v2_F0.py).

Usage:
    .venv/bin/python -B tools/verify/test_v2_F4.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from common import agg_eval, controls  # noqa: E402

LEVELS = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]


def part_a() -> int:
    f = agg_eval.decision_rule_conditions
    cases = [
        ((0.56, 0.51, 0.02, 0.001, 0.55, 0.52), True, True),
        ((0.56, 0.49, 0.02, -0.01, 0.55, 0.48), True, False),
        ((0.56, 0.49, -0.01, -0.03, 0.55, 0.48), False, False),
        ((np.nan, np.nan, 0.02, 0.01, 0.55, 0.52), False, False),
        ((0.5, 0.45, 0.0, -0.02, 0.6, 0.55), False, False),   # strict inequalities
    ]
    fails = 0
    for args, exp_point, exp_low in cases:
        r = f(*args)
        ok = r["all_point"] == exp_point and r["all_ci_low"] == exp_low
        fails += 0 if ok else 1
        print(f"{'ok  ' if ok else 'FAIL'} {args} -> point {r['all_point']}, ci_low {r['all_ci_low']}")
    return fails


def a1_levels(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "A1_LEVELS_FULL" for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def part_b() -> int:
    fails = 0
    hits = [f"{p.relative_to(ROOT)}:{i}" for p in (ROOT / "src").rglob("*.py")
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if re.search(r"pre-?declared", line, re.I)]
    print(f"{'ok  ' if not hits else 'FAIL'} PRE-DECLARED strings left in src/: {hits}")
    fails += int(bool(hits))
    for rel in ("src/12_aggregation_test.py", "src/13_controls_ci.py",
                "src/tessera/t04_aggregation_test.py", "src/tessera/t05_controls_ci.py"):
        txt = (ROOT / rel).read_text(encoding="utf-8")
        ok = "agg_eval.DECISION_RULE_LABEL" in txt
        print(f"{'ok  ' if ok else 'FAIL'} {rel} logs DECISION_RULE_LABEL")
        fails += int(not ok)
    for rel in ("src/13_controls_ci.py", "src/tessera/t05_controls_ci.py"):
        p = ROOT / rel
        txt = p.read_text(encoding="utf-8")
        ok = '"MAIN_decision_rule.csv"' in txt and '"MAIN_verdict.csv"' not in txt
        lv = a1_levels(p)
        ok2 = lv == LEVELS
        print(f"{'ok  ' if ok else 'FAIL'} {rel} writes MAIN_decision_rule.csv")
        print(f"{'ok  ' if ok2 else 'FAIL'} {rel} A1_LEVELS_FULL = {lv}")
        fails += int(not ok) + int(not ok2)
    print(f"     DECISION_RULE_LABEL = {agg_eval.DECISION_RULE_LABEL!r}")
    return fails


def part_c() -> int:
    rng = np.random.default_rng(42)
    rows = []
    pid = 0
    for d in range(6):                     # 6 districts x 2 classes, 1 year
        for cls in ("a", "b"):
            n_pos = 6                      # < 10 per (Y, district, class) ...
            for lab, n in ((1, n_pos), (0, 30)):
                for _ in range(n):
                    rows.append(dict(ID_DPB=pid, Y=2022, OKRES_KOD=d, KULTURANAZ=cls, label=lab,
                                     score=rng.normal(lab * 0.3, 1)))
                    pid += 1
    pool = pd.DataFrame(rows)              # ... but 12 positives per (Y, district)
    sel = controls.select_stratification_level(pool, "label", LEVELS, 10, 5, 50, 42, log=lambda *a: None)
    ok = sel["level_name"] == "(Y, OKRES_KOD)"
    print(f"{'ok  ' if ok else 'FAIL'} fallback level chosen: {sel['level_name']} "
          f"({sel['n_eligible']} eligible strata)")
    res = controls.a1_cluster_auc(pool, sel, 10, 50, 42)
    print(f"     cluster AUC on the fallback level: {res['auc']:.4f} "
          f"[{res['ci_low_two_stage']:.4f}, {res['ci_high_two_stage']:.4f}]")
    return int(not ok)


def main() -> int:
    fails = part_a() + part_b() + part_c()
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
