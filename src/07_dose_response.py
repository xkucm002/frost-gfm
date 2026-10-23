#!/usr/bin/env python
"""
07_dose_response.py
Dose-response analysis: does the CHMI-derived frost dose (TMI/TPM based,
interpolated to LPIS parcel centroids) explain the AlphaEarth (AEF) embedding
shift beyond phenology, and is it related to the SZIF frost-damage label?

Inputs (read-only; nothing under data/ or any existing src/ script is
modified):
  - results/04_validate_szif/parcel_scores.csv  (per-parcel: class, district,
    elevation, slope, stability, SZIF label, 2019-2023 loo distances, 2024
    d_raw)
  - data/processed/frost_dose_parcels.csv       (per-parcel x year 2019-2024:
    tmi_fdd, tpm_fdd, tmi_min, tpm_min, gdd; 2024 also carries the event-window
    tmi_fdd_ev / tpm_fdd_ev)

D1 - mixed-effects dose-response per class x year (M0 vs M1, primary TMI,
     secondary TPM, 2024 event-window sensitivity).
D2 - descriptive year-level phenology pattern (n=6 years, no tests).
D3 - AUC of SZIF label vs frost-exposure scores (ovocny sad, 2024), pooled
     block-bootstrap CI and district-stratified CI.

Methodology is fixed by this spec; nothing here is tuned on the labels. Any
failed hard check aborts the run with a message (STOP-and-report, no
workarounds).

Reuse note (why functions are copied, not imported, from 04/05)
-----------------------------------------------------------------
v2-F0 (2026-10-23): no script opens its run log at import any more; this note
describes the v1 code and the copies are kept unchanged.
src/04_validate_szif.py and src/05_robustness.py both run, at module import
time (unguarded by `if __name__ == "__main__"`),

    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")

which truncates their own results/*/run_log.txt the instant the module is
imported, before any function is called. Importing either module from here
would therefore destroy the provenance of their already-run analyses, which
we were told not to touch. So the small set of needed helpers
(make_weights, weighted_auc, auc_point, boot_aucs, ci95) are copied verbatim
below instead, and neither 04_validate_szif.py nor 05_robustness.py is
imported, executed, or edited.
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scipy.stats import chi2
from sklearn.metrics import roc_auc_score
import statsmodels.formula.api as smf

# =============================================================================
# CONFIG
# =============================================================================
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # repo root, for config.py
from config import PROCESSED_DIR, RESULTS_DIR  # noqa: E402
CONFIG = dict(
    parcel_scores_csv=RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv",
    frost_dose_csv=PROCESSED_DIR / "frost_dose_parcels.csv",
    out_dir=RESULTS_DIR / "07_dose_response",
    id_col="ID_DPB",
    years=[2019, 2020, 2021, 2022, 2023, 2024],
    baseline_years=[2019, 2020, 2021, 2022, 2023],
    event_year=2024,
    classes=["vinice", "ovocn\u00fd sad", "chmelnice"],
    orchard="ovocn\u00fd sad",
    expected_n_parcels=18718,
    expected_n_years=6,
    min_class_n_eligible=20,   # min damaged / undamaged orchards per eligible district (D3)
    n_boot=2000,
    seed=42,
    dpi=300,
)
OUT = CONFIG["out_dir"]
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Logging (everything printed is also written to run_log.txt)
# =============================================================================
_LOG = None  # file handle; opened inside main() only (v2-F0: no write at import)
WARNINGS_SEEN = []


def log(*args):
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def fail(msg):
    log("\n*** HARD CHECK FAILED - ABORTING ***")
    log(msg)
    if _LOG is not None:
        _LOG.close()
    sys.exit(1)


def _showwarning(message, category, filename, lineno, file=None, line=None):
    text = f"WARNING [{category.__name__}] {message} ({Path(filename).name}:{lineno})"
    WARNINGS_SEEN.append(text)
    log(text)


warnings.simplefilter("always")
warnings.showwarning = _showwarning


def header(t):
    log("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


# =============================================================================
# --- verbatim copies from src/04_validate_szif.py / src/05_robustness.py ---
# (see module docstring for why these are copied, not imported)
# =============================================================================
def make_weights(district_codes, n_boot, seed):
    """Spatial block bootstrap: resample districts with replacement.
    Returns W (n_boot x n_parcels) = number of times each parcel's district is drawn
    (a district drawn twice counts twice). Same seed + same district set =>
    identical resamples, which is what makes a paired bootstrap paired."""
    D = int(district_codes.max()) + 1
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(D, np.full(D, 1.0 / D), size=n_boot)   # (n_boot, D)
    return counts[:, district_codes].astype(np.float64)


def weighted_auc(score, label, W):
    """Weighted AUC = P(score_damaged > score_undamaged) + 0.5 P(tie), vectorised
    over the rows of W (one replicate per row). NaN where a replicate holds one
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


# =============================================================================
# Step 1 - load, hard checks, build the parcel-year table
# =============================================================================
def load_and_build():
    cfg = CONFIG
    idc = cfg["id_col"]

    header("STEP 1 - Load and verify")
    log(f"parcel_scores_csv = {cfg['parcel_scores_csv']}")
    log(f"frost_dose_csv    = {cfg['frost_dose_csv']}")
    ps = pd.read_csv(cfg["parcel_scores_csv"])
    fd = pd.read_csv(cfg["frost_dose_csv"])

    ps_need = [idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "stable", "label", "in_common"] + \
        [f"loo_d_{y}" for y in cfg["baseline_years"]] + ["d_raw"]
    missing = [c for c in ps_need if c not in ps.columns]
    if missing:
        fail(f"parcel_scores.csv missing expected columns: {missing}.")

    fd_need = [idc, "year", "tmi_fdd", "tpm_fdd", "tmi_min", "tpm_min", "gdd",
               "tmi_fdd_ev", "tpm_fdd_ev"]
    missing = [c for c in fd_need if c not in fd.columns]
    if missing:
        fail(f"frost_dose_parcels.csv missing expected columns: {missing}.")

    # ---- hard check: 18,718 parcels in both, identical ID sets ------------
    n_ps, n_fd = ps[idc].nunique(), fd[idc].nunique()
    log(f"Unique {idc} in parcel_scores.csv: {n_ps:,}; in frost_dose_parcels.csv: {n_fd:,}")
    if not ps[idc].is_unique:
        fail(f"parcel_scores.csv: {idc} is not unique ({ps[idc].duplicated().sum()} dups).")
    if n_ps != cfg["expected_n_parcels"]:
        fail(f"parcel_scores.csv has {n_ps} unique {idc}, expected {cfg['expected_n_parcels']}.")
    if n_fd != cfg["expected_n_parcels"]:
        fail(f"frost_dose_parcels.csv has {n_fd} unique {idc}, expected {cfg['expected_n_parcels']}.")

    ids_ps, ids_fd = set(ps[idc]), set(fd[idc])
    if ids_ps != ids_fd:
        fail(f"{idc} sets differ between the two inputs "
             f"(only in parcel_scores: {len(ids_ps - ids_fd)}, "
             f"only in frost_dose: {len(ids_fd - ids_ps)}).")
    log(f"{idc} sets identical across both inputs: True (n = {len(ids_ps):,})")

    # ---- hard check: 6 years per parcel in frost_dose_parcels.csv ---------
    years_found = sorted(fd["year"].unique().tolist())
    if years_found != cfg["years"]:
        fail(f"frost_dose_parcels.csv years = {years_found}, expected {cfg['years']}.")
    rows_per_parcel = fd.groupby(idc).size()
    bad = rows_per_parcel[rows_per_parcel != cfg["expected_n_years"]]
    if len(bad):
        fail(f"{len(bad)} parcel(s) in frost_dose_parcels.csv do not have exactly "
             f"{cfg['expected_n_years']} year-rows.")
    log(f"frost_dose_parcels.csv: exactly {cfg['expected_n_years']} rows per parcel "
        f"for all {len(rows_per_parcel):,} parcels; years = {years_found}")

    # ---- class set check (foundational for the per-class design) ----------
    classes_found = set(ps["KULTURANAZ"].unique())
    if classes_found != set(cfg["classes"]):
        fail(f"KULTURANAZ values {classes_found} != expected {set(cfg['classes'])}.")
    log(f"Class counts (parcel_scores.csv): {ps['KULTURANAZ'].value_counts().to_dict()}")

    # ---- hard check: dist columns strictly positive (log transform) -------
    dist_cols = [f"loo_d_{y}" for y in cfg["baseline_years"]] + ["d_raw"]
    if not (ps[dist_cols] > 0).all().all():
        fail("Non-positive value found among loo_d_* / d_raw; log(dist) undefined.")
    log(f"All of {dist_cols} are strictly positive in parcel_scores.csv: True")

    # ---- NaN checks on the columns actually used ---------------------------
    na_ps = ps[ps_need].isna().sum()
    na_ps = na_ps[na_ps.index != "label"]  # label is 0/1 by construction, never NaN
    if na_ps.any():
        fail(f"NaN found in required parcel_scores.csv columns: "
             f"{na_ps[na_ps > 0].to_dict()}")
    na_fd_always = fd[[idc, "year", "tmi_fdd", "tpm_fdd", "tmi_min", "tpm_min", "gdd"]].isna().sum()
    if na_fd_always.any():
        fail(f"NaN found in required (always-populated) frost_dose_parcels.csv columns: "
             f"{na_fd_always[na_fd_always > 0].to_dict()}")
    # tmi_fdd_ev / tpm_fdd_ev are documented as populated for 2024 only
    ev_2024_na = fd.loc[fd["year"] == cfg["event_year"], ["tmi_fdd_ev", "tpm_fdd_ev"]].isna().sum()
    if ev_2024_na.any():
        fail(f"NaN found in tmi_fdd_ev/tpm_fdd_ev for event year "
             f"{cfg['event_year']}: {ev_2024_na.to_dict()}")
    ev_other_notna = fd.loc[fd["year"] != cfg["event_year"], ["tmi_fdd_ev", "tpm_fdd_ev"]].notna().sum()
    log(f"tmi_fdd_ev/tpm_fdd_ev: NaN outside {cfg['event_year']} (expected, by spec): "
        f"non-NaN count outside event year = {ev_other_notna.to_dict()} (expected all 0)")
    if ev_other_notna.any():
        fail("tmi_fdd_ev/tpm_fdd_ev has non-NaN values outside the event year; "
             "spec says these columns are populated for 2024 only.")

    # ---- build the parcel-year table ---------------------------------------
    header("STEP 2 - Build the parcel-year table")
    static = ps[[idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "stable", "label"]].copy()

    # dist: loo_d_y for y in baseline_years, d_raw for event_year -- *within-year
    # only* comparisons are used throughout D1/D2/D3 (see note below), so the
    # fact that loo_d_y is a 4-year leave-one-out centroid distance while d_raw
    # is a 5-year centroid distance never enters a comparison and is immaterial
    # here.
    long_rows = []
    for y in cfg["baseline_years"]:
        d = ps[[idc, f"loo_d_{y}"]].rename(columns={f"loo_d_{y}": "dist"})
        d["year"] = y
        long_rows.append(d)
    d = ps[[idc, "d_raw"]].rename(columns={"d_raw": "dist"})
    d["year"] = cfg["event_year"]
    long_rows.append(d)
    dist_long = pd.concat(long_rows, ignore_index=True)
    log("NOTE: comparisons below are made WITHIN a year only (per class x year for D1; "
        "per class x year for D2; within 2024 only for D3). The 4-year (loo_d, "
        "2019-2023) vs 5-year (d_raw, 2024) leave-one-out centroid difference therefore "
        "never enters a comparison and does not affect within-year slopes or medians.")

    PY = fd.merge(static, on=idc, how="left").merge(dist_long, on=[idc, "year"], how="left")
    if len(PY) != cfg["expected_n_parcels"] * cfg["expected_n_years"]:
        fail(f"Parcel-year table has {len(PY)} rows, expected "
             f"{cfg['expected_n_parcels'] * cfg['expected_n_years']}.")
    if PY[["KULTURANAZ", "dist"]].isna().any().any():
        fail("NaN introduced by the parcel-year merge (KULTURANAZ or dist).")
    log(f"Parcel-year table: {len(PY):,} rows "
        f"({cfg['expected_n_parcels']:,} parcels x {cfg['expected_n_years']} years)")
    log(f"Class counts (parcel-year table, should be {cfg['expected_n_years']}x the "
        f"parcel-level counts): {PY['KULTURANAZ'].value_counts().to_dict()}")

    PY["log_dist"] = np.log(PY["dist"])

    # v2-F3: common AEF/TESSERA population only
    common_ids = set(ps.loc[ps["in_common"], idc])
    n_before = len(PY)
    PY = PY[PY[idc].isin(common_ids)].reset_index(drop=True)
    log(f"v2-F3: parcel-year table restricted to the common population "
        f"({len(common_ids):,} parcels): {n_before:,} -> {len(PY):,} rows; "
        f"class counts {PY['KULTURANAZ'].value_counts().to_dict()}")
    return PY


# =============================================================================
# Step 2b - within year x class standardisation + collinearity check
# =============================================================================
def standardise_and_collinearity(PY):
    cfg = CONFIG
    header("STEP 2b - Standardisation (within year x class) + collinearity check")

    def z(s):
        sd = s.std(ddof=1)
        return (s - s.mean()) / sd

    group = PY.groupby(["year", "KULTURANAZ"])
    for col in ["tmi_fdd", "tpm_fdd", "gdd", "SVAZITOST"]:
        PY[f"{col}_z"] = group[col].transform(z)
    log("Standardised within (year, class): tmi_fdd_z, tpm_fdd_z, gdd_z, SVAZITOST_z "
        "(ddof=1; SVAZITOST is a static parcel attribute, so its z-score is numerically "
        "identical across years for a given class since class membership does not "
        "change -- it is nonetheless recomputed per (year, class) group per spec).")

    # tmi_fdd_ev_z / tpm_fdd_ev_z: only meaningful for the event year; standardise
    # within class, restricted to the event-year rows.
    PY["tmi_fdd_ev_z"] = np.nan
    PY["tpm_fdd_ev_z"] = np.nan
    ev_mask = PY["year"] == cfg["event_year"]
    for col in ["tmi_fdd_ev", "tpm_fdd_ev"]:
        PY.loc[ev_mask, f"{col}_z"] = PY.loc[ev_mask].groupby("KULTURANAZ")[col].transform(z)
    log(f"Standardised tmi_fdd_ev_z / tpm_fdd_ev_z within class, {cfg['event_year']} rows only.")

    for col in ["tmi_fdd_z", "tpm_fdd_z", "gdd_z", "SVAZITOST_z"]:
        if not np.isfinite(PY[col]).all():
            fail(f"Non-finite values in {col} after standardisation (zero within-group std?).")
    if not np.isfinite(PY.loc[ev_mask, ["tmi_fdd_ev_z", "tpm_fdd_ev_z"]]).all().all():
        fail("Non-finite values in tmi_fdd_ev_z/tpm_fdd_ev_z after standardisation.")

    header("STEP 2b - Spearman correlation matrices (collinearity check): "
           "tmi_fdd, tpm_fdd, gdd, VYSKA")
    collin_rows = []
    vars_ = ["tmi_fdd", "tpm_fdd", "gdd", "VYSKA"]
    for year in cfg["years"]:
        for cls in cfg["classes"]:
            sub = PY[(PY["year"] == year) & (PY["KULTURANAZ"] == cls)]
            corr = sub[vars_].corr(method="spearman")
            log(f"\n-- year={year}, class={cls!r} (n={len(sub)}) --")
            log(corr.to_string())
            for v1 in vars_:
                for v2 in vars_:
                    collin_rows.append(dict(year=year, KULTURANAZ=cls, var1=v1, var2=v2,
                                             spearman_rho=corr.loc[v1, v2]))
    collin_df = pd.DataFrame(collin_rows)
    collin_df.to_csv(OUT / "D0_collinearity_spearman.csv", index=False)
    log(f"\nSaved D0_collinearity_spearman.csv ({len(collin_df)} rows; "
        f"{len(cfg['years'])} years x {len(cfg['classes'])} classes x {len(vars_)}^2 pairs)")
    return PY, collin_df


# =============================================================================
# D1 - mixed-effects dose-response models per class x year
# =============================================================================
def _is_degenerate(res):
    """Flag the known statsmodels MixedLM boundary pathology: the random-effects
    variance collapses exactly to 0 and the (now singular) covariance makes the
    reported log-likelihood blow up to a non-finite value (seen here as
    llf=+inf, aic=-inf) with NaN standard errors. This is not a usable MLE --
    it is a numerical artefact of evaluating the profiled likelihood at a
    singular boundary point, and must not be reported as a real fit."""
    return (not np.isfinite(res.llf)) or bool(np.isnan(res.bse).any())


def fit_mixedlm(formula, df, groups_col, label):
    def _fit(**kw):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            res = smf.mixedlm(formula, df, groups=df[groups_col]).fit(reml=False, **kw)
        return res, w

    res, w = _fit()
    conv_warn = [x for x in w if "onverg" in (x.category.__name__ + str(x.message))]
    for x in w:
        _showwarning(x.message, x.category, x.filename, x.lineno)
    retried = False
    degenerate_rejected = False
    if (not res.converged) or conv_warn:
        retried = True
        log(f"  [{label}] did not converge cleanly (converged={res.converged}, "
            f"convergence warnings={len(conv_warn)}): retrying once with method='lbfgs'")
        res2, w2 = _fit(method="lbfgs")
        for x in w2:
            _showwarning(x.message, x.category, x.filename, x.lineno)
        if not res2.converged:
            log(f"  [{label}] !!! STILL not converged after lbfgs retry.")
        if _is_degenerate(res2):
            # Known boundary pathology (see _is_degenerate docstring): the lbfgs
            # retry is WORSE than the pre-retry fit, not better. Reject it and
            # keep the pre-retry result (statsmodels' own default optimizer
            # cascade), even though it is itself flagged as not fully converged.
            degenerate_rejected = True
            log(f"  [{label}] !!! lbfgs retry produced a DEGENERATE fit "
                f"(llf={res2.llf}, random-effects variance at boundary, "
                f"NaN SE present) -- REJECTED. Keeping the pre-retry fit "
                f"(llf={res.llf:.4f}, converged={res.converged}) instead; "
                f"this class/year/model combination is flagged unreliable "
                f"(see degenerate_retry_rejected column).")
        else:
            res = res2
    return res, retried, degenerate_rejected


def model_aic(res):
    aic = res.aic
    if np.isfinite(aic):
        return aic, False
    k = len(res.fe_params) + len(res.cov_re) + 1
    return -2.0 * res.llf + 2.0 * k, True


def coef_rows_from(res, cls, year, model, dose_var, n_obs, n_districts, retried, degenerate):
    ci = res.conf_int().loc[res.fe_params.index]
    rows = []
    for t in res.fe_params.index:
        rows.append(dict(
            KULTURANAZ=cls, year=year, model=model, dose_var=dose_var, term=t,
            coef=res.fe_params[t], se=res.bse[t], ci_low=ci.loc[t, 0], ci_high=ci.loc[t, 1],
            p=res.pvalues[t], n_obs=n_obs, n_districts=n_districts,
            converged=bool(res.converged), lbfgs_retry=bool(retried),
            degenerate_retry_rejected=bool(degenerate),
        ))
    return rows


def run_d1(PY):
    cfg = CONFIG
    header("D1 - Does frost dose explain embedding shift beyond phenology? "
           "(per class, per year, mixedlm groups=OKRES_KOD, reml=False)")
    log("VYSKA is NOT included in M0/M1: both tmi_fdd/tpm_fdd (and their _ev variants) "
        "were interpolated to parcel centroids via an elevation (VYSKA) regression "
        "(see src/06_chmi_frost_dose.py, fit_elevation_regression); including VYSKA "
        "alongside a field that is itself partly a function of VYSKA would reintroduce "
        "that same elevation signal as a near-collinear covariate.")

    coef_rows, cmp_rows = [], []
    for cls in cfg["classes"]:
        for year in cfg["years"]:
            sub = PY[(PY["KULTURANAZ"] == cls) & (PY["year"] == year)].copy()
            need = ["log_dist", "gdd_z", "SVAZITOST_z", "tmi_fdd_z", "tpm_fdd_z", "OKRES_KOD"]
            if sub[need].isna().any().any():
                fail(f"NaN in D1 model inputs for class={cls!r}, year={year}.")
            n_obs = len(sub)
            n_districts = sub["OKRES_KOD"].nunique()

            lbl0 = f"{cls}/{year}/M0"
            res0, retried0, degen0 = fit_mixedlm("log_dist ~ gdd_z + SVAZITOST_z", sub,
                                                  "OKRES_KOD", lbl0)
            aic0, aic0_fb = model_aic(res0)
            log(f"{lbl0}: n={n_obs}, districts={n_districts}, converged={res0.converged}, "
                f"lbfgs_retry={retried0}, degenerate_retry_rejected={degen0}, "
                f"llf={res0.llf:.4f}, AIC={aic0:.4f}{' (fallback formula)' if aic0_fb else ''}")
            coef_rows += coef_rows_from(res0, cls, year, "M0", "none", n_obs, n_districts,
                                         retried0, degen0)

            dose_variants = [("tmi_fdd", "tmi_fdd_z"), ("tpm_fdd", "tpm_fdd_z")]
            if year == cfg["event_year"]:
                dose_variants += [("tmi_fdd_ev", "tmi_fdd_ev_z"), ("tpm_fdd_ev", "tpm_fdd_ev_z")]

            for dose_name, dose_zcol in dose_variants:
                s2 = sub.copy()
                s2["dose_z"] = s2[dose_zcol]
                if s2["dose_z"].isna().any():
                    fail(f"NaN in dose_z ({dose_zcol}) for class={cls!r}, year={year}.")
                lbl1 = f"{cls}/{year}/M1[{dose_name}]"
                res1, retried1, degen1 = fit_mixedlm(
                    "log_dist ~ gdd_z + dose_z + gdd_z:dose_z + SVAZITOST_z", s2,
                    "OKRES_KOD", lbl1)
                aic1, aic1_fb = model_aic(res1)
                coef_rows += coef_rows_from(res1, cls, year, "M1", dose_name, n_obs,
                                             n_districts, retried1, degen1)

                df_diff = len(res1.fe_params) - len(res0.fe_params)
                lrt_stat = 2.0 * (res1.llf - res0.llf)
                if degen0 or degen1:
                    log(f"  NOTE [{lbl1}]: M0 and/or M1 fit required rejecting a degenerate "
                        f"lbfgs retry (degenerate_retry_rejected: M0={degen0}, M1={degen1}); "
                        f"the underlying fit used for AIC/LRT is the pre-retry (not fully "
                        f"converged) optimum -- treat this row as lower-confidence.")
                if lrt_stat < 0:
                    log(f"  WARNING [{lbl1}]: negative LRT statistic ({lrt_stat:.4f}); "
                        f"M1 log-likelihood < M0 despite nesting (optimiser issue) -- "
                        f"kept as-is, p-value set to NaN.")
                    lrt_p = np.nan
                elif df_diff <= 0:
                    lrt_p = np.nan
                else:
                    lrt_p = float(chi2.sf(lrt_stat, df_diff))
                log(f"{lbl1}: converged={res1.converged}, lbfgs_retry={retried1}, "
                    f"degenerate_retry_rejected={degen1}, llf={res1.llf:.4f}, AIC={aic1:.4f}"
                    f"{' (fallback formula)' if aic1_fb else ''}, "
                    f"LRT vs M0: stat={lrt_stat:.4f}, df={df_diff}, p={lrt_p}")
                cmp_rows.append(dict(
                    KULTURANAZ=cls, year=year, dose_var=dose_name, n_obs=n_obs,
                    n_districts=n_districts, aic_m0=aic0, aic_m1=aic1, llf_m0=res0.llf,
                    llf_m1=res1.llf, lrt_stat=lrt_stat, lrt_df=df_diff, lrt_p=lrt_p,
                    converged_m0=bool(res0.converged), converged_m1=bool(res1.converged),
                    lbfgs_retry_m0=bool(retried0), lbfgs_retry_m1=bool(retried1),
                    degenerate_retry_rejected_m0=bool(degen0),
                    degenerate_retry_rejected_m1=bool(degen1),
                ))

    D1_coef = pd.DataFrame(coef_rows)
    D1_cmp = pd.DataFrame(cmp_rows)
    D1_coef.to_csv(OUT / "D1_coefficients.csv", index=False)
    D1_cmp.to_csv(OUT / "D1_model_comparison.csv", index=False)
    log(f"\nSaved D1_coefficients.csv ({len(D1_coef)} rows) and "
        f"D1_model_comparison.csv ({len(D1_cmp)} rows)")
    header("D1 - coefficients (dose_var='tmi_fdd' primary model + M0), all class x year")
    show = D1_coef[(D1_coef["dose_var"].isin(["none", "tmi_fdd"]))]
    log(show.to_string(index=False))
    header("D1 - model comparison (AIC, LRT), all class x year x dose_var")
    log(D1_cmp.to_string(index=False))
    n_degen = int(D1_coef["degenerate_retry_rejected"].sum())
    if n_degen:
        log(f"\nNOTE: {n_degen} coefficient row(s) came from a fit where a degenerate "
            f"lbfgs retry was rejected (see _is_degenerate / fit_mixedlm) -- "
            f"flagged via degenerate_retry_rejected=True:")
        log(D1_coef.loc[D1_coef["degenerate_retry_rejected"],
                        ["KULTURANAZ", "year", "model", "dose_var"]]
            .drop_duplicates().to_string(index=False))
    return D1_coef, D1_cmp


# =============================================================================
# D2 - year-level phenology pattern (descriptive, n=6 years, no tests)
# =============================================================================
def run_d2(PY):
    header("D2 - Year-level phenology pattern (descriptive, n=6 years, no tests)")
    PY = PY.copy()
    PY["gdd_parcel_mean"] = PY.groupby(CONFIG["id_col"])["gdd"].transform("mean")
    PY["abs_gdd_anom"] = (PY["gdd"] - PY["gdd_parcel_mean"]).abs()

    D2 = (PY.groupby(["KULTURANAZ", "year"])
            .agg(n=(CONFIG["id_col"], "size"),
                 median_dist=("dist", "median"),
                 median_gdd=("gdd", "median"),
                 median_tmi_fdd=("tmi_fdd", "median"),
                 median_abs_gdd_anom=("abs_gdd_anom", "median"))
            .reset_index()
            .sort_values(["KULTURANAZ", "year"]))
    D2.to_csv(OUT / "D2_year_level.csv", index=False)
    log(f"Saved D2_year_level.csv ({len(D2)} rows = {len(CONFIG['classes'])} classes x "
        f"{len(CONFIG['years'])} years)")
    log(D2.to_string(index=False))
    return D2


# =============================================================================
# D3 - Is the SZIF label related to frost exposure? (ovocny sad, 2024)
# =============================================================================
def run_d3(PY):
    cfg = CONFIG
    header("D3 - Is the SZIF label related to frost exposure? "
           f"({cfg['orchard']!r}, {cfg['event_year']})")
    log("District-stratified AUC is reported in addition to the pooled AUC because dose "
        "(interpolated station data) varies mostly BETWEEN districts rather than within "
        "them; pooled AUC can then partly reflect district composition rather than a "
        "within-district dose effect.")

    sub = PY[(PY["KULTURANAZ"] == cfg["orchard"]) & (PY["year"] == cfg["event_year"])].copy()
    need = ["label", "OKRES_KOD", "tmi_fdd", "tpm_fdd", "tmi_fdd_ev", "tpm_fdd_ev",
            "tmi_min", "gdd"]
    if sub[need].isna().any().any():
        fail("NaN in D3 inputs.")
    sub["tmi_min_rev"] = -sub["tmi_min"]
    log("tmi_min_rev = -tmi_min (sign reversed so that colder, i.e. more negative "
        "tmi_min, maps to a higher score -- consistent direction with the other dose "
        "scores where higher = more frost exposure).")

    label = sub["label"].to_numpy()
    nd, nu = int(label.sum()), int((1 - label).sum())
    n_districts = sub["OKRES_KOD"].nunique()
    log(f"n={len(sub)}: n_damaged={nd}, n_undamaged={nu}, districts={n_districts}")

    codes_all = pd.factorize(sub["OKRES_KOD"])[0]
    W_all = make_weights(codes_all, cfg["n_boot"], cfg["seed"])
    skipped = int(np.isnan(weighted_auc(sub["gdd"].to_numpy(), label, W_all)).sum())
    log(f"Pooled block bootstrap (resample districts): replicates skipped "
        f"(one class only): {skipped} / {cfg['n_boot']}")

    # eligible districts for the stratified AUC
    g = sub.groupby("OKRES_KOD")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    m = cfg["min_class_n_eligible"]
    elig = g[(g["n1"] >= m) & (g["n0"] >= m)].reset_index()
    n_elig = len(elig)
    share_elig = float(elig["n"].sum() / len(sub))
    log(f"Eligible districts (n_damaged>={m} and n_undamaged>={m}): {n_elig} / "
        f"{g.shape[0]}; orchards covered: {int(elig['n'].sum()):,} / {len(sub):,} "
        f"({share_elig:.4f})")
    if n_elig == 0:
        fail("No eligible districts found; cannot compute the district-stratified AUC.")

    elig_codes = elig["OKRES_KOD"].to_numpy()
    n1_arr = elig["n1"].to_numpy(dtype=np.float64)
    n0_arr = elig["n0"].to_numpy(dtype=np.float64)
    K = len(elig_codes)
    by_district = {dk: g_ for dk, g_ in sub.groupby("OKRES_KOD")}
    Wd = make_weights(np.arange(K), cfg["n_boot"], cfg["seed"])
    elig_mask = sub["OKRES_KOD"].isin(elig_codes)

    scores = {
        "tmi_fdd": "tmi_fdd", "tpm_fdd": "tpm_fdd",
        "tmi_fdd_ev": "tmi_fdd_ev", "tpm_fdd_ev": "tpm_fdd_ev",
        "tmi_min_rev": "tmi_min_rev", "gdd": "gdd",
    }
    rows = []
    for name, col in scores.items():
        s = sub[col].to_numpy()
        auc_p = auc_point(s, label)
        lo, hi = ci95(boot_aucs(s, label, W_all))

        auc_k = np.array([auc_point(by_district[dk][col].to_numpy(),
                                     by_district[dk]["label"].to_numpy())
                           for dk in elig_codes])
        strat_point = float((auc_k * n1_arr * n0_arr).sum() / (n1_arr * n0_arr).sum())
        boot = (Wd @ (auc_k * n1_arr * n0_arr)) / (Wd @ (n1_arr * n0_arr))
        slo, shi = ci95(boot)
        pooled_elig = auc_point(sub.loc[elig_mask, col].to_numpy(),
                                 sub.loc[elig_mask, "label"].to_numpy())

        rows.append(dict(
            score=name, note="sign reversed: colder = higher" if name == "tmi_min_rev" else "",
            n_damaged=nd, n_undamaged=nu, n_districts=n_districts,
            auc_pooled=auc_p, ci_low_pooled=lo, ci_high_pooled=hi,
            n_eligible_districts=n_elig, share_covered_eligible=share_elig,
            auc_stratified=strat_point, ci_low_stratified=slo, ci_high_stratified=shi,
            auc_pooled_eligible_only=pooled_elig,
        ))
    D3 = pd.DataFrame(rows)
    D3.to_csv(OUT / "D3_label_vs_dose.csv", index=False)
    log(f"\nSaved D3_label_vs_dose.csv ({len(D3)} rows)")
    log(D3.to_string(index=False))
    return D3


# =============================================================================
# Figures
# =============================================================================
def make_figures(D1_coef, D2):
    cfg = CONFIG
    header("FIGURES")

    # D1_fdd_coef_by_year.png
    fig, axes = plt.subplots(1, len(cfg["classes"]), figsize=(5 * len(cfg["classes"]), 5),
                              sharey=True)
    term_spec = [("dose_z", "tmi_fdd_z", "o", "tab:blue"),
                 ("gdd_z:dose_z", "gdd_z:tmi_fdd_z (interaction)", "s", "tab:orange")]
    for ax, cls in zip(axes, cfg["classes"]):
        base = D1_coef[(D1_coef["KULTURANAZ"] == cls) & (D1_coef["model"] == "M1") &
                       (D1_coef["dose_var"] == "tmi_fdd")]
        for term, lbl, marker, color in term_spec:
            t = base[base["term"] == term].sort_values("year")
            yerr = np.vstack([t["coef"] - t["ci_low"], t["ci_high"] - t["coef"]])
            ax.errorbar(t["year"], t["coef"], yerr=yerr, fmt=marker, capsize=4,
                        color=color, label=lbl)
        ax.axhline(0, color="grey", ls="--", lw=1)
        ax.set_title(cls)
        ax.set_xlabel("Year")
        ax.set_xticks(cfg["years"])
    axes[0].set_ylabel("Coefficient on log(dist)")
    axes[0].legend(loc="best", fontsize=8)
    fig.suptitle("D1: tmi_fdd_z main effect and gdd_z:tmi_fdd_z interaction, "
                 "by year (M1, primary, 95% CI)")
    fig.tight_layout()
    fig.savefig(FIG / "D1_fdd_coef_by_year.png", dpi=cfg["dpi"])
    plt.close(fig)

    # D2_dist_vs_gdd.png
    fig, ax = plt.subplots(figsize=(7, 6))
    colors = dict(zip(cfg["classes"], ["tab:blue", "tab:green", "tab:red"]))
    for cls in cfg["classes"]:
        sub = D2[D2["KULTURANAZ"] == cls].sort_values("year")
        ax.plot(sub["median_gdd"], sub["median_dist"], "o-", color=colors[cls], label=cls)
        for _, r in sub.iterrows():
            ax.annotate(str(int(r["year"])), (r["median_gdd"], r["median_dist"]),
                        textcoords="offset points", xytext=(5, 5), fontsize=8)
    ax.set_xlabel("Median GDD (per class x year)")
    ax.set_ylabel("Median dist (per class x year)")
    ax.set_title("D2: median dist vs median GDD, one labelled point per year")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(FIG / "D2_dist_vs_gdd.png", dpi=cfg["dpi"])
    plt.close(fig)

    log("Saved D1_fdd_coef_by_year.png, D2_dist_vs_gdd.png")


# =============================================================================
# MAIN
# =============================================================================
def main():
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    PY = load_and_build()
    PY, _collin = standardise_and_collinearity(PY)
    D1_coef, D1_cmp = run_d1(PY)
    D2 = run_d2(PY)
    D3 = run_d3(PY)
    make_figures(D1_coef, D2)

    header("DONE")
    log(f"Warnings raised during run: {len(WARNINGS_SEEN)}")
    for w in WARNINGS_SEEN:
        log("  " + w)
    _LOG.close()


if __name__ == "__main__":
    main()
