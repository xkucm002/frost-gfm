#!/usr/bin/env python3
"""Unit check for v2-F3: common AEF/TESSERA population.

Part A (synthetic invariance): ``common.population.tessera_validity`` gives the same
mask as the original t02 step0c rule (copied below from commit 7d24797,
src/tessera/t02_validate.py:463-468) on 200 random (n_pixels_weighted, NaN) matrices.

Part B (real inputs, label-free counts; no score or AUC): the shared rule applied
to the original merged TESSERA parquets reproduces t02's original exclusion list
(``_frozen/.../results/tessera/t02_validate/excluded_parcels.csv``, 85 parcels).
With the v2-F6 labels the common orchard set and its eligible districts are
reported (district counting only).

Part C (static): every script that runs an AEF/TESSERA parcel-level analysis
refers to the common population.

``src/common/population.py`` has no import-time side effects (checked in
test_v2_F0.py); it is loaded from its file path only.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F3.py [--skip-real]
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "_frozen" / "2026-10-23"
TESSERA_DIR = ROOT / "data" / "raw" / "tessera" / "v1.1_dclimate"
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
EMB_COLS = [f"T{i:03d}" for i in range(128)]
ORCH = "ovocný sad"
SEED = 42


def load_population():
    """Load src/common/population.py from its path (side-effect-free module)."""
    spec = importlib.util.spec_from_file_location("population_v2", ROOT / "src" / "common" / "population.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def old_rule(npw_mat: np.ndarray, nan_mat: np.ndarray) -> np.ndarray:
    """Original t02 step0c rule (7d24797, t02_validate.py:463-468)."""
    median_npw = np.median(npw_mat, axis=1)
    low_mat = npw_mat < 0.5 * median_npw[:, None]
    invalid_mask = (nan_mat | low_mat).any(axis=1)
    return ~invalid_mask


def part_a(pop) -> int:
    """Synthetic equality of the shared and original rule."""
    rng = np.random.default_rng(SEED)
    fails = 0
    for _ in range(200):
        n = 300
        npw = rng.gamma(2.0, 20.0, size=(n, 6))
        npw[rng.random((n, 6)) < 0.03] *= 0.2
        nan = rng.random((n, 6)) < 0.01
        new, _low, _med = pop.tessera_validity(npw, nan)
        fails += int(not np.array_equal(new, old_rule(npw, nan)))
    print(f"Part A: 200 synthetic matrices, rule mismatches: {fails}")
    return fails


def part_b(pop) -> int:
    """Shared rule on the real TESSERA parquets vs the original exclusion list."""
    tv = pop.load_tessera_validity(TESSERA_DIR, YEARS, EMB_COLS)
    excl = pd.read_csv(FROZEN / "results" / "tessera" / "t02_validate" / "excluded_parcels.csv")
    got = set(tv.loc[~tv["tessera_valid"], "ID_DPB"])
    exp = set(excl["ID_DPB"])
    fails = int(got != exp)
    print(f"Part B: invalid by shared rule {len(got)}, original excluded_parcels.csv {len(exp)}, "
          f"identical: {got == exp}")
    gpkg = pyogrio.read_dataframe(FROZEN / "data" / "processed" / "lpis_filtered_national.gpkg",
                                  read_geometry=False, columns=["ID_DPB", "KULTURANAZ", "OKRES_KOD"])
    m = gpkg.merge(tv, on="ID_DPB", how="left")
    nan_valid = int(m["tessera_valid"].isna().sum())
    print(f"        parcels without a TESSERA row: {nan_valid}")
    fails += int(nan_valid != 0)
    common = m[m["tessera_valid"].astype(bool)]  # AEF is finite for all 18,718 (04 aborts on NaN)
    orch = common[common["KULTURANAZ"] == ORCH]
    print(f"        common parcels {len(common):,}; common orchards {len(orch):,}")
    return fails


def part_c() -> int:
    """Static: each analysis script refers to the common population."""
    files = ["src/04_validate_szif.py", "src/05_robustness.py", "src/07_dose_response.py",
             "src/10_s2_validate.py", "src/12_aggregation_test.py", "src/13_controls_ci.py",
             "src/tessera/t02_validate.py", "src/tessera/t05_controls_ci.py"]
    fails = 0
    for f in files:
        txt = (ROOT / f).read_text(encoding="utf-8")
        ok = "in_common" in txt or "common_population" in txt
        fails += 0 if ok else 1
        print(f"{'ok  ' if ok else 'FAIL'} {f} uses the common population")
    return fails


def main() -> int:
    """Run all parts."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-real", action="store_true")
    args = ap.parse_args()
    pop = load_population()
    fails = part_a(pop) + part_c()
    if not args.skip_real:
        fails += part_b(pop)
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
