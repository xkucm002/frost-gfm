#!/usr/bin/env python3
"""Compare tools/verify/blind_v2.py output with the pipeline MAIN tables of a run.

Point estimates: |delta| < 1e-9 required. Two-stage CI bounds: |delta| < 0.01 required for E1
and E2 (task 3b.1a); reported for every other quantity. Reads only CSV files (float_precision="round_trip", so stored strings are parsed exactly).

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B \
       tools/verify/blind_v2_compare.py --blind <blind csv> --run runs/R2_20261023 --out <csv>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CONTRAST = {"E2": "matched (v2-F1, E2)", "Contrast_fd": "fd (F10a)",
            "Contrast_m_placebo": "placebo_2023 (F10b)", "D_placebo": "D_placebo (F10b)",
            "Contrast_m_excl2021": "excl_2021 (F10c)"}
AUCQ = {"E1": "d_event_m", "AUC_fd_2024": "fd_2024", "E1_placebo": "plc_d_event_m",
        "E1_excl2021": "x21_d_event_m", "AUC_d_raw": "d_raw"}
PREFIX = {"p_": "loo_d_", "m_": "m_d_"}


def pipe_score(name: str, model: str) -> str:
    """Pipeline score name of a blind score column."""
    for a, b in PREFIX.items():
        if name.startswith(a):
            name = b + name[len(a):]
            break
    if model == "TESSERA" and name not in ("d_event_m", "d_raw"):
        name += "_cosine"
    return name


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind", required=True)
    ap.add_argument("--run", default="runs/R2_20261023")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run = REPO / a.run / "results"
    bl = pd.read_csv(a.blind, float_precision="round_trip")
    src = {"AEF": run / "13_controls_ci", "TESSERA": run / "tessera/t05_controls_ci"}
    rows = []
    for model, d in src.items():
        auc = pd.read_csv(d / "MAIN_auc_two_stage.csv", float_precision="round_trip")
        auc = auc[(auc["model"] == model) & (auc["metric"] == "cosine")]
        con = pd.read_csv(d / "MAIN_contrast.csv", float_precision="round_trip")
        con = con[(con["model"] == model) & (con["metric"] == "cosine")]
        for _, r in bl[bl["model"] == model].iterrows():
            q = r["quantity"]
            if q in CONTRAST:
                m = con[con["contrast_type"] == CONTRAST[q]]
                val, srcf = "contrast", d / "MAIN_contrast.csv"
                key = f"contrast_type={CONTRAST[q]}"
            else:
                sname = AUCQ.get(q) or q[4:-1]
                sname = pipe_score(sname, model) if q not in AUCQ or model == "TESSERA" else sname
                if q in AUCQ and model == "TESSERA":
                    sname = pipe_score(AUCQ[q], model)
                m = auc[auc["score"] == sname]
                if q in ("E1", "AUC_d_raw"):
                    m = m[m["kind"] == "event"]
                val, srcf = "auc", d / "MAIN_auc_two_stage.csv"
                key = f"score={sname}"
            if len(m) != 1:
                rows.append({"model": model, "quantity": q, "pipeline_key": key, "status": f"rows={len(m)}"})
                continue
            m = m.iloc[0]
            dp = abs(float(m[val]) - r["point"])
            dlo = abs(float(m["ci_low_two_stage"]) - r["ci_lo"])
            dhi = abs(float(m["ci_high_two_stage"]) - r["ci_hi"])
            rows.append({"model": model, "quantity": q, "pipeline_file": str(srcf.relative_to(REPO)),
                         "pipeline_key": key, "pipeline_point": repr(float(m[val])),
                         "blind_point": repr(r["point"]), "abs_delta_point": repr(dp),
                         "pipeline_ci": f"[{float(m['ci_low_two_stage'])!r}, {float(m['ci_high_two_stage'])!r}]",
                         "blind_ci": f"[{r['ci_lo']!r}, {r['ci_hi']!r}]",
                         "abs_delta_ci_lo": repr(dlo), "abs_delta_ci_hi": repr(dhi),
                         "point_ok_1e-9": dp < 1e-9, "ci_ok_0.01": max(dlo, dhi) < 0.01})
    out = pd.DataFrame(rows)
    out.to_csv(a.out, index=False)
    print(out[["model", "quantity", "abs_delta_point", "abs_delta_ci_lo", "abs_delta_ci_hi",
               "point_ok_1e-9", "ci_ok_0.01"]].to_string())
    print("max |delta point|:", out["abs_delta_point"].astype(float).max(),
          "; all points < 1e-9:", bool(out["point_ok_1e-9"].all()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
