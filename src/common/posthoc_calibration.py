"""
common/posthoc_calibration.py

POST HOC (user review of the per-year tables, 2026-10-27): numerics for
src/16_posthoc_calibration.py. Not part of the v2 analysis plan; nothing here
changes or replaces a planned estimate.

P1  Positive-control event-time increment
        Inc = AUC(k = 0) - mean_{k in {-2, -1, +1, +2}} AUC(k)
    The five A1 pools (one per k) differ in their rows, so the planned
    ``agg_eval.cluster_two_stage_stratified_auc`` draws differ per k.
    ``shared_cluster_reps`` builds ONE set of two-stage cluster draws on the
    union of the pools' eligible rows (stage 1: the union's districts,
    ``make_weights``; stage 2: the union's claimed / unclaimed parcels per
    district, ``default_rng([seed, r, d_code, j, cls])``) and evaluates every
    pool on it. A pool's replicate statistic is computed exactly as in
    ``cluster_two_stage_stratified_auc`` (num_s = c1' M_s c0, den_s =
    (sum c1)(sum c0); copies of a district are pseudo-districts when the
    strata are nested in districts, pooled otherwise). With a single pool the
    replicates equal ``cluster_two_stage_stratified_auc``'s exactly.

P2  Temporal trend of the label-change association
        OLS line a + b*Y over the per-year AUCs, Dev = AUC_event - (a + b*2024),
    within every replicate of one ``agg_eval.TwoStageDraws`` (E1's draws).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common.agg_eval import TwoStageDraws, _stage2_counts, _two_stage_core
from common.embed_eval import ci95, make_weights

POST_HOC = "post hoc"


# =============================================================================
# P1 - shared two-stage cluster draws over several A1 pools
# =============================================================================
def _eligible_strata(stratum: np.ndarray, label: np.ndarray, min_per_class: int) -> np.ndarray:
    """Strata with >= min_per_class rows of label 1 AND of label 0 (agg_eval's rule)."""
    g = pd.DataFrame({"s": stratum, "label": label}).groupby("s")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    return g[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].index.to_numpy()


def shared_cluster_reps(pools: list[dict], min_per_class: int = 10, n_boot: int = 2000,
                        seed: int = 42) -> tuple[list[dict], dict]:
    """Stratified AUC of every pool with ONE shared set of two-stage cluster draws.

    Each pool is a dict with arrays ``score``, ``label``, ``stratum``,
    ``district``, ``parcel`` (one row per (parcel, stratum) occurrence, finite
    scores) and the flag ``strata_within_district``.

    Returns (per_pool, universe): per_pool[i] = dict(auc, reps_fixed,
    reps_two_stage, n_eligible, n_rows_eligible); universe = dict(n_districts,
    n_units_label1, n_units_label0).
    """
    kept = []
    for i, p in enumerate(pools):
        score = np.asarray(p["score"], dtype=np.float64)
        label = np.asarray(p["label"], dtype=np.float64)
        stratum, district, parcel = (np.asarray(p[k]) for k in ("stratum", "district", "parcel"))
        if not np.isfinite(score).all():
            raise ValueError(f"pool {i}: non-finite score; drop NaN rows first.")
        elig = _eligible_strata(stratum, label, min_per_class)
        if len(elig) == 0:
            raise ValueError(f"pool {i}: no eligible stratum.")
        keep = np.isin(stratum, elig)
        kept.append(dict(sc=score[keep], lab=label[keep], st=stratum[keep], di=district[keep],
                         pa=parcel[keep], elig=elig, within=bool(p["strata_within_district"])))

    # union universe of the eligible rows of all pools
    di_all = np.concatenate([x["di"] for x in kept])
    pa_all = np.concatenate([x["pa"] for x in kept])
    lab_all = np.concatenate([x["lab"] for x in kept])
    lab_by_parcel = pd.Series(lab_all).groupby(pa_all).agg(["min", "max"])
    if (lab_by_parcel["min"] != lab_by_parcel["max"]).any():
        raise ValueError("A parcel carries both labels across the pools.")
    if (pd.Series(di_all).groupby(pa_all).nunique() > 1).any():
        raise ValueError("A parcel lies in more than one district.")
    d_codes = np.unique(di_all)
    D = len(d_codes)
    d_index = {d: i for i, d in enumerate(d_codes)}
    units = {}                                         # (d, cls) -> sorted parcel ids; cls 0 = label 1
    for d in d_codes:
        for cls, lv in ((0, 1.0), (1, 0.0)):
            units[(d, cls)] = np.unique(pa_all[(di_all == d) & (lab_all == lv)])

    W1 = make_weights(np.arange(D), n_boot, seed)      # (n_boot, D)
    copies = {d: [(r, j) for r in range(n_boot) for j in range(int(W1[r, d_index[d]]))] for d in d_codes}
    reps_idx = {d: np.array([r for r, _j in copies[d]], dtype=np.int64) for d in d_codes}

    def counts(stage2: bool) -> dict:
        cnt = {}
        for d in d_codes:
            for cls in (0, 1):
                n_u = len(units[(d, cls)])
                if stage2 and n_u:
                    cnt[(d, cls)] = _stage2_counts(n_u, copies[d], seed, int(d) & 0x7FFFFFFF, cls)
                else:
                    cnt[(d, cls)] = np.ones((len(copies[d]), n_u))
        return cnt

    def unit_pos(d_arr: np.ndarray, p_arr: np.ndarray, cls: int) -> np.ndarray:
        out = np.empty(len(p_arr), dtype=np.int64)
        for d in np.unique(d_arr):
            m = d_arr == d
            u = units[(d, cls)]
            pos = np.searchsorted(u, p_arr[m])
            if not (u[pos] == p_arr[m]).all():
                raise AssertionError("parcel not found in its unit table.")
            out[m] = pos
        return out

    strata_by_pool = []
    for x in kept:
        strata = []
        for s_code in x["elig"]:
            m_s = x["st"] == s_code
            i1, i0 = np.flatnonzero(m_s & (x["lab"] == 1)), np.flatnonzero(m_s & (x["lab"] == 0))
            M = (x["sc"][i1][:, None] > x["sc"][i0][None, :]).astype(np.float64)
            M += 0.5 * (x["sc"][i1][:, None] == x["sc"][i0][None, :])
            strata.append(dict(i1=i1, i0=i0, M=M, d1=x["di"][i1], d0=x["di"][i0],
                               u1=unit_pos(x["di"][i1], x["pa"][i1], 0),
                               u0=unit_pos(x["di"][i0], x["pa"][i0], 1)))
        strata_by_pool.append(strata)

    def pool_stats(strata: list[dict], within: bool, cnt: dict, tot: dict | None) -> np.ndarray:
        num, den = np.zeros(n_boot), np.zeros(n_boot)
        if within:
            for x in strata:
                d = x["d1"][0]
                if not ((x["d1"] == d).all() and (x["d0"] == d).all()):
                    raise ValueError("strata_within_district=True but a stratum spans districts.")
                rep = reps_idx[d]
                if len(rep) == 0:
                    continue
                P, N = cnt[(d, 0)][:, x["u1"]], cnt[(d, 1)][:, x["u0"]]
                np.add.at(num, rep, ((P @ x["M"]) * N).sum(axis=1))
                np.add.at(den, rep, P.sum(axis=1) * N.sum(axis=1))
        else:
            for x in strata:
                P = np.column_stack([tot[(d, 0)][:, u] for d, u in zip(x["d1"], x["u1"])])
                N = np.column_stack([tot[(d, 1)][:, u] for d, u in zip(x["d0"], x["u0"])])
                num += ((P @ x["M"]) * N).sum(axis=1)
                den += P.sum(axis=1) * N.sum(axis=1)
        out = np.full(n_boot, np.nan)
        ok = den > 0
        out[ok] = num[ok] / den[ok]
        return out

    def totals(cnt: dict) -> dict:
        tot = {}
        for (d, cls), c in cnt.items():
            t = np.zeros((n_boot, c.shape[1]))
            if len(reps_idx[d]):
                np.add.at(t, reps_idx[d], c)
            tot[(d, cls)] = t
        return tot

    need_tot = any(not x["within"] for x in kept)
    reps = {}
    for name, stage2 in (("reps_fixed", False), ("reps_two_stage", True)):
        cnt = counts(stage2)
        tot = totals(cnt) if need_tot else None
        reps[name] = [pool_stats(s, x["within"], cnt, tot) for s, x in zip(strata_by_pool, kept)]

    per_pool = []
    for i, (x, strata) in enumerate(zip(kept, strata_by_pool)):
        num0 = sum(float(s["M"].sum()) for s in strata)
        den0 = sum(float(len(s["i1"]) * len(s["i0"])) for s in strata)
        per_pool.append(dict(auc=num0 / den0, reps_fixed=reps["reps_fixed"][i],
                             reps_two_stage=reps["reps_two_stage"][i],
                             n_eligible=len(x["elig"]), n_rows_eligible=len(x["sc"])))
    universe = dict(n_districts=D,
                    n_units_label1=int(sum(len(units[(d, 0)]) for d in d_codes)),
                    n_units_label0=int(sum(len(units[(d, 1)]) for d in d_codes)))
    return per_pool, universe


def increment(auc_by_k: dict[int, np.ndarray | float], k0: int = 0) -> np.ndarray | float:
    """Inc = AUC(k0) - mean of AUC(k) over the other k (scalars or replicate arrays)."""
    others = [v for k, v in auc_by_k.items() if k != k0]
    return auc_by_k[k0] - np.mean(others, axis=0)


# =============================================================================
# P2 - per-year AUC replicates on fixed draws, OLS trend and deviation
# =============================================================================
def year_reps(score: np.ndarray, draws: TwoStageDraws) -> tuple[float, np.ndarray]:
    """Point AUC (n1*n0-weighted, as stratified_auc_two_stage) and the two-stage replicates."""
    auc_k, _boot_fixed, boot_ts = _two_stage_core(score, draws)
    point = float((auc_k * draws.weights).sum() / draws.weights.sum())
    return point, boot_ts


def trend_deviation(years: list[int], auc_fit: np.ndarray, auc_event: np.ndarray | float,
                    event_year: int) -> dict:
    """OLS line a + b*Y through auc_fit (shape (n_years,) or (n_rep, n_years)) and
    Dev = auc_event - (a + b*event_year). Returns dict(a, b, pred, dev) (scalars or arrays)."""
    x = np.asarray(years, dtype=np.float64)
    y = np.asarray(auc_fit, dtype=np.float64)
    xc = x - x.mean()
    b = (y - y.mean(axis=-1, keepdims=True)) @ xc / (xc @ xc)
    a = y.mean(axis=-1) - b * x.mean()
    pred = a + b * event_year
    return dict(a=a, b=b, pred=pred, dev=np.asarray(auc_event) - pred)


def ci(x: np.ndarray) -> tuple[float, float, int]:
    """95 % percentile interval over the finite replicates and their count."""
    x = np.asarray(x, dtype=np.float64)
    lo, hi = ci95(x)
    return float(lo), float(hi), int(np.isfinite(x).sum())
