#!/usr/bin/env python3
"""Parcel-level check: blind_v2 scores vs the pipeline score tables of a run.

Compares every score that blind_v2.all_scores() builds with the matching column of
results/04_validate_szif/parcel_scores.csv (AEF) and
results/tessera/t02_validate/tessera_parcel_scores.csv (TESSERA, suffix _cosine), on the
common population (in_common). Prints max |delta| and NaN counts per column.
Imports only tools/verify/blind_v2.py (independent code), never src/.

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B \
       tools/verify/blind_v2_scores_check.py --run runs/R2_20261023
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_v2 as bv  # noqa: E402

NAME_MAP = {"p_": "loo_d_", "m_": "m_d_"}


def pipeline_name(c: str) -> str:
    """Map a blind column name to the pipeline name (without the TESSERA suffix)."""
    for a, b in NAME_MAP.items():
        if c.startswith(a):
            return b + c[len(a):]
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R2_20261023")
    a = ap.parse_args()
    run = bv.REPO / a.run
    pop = pd.read_csv(run / "data/processed/common_population.csv").set_index("ID_DPB")
    common = pop.index[pop["in_common"].astype(bool)]
    aef_ids, EA, _ = bv.load_aef(bv.REPO / "data/raw/gee_exports")
    _, ET, _ = bv.load_tessera(run / "data/raw/tessera/v1.1_dclimate")
    ps = pd.read_csv(run / "results/04_validate_szif/parcel_scores.csv").set_index("ID_DPB")
    ts = pd.read_csv(run / "results/tessera/t02_validate/tessera_parcel_scores.csv").set_index("ID_DPB")
    worst = 0.0
    for nm, E, tab, suf in (("AEF", EA, ps, ""), ("TESSERA", ET, ts, "_cosine")):
        sc = bv.all_scores(E)
        sc.index = aef_ids
        sc = sc.loc[common]
        for c in sc.columns:
            pc = pipeline_name(c) + suf
            if pc not in tab.columns:
                print(f"{nm} {c}: pipeline column {pc} absent")
                continue
            p = tab.loc[common, pc].to_numpy(dtype=float)
            b = sc[c].to_numpy()
            nan_p, nan_b = int(np.isnan(p).sum()), int(np.isnan(b).sum())
            d = float(np.nanmax(np.abs(p - b)))
            worst = max(worst, d)
            print(f"{nm} {c:16s} vs {pc:24s} n={len(b)} NaN pipeline {nan_p} blind {nan_b} max|d| {d!r}")
    print(f"overall max |delta| = {worst!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
