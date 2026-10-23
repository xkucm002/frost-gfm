#!/usr/bin/env python3
"""Unit check for v2-F2: two-stage bootstrap (synthetic data only).

Part 0: agg_eval.run_unit_checks (point estimate = embed_eval.stratified_auc; stage-2
        counts of 1 reduce exactly to CI_fixed; CI_two_stage >= CI_fixed) passes with
        the new draws; the draws are reproducible (same seed -> identical counts) and
        independent across the copies of a district drawn twice.
Part A (F2a): 95 % CI coverage of a known superpopulation stratified AUC,
        200 simulations, B = 200; old (one stage-2 resample per district, reused for
        every replicate and copy; code copied from commit 298da49) vs new
        (agg_eval.stratified_auc_two_stage).
Part B (F2b): positive-control design (negatives repeated in every year stratum,
        shared parcel and district effects); coverage of the known AUC, 200 simulations,
        B = 200; old (strata resampled as independent units with the old two-stage code)
        vs new (agg_eval.cluster_two_stage_stratified_auc).
Pass (fixed before the full run): Part 0 holds and the new coverage is >= 0.90 in A and
B (nominal 0.95 minus 3 Monte-Carlo SE at 200 simulations). Old coverage is reported.
Note: reusing one stage-2 resample for every copy of a district (old) makes the copies
perfectly correlated, so the old CI can be WIDER than the new one.

Only side-effect-free common modules are loaded (see test_v2_F0.py).

Usage:
    .venv/bin/python -B tools/verify/test_v2_F2.py [--n-sim 200] [--n-boot 200]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from common import agg_eval  # noqa: E402
from common.embed_eval import make_weights, ci95  # noqa: E402

SEED = 42


# ---------------------------------------------------------------- old (298da49)
def old_two_stage_ci(score, label, district, min_per_class, n_boot, seed):
    """Old two-stage CI: stage-2 draws once per district, seeded (seed, code, class)."""
    elig, idx1, idx0, C1, C0 = [], {}, {}, {}, {}
    for dk in np.unique(district):
        in_d = np.flatnonzero(district == dk)
        i1, i0 = in_d[label[in_d] == 1], in_d[label[in_d] == 0]
        if len(i1) >= min_per_class and len(i0) >= min_per_class:
            elig.append(dk)
            idx1[dk], idx0[dk] = i1, i0
            dk_int = int(dk) & 0x7FFFFFFF
            C1[dk] = np.random.default_rng([seed, dk_int, 0]).multinomial(
                len(i1), np.full(len(i1), 1 / len(i1)), size=n_boot).astype(float)
            C0[dk] = np.random.default_rng([seed, dk_int, 1]).multinomial(
                len(i0), np.full(len(i0), 1 / len(i0)), size=n_boot).astype(float)
    K = len(elig)
    W1 = make_weights(np.arange(K), n_boot, seed)
    w = np.array([len(idx1[d]) * len(idx0[d]) for d in elig], float)
    per = np.empty((K, n_boot))
    auc_k = np.empty(K)
    for k, dk in enumerate(elig):
        s1, s0 = score[idx1[dk]], score[idx0[dk]]
        M = (s1[:, None] > s0[None, :]) + 0.5 * (s1[:, None] == s0[None, :])
        auc_k[k] = M.sum() / w[k]
        per[k] = ((C1[dk] @ M) * C0[dk]).sum(axis=1) / w[k]
    WW = W1 * w[None, :]
    boot = (WW * per.T).sum(axis=1) / WW.sum(axis=1)
    return float((auc_k * w).sum() / w.sum()), ci95(boot)


# ---------------------------------------------------------------- Part 0
def part0(n_boot: int) -> int:
    fails = 0
    try:
        agg_eval.run_unit_checks(seed=SEED, n_boot=n_boot, log=lambda *a: print("  ", *a))
    except AssertionError as e:
        print("FAIL run_unit_checks:", e)
        fails += 1
    rng = np.random.default_rng(SEED)
    district = np.repeat(np.arange(4), 60)
    label = np.tile(np.r_[np.ones(30), np.zeros(30)], 4)
    d1 = agg_eval.make_two_stage_draws(label, district, 20, n_boot, SEED)
    d2 = agg_eval.make_two_stage_draws(label, district, 20, n_boot, SEED)
    same = all(np.array_equal(d1.C1[k], d2.C1[k]) and np.array_equal(d1.C0[k], d2.C0[k]) for k in d1.elig_codes)
    n_rows_ok = all(d1.C1[k].shape[0] == int(d1.W1[:, i].sum()) for i, k in enumerate(d1.elig_codes))
    # copies of a district drawn >= 2 times in one replicate must differ
    dup = 0
    for i, k in enumerate(d1.elig_codes):
        for r in np.flatnonzero(d1.W1[:, i] >= 2):
            rows = d1.C1[k][d1.rep[k] == r]
            dup += int(any(np.array_equal(rows[0], rows[j]) for j in range(1, len(rows))))
    print(f"Part 0: reproducible draws {same}; rows per district = sum of stage-1 counts {n_rows_ok}; "
          f"identical copies within a replicate {dup}")
    _ = rng
    return fails + int(not same) + int(not n_rows_ok) + int(dup > 0)


# ---------------------------------------------------------------- Part A
def part_a(n_sim: int, n_boot: int) -> tuple[float, float]:
    K, n_per, mu0, tau = 15, 25, norm.ppf(0.6) * np.sqrt(2), 0.25
    big = np.random.default_rng(7).normal(mu0, tau, 2_000_000)
    theta = float(norm.cdf(big / np.sqrt(2)).mean())
    rng = np.random.default_rng(SEED)
    cov_old = cov_new = 0
    w_old, w_new = [], []
    for _ in range(n_sim):
        mu_k = rng.normal(mu0, tau, K)
        district = np.repeat(np.arange(K), 2 * n_per)
        label = np.tile(np.r_[np.ones(n_per), np.zeros(n_per)], K)
        score = rng.normal(0, 1, len(label)) + label * mu_k[district]
        _p, (lo_o, hi_o) = old_two_stage_ci(score, label, district, 20, n_boot, SEED)
        res = agg_eval.stratified_auc_two_stage(score, label, district, 20, n_boot, SEED)
        cov_old += int(lo_o <= theta <= hi_o)
        cov_new += int(res["ci_low_two_stage"] <= theta <= res["ci_high_two_stage"])
        w_old.append(hi_o - lo_o)
        w_new.append(res["ci_high_two_stage"] - res["ci_low_two_stage"])
    print(f"Part A (F2a): target AUC {theta:.4f}; coverage old {cov_old / n_sim:.3f} "
          f"(mean width {np.mean(w_old):.4f}), new {cov_new / n_sim:.3f} (mean width {np.mean(w_new):.4f})")
    return cov_old / n_sim, cov_new / n_sim


# ---------------------------------------------------------------- Part B
def part_b(n_sim: int, n_boot: int) -> tuple[float, float]:
    D, years, n_pos, n_neg = 12, 5, 12, 40
    su, se, d0, sd = 1.0, 0.5, 0.5, 0.3
    s_tot = np.sqrt(2 * (su ** 2 + se ** 2))
    big = np.random.default_rng(7).normal(d0, sd, 2_000_000)
    theta = float(norm.cdf(big / s_tot).mean())
    rng = np.random.default_rng(SEED)
    cov_old = cov_new = 0
    w_old, w_new = [], []
    for _ in range(n_sim):
        sc, lab, st, di, pa = [], [], [], [], []
        pid = 0
        for d in range(D):
            delta = rng.normal(d0, sd)
            u_neg = rng.normal(0, su, n_neg)
            neg_ids = np.arange(pid, pid + n_neg)
            pid += n_neg
            for y in range(years):
                s_code = d * years + y
                sc += list(u_neg + rng.normal(0, se, n_neg)); lab += [0] * n_neg
                st += [s_code] * n_neg; di += [d] * n_neg; pa += list(neg_ids)
                sc += list(rng.normal(0, su, n_pos) + rng.normal(0, se, n_pos) + delta); lab += [1] * n_pos
                st += [s_code] * n_pos; di += [d] * n_pos; pa += list(range(pid, pid + n_pos))
                pid += n_pos
        sc, lab, st, di, pa = map(np.asarray, (sc, lab, st, di, pa))
        _p, (lo_o, hi_o) = old_two_stage_ci(sc, lab.astype(float), st, 10, n_boot, SEED)
        res = agg_eval.cluster_two_stage_stratified_auc(sc, lab, st, di, pa, True, 10, n_boot, SEED)
        cov_old += int(lo_o <= theta <= hi_o)
        cov_new += int(res["ci_low_two_stage"] <= theta <= res["ci_high_two_stage"])
        w_old.append(hi_o - lo_o)
        w_new.append(res["ci_high_two_stage"] - res["ci_low_two_stage"])
    print(f"Part B (F2b): target AUC {theta:.4f}; coverage old {cov_old / n_sim:.3f} "
          f"(mean width {np.mean(w_old):.4f}), new {cov_new / n_sim:.3f} (mean width {np.mean(w_new):.4f})")
    return cov_old / n_sim, cov_new / n_sim


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sim", type=int, default=200)
    ap.add_argument("--n-boot", type=int, default=200)
    args = ap.parse_args()
    fails = part0(args.n_boot)
    a_old, a_new = part_a(args.n_sim, args.n_boot)
    b_old, b_new = part_b(args.n_sim, args.n_boot)
    fails += int(a_new < 0.90) + int(b_new < 0.90)
    print(f"Pass criterion new coverage >= 0.90: A {a_new:.3f}, B {b_new:.3f}")
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
