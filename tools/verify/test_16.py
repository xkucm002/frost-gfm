#!/usr/bin/env python3
"""Unit check for src/common/posthoc_calibration.py (POST HOC P1 / P2; synthetic data only).

No pipeline script is imported or run; only the helper module and agg_eval/embed_eval.

Part A (hand-computed, min_per_class = 2):
  P1: five pools k = -2..2, two identical districts, one stratum per district, claimed
  parcels P1, P2 and unclaimed N1, N2 (same parcel ids in every pool):
    k=-2  claimed [1, 3] unclaimed [2, 4]  AUC 1/4
    k=-1  claimed [1, 2] unclaimed [1, 2]  AUC 2/4 (two ties)
    k= 0  claimed [3, 4] unclaimed [1, 2]  AUC 1
    k=+1  claimed [2, 4] unclaimed [1, 3]  AUC 3/4
    k=+2  claimed [1, 2] unclaimed [3, 4]  AUC 0
  Inc = 1 - (0.25 + 0.5 + 0.75 + 0) / 4 = 0.625.
  P2: years 2020..2023, AUCs [0.5, 0.6, 0.5, 0.6], event 0.7: b = 0.1 / 5 = 0.02,
  a + b*2024 = 0.55 + 0.02*2.5 = 0.6, Dev = 0.1; years 2019..2023 constant 0.5,
  event 0.53: b = 0, Dev = 0.03; linear [0.50, 0.52, 0.54, 0.56], event 0.58: Dev = 0.
Part B (random, seed 42, B = 200):
  1. one pool -> shared_cluster_reps replicates/CIs equal
     agg_eval.cluster_two_stage_stratified_auc exactly (strata nested in districts and
     strata = (Y) across districts);
  2. reproducibility: two calls give identical replicates;
  3. shared draws: five pools that are strictly increasing transforms of one pool give
     identical replicates, so Inc = 0 in every replicate; with pools of different rows the
     per-pool point AUCs equal cluster_two_stage_stratified_auc's;
  4. P2 replicates from year_reps on make_two_stage_draws reproduce
     stratified_auc_two_stage (point and two-stage CI) and per-replicate Dev equals
     numpy.polyfit on that replicate row.

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/test_16.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from common import agg_eval  # noqa: E402
from common import posthoc_calibration as pc  # noqa: E402

TOL = 1e-12
SEED = 42
FAILS: list[str] = []


def check(name: str, got, want, tol: float = TOL) -> None:
    got, want = np.asarray(got, dtype=np.float64), np.asarray(want, dtype=np.float64)
    ok = got.shape == want.shape and bool(np.all((np.abs(got - want) <= tol)
                                                 | (np.isnan(got) & np.isnan(want))))
    shown = (f"got {got.item()!r}, want {want.item()!r}" if got.size == 1
             else f"max |diff| {np.nanmax(np.abs(got - want)) if got.shape == want.shape else 'shape'}")
    print(f"  {'OK  ' if ok else 'FAIL'} {name}: {shown}")
    if not ok:
        FAILS.append(name)


def part_a() -> None:
    print("Part A - hand-computed values")
    design = {-2: ([1, 3], [2, 4]), -1: ([1, 2], [1, 2]), 0: ([3, 4], [1, 2]),
              1: ([2, 4], [1, 3]), 2: ([1, 2], [3, 4])}
    want = {-2: 0.25, -1: 0.5, 0: 1.0, 1: 0.75, 2: 0.0}
    pools = []
    for k, (s1, s0) in design.items():
        rows = []
        for d in (1, 2):
            rows += [dict(score=s, label=1, stratum=d, district=d, parcel=10 * d + i) for i, s in enumerate(s1)]
            rows += [dict(score=s, label=0, stratum=d, district=d, parcel=10 * d + 5 + i) for i, s in enumerate(s0)]
        df = pd.DataFrame(rows)
        pools.append(dict(**{c: df[c].to_numpy() for c in df.columns}, strata_within_district=True))
    res, _u = pc.shared_cluster_reps(pools, min_per_class=2, n_boot=50, seed=SEED)
    aucs = {k: r["auc"] for k, r in zip(design, res)}
    for k in design:
        check(f"P1 AUC k={k}", aucs[k], want[k])
    check("P1 Inc point", pc.increment(aucs), 0.625)

    t = pc.trend_deviation([2020, 2021, 2022, 2023], np.array([0.5, 0.6, 0.5, 0.6]), 0.7, 2024)
    check("P2 zigzag b", t["b"], 0.02)
    check("P2 zigzag pred 2024", t["pred"], 0.6)
    check("P2 zigzag Dev", t["dev"], 0.1)
    t = pc.trend_deviation([2019, 2020, 2021, 2022, 2023], np.full(5, 0.5), 0.53, 2024)
    check("P2 constant b", t["b"], 0.0)
    check("P2 constant Dev", t["dev"], 0.03)
    t = pc.trend_deviation([2020, 2021, 2022, 2023], np.array([0.50, 0.52, 0.54, 0.56]), 0.58, 2024)
    check("P2 linear Dev", t["dev"], 0.0)


def random_pool(rng: np.random.Generator, n_districts: int = 6, years=(2020, 2021, 2022)) -> pd.DataFrame:
    """A1-like pool: positives once, negatives repeated in every year stratum."""
    rows, pid = [], 0
    for d in range(101, 101 + n_districts):
        n_pos, n_neg = rng.integers(15, 30), rng.integers(15, 30)
        for y in years:
            for _ in range(n_pos // len(years) + 4):
                rows.append(dict(parcel=pid, district=d, label=1, Y=y, score=rng.normal(0.3)))
                pid += 1
        negs = list(range(pid, pid + n_neg))
        pid += n_neg
        for y in years:
            for p in negs:
                rows.append(dict(parcel=p, district=d, label=0, Y=y, score=rng.normal()))
    df = pd.DataFrame(rows)
    df["score"] = df["score"].round(1)          # ties
    return df


def as_pool(df: pd.DataFrame, within: bool, score=None) -> dict:
    stratum = (df["district"] * 10000 + df["Y"]).to_numpy() if within else df["Y"].to_numpy()
    return dict(score=df["score"].to_numpy() if score is None else score, label=df["label"].to_numpy(),
                stratum=stratum, district=df["district"].to_numpy(), parcel=df["parcel"].to_numpy(),
                strata_within_district=within)


def part_b() -> None:
    print("Part B - random data (seed 42, B = 200)")
    rng = np.random.default_rng(SEED)
    df = random_pool(rng)
    for within in (True, False):
        p = as_pool(df, within)
        ref = agg_eval.cluster_two_stage_stratified_auc(p["score"], p["label"], p["stratum"], p["district"],
                                                        p["parcel"], within, min_per_class=10, n_boot=200,
                                                        seed=SEED)
        (r,), _u = pc.shared_cluster_reps([p], min_per_class=10, n_boot=200, seed=SEED)
        tag = "within" if within else "pooled"
        check(f"B1 {tag} point", r["auc"], ref["auc"], 0.0)
        check(f"B1 {tag} CI_fixed", pc.ci(r["reps_fixed"])[:2], [ref["ci_low_fixed"], ref["ci_high_fixed"]], 0.0)
        check(f"B1 {tag} CI_two_stage", pc.ci(r["reps_two_stage"])[:2],
              [ref["ci_low_two_stage"], ref["ci_high_two_stage"]], 0.0)

        (r2,), _u = pc.shared_cluster_reps([p], min_per_class=10, n_boot=200, seed=SEED)
        check(f"B2 {tag} reproducible replicates", r2["reps_two_stage"], r["reps_two_stage"], 0.0)

        s = p["score"]
        pools = [as_pool(df, within, f(s)) for f in (lambda v: v, lambda v: 2 * v + 1, np.exp,
                                                     lambda v: v ** 3, lambda v: v - 7)]
        res, _u = pc.shared_cluster_reps(pools, min_per_class=10, n_boot=200, seed=SEED)
        inc = pc.increment({k: x["reps_two_stage"] for k, x in zip((-2, -1, 0, 1, 2), res)})
        check(f"B3 {tag} monotone transforms: Inc replicates all 0", np.abs(inc).max(), 0.0, 1e-15)

        # pools with different rows (different subsets of districts / years): point AUC unchanged
        subs = [df, df[df["district"] != 101], df[df["Y"] != 2020], df[df["district"] != 104],
                df[df["Y"] != 2022]]
        pools = [as_pool(x.reset_index(drop=True), within) for x in subs]
        res, u = pc.shared_cluster_reps(pools, min_per_class=10, n_boot=200, seed=SEED)
        for i, (x, pp) in enumerate(zip(res, pools)):
            ref_i = agg_eval.cluster_two_stage_stratified_auc(pp["score"], pp["label"], pp["stratum"],
                                                              pp["district"], pp["parcel"], within,
                                                              min_per_class=10, n_boot=20, seed=SEED)
            check(f"B3 {tag} differing pools, pool {i} point", x["auc"], ref_i["auc"], 0.0)
        print(f"    union universe: {u}")

    # B4: P2 on two-stage draws
    n = 900
    district = rng.integers(1, 7, n)
    label = (rng.random(n) < 0.45).astype(float)
    years = [2019, 2020, 2021, 2022, 2023]
    scores = {y: rng.normal(size=n) + 0.05 * (y - 2019) * label for y in years}
    event = rng.normal(size=n) + 0.3 * label
    draws = agg_eval.make_two_stage_draws(label, district, 20, 200, SEED)
    draws2 = agg_eval.make_two_stage_draws(label, district, 20, 200, SEED)
    check("B4 make_two_stage_draws reproducible W1", draws2.W1, draws.W1, 0.0)
    pts, reps = [], []
    for y in years:
        ref = agg_eval.stratified_auc_two_stage(scores[y], label, district, 20, 200, SEED, draws=draws)
        pt, rp = pc.year_reps(scores[y], draws)
        check(f"B4 year {y} point", pt, ref["auc"], 0.0)
        check(f"B4 year {y} CI_two_stage", pc.ci(rp)[:2], [ref["ci_low_two_stage"], ref["ci_high_two_stage"]], 0.0)
        pts.append(pt)
        reps.append(rp)
    ev_pt, ev_rp = pc.year_reps(event, draws)
    R = np.column_stack(reps)
    t = pc.trend_deviation(years, R, ev_rp, 2024)
    want = np.array([ev_rp[r] - np.polyval(np.polyfit(years, R[r], 1), 2024) for r in range(R.shape[0])])
    check("B4 per-replicate Dev vs numpy.polyfit", t["dev"], want, 1e-9)
    tp = pc.trend_deviation(years, np.array(pts), ev_pt, 2024)
    check("B4 point Dev vs numpy.polyfit", tp["dev"], ev_pt - np.polyval(np.polyfit(years, pts, 1), 2024), 1e-12)


def main() -> None:
    part_a()
    part_b()
    print(f"\nRESULT: {'PASS' if not FAILS else 'FAIL'}" + (f" ({len(FAILS)} failed: {FAILS})" if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
