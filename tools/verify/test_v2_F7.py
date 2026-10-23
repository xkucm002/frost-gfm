#!/usr/bin/env python3
"""Unit check for v2-F7: positive-control change years (D6) and the two stability
definitions.

Part A (synthetic): ``controls.derive_stability_groups`` on hand-made dates gives the
        documented groups (stable_full = both dates <= 2019-01-01; culture_change =
        KULTURAOD > 2019-01-01; edit_only otherwise; NaT -> none).
Part B (static): ``A1_CHANGE_YEARS`` in 13 and t05 (``ast.literal_eval``) is
        {"2020-2024 (primary, D6)": (2020, 2024), "2019-2024 (sensitivity)": (2019, 2024)}
        with the primary set first; both scripts tag every A1 row with `change_years`.
Part C (real inputs, counts only; no score or AUC): positives per change year in the
        common population from the original lpis_dates.csv and the shared TESSERA
        validity rule, primary vs sensitivity.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F7.py [--skip-real]
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from common import controls, population  # noqa: E402

EXPECTED = {"2020-2024 (primary, D6)": (2020, 2024), "2019-2024 (sensitivity)": (2019, 2024)}
FROZEN = ROOT / "_frozen" / "2026-10-23"


def part_a() -> int:
    df = pd.DataFrame({
        "ID_DPB": [1, 2, 3, 4, 5],
        "PLATNYOD": pd.to_datetime(["2015-01-01", "2020-05-01", "2018-01-01", "2021-01-01", None]),
        "KULTURAOD": pd.to_datetime(["2010-01-01", "2010-01-01", "2019-06-01", "2023-03-01", "2010-01-01"]),
    })
    g = controls.derive_stability_groups(df)
    exp = {"stable_full": [True, False, False, False, False],
           "edit_only": [False, True, False, False, False],
           "culture_change": [False, False, True, True, False]}
    fails = sum(int(g[k].tolist() != v) for k, v in exp.items())
    cy = g["change_year"].tolist()
    fails += int(not (cy[2] == 2019 and cy[3] == 2023 and pd.isna(cy[0])))
    print(f"Part A: stability groups {'ok' if fails == 0 else 'FAIL'}: "
          f"{g[['stable_full', 'edit_only', 'culture_change', 'change_year']].to_dict('list')}")
    return fails


def part_b() -> int:
    fails = 0
    for rel in ("src/13_controls_ci.py", "src/tessera/t05_controls_ci.py"):
        p = ROOT / rel
        tree = ast.parse(p.read_text(encoding="utf-8"))
        val = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "A1_CHANGE_YEARS" for t in node.targets):
                val = ast.literal_eval(node.value)
        ok = val == EXPECTED and list(val)[0].startswith("2020-2024")
        tagged = p.read_text(encoding="utf-8").count("change_years=") >= 3
        print(f"{'ok  ' if ok and tagged else 'FAIL'} {rel}: A1_CHANGE_YEARS {val}; rows tagged {tagged}")
        fails += int(not (ok and tagged))
    return fails


def part_c() -> None:
    tv = population.load_tessera_validity(ROOT / "data" / "raw" / "tessera" / "v1.1_dclimate",
                                          [2019, 2020, 2021, 2022, 2023, 2024], [f"T{i:03d}" for i in range(128)])
    gpkg = pyogrio.read_dataframe(FROZEN / "data" / "processed" / "lpis_filtered_national.gpkg",
                                  read_geometry=False, columns=["ID_DPB", "KULTURANAZ", "OKRES_KOD"])
    dates = pd.read_csv(FROZEN / "data" / "processed" / "lpis_dates.csv")
    for c in ("PLATNYOD", "KULTURAOD"):
        dates[c] = pd.to_datetime(dates[c], errors="coerce")
    m = gpkg.merge(dates, on="ID_DPB").merge(tv, on="ID_DPB")
    m = m[m["tessera_valid"]].reset_index(drop=True)
    g = controls.derive_stability_groups(m)
    pos = g[g["culture_change"] & g["change_year"].notna()]
    vc = pos["change_year"].astype(int).value_counts().sort_index().to_dict()
    print(f"Part C: common population {len(m):,}; positives by change year {vc}; "
          f"primary (2020-2024) {sum(v for k, v in vc.items() if 2020 <= k <= 2024):,}, "
          f"sensitivity (2019-2024) {sum(vc.values()):,}; negatives (stable_full) {int(g['stable_full'].sum()):,}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-real", action="store_true")
    args = ap.parse_args()
    fails = part_a() + part_b()
    if not args.skip_real:
        part_c()
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
