#!/usr/bin/env python3
"""Unit check for src/common/district_influence.py (POST HOC, D22; synthetic data only).

No pipeline script is imported or run; only the helper module and agg_eval/embed_eval.

Part A (hand-computed, min_per_class = 2):
  districts 1..4; district 4 is ineligible (1 claimed).
    d1: claimed [3, 4], unclaimed [1, 2]       AUC 1.0,  w 4
    d2: claimed [1, 2], unclaimed [3, 4]       AUC 0.0,  w 4
    d3: claimed [1, 3, 5], unclaimed [2, 4]    AUC 0.5,  w 6
    d4: claimed [9], unclaimed [0, 1]          ineligible
  E1 = (4*1 + 4*0 + 6*0.5) / 14 = 0.5; LODO without d1 = 3/10 = 0.3, without d2 = 7/10 = 0.7,
  without d3 = 4/8 = 0.5; equal weights = (1 + 0 + 0.5) / 3 = 0.5.
  Contrast with one pseudo score (d1 AUC 0.5 via a tie, d2 1.0, d3 0.5):
  terms 0.5, -1.0, 0.0 -> weighted (2 - 4 + 0) / 14 = -1/7; equal -1/6;
  LODO without d2 = (2 + 0) / 10 = 0.2.
  A1-style strata (min 2): d1 strata s1 (AUC 1, w 4) and s2 (AUC 0.5 with a tie, w 4),
  d2 stratum s3 (AUC 0, w 6): district terms d1 0.75 (w 8), d2 0 (w 6); overall 6/14;
  equal 0.375; LODO without d1 = 0, without d2 = 0.75.
Part B (random, 8 districts of unequal size, seed 42): full estimates equal agg_eval
  (stratified_auc_two_stage point, contrast_matched, contrast_vs_pseudo,
  cluster_two_stage_stratified_auc point) and every LODO value equals the agg_eval point
  estimate recomputed on the data without that district (|diff| < 1e-12).

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/test_15_district_influence.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from common import agg_eval  # noqa: E402
from common import district_influence as di  # noqa: E402

TOL = 1e-12
SEED = 42
FAILS: list[str] = []


def check(name: str, got: float, want: float, tol: float = TOL) -> None:
    ok = abs(got - want) < tol
    print(f"  {'OK  ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        FAILS.append(name)


def part_a() -> None:
    print("Part A - hand-computed values")
    dist = np.array([1] * 4 + [2] * 4 + [3] * 5 + [4] * 3)
    lab = np.array([1, 1, 0, 0, 1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 0, 0])
    ev = np.array([3, 4, 1, 2, 1, 2, 3, 4, 1, 3, 5, 2, 4, 9, 0, 1], dtype=float)
    t = di.district_terms(lab, dist, [ev], None, min_per_class=2)
    if t["district"].tolist() != [1, 2, 3]:
        FAILS.append("eligible districts")
    check("E1 weighted", di.weighted(t), 0.5)
    check("E1 equal", di.equal_weight(t), 0.5)
    lo = di.lodo(t).set_index("district_dropped")["estimate_without"]
    check("E1 LODO -d1", lo[1], 0.3)
    check("E1 LODO -d2", lo[2], 0.7)
    check("E1 LODO -d3", lo[3], 0.5)
    sm = di.lodo_summary(di.lodo(t))
    check("E1 LODO min", sm["lodo_min"], 0.3)
    check("E1 LODO max", sm["lodo_max"], 0.7)
    # pseudo: d1 claimed [2, 2] vs unclaimed [1, 3] -> 0.5; d2 claimed [5, 6] vs [3, 4] -> 1.0;
    # d3 = ev (0.5); d4 anything
    ps = np.array([2, 2, 1, 3, 5, 6, 3, 4, 1, 3, 5, 2, 4, 0, 0, 1], dtype=float)
    tc = di.district_terms(lab, dist, [ev], [ps], min_per_class=2)
    check("contrast weighted", di.weighted(tc), -1 / 7)
    check("contrast equal", di.equal_weight(tc), -1 / 6)
    check("contrast LODO -d2", di.lodo(tc).set_index("district_dropped").loc[2, "estimate_without"], 0.2)
    # A1-style strata
    pool = pd.DataFrame({
        "OKRES_KOD": [1] * 4 + [1] * 4 + [2] * 5,
        "label": [1, 1, 0, 0, 1, 1, 0, 0, 1, 1, 1, 0, 0],
        "score": [3, 4, 1, 2, 2, 2, 1, 3, 1, 2, 3, 4, 5],
    })
    stratum = np.array(["s1"] * 4 + ["s2"] * 4 + ["s3"] * 5)
    st = di.strata_terms(pool, stratum, "OKRES_KOD", min_per_class=2)
    dt = di.strata_to_districts(st)
    check("A1 d1 term", float(dt.loc[dt["district"] == 1, "term"].iloc[0]), 0.75)
    check("A1 d1 weight", float(dt.loc[dt["district"] == 1, "w"].iloc[0]), 8.0)
    check("A1 weighted", di.weighted(dt), 6 / 14)
    check("A1 equal", di.equal_weight(dt), 0.375)
    la = di.lodo(dt).set_index("district_dropped")["estimate_without"]
    check("A1 LODO -d1", la[1], 0.0)
    check("A1 LODO -d2", la[2], 0.75)


def part_b() -> None:
    print("Part B - agg_eval equality and brute-force LODO (random data)")
    rng = np.random.default_rng(SEED)
    K = 8      # unequal district sizes, so weighted != equal-weight estimates
    n1s, n0s = [20 + 7 * k for k in range(K)], [60 - 5 * k for k in range(K)]
    dist = np.concatenate([np.full(a + b, 101 + k) for k, (a, b) in enumerate(zip(n1s, n0s))])
    lab = np.concatenate([np.r_[np.ones(a), np.zeros(b)] for a, b in zip(n1s, n0s)])
    years = [2019, 2020, 2021, 2022, 2023]
    m = {y: rng.normal(size=len(lab)) + 0.3 * lab for y in years}
    p = {y: rng.normal(size=len(lab)) for y in years}
    e1 = rng.normal(size=len(lab)) + 0.2 * lab * (dist % 3)

    def e1_ref(mask):
        return agg_eval.stratified_auc_two_stage(e1[mask], lab[mask], dist[mask], 20, 20, SEED)["auc"]

    def e2_ref(mask):
        return agg_eval.contrast_matched({y: m[y][mask] for y in years}, {y: p[y][mask] for y in years},
                                         lab[mask], dist[mask], years, 20, 20, SEED)["contrast"]

    def fd_ref(mask):
        s = {y: p[y][mask] for y in years[:-1]}
        s[2024] = e1[mask]
        return agg_eval.contrast_vs_pseudo(s, lab[mask], dist[mask], years[:-1], 2024, 20, 20, SEED)["contrast"]

    allm = np.ones(len(lab), dtype=bool)
    tabs = {
        "E1": (di.district_terms(lab, dist, [e1], None), e1_ref),
        "E2": (di.district_terms(lab, dist, [m[y] for y in years], [p[y] for y in years]), e2_ref),
        "fd": (di.district_terms(lab, dist, [e1], [p[y] for y in years[:-1]]), fd_ref),
    }
    for name, (tab, ref) in tabs.items():
        check(f"{name} full = agg_eval", di.weighted(tab), ref(allm))
        lo = di.lodo(tab)
        worst = max(abs(r["estimate_without"] - ref(dist != r["district_dropped"])) for _, r in lo.iterrows())
        check(f"{name} LODO max |diff| vs recompute", worst, 0.0)
        check(f"{name} equal = mean of per-district agg_eval", di.equal_weight(tab),
              float(np.mean([ref(dist == d) for d in tab["district"]])))

    # A1-style: strata (Y, district), parcels repeated across Y as negatives
    rows = []
    pid = 0
    for d in range(201, 207):
        for y in (2021, 2022):
            for _ in range(12):
                rows.append(dict(ID_DPB=pid, OKRES_KOD=d, Y=y, label=1, score=rng.normal() + 0.5)); pid += 1
        negs = list(range(pid, pid + 15)); pid += 15
        for y in (2021, 2022):
            for q in negs:
                rows.append(dict(ID_DPB=q, OKRES_KOD=d, Y=y, label=0, score=rng.normal()))
    pool = pd.DataFrame(rows)
    code = pd.factorize(pool["Y"].astype(str) + "|" + pool["OKRES_KOD"].astype(str), sort=True)[0]

    def a1_ref(mask):
        return agg_eval.cluster_two_stage_stratified_auc(
            pool["score"].to_numpy()[mask], pool["label"].to_numpy()[mask], code[mask],
            pool["OKRES_KOD"].to_numpy()[mask], pool["ID_DPB"].to_numpy()[mask],
            strata_within_district=True, min_per_class=10, n_boot=10, seed=SEED)["auc"]

    dt = di.strata_to_districts(di.strata_terms(pool, code, "OKRES_KOD", 10))
    check("A1 full = cluster_two_stage point", di.weighted(dt), a1_ref(np.ones(len(pool), dtype=bool)))
    worst = max(abs(r["estimate_without"] - a1_ref(pool["OKRES_KOD"].to_numpy() != r["district_dropped"]))
                for _, r in di.lodo(dt).iterrows())
    check("A1 LODO max |diff| vs recompute", worst, 0.0)
    check("A1 equal = mean of per-district cluster point", di.equal_weight(dt),
          float(np.mean([a1_ref(pool["OKRES_KOD"].to_numpy() == d) for d in dt["district"]])))


if __name__ == "__main__":
    part_a()
    part_b()
    print(f"\nRESULT: {'PASS' if not FAILS else 'FAIL ' + ', '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)
