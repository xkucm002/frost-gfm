"""
common/agg_eval.py

Shared evaluation code for the "aggregation test" (distance-then-aggregate
vs. aggregate-then-distance), used identically by the AEF runner
(``src/12_aggregation_test.py``) and the TESSERA runner
(``src/tessera/t04_aggregation_test.py``).

Imports from ``embed_eval`` (``make_weights``, ``auc_point``, ``ci95``,
``stratified_auc``, ``boot_aucs``, ``weighted_auc``); never modifies it.

Contents
--------
- ``aggregate``                 per-pixel -> per-parcel-per-year summaries.
- ``tau_from_pseudo_years``     label-free, 2024-free threshold for ``exc``.
- ``z_score``                   per-parcel z of an aggregate across years.
- ``per_district_aucs``         per-district point AUC_k on eligible districts.
- ``TwoStageDraws``             frozen bootstrap draws for one parcel
                                 population (reusable across scores/years).
- ``make_two_stage_draws``      builds a ``TwoStageDraws``.
- ``stratified_auc_two_stage``  point AUC + CI_fixed + CI_two_stage.
- ``stratified_diff``           paired AUC difference of two scores.
- ``contrast_vs_pseudo``        AUC(2024) - mean(AUC(pseudo-years)), paired.
- ``contrast_matched``          v2-F1: mean_Y [AUC(m_Y) - AUC(p_Y)], paired,
                                 with matched reference years per Y.
- ``run_unit_checks``           the three unit checks required before any
                                 runner computes a new result (spec Part 4
                                 "Reproduction gates" / "Order of steps").

Two-stage bootstrap design
---------------------------
Stage 1 resamples WHICH eligible districts count in a replicate (exactly
``embed_eval.make_weights``'s mechanism: a multinomial draw over the K
eligible districts, same seed => identical draws across every score, which
is what makes every comparison in this module paired). Stage 2 (v2-F2a):
for replicate r and a district k drawn n_{r,k} times, n_{r,k} INDEPENDENT
within-district resamples are drawn (damaged and undamaged parcels
separately, class sizes fixed), seeded ``default_rng([seed, r, k_code, j,
class])`` (j = copy, class 0 = damaged, 1 = undamaged), so they are identical
across scores/years for one parcel population. Each copy enters the
replicate as its own district with weight n1_k * n0_k. (Before v2-F2 one
stage-2 resample per district was drawn and reused for every replicate and
every copy.)

``cluster_two_stage_stratified_auc`` (v2-F2b) is the positive-control
version: stage 1 resamples districts, stage 2 resamples parcels within each
drawn district copy, and every parcel keeps all of its (year, ...) stratum
rows; the statistic is the n1*n0-weighted stratified AUC over the original
eligible strata, recomputed on each resampled data set.

Given a score array, the per-district pairwise comparison matrix
``M[i, j] = 1[s1_i > s0_j] + 0.5 * 1[s1_i == s0_j]`` is built once per
district (``s1``/``s0`` = that district's damaged/undamaged scores), and
every one of the ``n_boot`` stage-2 replicates for that district is then a
single matrix contraction: ``AUC_b = (C1_b @ M) . C0_b / (n1 * n0)``,
vectorised over all replicates at once (in row-chunks, to bound memory for
large districts) as ``rowsum((C1 @ M) * C0) / (n1 * n0)``. The district-level
results are combined into one bootstrap-replicate vector with the SAME
``n1 * n0`` weights as ``embed_eval.stratified_auc``, via the stage-1 draw
matrix -- so setting every stage-2 count to 1 (no intra-district resampling)
collapses this exactly to ``embed_eval.stratified_auc``'s own bootstrap
(verified by unit check (b) below).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # src/ on sys.path

from common.embed_eval import (  # noqa: E402
    make_weights,
    auc_point,
    ci95,
    stratified_auc,
)

__all__ = [
    "aggregate", "tau_from_pseudo_years", "z_score", "per_district_aucs",
    "TwoStageDraws", "make_two_stage_draws", "stratified_auc_two_stage",
    "stratified_diff", "contrast_vs_pseudo", "contrast_matched",
    "cluster_two_stage_stratified_auc", "run_unit_checks",
    "DECISION_RULE_LABEL", "decision_rule_conditions",
]

# v2-F4 (D8): the decision rule was written on 2026-10-07 (pixel test) and
# applied to the parcel-level scores on 2026-10-12, after preliminary 2024
# results existed (01_inventory.md F). It is reported under both readings as
# a secondary table; no binary verdict is a primary result.
DECISION_RULE_LABEL = "DECISION RULE (formulated 2026-10-07/12, after preliminary results)"

MIN_PX_PER_PARCEL_VARIANT = 5   # spec Part 4.1: "n_px < 5 in a variant -> NaN"
EDGE_DIST_MIN_M = 10.0          # spec Part 4.1: V1 = pixels with edge_dist_m >= 10


# =============================================================================
# 4.1 aggregate()
# =============================================================================
def aggregate(
    pixels_df: pd.DataFrame,
    tau: float,
    variant: str,
    years: list[int],
    id_col: str = "ID_DPB",
) -> pd.DataFrame:
    """Per-pixel distances -> per-parcel x per-year summary statistics.

    Parameters
    ----------
    pixels_df : pd.DataFrame
        Long-format pixel table with columns ``id_col``, ``d{y}`` for every
        ``y`` in `years`, and ``edge_dist_m`` (required for variant "V1").
    tau : float
        Threshold distance for the ``exc`` ("exceedance share") statistic.
    variant : {"V0", "V1"}
        "V0" uses every pixel row. "V1" restricts to rows with
        ``edge_dist_m >= EDGE_DIST_MIN_M`` (10 m) BEFORE aggregating.
    years : list[int]
        Years to aggregate (one output row per (parcel, year)).
    id_col : str, default "ID_DPB"
        Parcel identifier column.

    Returns
    -------
    pd.DataFrame
        Columns ``[id_col, "year", "pmean", "pmed", "p90", "exc", "n_px"]``.
        A (parcel, year) with ``n_px < MIN_PX_PER_PARCEL_VARIANT`` (5) gets
        NaN in ``pmean``/``pmed``/``p90``/``exc`` (``n_px`` itself is kept,
        never NaN'd, so callers can see why a cell was dropped).
    """
    if variant == "V0":
        df = pixels_df
    elif variant == "V1":
        if "edge_dist_m" not in pixels_df.columns:
            raise ValueError('variant "V1" requires an edge_dist_m column.')
        df = pixels_df[pixels_df["edge_dist_m"] >= EDGE_DIST_MIN_M]
    else:
        raise ValueError(f'variant must be "V0" or "V1", got {variant!r}.')

    d_cols = [f"d{y}" for y in years]
    missing = [c for c in d_cols if c not in df.columns]
    if missing:
        raise ValueError(f"pixels_df is missing distance column(s): {missing}")

    long = df[[id_col, *d_cols]].melt(
        id_vars=id_col, value_vars=d_cols, var_name="year", value_name="d"
    )
    long["year"] = long["year"].str[1:].astype(int)
    long["exceeds"] = long["d"] > tau

    g = long.groupby([id_col, "year"], sort=True)
    out = g["d"].agg(pmean="mean", pmed="median", n_px="count").reset_index()
    out["p90"] = g["d"].quantile(0.90).to_numpy()
    out["exc"] = g["exceeds"].mean().to_numpy()

    low_n = out["n_px"] < MIN_PX_PER_PARCEL_VARIANT
    out.loc[low_n, ["pmean", "pmed", "p90", "exc"]] = np.nan
    return out[[id_col, "year", "pmean", "pmed", "p90", "exc", "n_px"]]


# =============================================================================
# 4.2 tau_from_pseudo_years()
# =============================================================================
def tau_from_pseudo_years(
    pixels_df: pd.DataFrame,
    orchard_ids: set | np.ndarray | pd.Series,
    baseline_years: list[int],
    id_col: str = "ID_DPB",
    percentile: float = 95.0,
) -> float:
    """95th percentile of all orchard pixel distances (V0, i.e. unfiltered
    by edge_dist_m), pooled over the baseline years only. Uses no label and
    no event-year (2024) data by construction (`baseline_years` must not
    include the event year -- the caller is responsible for that).
    """
    orchard_ids = set(orchard_ids)
    df = pixels_df[pixels_df[id_col].isin(orchard_ids)]
    d_cols = [f"d{y}" for y in baseline_years]
    missing = [c for c in d_cols if c not in df.columns]
    if missing:
        raise ValueError(f"pixels_df is missing distance column(s): {missing}")
    pooled = df[d_cols].to_numpy(dtype=np.float64).ravel()
    pooled = pooled[np.isfinite(pooled)]
    if pooled.size == 0:
        raise ValueError("No finite orchard pixel distances to compute tau from.")
    return float(np.percentile(pooled, percentile))


# =============================================================================
# 4.3 z_score()
# =============================================================================
def z_score(
    agg_by_year: pd.DataFrame,
    score_col: str,
    baseline_years: list[int],
    event_year: int,
    id_col: str = "ID_DPB",
) -> tuple[pd.DataFrame, int]:
    """z = (s_event - mean(s_baseline)) / sd(s_baseline, ddof=1), per parcel.

    `agg_by_year` is the output of `aggregate()` (one row per parcel x
    year). Uses plain (non-NaN-skipping) mean/std, so a parcel with a NaN
    value for ANY baseline year (e.g. `n_px < 5` that year) correctly gets
    NaN z rather than a silently-biased estimate from the remaining years.

    Returns
    -------
    df : pd.DataFrame
        Columns ``[id_col, "z"]``, one row per parcel in `agg_by_year`.
    n_sd0 : int
        Number of parcels with sd(baseline) == 0 exactly (z forced to NaN;
        does not count parcels that were already NaN from a missing year).
    """
    wide = agg_by_year.pivot(index=id_col, columns="year", values=score_col)
    needed = [*baseline_years, event_year]
    missing = [y for y in needed if y not in wide.columns]
    if missing:
        raise ValueError(f"agg_by_year is missing year(s) {missing} for {score_col!r}.")

    base = wide[baseline_years].to_numpy(dtype=np.float64)
    ev = wide[event_year].to_numpy(dtype=np.float64)
    mean_b = base.mean(axis=1)
    sd_b = base.std(axis=1, ddof=1)
    sd0 = sd_b == 0

    z = np.full(len(wide), np.nan)
    ok = ~sd0 & ~np.isnan(sd_b)
    z[ok] = (ev[ok] - mean_b[ok]) / sd_b[ok]

    out = pd.DataFrame({id_col: wide.index.to_numpy(), "z": z})
    return out, int(sd0.sum())


# =============================================================================
# 4.4 per_district_aucs()
# =============================================================================
def per_district_aucs(
    score: np.ndarray, label: np.ndarray, district: np.ndarray, min_per_class: int = 20,
) -> pd.DataFrame:
    """Per-district point AUC_k on the eligible districts only.

    Eligibility rule is IDENTICAL to `embed_eval.stratified_auc`: a
    district needs >= `min_per_class` damaged AND >= `min_per_class`
    undamaged parcels.

    Returns
    -------
    pd.DataFrame with columns ``["district", "n1", "n0", "auc_k"]``,
    sorted by district (ascending), one row per eligible district.
    """
    score = np.asarray(score, dtype=np.float64)
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)

    df = pd.DataFrame({"district": district, "label": label, "score": score})
    g = df.groupby("district")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    elig = g[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].reset_index()
    if len(elig) == 0:
        return pd.DataFrame(columns=["district", "n1", "n0", "auc_k"])

    by_district = {dk: gdf for dk, gdf in df.groupby("district")}
    auc_k = np.array([
        auc_point(by_district[dk]["score"].to_numpy(), by_district[dk]["label"].to_numpy())
        for dk in elig["district"]
    ])
    elig["auc_k"] = auc_k
    return elig[["district", "n1", "n0", "auc_k"]]


# =============================================================================
# Two-stage bootstrap machinery (4.5-4.7)
# =============================================================================
@dataclass
class TwoStageDraws:
    """Frozen bootstrap draws for ONE parcel population (label + district),
    reusable across every score and every year evaluated on that exact
    population (same ``seed`` => identical draws => paired comparisons).

    Attributes
    ----------
    elig_codes : np.ndarray, shape (K,)
        Eligible district codes (>= min_per_class damaged AND undamaged).
    idx1, idx0 : dict[Any, np.ndarray]
        Per eligible district: row-INDICES (into the original `label`/
        `district` arrays passed to `make_two_stage_draws`) of its damaged
        (idx1) / undamaged (idx0) parcels. Any score array aligned to that
        same original row order can be indexed with these.
    n1, n0, weights : np.ndarray, shape (K,)
        Damaged / undamaged counts and `weights = n1 * n0` per eligible
        district (fixed; never resampled).
    W1 : np.ndarray, shape (n_boot, K)
        Stage-1 district draw counts, `make_weights(arange(K), n_boot, seed)`
        -- IDENTICAL mechanism/seed to `embed_eval.stratified_auc`'s own
        internal bootstrap, so CI_fixed derived from this matches it exactly.
    C1, C0 : dict[Any, np.ndarray], shape (n_copies_k, n1_k) / (n_copies_k, n0_k)
        Stage-2 multinomial resample counts per eligible district, one row
        per (replicate r, copy j) with j < W1[r, k] (v2-F2a), for the damaged
        (C1) / undamaged (C0) parcels, seeded from `(seed, r, district code,
        j, 0-or-1)`.
    rep : dict[Any, np.ndarray], shape (n_copies_k,)
        Replicate index r of every row of C1[dk] / C0[dk].
    """
    elig_codes: np.ndarray
    idx1: dict
    idx0: dict
    n1: np.ndarray
    n0: np.ndarray
    weights: np.ndarray
    W1: np.ndarray
    C1: dict
    C0: dict
    rep: dict
    n_boot: int
    seed: int
    min_per_class: int
    n_total: int   # length of the original label/district arrays (for validation)


def make_two_stage_draws(
    label: np.ndarray, district: np.ndarray, min_per_class: int = 20,
    n_boot: int = 2000, seed: int = 42,
) -> TwoStageDraws:
    """Build the frozen stage-1 + stage-2 bootstrap draws for one parcel
    population (see `TwoStageDraws`). Generated once per parcel population
    (label/district pair) and reused for every score/year evaluated on it.
    """
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)
    n = len(label)

    df = pd.DataFrame({"district": district, "label": label})
    g = df.groupby("district")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    elig = g[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].reset_index()
    elig_codes = elig["district"].to_numpy()
    K = len(elig_codes)
    n1_arr = elig["n1"].to_numpy(dtype=np.float64)
    n0_arr = elig["n0"].to_numpy(dtype=np.float64)
    weights = n1_arr * n0_arr

    W1 = make_weights(np.arange(K), n_boot, seed) if K > 0 else np.zeros((n_boot, 0))

    idx1, idx0, C1, C0, rep = {}, {}, {}, {}, {}
    for k_i, dk in enumerate(elig_codes):
        in_d = np.flatnonzero(district == dk)
        i1 = in_d[label[in_d] == 1]
        i0 = in_d[label[in_d] == 0]
        idx1[dk], idx0[dk] = i1, i0
        dk_int = int(dk) & 0x7FFFFFFF
        copies = [(r, j) for r in range(n_boot) for j in range(int(W1[r, k_i]))]
        rep[dk] = np.array([r for r, _j in copies], dtype=np.int64)
        C1[dk] = _stage2_counts(len(i1), copies, seed, dk_int, 0)
        C0[dk] = _stage2_counts(len(i0), copies, seed, dk_int, 1)

    return TwoStageDraws(
        elig_codes=elig_codes, idx1=idx1, idx0=idx0, n1=n1_arr, n0=n0_arr,
        weights=weights, W1=W1, C1=C1, C0=C0, rep=rep, n_boot=n_boot, seed=seed,
        min_per_class=min_per_class, n_total=n,
    )


def _stage2_counts(n_units: int, copies: list, seed: int, code: int, cls: int) -> np.ndarray:
    """v2-F2: one multinomial resample of `n_units` per (replicate r, copy j),
    seeded default_rng([seed, r, code, j, cls]). Shape (len(copies), n_units)."""
    out = np.empty((len(copies), n_units), dtype=np.float64)
    p = np.full(n_units, 1.0 / n_units)
    for i, (r, j) in enumerate(copies):
        out[i] = np.random.default_rng([int(seed), int(r), int(code), int(j), int(cls)]).multinomial(n_units, p)
    return out


def _two_stage_core(
    score: np.ndarray, draws: TwoStageDraws, chunk_size: int = 500,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Core computation shared by every public two-stage function.

    Returns
    -------
    auc_k_fixed : np.ndarray, shape (K,)
        Point AUC per eligible district (no resampling).
    boot_fixed : np.ndarray, shape (n_boot,)
        Stage-1-only bootstrap (district resampling, auc_k FIXED) -- this
        IS `CI_fixed`'s underlying replicate array.
    boot_two_stage : np.ndarray, shape (n_boot,)
        Full two-stage bootstrap (stage-1 district resample + stage-2
        intra-district parcel resample).
    """
    score = np.asarray(score, dtype=np.float64)
    if score.shape[0] != draws.n_total:
        raise ValueError(
            f"score has length {score.shape[0]}, but draws were built for "
            f"a population of length {draws.n_total}."
        )
    K = len(draws.elig_codes)
    n_boot = draws.n_boot
    auc_k_fixed = np.empty(K, dtype=np.float64)
    num_two_stage = np.zeros(n_boot, dtype=np.float64)   # sum over copies of w_k * AUC_copy

    for k_i, dk in enumerate(draws.elig_codes):
        i1, i0 = draws.idx1[dk], draws.idx0[dk]
        s1, s0 = score[i1], score[i0]
        if not np.isfinite(s1).all() or not np.isfinite(s0).all():
            raise ValueError(
                f"Non-finite score in eligible district {dk!r}; filter NaNs "
                "before calling the two-stage bootstrap."
            )
        M = (s1[:, None] > s0[None, :]).astype(np.float64)
        M += 0.5 * (s1[:, None] == s0[None, :])
        denom = draws.n1[k_i] * draws.n0[k_i]
        auc_k_fixed[k_i] = M.sum() / denom

        C1k, C0k = draws.C1[dk], draws.C0[dk]
        n_copies = C1k.shape[0]
        out = np.empty(n_copies, dtype=np.float64)
        for start in range(0, n_copies, chunk_size):
            end = min(start + chunk_size, n_copies)
            Z = C1k[start:end] @ M                       # (chunk, n0_k)
            out[start:end] = (Z * C0k[start:end]).sum(axis=1) / denom
        # v2-F2a: every copy of district k in replicate r counts with weight w_k
        np.add.at(num_two_stage, draws.rep[dk], draws.weights[k_i] * out)

    if K == 0:
        return auc_k_fixed, np.full(n_boot, np.nan), np.full(n_boot, np.nan)

    WW = draws.W1 * draws.weights[None, :]                # (n_boot, K)
    denom_b = WW.sum(axis=1)
    boot_fixed = (WW * auc_k_fixed[None, :]).sum(axis=1) / denom_b
    boot_two_stage = num_two_stage / denom_b
    return auc_k_fixed, boot_fixed, boot_two_stage


# =============================================================================
# 4.5 stratified_auc_two_stage()
# =============================================================================
def stratified_auc_two_stage(
    score: np.ndarray, label: np.ndarray, district: np.ndarray,
    min_per_class: int = 20, n_boot: int = 2000, seed: int = 42,
    draws: Optional[TwoStageDraws] = None, assert_tol: float = 1e-6,
) -> dict:
    """Point AUC + CI_fixed (embed_eval's own bootstrap) + CI_two_stage.

    If `draws` is given, it MUST have been built with
    `make_two_stage_draws(label, district, min_per_class, n_boot, seed)`
    (same population) -- pass it in to reuse the SAME draws across every
    score/year on that population (required for paired comparisons and for
    performance).

    Returns
    -------
    dict with keys: auc, ci_low_fixed, ci_high_fixed, ci_low_two_stage,
    ci_high_two_stage, n_eligible, share_covered, draws (so callers can
    reuse it for the next score/year on the same population).
    """
    score = np.asarray(score, dtype=np.float64)
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)
    n = len(score)

    if draws is None:
        draws = make_two_stage_draws(label, district, min_per_class, n_boot, seed)
    if draws.n_total != n:
        raise ValueError(f"draws built for n={draws.n_total}, got score of length {n}.")

    K = len(draws.elig_codes)
    if K == 0:
        return dict(auc=np.nan, ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                    ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                    n_eligible=0, share_covered=0.0, draws=draws)

    auc_k_fixed, boot_fixed, boot_two_stage = _two_stage_core(score, draws)
    weights = draws.weights
    point = float((auc_k_fixed * weights).sum() / weights.sum())

    # --- Reproduction gate: point estimate must equal embed_eval.stratified_auc
    ref_point, ref_lo, ref_hi, ref_nelig, ref_share = stratified_auc(
        score, label, district, min_per_class, n_boot, seed)
    if not (np.isnan(point) and np.isnan(ref_point)):
        assert abs(point - ref_point) < assert_tol, (
            f"stratified_auc_two_stage point estimate {point} != "
            f"embed_eval.stratified_auc {ref_point}"
        )
    assert K == ref_nelig, f"n_eligible mismatch: {K} vs {ref_nelig}"

    ci_low_fixed, ci_high_fixed = ci95(boot_fixed)
    # CI_fixed must match embed_eval.stratified_auc's own bootstrap CI exactly
    # (same W1 mechanism/seed, same fixed auc_k/weights formula).
    assert abs(ci_low_fixed - ref_lo) < assert_tol, (ci_low_fixed, ref_lo)
    assert abs(ci_high_fixed - ref_hi) < assert_tol, (ci_high_fixed, ref_hi)

    ci_low_ts, ci_high_ts = ci95(boot_two_stage)
    return dict(auc=point, ci_low_fixed=ci_low_fixed, ci_high_fixed=ci_high_fixed,
                ci_low_two_stage=ci_low_ts, ci_high_two_stage=ci_high_ts,
                n_eligible=K, share_covered=ref_share, draws=draws)


# =============================================================================
# 4.6 stratified_diff()
# =============================================================================
def stratified_diff(
    score_a: np.ndarray, score_b: np.ndarray, label: np.ndarray, district: np.ndarray,
    min_per_class: int = 20, n_boot: int = 2000, seed: int = 42,
) -> dict:
    """Paired AUC(score_a) - AUC(score_b), on the intersection of parcels
    where both scores are finite. The SAME district (stage 1) and
    within-district (stage 2) resamples are used for `a` and `b` (one
    `TwoStageDraws` built on the intersection population, applied to both).

    Returns
    -------
    dict with keys: diff, auc_a, auc_b, ci_low_fixed, ci_high_fixed,
    ci_low_two_stage, ci_high_two_stage, n, n_dropped_nan, n_damaged,
    n_eligible_districts.
    """
    score_a = np.asarray(score_a, dtype=np.float64)
    score_b = np.asarray(score_b, dtype=np.float64)
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)

    ok = np.isfinite(score_a) & np.isfinite(score_b)
    n_dropped = int((~ok).sum())
    a, b, lab, dist = score_a[ok], score_b[ok], label[ok], district[ok]
    n = len(a)
    n_damaged = int(lab.sum())

    draws = make_two_stage_draws(lab, dist, min_per_class, n_boot, seed)
    K = len(draws.elig_codes)
    if K == 0:
        return dict(diff=np.nan, auc_a=np.nan, auc_b=np.nan,
                    ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                    ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                    n=n, n_dropped_nan=n_dropped, n_damaged=n_damaged,
                    n_eligible_districts=0)

    auc_k_a, boot_fixed_a, boot_ts_a = _two_stage_core(a, draws)
    auc_k_b, boot_fixed_b, boot_ts_b = _two_stage_core(b, draws)
    weights = draws.weights

    auc_a = float((auc_k_a * weights).sum() / weights.sum())
    auc_b = float((auc_k_b * weights).sum() / weights.sum())
    diff = auc_a - auc_b

    ci_low_fixed, ci_high_fixed = ci95(boot_fixed_a - boot_fixed_b)
    ci_low_ts, ci_high_ts = ci95(boot_ts_a - boot_ts_b)

    return dict(diff=diff, auc_a=auc_a, auc_b=auc_b,
                ci_low_fixed=ci_low_fixed, ci_high_fixed=ci_high_fixed,
                ci_low_two_stage=ci_low_ts, ci_high_two_stage=ci_high_ts,
                n=n, n_dropped_nan=n_dropped, n_damaged=n_damaged,
                n_eligible_districts=K)


# =============================================================================
# 4.7 contrast_vs_pseudo()
# =============================================================================
def contrast_vs_pseudo(
    scores_by_year: dict[int, np.ndarray], label: np.ndarray, district: np.ndarray,
    baseline_years: list[int], event_year: int,
    min_per_class: int = 20, n_boot: int = 2000, seed: int = 42,
) -> dict:
    """Per-district AUC_k(event_year) - mean_{Y in baseline}(AUC_k(Y)),
    weighted by n1*n0, with ONE set of two-stage resamples (stage 1 + stage
    2) shared across every year -- so the contrast is a genuinely paired
    bootstrap difference, not an independent-years approximation.

    Uses the intersection of parcels with a finite score in EVERY year
    (baseline + event); a parcel missing any single year is dropped (its
    district counts are therefore based on the intersection population).

    Returns
    -------
    dict with keys: contrast, auc_event, auc_pseudo_mean, ci_low_fixed,
    ci_high_fixed, ci_low_two_stage, ci_high_two_stage, n, n_damaged,
    n_eligible_districts.
    """
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)
    years = [*baseline_years, event_year]

    ok = np.ones(len(label), dtype=bool)
    for y in years:
        ok &= np.isfinite(np.asarray(scores_by_year[y], dtype=np.float64))
    lab, dist = label[ok], district[ok]
    n = len(lab)
    n_damaged = int(lab.sum())

    draws = make_two_stage_draws(lab, dist, min_per_class, n_boot, seed)
    K = len(draws.elig_codes)
    if K == 0:
        return dict(contrast=np.nan, auc_event=np.nan, auc_pseudo_mean=np.nan,
                    ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                    ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                    n=n, n_damaged=n_damaged, n_eligible_districts=0)

    weights = draws.weights
    ev_arr = np.asarray(scores_by_year[event_year], dtype=np.float64)[ok]
    auc_k_ev, boot_fixed_ev, boot_ts_ev = _two_stage_core(ev_arr, draws)

    auc_k_base_list, boot_fixed_base_list, boot_ts_base_list = [], [], []
    for y in baseline_years:
        arr = np.asarray(scores_by_year[y], dtype=np.float64)[ok]
        auc_k_y, boot_fixed_y, boot_ts_y = _two_stage_core(arr, draws)
        auc_k_base_list.append(auc_k_y)
        boot_fixed_base_list.append(boot_fixed_y)
        boot_ts_base_list.append(boot_ts_y)
    auc_k_base_mean = np.mean(auc_k_base_list, axis=0)
    boot_fixed_base_mean = np.mean(boot_fixed_base_list, axis=0)
    boot_ts_base_mean = np.mean(boot_ts_base_list, axis=0)

    auc_event = float((auc_k_ev * weights).sum() / weights.sum())
    auc_pseudo_mean = float((auc_k_base_mean * weights).sum() / weights.sum())
    contrast = auc_event - auc_pseudo_mean

    ci_low_fixed, ci_high_fixed = ci95(boot_fixed_ev - boot_fixed_base_mean)
    ci_low_ts, ci_high_ts = ci95(boot_ts_ev - boot_ts_base_mean)

    return dict(contrast=contrast, auc_event=auc_event, auc_pseudo_mean=auc_pseudo_mean,
                ci_low_fixed=ci_low_fixed, ci_high_fixed=ci_high_fixed,
                ci_low_two_stage=ci_low_ts, ci_high_two_stage=ci_high_ts,
                n=n, n_damaged=n_damaged, n_eligible_districts=K)


# =============================================================================
# v2-F1 contrast_matched()
# =============================================================================
def contrast_matched(
    event_by_year: dict[int, np.ndarray], pseudo_by_year: dict[int, np.ndarray],
    label: np.ndarray, district: np.ndarray, baseline_years: list[int],
    min_per_class: int = 20, n_boot: int = 2000, seed: int = 42,
    return_reps: bool = False,
) -> dict:
    """v2-F1 matched contrast.

    For every reference year Y in `baseline_years`, the event score m_Y
    (event year vs the reference years B minus {Y}) and the pseudo score p_Y
    (year Y vs the same reference years) use identical reference sets, so the
    two are exchangeable when there is no event effect:

        Contrast_m = sum_k w_k mean_Y [AUC_k(m_Y) - AUC_k(p_Y)] / sum_k w_k,
        w_k = n1_k * n0_k.

    ONE set of two-stage draws (stage 1 + stage 2) is shared by all 2 x |B|
    score arrays, so every term is paired. Population = parcels with a finite
    value in all 2 x |B| arrays.

    Returns
    -------
    dict with keys: contrast, auc_event_mean (mean_Y AUC(m_Y)),
    auc_pseudo_mean (mean_Y AUC(p_Y)), ci_low_fixed, ci_high_fixed,
    ci_low_two_stage, ci_high_two_stage, n, n_damaged, n_eligible_districts,
    elig_codes; with `return_reps` also reps_fixed / reps_two_stage, the
    (n_boot,) replicate arrays of the contrast (v2-F10, paired differences
    between contrasts on the same population).
    """
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)
    ok = np.ones(len(label), dtype=bool)
    for y in baseline_years:
        ok &= np.isfinite(np.asarray(event_by_year[y], dtype=np.float64))
        ok &= np.isfinite(np.asarray(pseudo_by_year[y], dtype=np.float64))
    lab, dist = label[ok], district[ok]
    n, n_damaged = len(lab), int(lab.sum())

    draws = make_two_stage_draws(lab, dist, min_per_class, n_boot, seed)
    K = len(draws.elig_codes)
    if K == 0:
        return dict(contrast=np.nan, auc_event_mean=np.nan, auc_pseudo_mean=np.nan,
                    ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                    ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                    n=n, n_damaged=n_damaged, n_eligible_districts=0, elig_codes=draws.elig_codes)

    weights = draws.weights
    d_fixed, d_ts, a_ev, a_ps = [], [], [], []
    for y in baseline_years:
        k_m, f_m, t_m = _two_stage_core(np.asarray(event_by_year[y], dtype=np.float64)[ok], draws)
        k_p, f_p, t_p = _two_stage_core(np.asarray(pseudo_by_year[y], dtype=np.float64)[ok], draws)
        a_ev.append(float((k_m * weights).sum() / weights.sum()))
        a_ps.append(float((k_p * weights).sum() / weights.sum()))
        d_fixed.append(f_m - f_p)
        d_ts.append(t_m - t_p)
    contrast = float(np.mean(a_ev) - np.mean(a_ps))
    reps_fixed, reps_ts = np.mean(d_fixed, axis=0), np.mean(d_ts, axis=0)
    ci_low_fixed, ci_high_fixed = ci95(reps_fixed)
    ci_low_ts, ci_high_ts = ci95(reps_ts)
    out = dict(contrast=contrast, auc_event_mean=float(np.mean(a_ev)),
               auc_pseudo_mean=float(np.mean(a_ps)),
               ci_low_fixed=ci_low_fixed, ci_high_fixed=ci_high_fixed,
               ci_low_two_stage=ci_low_ts, ci_high_two_stage=ci_high_ts,
               n=n, n_damaged=n_damaged, n_eligible_districts=K, elig_codes=draws.elig_codes)
    if return_reps:
        out.update(reps_fixed=reps_fixed, reps_two_stage=reps_ts)
    return out


# =============================================================================
# v2-F2b cluster_two_stage_stratified_auc()  (positive control)
# =============================================================================
def cluster_two_stage_stratified_auc(
    score: np.ndarray, label: np.ndarray, stratum: np.ndarray, district: np.ndarray,
    parcel: np.ndarray, strata_within_district: bool,
    min_per_class: int = 10, n_boot: int = 2000, seed: int = 42,
) -> dict:
    """Stratified AUC with a two-stage CLUSTER bootstrap (v2-F2b).

    Rows are (parcel, stratum) occurrences; a parcel may occur in several strata
    (e.g. an A1 negative in every year-stratum). Eligible strata (>= min_per_class
    rows with label 1 AND label 0) and their weights are fixed from the data:

        AUC = sum_s n1_s n0_s AUC_s / sum_s n1_s n0_s = sum_s num_s / sum_s den_s.

    Replicate r: stage 1 draws the districts of the eligible rows with
    replacement (``make_weights``); for a district drawn n_{r,d} times, n_{r,d}
    independent stage-2 resamples of its parcels are drawn, label-1 and label-0
    parcels separately (``default_rng([seed, r, d_code, j, class])``). A parcel's
    count multiplies ALL of its rows. The statistic is recomputed on the
    resampled data set, num_s = c1' M_s c0, den_s = (sum c1)(sum c0). If the
    strata are nested in districts (`strata_within_district`), every copy of a
    district is its own pseudo-district; otherwise (e.g. strata = (Y)) the copies
    are pooled into the cross-district strata.

    CI_fixed = the same with every stage-2 count set to 1 (district resampling
    only). Returns dict(auc, ci_low_fixed, ci_high_fixed, ci_low_two_stage,
    ci_high_two_stage, n_eligible, share_covered, n_districts).
    """
    score = np.asarray(score, dtype=np.float64)
    label = np.asarray(label, dtype=np.float64)
    stratum, district, parcel = np.asarray(stratum), np.asarray(district), np.asarray(parcel)
    n = len(score)
    if not np.isfinite(score).all():
        raise ValueError("Non-finite score; drop NaN rows before the cluster bootstrap.")

    g = pd.DataFrame({"s": stratum, "label": label}).groupby("s")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    elig = g[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].index.to_numpy()
    nan_out = dict(auc=np.nan, ci_low_fixed=np.nan, ci_high_fixed=np.nan, ci_low_two_stage=np.nan,
                   ci_high_two_stage=np.nan, n_eligible=0, share_covered=0.0, n_districts=0)
    if len(elig) == 0:
        return nan_out
    keep = np.isin(stratum, elig)
    share_covered = float(keep.sum() / n)
    sc, lab, st, di, pa = score[keep], label[keep], stratum[keep], district[keep], parcel[keep]

    # parcel tables per district and class (a parcel has one label)
    lab_by_parcel = pd.Series(lab).groupby(pa).agg(["min", "max"])
    if (lab_by_parcel["min"] != lab_by_parcel["max"]).any():
        raise ValueError("A parcel carries both labels; cluster bootstrap needs one label per parcel.")
    dist_by_parcel = pd.Series(di).groupby(pa).nunique()
    if (dist_by_parcel > 1).any():
        raise ValueError("A parcel lies in more than one district.")
    d_codes = np.unique(di)
    D = len(d_codes)
    d_index = {d: i for i, d in enumerate(d_codes)}
    units = {}                                         # (d, cls) -> sorted parcel ids
    for d in d_codes:
        for cls, lv in ((0, 1.0), (1, 0.0)):
            units[(d, cls)] = np.unique(pa[(di == d) & (lab == lv)])
    pos_in_unit = {}
    for (d, cls), ids in units.items():
        pos_in_unit[(d, cls)] = pd.Series(np.arange(len(ids)), index=ids)

    # per-stratum pieces: rows of each class, their district and unit position
    strata = []
    for s_code in elig:
        m_s = st == s_code
        i1, i0 = np.flatnonzero(m_s & (lab == 1)), np.flatnonzero(m_s & (lab == 0))
        M = (sc[i1][:, None] > sc[i0][None, :]).astype(np.float64)
        M += 0.5 * (sc[i1][:, None] == sc[i0][None, :])
        strata.append(dict(i1=i1, i0=i0, M=M, d1=di[i1], d0=di[i0],
                           u1=np.array([pos_in_unit[(di[i], 0)][pa[i]] for i in i1]),
                           u0=np.array([pos_in_unit[(di[i], 1)][pa[i]] for i in i0])))
    num0 = sum(float(x["M"].sum()) for x in strata)
    den0 = sum(float(len(x["i1"]) * len(x["i0"])) for x in strata)
    point = num0 / den0

    W1 = make_weights(np.arange(D), n_boot, seed)      # (n_boot, D)
    copies = {d: [(r, j) for r in range(n_boot) for j in range(int(W1[r, d_index[d]]))] for d in d_codes}

    def replicate_stats(stage2: bool) -> np.ndarray:
        cnt = {}
        for d in d_codes:
            for cls in (0, 1):
                n_u = len(units[(d, cls)])
                if stage2 and n_u:
                    cnt[(d, cls)] = _stage2_counts(n_u, copies[d], seed, int(d) & 0x7FFFFFFF, cls)
                else:
                    cnt[(d, cls)] = np.ones((len(copies[d]), n_u))
        num, den = np.zeros(n_boot), np.zeros(n_boot)
        if strata_within_district:
            for x in strata:
                d = x["d1"][0]
                if not ((x["d1"] == d).all() and (x["d0"] == d).all()):
                    raise ValueError("strata_within_district=True but a stratum spans districts.")
                rep = np.array([r for r, _j in copies[d]], dtype=np.int64)
                if len(rep) == 0:
                    continue
                P, N = cnt[(d, 0)][:, x["u1"]], cnt[(d, 1)][:, x["u0"]]
                np.add.at(num, rep, ((P @ x["M"]) * N).sum(axis=1))
                np.add.at(den, rep, P.sum(axis=1) * N.sum(axis=1))
        else:
            tot = {}
            for (d, cls), c in cnt.items():
                t = np.zeros((n_boot, c.shape[1]))
                rep = np.array([r for r, _j in copies[d]], dtype=np.int64)
                if len(rep):
                    np.add.at(t, rep, c)
                tot[(d, cls)] = t
            for x in strata:
                P = np.column_stack([tot[(d, 0)][:, u] for d, u in zip(x["d1"], x["u1"])])
                N = np.column_stack([tot[(d, 1)][:, u] for d, u in zip(x["d0"], x["u0"])])
                num += ((P @ x["M"]) * N).sum(axis=1)
                den += P.sum(axis=1) * N.sum(axis=1)
        out = np.full(n_boot, np.nan)
        ok = den > 0
        out[ok] = num[ok] / den[ok]
        return out

    lo_f, hi_f = ci95(replicate_stats(stage2=False))
    lo_t, hi_t = ci95(replicate_stats(stage2=True))
    return dict(auc=point, ci_low_fixed=lo_f, ci_high_fixed=hi_f, ci_low_two_stage=lo_t,
                ci_high_two_stage=hi_t, n_eligible=len(elig), share_covered=share_covered,
                n_districts=D)


# =============================================================================
# v2-F4 decision_rule_conditions()  (D8: both readings)
# =============================================================================
def decision_rule_conditions(auc: float, auc_ci_low: float, contrast: float, contrast_ci_low: float,
                             z_auc: float, z_auc_ci_low: float) -> dict:
    """Conditions (i)-(iii) of the decision rule under both readings (D8):
    point estimate and two-stage CI lower bound. (i) 2024 AUC > 0.5,
    (ii) contrast > 0, (iii) z-version 2024 AUC > 0.5. NaN -> False.
    `all_point` / `all_ci_low` summarise each reading; neither is a primary result."""
    def gt(x, thr):
        return bool(pd.notna(x) and x > thr)
    out = dict(
        cond1_auc2024_point_gt_0p5=gt(auc, 0.5), cond1_auc2024_ci_low_gt_0p5=gt(auc_ci_low, 0.5),
        cond2_contrast_point_gt_0=gt(contrast, 0.0), cond2_contrast_ci_low_gt_0=gt(contrast_ci_low, 0.0),
        cond3_z_auc2024_point_gt_0p5=gt(z_auc, 0.5), cond3_z_auc2024_ci_low_gt_0p5=gt(z_auc_ci_low, 0.5),
    )
    out["all_point"] = bool(out["cond1_auc2024_point_gt_0p5"] and out["cond2_contrast_point_gt_0"]
                            and out["cond3_z_auc2024_point_gt_0p5"])
    out["all_ci_low"] = bool(out["cond1_auc2024_ci_low_gt_0p5"] and out["cond2_contrast_ci_low_gt_0"]
                             and out["cond3_z_auc2024_ci_low_gt_0p5"])
    return out


# =============================================================================
# Unit checks (spec Part 4, "Reproduction gates" / "Order of steps" step 2):
# run once at the start of every runner, BEFORE any new result is computed.
# =============================================================================
def run_unit_checks(seed: int = 42, n_boot: int = 2000, log=print) -> None:
    """Run the three required unit checks; raises AssertionError on failure.

    (a) The two-stage point estimate equals `embed_eval.stratified_auc`'s.
    (b) With every stage-2 count forced to 1 (no intra-district resampling),
        the two-stage bootstrap reduces EXACTLY to CI_fixed.
    (c) On synthetic data (seed=42, 10 districts, a planted AUC=0.6 effect),
        CI_two_stage is at least as wide as CI_fixed.
    """
    rng = np.random.default_rng(seed)

    # ---- synthetic population: 10 districts, planted AUC ~ 0.6 -----------
    n_districts = 10
    n_per_class_per_district = 30   # => eligible under min_per_class=20
    district = np.repeat(np.arange(n_districts), 2 * n_per_class_per_district)
    label = np.tile(
        np.r_[np.ones(n_per_class_per_district), np.zeros(n_per_class_per_district)],
        n_districts,
    )
    n = len(label)
    # Planted effect: damaged ~ N(mu,1), undamaged ~ N(0,1); mu chosen so
    # the population AUC = Phi(mu/sqrt(2)) ~ 0.6.
    from scipy.stats import norm
    mu = float(norm.ppf(0.6) * np.sqrt(2.0))
    score = np.where(label == 1, rng.normal(mu, 1.0, n), rng.normal(0.0, 1.0, n))

    # (a) point estimate matches embed_eval.stratified_auc ------------------
    res = stratified_auc_two_stage(score, label, district, min_per_class=20,
                                    n_boot=n_boot, seed=seed)
    ref_point, ref_lo, ref_hi, ref_nelig, _ = stratified_auc(
        score, label, district, 20, n_boot, seed)
    assert abs(res["auc"] - ref_point) < 1e-6, (
        f"unit check (a) FAILED: two-stage point {res['auc']} != "
        f"embed_eval.stratified_auc {ref_point}"
    )
    log(f"  unit check (a) OK: two-stage point estimate {res['auc']:.6f} == "
        f"embed_eval.stratified_auc {ref_point:.6f}")

    # (b) stage-2 counts forced to 1 -> CI_two_stage == CI_fixed exactly ----
    draws = make_two_stage_draws(label, district, 20, n_boot, seed)
    degenerate = TwoStageDraws(
        elig_codes=draws.elig_codes, idx1=draws.idx1, idx0=draws.idx0,
        n1=draws.n1, n0=draws.n0, weights=draws.weights, W1=draws.W1,
        C1={dk: np.ones_like(draws.C1[dk]) for dk in draws.elig_codes},
        C0={dk: np.ones_like(draws.C0[dk]) for dk in draws.elig_codes},
        rep=draws.rep, n_boot=draws.n_boot, seed=draws.seed, min_per_class=draws.min_per_class,
        n_total=draws.n_total,
    )
    _auc_k, boot_fixed, boot_two_stage_degenerate = _two_stage_core(score, degenerate)
    assert np.allclose(boot_fixed, boot_two_stage_degenerate, atol=1e-12), (
        "unit check (b) FAILED: with all stage-2 counts = 1, the two-stage "
        "bootstrap did not reduce exactly to the stage-1-only (CI_fixed) "
        f"bootstrap (max abs diff = {np.max(np.abs(boot_fixed - boot_two_stage_degenerate))})."
    )
    lo_deg, hi_deg = ci95(boot_two_stage_degenerate)
    assert abs(lo_deg - ref_lo) < 1e-6 and abs(hi_deg - ref_hi) < 1e-6, (
        f"unit check (b) FAILED: degenerate CI [{lo_deg}, {hi_deg}] != "
        f"embed_eval CI_fixed [{ref_lo}, {ref_hi}]"
    )
    log(f"  unit check (b) OK: stage-2 counts == 1 reduces exactly to "
        f"CI_fixed [{lo_deg:.6f}, {hi_deg:.6f}] == embed_eval "
        f"[{ref_lo:.6f}, {ref_hi:.6f}]")

    # (c) CI_two_stage is at least as wide as CI_fixed -----------------------
    width_fixed = res["ci_high_fixed"] - res["ci_low_fixed"]
    width_two_stage = res["ci_high_two_stage"] - res["ci_low_two_stage"]
    assert width_two_stage >= width_fixed - 1e-9, (
        f"unit check (c) FAILED: CI_two_stage width {width_two_stage:.6f} < "
        f"CI_fixed width {width_fixed:.6f} on the synthetic planted-effect data."
    )
    log(f"  unit check (c) OK: CI_two_stage width {width_two_stage:.6f} >= "
        f"CI_fixed width {width_fixed:.6f} (synthetic, planted AUC~0.6, "
        f"{n_districts} districts, seed={seed})")
