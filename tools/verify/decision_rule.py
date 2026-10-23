#!/usr/bin/env python3
"""Evaluate the Section 3.2 decision rule under two readings (Phase 3a, task a).

Reading L (as coded, src/13_controls_ci.py:311-313, 463-465; t05 and 12/t04 equivalents):
    (i)   2024 stratified AUC two-stage CI lower bound > 0.5
    (ii)  contrast (2024 - mean pseudo-years) two-stage CI lower bound > 0
    (iii) z-version 2024 stratified AUC two-stage CI lower bound > 0.5
Reading P (draft C21 wording): (i) as coded; (ii) contrast point estimate > 0;
    (iii) z-version 2024 AUC point estimate > 0.5.

Reads only verdict tables (no src/ import). For every row it also re-derives the
coded booleans from the stored numbers and flags any disagreement with the stored
cond* columns. Rows of both the rerun and the original are evaluated.

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/decision_rule.py \
        --run runs/R1_20261023 --frozen _frozen/2026-10-23 [--csv out.csv]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]

SOURCES = [
    ("results/13_controls_ci/MAIN_verdict.csv", "main"),
    ("results/tessera/t05_controls_ci/MAIN_verdict.csv", "main"),
    ("results/13_controls_ci/A2_stability.csv", "a2"),
    ("results/tessera/t05_controls_ci/A2_stability.csv", "a2"),
    ("results/12_aggregation_test/AGG_verdict.csv", "agg_AEF"),
    ("results/tessera/t04_aggregation_test/AGG_verdict.csv", "agg_TESSERA"),
]


def standardise(df: pd.DataFrame, kind: str, src: str) -> pd.DataFrame:
    """Bring the different verdict tables into one schema."""
    if kind == "main":
        out = pd.DataFrame({
            "model": df.model, "score": df.score + " (" + df.metric + ")", "z_score": df.z_score,
            "parcel_set": "all", "auc": df.auc_2024, "auc_lo": df.auc_2024_ci_low_two_stage,
            "contrast": df.contrast, "contrast_lo": df.contrast_ci_low_two_stage,
            "z_auc": df.z_auc_2024, "z_lo": df.z_auc_2024_ci_low_two_stage,
        })
    elif kind == "a2":
        d = df[df.kind == "summary"].reset_index(drop=True)
        out = pd.DataFrame({
            "model": d.model, "score": d.score + " (" + d.metric + ")", "z_score": d.z_score,
            "parcel_set": d.parcel_set, "auc": d.auc, "auc_lo": d.ci_low_two_stage,
            "contrast": d.contrast, "contrast_lo": d.contrast_ci_low_two_stage,
            "z_auc": d.z_auc, "z_lo": d.z_ci_low_two_stage,
        })
        df = d
    else:
        model = kind.split("_", 1)[1]
        out = pd.DataFrame({
            "model": model + " pixel-agg", "score": df.score + df.is_primary.map({True: " [primary]", False: ""}),
            "z_score": "z of " + df.score, "parcel_set": "all", "auc": df.auc_2024,
            "auc_lo": df.auc_2024_ci_low_two_stage, "contrast": df.contrast,
            "contrast_lo": df.contrast_ci_low_two_stage, "z_auc": df.z_auc_2024,
            "z_lo": df.z_auc_2024_ci_low_two_stage,
        })
    out["source"] = src
    out["stored_c1"] = df["cond1_auc2024_ci_low_gt_0p5"].astype(bool).to_numpy()
    out["stored_c2"] = df["cond2_contrast_ci_low_gt_0"].astype(bool).to_numpy()
    out["stored_c3"] = df["cond3_z_auc2024_ci_low_gt_0p5"].astype(bool).to_numpy()
    out["stored_all"] = df["all_conditions_hold"].astype(bool).to_numpy()
    return out


def evaluate(t: pd.DataFrame) -> pd.DataFrame:
    """Add L and P readings and the stored-vs-recomputed check."""
    t = t.copy()
    t["c1"] = t.auc_lo > 0.5
    t["c2_L"] = t.contrast_lo > 0
    t["c3_L"] = t.z_lo > 0.5
    t["c2_P"] = t.contrast > 0
    t["c3_P"] = t.z_auc > 0.5
    t["all_L"] = t.c1 & t.c2_L & t.c3_L
    t["all_P"] = t.c1 & t.c2_P & t.c3_P
    t["stored_matches_L"] = (
        (t.stored_c1 == t.c1) & (t.stored_c2 == t.c2_L) & (t.stored_c3 == t.c3_L) & (t.stored_all == t.all_L)
    )
    return t


def load(root: Path) -> pd.DataFrame:
    parts = [standardise(pd.read_csv(root / p, float_precision="round_trip"), k, p) for p, k in SOURCES]
    return evaluate(pd.concat(parts, ignore_index=True))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    ap.add_argument("--frozen", default="_frozen/2026-10-23")
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    r = load(REPO / a.run)
    o = load(REPO / a.frozen)
    cols = ["c1", "c2_L", "c3_L", "all_L", "c2_P", "c3_P", "all_P"]
    same = (r[cols].to_numpy() == o[cols].to_numpy()).all() and r[["auc", "contrast", "z_auc"]].equals(
        o[["auc", "contrast", "z_auc"]])
    print(f"rows: {len(r)}; original identical in all readings and values: {same}")
    print(f"stored cond columns reproduce reading L in all rows: {bool(r.stored_matches_L.all())}")
    f = lambda b: "PASS" if b else "fail"
    print("| source | model | score | parcel set | z-version | AUC 2024 [two-stage lo] | (i) | contrast [lo] | (ii) L | (ii) P "
          "| z AUC [lo] | (iii) L | (iii) P | all L | all P |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for _, x in r.iterrows():
        print(f"| {x.source.split('/')[-2]}/{x.source.split('/')[-1]} | {x.model} | {x.score} | {x.parcel_set} | {x.z_score} "
              f"| {x.auc!r} [{x.auc_lo!r}] | {f(x.c1)} | {x.contrast!r} [{x.contrast_lo!r}] | {f(x.c2_L)} | {f(x.c2_P)} "
              f"| {x.z_auc!r} [{x.z_lo!r}] | {f(x.c3_L)} | {f(x.c3_P)} | **{f(x.all_L)}** | **{f(x.all_P)}** |")
    print("\nCounts: all_L PASS =", int(r.all_L.sum()), "; all_P PASS =", int(r.all_P.sum()))
    print("Rows passing under P:")
    print(r[r.all_P][["source", "model", "score", "parcel_set"]].to_string(index=False))
    if a.csv:
        r.to_csv(a.csv, index=False)


if __name__ == "__main__":
    main()
