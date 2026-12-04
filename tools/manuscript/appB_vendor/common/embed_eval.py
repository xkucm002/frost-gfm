"""
common/embed_eval.py

Numerics for scoring embedding-derived distances against a binary ground-truth
label (AUC, weighted/bootstrap AUC, cosine distance, etc.).

SOURCE: every function below is copied VERBATIM (unchanged) from
``src/04_validate_szif.py`` (functions ``cosine_distance``, ``make_weights``,
``weighted_auc``, ``auc_point``, ``boot_aucs``, ``ci95``; ``l2_normalise`` and
``stratified_auc`` were added later), so that both the
AlphaEarth (04_validate_szif.py) and TESSERA pipelines evaluate scores with
the exact same, already-validated code. Do not edit 04_validate_szif.py to
keep this in sync manually; if the logic ever needs to change, change it
here and re-derive 04's copy, or vice versa, and update this docstring.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


def cosine_distance(a, b):
    """Row-wise 1 - a.b / (|a||b|)."""
    na, nb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    return 1.0 - np.einsum("ij,ij->i", a, b) / (na * nb)


def l2_normalise(a):
    """Row-wise a / |a| (v2-F8). Used before d_mahal and the Euclidean scores;
    cosine scores are computed on the raw vectors (cosine is scale-invariant per
    vector, but centroids of normalised vectors differ from raw centroids)."""
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def make_weights(district_codes, n_boot, seed):
    """Spatial block bootstrap: resample districts with replacement.
    Returns W (n_boot x n_parcels) = number of times each parcel's district is drawn
    (a district drawn twice counts twice).  Same seed + same district set =>
    identical resamples, which is what makes the paired bootstrap paired."""
    D = int(district_codes.max()) + 1
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(D, np.full(D, 1.0 / D), size=n_boot)   # (n_boot, D)
    return counts[:, district_codes].astype(np.float64)


def weighted_auc(score, label, W):
    """Weighted AUC = P(score_damaged > score_undamaged) + 0.5 P(tie), vectorised
    over the rows of W (one replicate per row).  NaN where a replicate holds one
    class only."""
    order = np.argsort(score, kind="stable")
    s, lab, Ws = score[order], label[order], W[:, order]
    starts = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])       # tie groups
    w1 = Ws * lab
    w0 = Ws * (1 - lab)
    g1 = np.add.reduceat(w1, starts, axis=1)
    g0 = np.add.reduceat(w0, starts, axis=1)
    below0 = np.cumsum(g0, axis=1) - g0
    num = (g1 * (below0 + 0.5 * g0)).sum(axis=1)
    den = w1.sum(axis=1) * w0.sum(axis=1)
    out = np.full(len(W), np.nan)
    ok = den > 0
    out[ok] = num[ok] / den[ok]
    return out


def auc_point(score, label):
    a = weighted_auc(score, label, np.ones((1, len(score))))[0]
    ref = roc_auc_score(label, score)
    assert abs(a - ref) < 1e-12, (a, ref)
    return ref


def boot_aucs(score, label, W):
    return weighted_auc(score, label, W)


def ci95(x):
    x = x[~np.isnan(x)]
    return np.percentile(x, 2.5), np.percentile(x, 97.5)


def stratified_auc(score, label, district, min_per_class=20, n_boot=2000, seed=42):
    """District-stratified AUC of `score` vs. a binary `label`.

    An "eligible" district has >= `min_per_class` damaged (label == 1) AND
    >= `min_per_class` undamaged (label == 0) parcels. The point estimate is
    the weighted mean of per-district AUCs (each computed with `auc_point`),
    weights = n1 * n0 (n1/n0 = damaged/undamaged count in that district) --
    the standard inverse-variance-like weighting for a Mann-Whitney-type
    statistic, which also matches the pooled-AUC weighting already used
    elsewhere in this project (src/10_s2_validate.py
    ``stratified_and_pooled_auc``).

    The 95% CI is a bootstrap over the ELIGIBLE districts only: per-district
    AUCs are held FIXED, and only the resampling weights (how many times
    each eligible district is drawn) are randomised via `make_weights`
    (same paired block-bootstrap machinery used for the pooled AUC CI
    elsewhere in this project). Ineligible districts never contribute to
    either the point estimate or the CI.

    Parameters
    ----------
    score : array-like, shape (n,)
        Higher = more damage-like, by convention (as throughout this
        project).
    label : array-like, shape (n,)
        Binary ground-truth label (1 = damaged, 0 = undamaged).
    district : array-like, shape (n,)
        District code/id per parcel (any hashable; need not be a dense
        0..D-1 integer range).
    min_per_class : int, default 20
        Minimum number of damaged AND undamaged parcels a district needs to
        be "eligible".
    n_boot : int, default 2000
        Number of bootstrap replicates.
    seed : int, default 42
        RNG seed for `make_weights` (same seed + same eligible-district set
        => identical resamples, which is what makes bootstraps paired across
        scores computed on the same population).

    Returns
    -------
    auc : float
        Stratified point estimate (NaN if no eligible district).
    ci_low, ci_high : float
        95% bootstrap CI bounds (NaN if no eligible district).
    n_eligible : int
        Number of eligible districts.
    share_covered : float
        Share of all input parcels (rows of `score`/`label`/`district`)
        that fall in an eligible district (0.0 if no eligible district).
    """
    score = np.asarray(score, dtype=np.float64)
    label = np.asarray(label, dtype=np.float64)
    district = np.asarray(district)
    n = len(score)

    df = pd.DataFrame({"district": district, "label": label, "score": score})
    g = df.groupby("district")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    elig = g[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].reset_index()
    n_eligible = len(elig)
    if n_eligible == 0:
        return np.nan, np.nan, np.nan, 0, 0.0

    share_covered = float(elig["n"].sum() / n)
    elig_codes = elig["district"].to_numpy()
    n1_arr = elig["n1"].to_numpy(dtype=np.float64)
    n0_arr = elig["n0"].to_numpy(dtype=np.float64)
    weights = n1_arr * n0_arr

    by_district = {dk: gdf for dk, gdf in df.groupby("district")}
    auc_k = np.array([
        auc_point(by_district[dk]["score"].to_numpy(), by_district[dk]["label"].to_numpy())
        for dk in elig_codes
    ])
    auc = float((auc_k * weights).sum() / weights.sum())

    K = len(elig_codes)
    Wd = make_weights(np.arange(K), n_boot, seed)      # resample eligible districts
    boot = (Wd @ (auc_k * weights)) / (Wd @ weights)   # per-district AUCs fixed
    ci_low, ci_high = ci95(boot)
    return auc, ci_low, ci_high, n_eligible, share_covered


# v2-F10: gap-matched, placebo and baseline-sensitivity scores (parcel level).
F10_FD_YEARS = [2020, 2021, 2022, 2023, 2024]          # fd_Y = dist(e_Y, e_{Y-1})
F10_PLACEBO_EVENT = 2023                                # placebo event year
F10_PLACEBO_BASE = [2019, 2020, 2021, 2022]             # B_p
F10_EXCL_EVENT = 2024
F10_EXCL_BASE = [2019, 2020, 2022, 2023]                # B' = B without 2021


def matched_scores(E, ref_years, event_year, dist_fn):
    """v2-F1 matched scores for one reference set: for every Y in `ref_years`,
    c_-Y = mean of e_b over ref_years minus {Y} (not renormalised),
    p_Y = dist(e_Y, c_-Y), m_Y = dist(e_event, c_-Y); d_event_m = mean_Y m_Y.
    Returns (p, m, d_event_m) with p, m dicts keyed by Y."""
    Eb = np.stack([E[y] for y in ref_years])
    s = Eb.sum(axis=0)
    p, m = {}, {}
    for i, y in enumerate(ref_years):
        cen = (s - Eb[i]) / (len(ref_years) - 1)
        p[y] = dist_fn(Eb[i], cen)
        m[y] = dist_fn(E[event_year], cen)
    d_event_m = np.column_stack([m[y] for y in ref_years]).mean(axis=1)
    return p, m, d_event_m


def f10_scores(E, dist_fn):
    """v2-F10 score columns (names without metric suffix), from parcel vectors
    E[year] (n, dim) aligned on the same parcels:
      fd_{Y}            a) first differences dist(e_Y, e_{Y-1}), Y in F10_FD_YEARS;
      plc_p_{Y}, plc_m_{Y}, plc_d_event_m
                        b) placebo: event 2023, reference years F10_PLACEBO_BASE;
      x21_p_{Y}, x21_m_{Y}, x21_d_event_m
                        c) event 2024, reference years F10_EXCL_BASE (no 2021)."""
    out = {}
    for y in F10_FD_YEARS:
        out[f"fd_{y}"] = dist_fn(E[y], E[y - 1])
    for pref, base, ev in (("plc", F10_PLACEBO_BASE, F10_PLACEBO_EVENT),
                           ("x21", F10_EXCL_BASE, F10_EXCL_EVENT)):
        p, m, dm = matched_scores(E, base, ev, dist_fn)
        for y in base:
            out[f"{pref}_p_{y}"] = p[y]
        for y in base:
            out[f"{pref}_m_{y}"] = m[y]
        out[f"{pref}_d_event_m"] = dm
    return out
