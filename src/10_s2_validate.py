#!/usr/bin/env python
"""
10_s2_validate.py
==================
Validate Sentinel-2 vegetation-index (NDVI, CIre) damage scores for LPIS
parcels against the SZIF frost-damage ground truth, and compare them to the
AlphaEarth (AEF) d_raw reference score from results/04_validate_szif/.

Does NOT modify any existing script or any file under data/. Reads:
  - data/raw/s2_exports/s2_<YEAR>_chunk<NN>.csv          (60 files, 2019-2024)
  - data/processed/szif_ground_truth_by_dpb.csv
  - results/04_validate_szif/parcel_scores.csv           (OKRES_KOD, VYSKA,
    SVAZITOST, stable, d_raw)
  - data/processed/frost_dose_parcels.csv                (tmi_fdd, gdd)

Methodology is fixed by the task spec; nothing here is tuned on the labels.
Any failed hard check aborts the run with a message (STOP-and-report).

Reuse note (why helper functions are copied, not imported, from 04/07)
-----------------------------------------------------------------------
v2-F0 (2026-10-23): no script opens its run log at import any more; this note
describes the v1 code and the copies are kept unchanged.
src/04_validate_szif.py and src/07_dose_response.py both open their own
results/*/run_log.txt at MODULE IMPORT time (unguarded by
`if __name__ == "__main__"`). Importing either module from here would
truncate their already-produced run logs. So the small set of needed
helpers (make_weights, weighted_auc, auc_point, boot_aucs, ci95,
fit_mixedlm/_is_degenerate/model_aic) are copied verbatim below instead,
exactly as 07_dose_response.py already does for 04/05. Neither script is
imported, executed, or edited by this one.

Sign convention (fixed in advance, per spec - never revisited)
-----------------------------------------------------------------------
Frost damage is assumed to LOWER the vegetation index (less green canopy).
So a raw score (lvl_* or did_*) that is MORE NEGATIVE indicates MORE damage.
For every AUC in this script, `damage_score = -score` is used, so that
"higher damage_score = more damage" consistently, matching the orientation
of the AEF d_raw score (which is already "higher = more different from
baseline = more likely damaged"). This sign is fixed before any AUC is
computed and is never flipped based on what the data show.

Population-matching convention for the S2-vs-AEF comparison (Step 3)
-----------------------------------------------------------------------
Each of the 12 S2 scores has its own missing-data pattern (a parcel's score
is NaN if its 2024 window value was excluded by the NOBS<2 rule, or if it
has fewer than 3 valid baseline years). For a given S2 score, "eligible
districts" (>=20 damaged, >=20 undamaged) are computed on exactly the set
of orchard parcels where THAT score is valid. The AEF d_raw AUC reported
alongside it (the "AEF reference row") is computed on that exact same
parcel subset and (since eligibility depends only on the label/district
split of that subset, not on the score itself) therefore automatically the
same eligible-district set - giving a like-for-like comparison per score,
as specified. This is why one shared helper function
(`stratified_and_pooled_auc`) is called once per S2 score and once more for
d_raw on the identical mask.

v2-F3 / D7: every S2 AUC population is additionally restricted to the common
AEF/TESSERA population (parcel_scores.csv `in_common`), so that AEF and
TESSERA can be evaluated on exactly the same parcels and districts as each S2
score. The S2 dose-response (Step 4) is S2-only and keeps the NOBS-filtered
population without that restriction.
"""
import glob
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
from config import RAW_DIR, PROCESSED_DIR, RESULTS_DIR  # noqa: E402
CONFIG = dict(
    s2_dir=RAW_DIR / "s2_exports",
    szif_csv=PROCESSED_DIR / "szif_ground_truth_by_dpb.csv",
    parcel_scores_csv=RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv",
    frost_dose_csv=PROCESSED_DIR / "frost_dose_parcels.csv",
    out_dir=RESULTS_DIR / "10_s2",
    id_col="ID_DPB",
    class_col="KULTURANAZ",
    years=[2019, 2020, 2021, 2022, 2023, 2024],
    baseline_years=[2019, 2020, 2021, 2022, 2023],
    event_year=2024,
    n_chunks=10,
    file_pattern="s2_{year}_chunk*.csv",
    expected_rows=18718,
    expected_classes={"vinice": 11470, "ovocn\u00fd sad": 4800, "chmelnice": 2448},
    orchard="ovocn\u00fd sad",
    vinice="vinice",
    windows=["PRE", "POST1", "POST2", "SUMMER"],
    dose_windows=["POST1", "POST2", "SUMMER"],
    indices=["NDVI", "CIre"],
    min_nobs=2,
    min_valid_baseline=3,
    min_class_n_eligible=20,
    dose_response_scores=["lvl_NDVI_POST1", "did_NDVI_POST1", "lvl_CIre_POST1", "did_CIre_POST1"],
    dose_response_classes=["vinice", "ovocn\u00fd sad"],
    n_boot=2000,
    seed=42,
    dpi=300,
)
OUT = CONFIG["out_dir"]
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

SCORE_DEFS = [(t, idx, w) for t in ("lvl", "did") for idx in CONFIG["indices"]
              for w in CONFIG["dose_windows"]]
SCORE_NAMES = [f"{t}_{idx}_{w}" for (t, idx, w) in SCORE_DEFS]
SCORE_META = {f"{t}_{idx}_{w}": dict(score_type=t, index_name=idx, window=w)
              for (t, idx, w) in SCORE_DEFS}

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
# --- verbatim copies from src/04_validate_szif.py / src/07_dose_response.py ---
# (see module docstring for why these are copied, not imported)
# =============================================================================
def make_weights(district_codes, n_boot, seed):
    """Spatial block bootstrap: resample districts with replacement.
    Returns W (n_boot x n_parcels) = number of times each parcel's district is
    drawn (a district drawn twice counts twice). Same seed + same district set
    => identical resamples, which is what makes a paired bootstrap paired."""
    D = int(district_codes.max()) + 1
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(D, np.full(D, 1.0 / D), size=n_boot)   # (n_boot, D)
    return counts[:, district_codes].astype(np.float64)


def weighted_auc(score, label, W):
    """Weighted AUC = P(score_damaged > score_undamaged) + 0.5 P(tie),
    vectorised over the rows of W (one replicate per row). NaN where a
    replicate holds one class only."""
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
    assert abs(a - ref) < 1e-9, (a, ref)
    return ref


def boot_aucs(score, label, W):
    return weighted_auc(score, label, W)


def ci95(x):
    x = np.asarray(x, dtype=np.float64)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return np.nan, np.nan
    return np.percentile(x, 2.5), np.percentile(x, 97.5)


def _is_degenerate(res):
    """Known statsmodels MixedLM boundary pathology: the random-effects
    variance collapses exactly to 0 and the (now singular) covariance makes
    the reported log-likelihood blow up to a non-finite value, with NaN
    standard errors. Not a usable MLE -- must not be reported as a real fit.
    (copied from src/07_dose_response.py)"""
    return (not np.isfinite(res.llf)) or bool(np.isnan(res.bse).any())


def fit_mixedlm(formula, df, groups_col, label):
    """(copied from src/07_dose_response.py, see _is_degenerate docstring)"""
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
            degenerate_rejected = True
            log(f"  [{label}] !!! lbfgs retry produced a DEGENERATE fit "
                f"(llf={res2.llf}, random-effects variance at boundary, NaN SE "
                f"present) -- REJECTED. Keeping the pre-retry fit "
                f"(llf={res.llf:.4f}, converged={res.converged}) instead; this "
                f"group is flagged unreliable (see degenerate_retry_rejected).")
        else:
            res = res2
    return res, retried, degenerate_rejected


def model_aic(res):
    aic = res.aic
    if np.isfinite(aic):
        return aic, False
    k = len(res.fe_params) + len(res.cov_re) + 1
    return -2.0 * res.llf + 2.0 * k, True


# =============================================================================
# Step 1 - load S2 exports, hard structural checks, NOBS<2 exclusion
# =============================================================================
def load_s2(cfg):
    idc, clsc = cfg["id_col"], cfg["class_col"]
    years = cfg["years"]
    need_cols = ([idc, clsc]
                 + [f"NDVI_{w}" for w in cfg["windows"]]
                 + [f"CIre_{w}" for w in cfg["windows"]]
                 + [f"NOBS_{w}" for w in cfg["windows"]])

    raw, nfiles = {}, {}
    for y in years:
        files = sorted(glob.glob(str(cfg["s2_dir"] / cfg["file_pattern"].format(year=y))))
        nfiles[y] = len(files)
        if len(files) != cfg["n_chunks"]:
            fail(f"Year {y}: found {len(files)} chunk files matching "
                 f"'{cfg['file_pattern'].format(year=y)}', expected {cfg['n_chunks']}.")
        dfs = []
        for f in files:
            d = pd.read_csv(f)
            missing = [c for c in need_cols if c not in d.columns]
            if missing:
                fail(f"{f}: missing expected columns {missing}.")
            dfs.append(d[need_cols])
        df = pd.concat(dfs, ignore_index=True)
        if len(df) != cfg["expected_rows"]:
            fail(f"Year {y}: {len(df)} total rows across {len(files)} chunks, "
                 f"expected {cfg['expected_rows']}.")
        if not df[idc].is_unique:
            fail(f"Year {y}: {idc} is not unique ({df[idc].duplicated().sum()} duplicates).")
        raw[y] = df
        log(f"Year {y}: {nfiles[y]} chunk files, {len(df):,} rows, {idc} unique = True")

    ref_year = years[0]
    ref_ids = set(raw[ref_year][idc])
    for y in years:
        s = set(raw[y][idc])
        if s != ref_ids:
            fail(f"Year {y}: {idc} set differs from year {ref_year} "
                 f"(only in {y}: {len(s - ref_ids)}, only in {ref_year}: {len(ref_ids - s)}).")
    ids = np.array(sorted(ref_ids))
    log(f"{idc} set identical across all {len(years)} years: True (n = {len(ids):,}); "
        "all years aligned to one sorted ID order")

    aligned = {}
    for y in years:
        d = raw[y].set_index(idc).loc[ids].reset_index()
        assert (d[idc].to_numpy() == ids).all()
        aligned[y] = d

    # class consistency across years (static LPIS attribute)
    ref_cls = aligned[ref_year][clsc].to_numpy()
    mismatch = {}
    for y in years:
        if y == ref_year:
            continue
        cy = aligned[y][clsc].to_numpy()
        nbad = int((cy != ref_cls).sum())
        if nbad:
            mismatch[y] = nbad
    if mismatch:
        fail(f"{clsc} differs from year {ref_year} for some parcels: {mismatch}")
    log(f"{clsc} identical across all years for every {idc}: True "
        f"(compared {len(years) - 1} years)")

    cc = pd.Series(ref_cls).value_counts().to_dict()
    log(f"Class counts (year {ref_year}, applies to all years): {cc}")
    if cc != cfg["expected_classes"]:
        fail(f"Class counts {cc} != expected {cfg['expected_classes']}.")

    return ids, ref_cls, aligned, nfiles


def build_exclusion_and_arrays(cfg, ids, classes, aligned):
    """Apply the NOBS<2 exclusion rule (set NDVI_w/CIre_w to NaN where
    NOBS_w < min_nobs or the raw value is already missing). Returns X[(idx,
    win, year)] -> masked array aligned to `ids`, plus the Step-1 exclusion
    summary table (year x window x class)."""
    header("STEP 1 - NOBS < 2 / missing-index exclusion")
    X = {}
    rows = []
    for y in cfg["years"]:
        d = aligned[y]
        for w in cfg["windows"]:
            nobs = d[f"NOBS_{w}"].to_numpy(dtype=np.float64)
            ndvi = d[f"NDVI_{w}"].to_numpy(dtype=np.float64)
            cire = d[f"CIre_{w}"].to_numpy(dtype=np.float64)
            bad = (nobs < cfg["min_nobs"]) | np.isnan(ndvi) | np.isnan(cire)
            X[("NDVI", w, y)] = np.where(bad, np.nan, ndvi)
            X[("CIre", w, y)] = np.where(bad, np.nan, cire)
            for cls in sorted(cfg["expected_classes"]):
                m = classes == cls
                n = int(m.sum())
                nb = int(bad[m].sum())
                rows.append(dict(year=y, window=w, KULTURANAZ=cls, n=n, n_excluded=nb,
                                  share_excluded=nb / n if n else np.nan))
    excl = pd.DataFrame(rows)
    excl.to_csv(OUT / "S2_nobs_exclusion.csv", index=False)
    log(f"Saved S2_nobs_exclusion.csv ({len(excl)} rows = {len(cfg['years'])} years x "
        f"{len(cfg['windows'])} windows x {len(cfg['expected_classes'])} classes)")
    log("Share of parcels with NOBS < min_nobs or a missing index, by (year, window, class) "
        "[min_nobs = %d]:" % cfg["min_nobs"])
    log(excl.to_string(index=False))
    return X, excl


# =============================================================================
# Step 2 - damage scores (lvl_*, did_*), real event year + pseudo-years
# =============================================================================
def compute_scores_for_point(cfg, X, event_year, baseline_years):
    """Return {score_name: array aligned to ids} for one event-year /
    baseline-years pair ('real' 2024 or one of the 5 leave-one-out
    pseudo-years)."""
    min_valid = cfg["min_valid_baseline"]
    scores = {}
    for idx in cfg["indices"]:
        Xp_ev = X[(idx, "PRE", event_year)]
        Xp_b = np.column_stack([X[(idx, "PRE", y)] for y in baseline_years])
        for win in cfg["dose_windows"]:
            Xw_ev = X[(idx, win, event_year)]
            Xw_b = np.column_stack([X[(idx, win, y)] for y in baseline_years])
            n_valid_b = np.sum(~np.isnan(Xw_b), axis=1)
            with warnings.catch_warnings():
                # expected: all-NaN rows raise "Mean of empty slice"; the
                # resulting NaN is intentional and is explicitly re-asserted
                # below via the min_valid mask, so this specific warning is
                # not noise worth logging.
                warnings.filterwarnings("ignore", message="Mean of empty slice",
                                         category=RuntimeWarning)
                mean_b = np.nanmean(Xw_b, axis=1)
            lvl = Xw_ev - mean_b
            lvl[(n_valid_b < min_valid) | np.isnan(Xw_ev)] = np.nan

            diff_ev = Xw_ev - Xp_ev
            diff_b = Xw_b - Xp_b
            n_valid_diff_b = np.sum(~np.isnan(diff_b), axis=1)
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Mean of empty slice",
                                         category=RuntimeWarning)
                mean_diff_b = np.nanmean(diff_b, axis=1)
            did = diff_ev - mean_diff_b
            did[(n_valid_diff_b < min_valid) | np.isnan(diff_ev)] = np.nan

            scores[f"lvl_{idx}_{win}"] = lvl
            scores[f"did_{idx}_{win}"] = did
    return scores


def run_step2(cfg, ids, classes, X, meta):
    header("STEP 2 - Damage scores (lvl_INDEX_WIN, did_INDEX_WIN)")
    log(f"Baseline B = {cfg['baseline_years']}; event year = {cfg['event_year']}; "
        f"require >= {cfg['min_valid_baseline']} valid baseline years per parcel, else NaN.")
    log("Direction fixed in advance: damage = LOWER index. For every AUC, "
        "damage_score = -score is used; the sign is never flipped afterwards.")

    SCORES_EVENT = compute_scores_for_point(cfg, X, cfg["event_year"], cfg["baseline_years"])

    SCORES_PSEUDO = {}
    for y in cfg["baseline_years"]:
        other = [b for b in cfg["baseline_years"] if b != y]
        log(f"Pseudo-year {y}: event = {y}, baseline = {other} (leave-one-out of B)")
        SCORES_PSEUDO[y] = compute_scores_for_point(cfg, X, y, other)

    # v2-F1: matched event versions -- event year scored against the SAME
    # reference years B minus {Y} as pseudo-year Y (>= min_valid_baseline valid
    # reference years, as for the pseudo-years). `_eventm` = mean over Y of the
    # five matched versions, NaN unless all five are finite.
    SCORES_EVENT_M = {}
    for y in cfg["baseline_years"]:
        other = [b for b in cfg["baseline_years"] if b != y]
        log(f"Matched event version for Y={y}: event = {cfg['event_year']}, baseline = {other}")
        SCORES_EVENT_M[y] = compute_scores_for_point(cfg, X, cfg["event_year"], other)

    is_orch = classes == cfg["orchard"]
    is_vin = classes == cfg["vinice"]
    rows = []
    for name in SCORE_NAMES:
        v = SCORES_EVENT[name]
        n_orch = int(np.sum(~np.isnan(v[is_orch])))
        n_vin = int(np.sum(~np.isnan(v[is_vin])))
        rows.append(dict(score=name, n_orchard_valid=n_orch, n_orchard_total=int(is_orch.sum()),
                          share_orchard_valid=n_orch / is_orch.sum(),
                          n_vinice_valid=n_vin, n_vinice_total=int(is_vin.sum()),
                          share_vinice_valid=n_vin / is_vin.sum()))
    cov = pd.DataFrame(rows)
    cov.to_csv(OUT / "S2_score_coverage.csv", index=False)
    log("\nHow many orchards (and vinice) remain, per score, after the NOBS exclusion "
        "and the >=3-valid-baseline-years requirement (2024 event-year scores):")
    log(cov.to_string(index=False))

    # assemble s2_parcel_scores.csv: ids/class + metadata from 04 + all 72 scores
    sc = pd.DataFrame({cfg["id_col"]: ids, cfg["class_col"]: classes})
    for c in ["OKRES_KOD", "VYSKA", "SVAZITOST", "stable", "label", "d_raw", "in_common"]:
        sc[c] = meta[c].to_numpy()
    for name in SCORE_NAMES:
        sc[name] = SCORES_EVENT[name]
    for y in cfg["baseline_years"]:
        for name in SCORE_NAMES:
            sc[f"{name}_pseudo{y}"] = SCORES_PSEUDO[y][name]
    for y in cfg["baseline_years"]:                      # v2-F1 matched event versions
        for name in SCORE_NAMES:
            sc[f"{name}_event{y}"] = SCORES_EVENT_M[y][name]
    for name in SCORE_NAMES:
        mat = np.column_stack([SCORES_EVENT_M[y][name] for y in cfg["baseline_years"]])
        sc[f"{name}_eventm"] = np.where(np.isfinite(mat).all(axis=1), mat.mean(axis=1), np.nan)
    log("v2-F1: added {score}_event{Y} (2024 vs B minus {Y}) and {score}_eventm "
        "(mean of the five, NaN unless all five are finite)")
    sc.to_csv(OUT / "s2_parcel_scores.csv", index=False)
    log(f"\nSaved s2_parcel_scores.csv ({len(sc):,} rows, {sc.shape[1]} columns: "
        f"{len(['ID_DPB','KULTURANAZ','OKRES_KOD','VYSKA','SVAZITOST','stable','label','d_raw','in_common'])} "
        f"metadata + {len(SCORE_NAMES)} event-year scores + "
        f"{len(cfg['baseline_years'])}x{len(SCORE_NAMES)} pseudo-year scores + "
        f"{len(cfg['baseline_years'])}x{len(SCORE_NAMES)} matched event versions + "
        f"{len(SCORE_NAMES)} _eventm)")

    return SCORES_EVENT, SCORES_PSEUDO


# =============================================================================
# Step 3 - discrimination vs SZIF label
# =============================================================================
def stratified_and_pooled_auc(score, label, okres, n_boot, seed, min_n):
    """score/label/okres already restricted to the analysis population (no
    NaN in score). Returns dict with pooled AUC (district block-bootstrap CI)
    and district-stratified AUC (eligible districts only, weight = n1*n0,
    bootstrap over eligible districts)."""
    label = label.astype(np.float64)
    nd, nu = int(label.sum()), int((1 - label).sum())

    codes_all = pd.factorize(okres)[0]
    n_districts = int(codes_all.max()) + 1 if len(codes_all) else 0
    if nd == 0 or nu == 0 or len(score) == 0:
        return dict(n=len(score), n_damaged=nd, n_undamaged=nu, n_districts=n_districts,
                    auc_pooled=np.nan, ci_low_pooled=np.nan, ci_high_pooled=np.nan,
                    n_eligible_districts=0, share_covered_eligible=np.nan,
                    auc_stratified=np.nan, ci_low_stratified=np.nan, ci_high_stratified=np.nan)

    W_all = make_weights(codes_all, n_boot, seed)
    auc_pooled = auc_point(score, label)
    lo_p, hi_p = ci95(boot_aucs(score, label, W_all))

    dfw = pd.DataFrame({"OKRES_KOD": okres, "label": label, "score": score})
    g = dfw.groupby("OKRES_KOD")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    elig = g[(g["n1"] >= min_n) & (g["n0"] >= min_n)].reset_index()
    n_elig = len(elig)
    share_elig = float(elig["n"].sum() / len(dfw)) if n_elig else 0.0

    out = dict(n=len(score), n_damaged=nd, n_undamaged=nu, n_districts=n_districts,
               auc_pooled=auc_pooled, ci_low_pooled=lo_p, ci_high_pooled=hi_p,
               n_eligible_districts=n_elig, share_covered_eligible=share_elig,
               auc_stratified=np.nan, ci_low_stratified=np.nan, ci_high_stratified=np.nan)
    if n_elig == 0:
        return out

    elig_codes = elig["OKRES_KOD"].to_numpy()
    n1_arr = elig["n1"].to_numpy(dtype=np.float64)
    n0_arr = elig["n0"].to_numpy(dtype=np.float64)
    K = len(elig_codes)
    by_district = {dk: gdf for dk, gdf in dfw.groupby("OKRES_KOD")}
    Wd = make_weights(np.arange(K), n_boot, seed)
    auc_k = np.array([auc_point(by_district[dk]["score"].to_numpy(),
                                 by_district[dk]["label"].to_numpy())
                       for dk in elig_codes])
    strat_point = float((auc_k * n1_arr * n0_arr).sum() / (n1_arr * n0_arr).sum())
    boot = (Wd @ (auc_k * n1_arr * n0_arr)) / (Wd @ (n1_arr * n0_arr))
    slo, shi = ci95(boot)
    out["auc_stratified"] = strat_point
    out["ci_low_stratified"] = slo
    out["ci_high_stratified"] = shi
    return out


def run_step3(cfg, ids, classes, SCORES_EVENT, SCORES_PSEUDO, meta):
    header("STEP 3 - Discrimination vs SZIF label (ovocn\u00fd sad)")
    is_orch = (classes == cfg["orchard"]) & meta["in_common"].to_numpy()   # v2-F3 / D7
    log("v2-F3 / D7: orchard populations restricted to the common AEF/TESSERA set "
        f"(in_common): {int(is_orch.sum()):,} of {int((classes == cfg['orchard']).sum()):,} orchards")
    label_all = meta["label"].to_numpy()
    okres_all = meta["OKRES_KOD"].to_numpy()
    d_raw_all = meta["d_raw"].to_numpy()
    n_boot, seed, min_n = cfg["n_boot"], cfg["seed"], cfg["min_class_n_eligible"]

    log(f"Orchards total: {int(is_orch.sum()):,}; damaged (label=1): "
        f"{int(label_all[is_orch].sum()):,}; districts: "
        f"{pd.Series(okres_all[is_orch]).nunique()}")
    log(f"Eligibility rule: a district is eligible if it has >= {min_n} damaged AND "
        f">= {min_n} undamaged orchards WITHIN the parcel population valid for that "
        f"particular score (see module docstring: 'Population-matching convention').")

    rows_main = []
    rows_pseudo = []
    for name in SCORE_NAMES:
        meta_s = SCORE_META[name]
        mask = is_orch & ~np.isnan(SCORES_EVENT[name])
        lab = label_all[mask]
        okr = okres_all[mask]
        dmg = -SCORES_EVENT[name][mask]          # fixed sign convention
        d_raw_m = d_raw_all[mask]

        res_s2 = stratified_and_pooled_auc(dmg, lab, okr, n_boot, seed, min_n)
        res_aef = stratified_and_pooled_auc(d_raw_m, lab, okr, n_boot, seed, min_n)
        assert res_s2["n_eligible_districts"] == res_aef["n_eligible_districts"], \
            "AEF reference must share the S2 score's eligible-district set by construction."

        row = dict(score=name, **meta_s, n=int(mask.sum()),
                    n_damaged=res_s2["n_damaged"], n_undamaged=res_s2["n_undamaged"],
                    n_districts_total=res_s2["n_districts"],
                    n_eligible_districts=res_s2["n_eligible_districts"],
                    share_covered_eligible=res_s2["share_covered_eligible"],
                    auc_stratified=res_s2["auc_stratified"],
                    ci_low_stratified=res_s2["ci_low_stratified"],
                    ci_high_stratified=res_s2["ci_high_stratified"],
                    auc_pooled=res_s2["auc_pooled"],
                    ci_low_pooled=res_s2["ci_low_pooled"],
                    ci_high_pooled=res_s2["ci_high_pooled"],
                    aef_auc_stratified=res_aef["auc_stratified"],
                    aef_ci_low_stratified=res_aef["ci_low_stratified"],
                    aef_ci_high_stratified=res_aef["ci_high_stratified"],
                    aef_auc_pooled=res_aef["auc_pooled"],
                    aef_ci_low_pooled=res_aef["ci_low_pooled"],
                    aef_ci_high_pooled=res_aef["ci_high_pooled"])
        rows_main.append(row)

        # pseudo-years (stratified AUC only, per spec)
        for y in cfg["baseline_years"]:
            mask_y = is_orch & ~np.isnan(SCORES_PSEUDO[y][name])
            lab_y = label_all[mask_y]
            okr_y = okres_all[mask_y]
            dmg_y = -SCORES_PSEUDO[y][name][mask_y]
            res_y = stratified_and_pooled_auc(dmg_y, lab_y, okr_y, n_boot, seed, min_n)
            rows_pseudo.append(dict(score=name, **meta_s, year=y, n=int(mask_y.sum()),
                                     n_damaged=res_y["n_damaged"], n_undamaged=res_y["n_undamaged"],
                                     n_districts_total=res_y["n_districts"],
                                     n_eligible_districts=res_y["n_eligible_districts"],
                                     share_covered_eligible=res_y["share_covered_eligible"],
                                     auc_stratified=res_y["auc_stratified"],
                                     ci_low_stratified=res_y["ci_low_stratified"],
                                     ci_high_stratified=res_y["ci_high_stratified"]))

    S2_auc = pd.DataFrame(rows_main)
    S2_auc.to_csv(OUT / "S2_auc.csv", index=False)
    log(f"\nSaved S2_auc.csv ({len(S2_auc)} rows = 12 scores, each with a "
        f"population-matched AEF d_raw reference)")
    log(S2_auc.to_string(index=False))

    S2_pseudo = pd.DataFrame(rows_pseudo)
    S2_pseudo.to_csv(OUT / "S2_pseudo_years.csv", index=False)
    log(f"\nSaved S2_pseudo_years.csv ({len(S2_pseudo)} rows = 12 scores x "
        f"{len(cfg['baseline_years'])} pseudo-years)")
    log(S2_pseudo.to_string(index=False))

    return S2_auc, S2_pseudo


# =============================================================================
# Step 4 - dose-response (vinice and ovocny sad, 2024 and pseudo-years)
# =============================================================================
def _z(s):
    sd = s.std(ddof=1)
    return (s - s.mean()) / sd


def run_step4(cfg, ids, classes, SCORES_EVENT, SCORES_PSEUDO, meta, frost_dose):
    header("STEP 4 - Dose-response (mixedlm, groups=OKRES_KOD, reml=False)")
    log("NOTE: VYSKA is NOT included in M0/M1. tmi_fdd and gdd were interpolated to "
        "parcel centroids via an elevation (VYSKA) regression (see "
        "src/06_chmi_frost_dose.py, fit_elevation_regression); including VYSKA alongside "
        "a field that is itself partly a function of VYSKA would reintroduce that same "
        "elevation signal as a near-collinear covariate.")
    log("z-scores (gdd, tmi_fdd, SVAZITOST) are computed within each (year, class) subset "
        "used for that model (i.e. within the exact population being fit).")

    okres_s = meta["OKRES_KOD"].to_numpy()
    svaz_s = meta["SVAZITOST"].to_numpy()

    fd_by_year = {y: frost_dose[frost_dose["year"] == y].set_index(cfg["id_col"])
                  for y in cfg["years"]}

    coef_rows = []
    for score in cfg["dose_response_scores"]:
        for cls in cfg["dose_response_classes"]:
            is_cls = classes == cls
            for year in cfg["years"]:
                if year == cfg["event_year"]:
                    raw = SCORES_EVENT[score]
                else:
                    raw = SCORES_PSEUDO[year][score]
                damage = -raw                       # fixed sign convention
                mask = is_cls & ~np.isnan(damage)
                sub_ids = ids[mask]
                lbl = f"{score}/{cls}/{year}"

                fd_y = fd_by_year[year]
                missing_dose = [i for i in sub_ids if i not in fd_y.index]
                if missing_dose:
                    fail(f"{lbl}: {len(missing_dose)} parcel(s) missing from "
                         f"frost_dose_parcels.csv for year {year}.")
                dose_sub = fd_y.loc[sub_ids]

                dfm = pd.DataFrame({
                    "damage_score": damage[mask],
                    "OKRES_KOD": okres_s[mask],
                    "SVAZITOST": svaz_s[mask],
                    "gdd": dose_sub["gdd"].to_numpy(),
                    "tmi_fdd": dose_sub["tmi_fdd"].to_numpy(),
                })
                if dfm[["gdd", "tmi_fdd", "SVAZITOST", "OKRES_KOD"]].isna().any().any():
                    fail(f"{lbl}: NaN found in dose-response model inputs.")
                n_obs = len(dfm)
                n_districts = dfm["OKRES_KOD"].nunique()
                if n_obs < 10 or n_districts < 2:
                    log(f"{lbl}: SKIPPED (n_obs={n_obs}, n_districts={n_districts} "
                        f"too small for a meaningful mixedlm fit).")
                    continue

                dfm["gdd_z"] = _z(dfm["gdd"])
                dfm["tmi_fdd_z"] = _z(dfm["tmi_fdd"])
                dfm["SVAZITOST_z"] = _z(dfm["SVAZITOST"])
                if not np.isfinite(dfm[["gdd_z", "tmi_fdd_z", "SVAZITOST_z"]]).all().all():
                    fail(f"{lbl}: non-finite z-score (zero within-group std?).")

                res0, retried0, degen0 = fit_mixedlm(
                    "damage_score ~ gdd_z + SVAZITOST_z", dfm, "OKRES_KOD", f"{lbl}/M0")
                aic0, aic0_fb = model_aic(res0)
                res1, retried1, degen1 = fit_mixedlm(
                    "damage_score ~ gdd_z + tmi_fdd_z + gdd_z:tmi_fdd_z + SVAZITOST_z",
                    dfm, "OKRES_KOD", f"{lbl}/M1")
                aic1, aic1_fb = model_aic(res1)

                df_diff = len(res1.fe_params) - len(res0.fe_params)
                lrt_stat = 2.0 * (res1.llf - res0.llf)
                if lrt_stat < 0:
                    log(f"  WARNING [{lbl}]: negative LRT statistic ({lrt_stat:.4f}); "
                        f"M1 log-likelihood < M0 despite nesting (optimiser issue) -- "
                        f"kept as-is, p-value set to NaN.")
                    lrt_p = np.nan
                elif df_diff <= 0:
                    lrt_p = np.nan
                else:
                    lrt_p = float(chi2.sf(lrt_stat, df_diff))

                log(f"{lbl}: n={n_obs}, districts={n_districts}  "
                    f"M0: converged={res0.converged}, llf={res0.llf:.4f}, AIC={aic0:.4f}"
                    f"{' (fallback)' if aic0_fb else ''}  "
                    f"M1: converged={res1.converged}, llf={res1.llf:.4f}, AIC={aic1:.4f}"
                    f"{' (fallback)' if aic1_fb else ''}  "
                    f"LRT: stat={lrt_stat:.4f}, df={df_diff}, p={lrt_p}")

                for model_name, res, retried, degen, aic in (
                        ("M0", res0, retried0, degen0, aic0), ("M1", res1, retried1, degen1, aic1)):
                    ci = res.conf_int().loc[res.fe_params.index]
                    for t in res.fe_params.index:
                        coef_rows.append(dict(
                            score=score, KULTURANAZ=cls, year=year, model=model_name, term=t,
                            coef=res.fe_params[t], se=res.bse[t],
                            ci_low=ci.loc[t, 0], ci_high=ci.loc[t, 1], p=res.pvalues[t],
                            n_obs=n_obs, n_districts=n_districts,
                            converged=bool(res.converged), lbfgs_retry=bool(retried),
                            degenerate_retry_rejected=bool(degen),
                            aic=aic, llf=res.llf,
                            lrt_stat=lrt_stat if model_name == "M1" else np.nan,
                            lrt_df=df_diff if model_name == "M1" else np.nan,
                            lrt_p=lrt_p if model_name == "M1" else np.nan,
                        ))

    D = pd.DataFrame(coef_rows)
    D.to_csv(OUT / "S2_dose_response.csv", index=False)
    log(f"\nSaved S2_dose_response.csv ({len(D)} rows)")
    n_degen = int(D["degenerate_retry_rejected"].sum())
    if n_degen:
        log(f"NOTE: {n_degen} coefficient row(s) came from a fit where a degenerate lbfgs "
            f"retry was rejected (degenerate_retry_rejected=True):")
        log(D.loc[D["degenerate_retry_rejected"], ["score", "KULTURANAZ", "year", "model"]]
            .drop_duplicates().to_string(index=False))
    return D


# =============================================================================
# Step 5 - figures
# =============================================================================
def make_figures(cfg, ids, classes, S2_auc, S2_pseudo, X, meta):
    header("STEP 5 - Figures")
    dpi = cfg["dpi"]

    # ---- S2_vs_AEF_stratified_auc.png --------------------------------------
    fig, ax = plt.subplots(figsize=(8, 7))
    y_pos = np.arange(len(S2_auc))
    offset = 0.17
    s2_err = np.vstack([S2_auc["auc_stratified"] - S2_auc["ci_low_stratified"],
                         S2_auc["ci_high_stratified"] - S2_auc["auc_stratified"]])
    aef_err = np.vstack([S2_auc["aef_auc_stratified"] - S2_auc["aef_ci_low_stratified"],
                          S2_auc["aef_ci_high_stratified"] - S2_auc["aef_auc_stratified"]])
    ax.errorbar(S2_auc["auc_stratified"], y_pos + offset, xerr=s2_err, fmt="o",
                color="tab:blue", capsize=3, label="S2 score (damage_score = -score)")
    ax.errorbar(S2_auc["aef_auc_stratified"], y_pos - offset, xerr=aef_err, fmt="s",
                color="tab:orange", capsize=3, label="AEF d_raw (same matched population)")
    ax.axvline(0.5, color="grey", ls="--", lw=1)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(S2_auc["score"])
    ax.invert_yaxis()
    ax.set_xlabel("District-stratified AUC vs SZIF label (95% bootstrap CI)")
    ax.set_title("S2 damage scores vs AEF d_raw (ovocn\u00fd sad, population-matched per score)")
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "S2_vs_AEF_stratified_auc.png", dpi=dpi)
    plt.close(fig)

    # ---- S2_pseudo_years.png ------------------------------------------------
    focus_scores = ["lvl_NDVI_POST1", "did_NDVI_POST1", "lvl_CIre_POST1", "did_CIre_POST1"]
    colors = dict(zip(focus_scores, ["tab:blue", "tab:cyan", "tab:red", "tab:orange"]))
    fig, ax = plt.subplots(figsize=(8, 6))
    for name in focus_scores:
        pdf = S2_pseudo[S2_pseudo["score"] == name].sort_values("year")
        yerr = np.vstack([pdf["auc_stratified"] - pdf["ci_low_stratified"],
                           pdf["ci_high_stratified"] - pdf["auc_stratified"]])
        ax.errorbar(pdf["year"], pdf["auc_stratified"], yerr=yerr, fmt="o--", capsize=3,
                    color=colors[name], label=f"{name} (pseudo-years)")
        main_row = S2_auc[S2_auc["score"] == name].iloc[0]
        ev_err = [[main_row["auc_stratified"] - main_row["ci_low_stratified"]],
                  [main_row["ci_high_stratified"] - main_row["auc_stratified"]]]
        ax.errorbar([cfg["event_year"]], [main_row["auc_stratified"]], yerr=ev_err, fmt="*",
                    markersize=14, capsize=3, color=colors[name])
    ax.axhline(0.5, color="grey", ls="--", lw=1)
    ax.set_xticks(cfg["years"])
    ax.set_xlabel(f"Year (circles = pseudo-event years {cfg['baseline_years']}; "
                  f"star = real event year {cfg['event_year']})")
    ax.set_ylabel("District-stratified AUC (95% bootstrap CI)")
    ax.set_title("Negative control: stratified AUC by pseudo-event year (ovocn\u00fd sad)")
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "S2_pseudo_years.png", dpi=dpi)
    plt.close(fig)

    # ---- S2_ndvi_timecourse.png ---------------------------------------------
    is_orch = classes == cfg["orchard"]
    label_all = meta["label"].to_numpy()
    windows_order = cfg["windows"]
    rows = []
    for w in windows_order:
        ev = X[("NDVI", w, cfg["event_year"])]
        base_stack = np.column_stack([X[("NDVI", w, y)] for y in cfg["baseline_years"]])
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Mean of empty slice", category=RuntimeWarning)
            base_mean = np.nanmean(base_stack, axis=1)
        for lab_val, lab_name in ((1, "damaged"), (0, "undamaged")):
            m = is_orch & (label_all == lab_val)
            ev_med = float(np.nanmedian(ev[m])) if np.any(~np.isnan(ev[m])) else np.nan
            base_med = float(np.nanmedian(base_mean[m])) if np.any(~np.isnan(base_mean[m])) else np.nan
            rows.append(dict(window=w, label=lab_name, period=str(cfg["event_year"]), median_ndvi=ev_med))
            rows.append(dict(window=w, label=lab_name,
                              period=f"baseline mean ({cfg['baseline_years'][0]}-{cfg['baseline_years'][-1]})",
                              median_ndvi=base_med))
    tc = pd.DataFrame(rows)
    tc.to_csv(OUT / "S2_ndvi_timecourse.csv", index=False)
    log(f"Saved S2_ndvi_timecourse.csv ({len(tc)} rows)")

    fig, ax = plt.subplots(figsize=(8, 6))
    styles = {("damaged", str(cfg["event_year"])): dict(color="tab:red", ls="-", marker="o"),
              ("damaged", f"baseline mean ({cfg['baseline_years'][0]}-{cfg['baseline_years'][-1]})"):
                  dict(color="tab:red", ls="--", marker="o"),
              ("undamaged", str(cfg["event_year"])): dict(color="tab:green", ls="-", marker="s"),
              ("undamaged", f"baseline mean ({cfg['baseline_years'][0]}-{cfg['baseline_years'][-1]})"):
                  dict(color="tab:green", ls="--", marker="s")}
    for (lab_name, period), style in styles.items():
        sub = tc[(tc["label"] == lab_name) & (tc["period"] == period)]
        sub = sub.set_index("window").loc[windows_order].reset_index()
        ax.plot(windows_order, sub["median_ndvi"], label=f"{lab_name}, {period}", **style)
    ax.set_xlabel("Phenological window")
    ax.set_ylabel("Median NDVI (orchards, NOBS<2-excluded)")
    ax.set_title(f"NDVI time-course: damaged vs undamaged orchards, "
                 f"{cfg['event_year']} vs baseline mean")
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "S2_ndvi_timecourse.png", dpi=dpi)
    plt.close(fig)

    log("Saved S2_vs_AEF_stratified_auc.png, S2_pseudo_years.png, S2_ndvi_timecourse.png")


# =============================================================================
# MAIN
# =============================================================================
def main():
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    cfg = CONFIG
    idc = cfg["id_col"]
    header("10_s2_validate.py - Sentinel-2 damage scores vs SZIF / AEF")
    log(f"s2_dir            = {cfg['s2_dir']}")
    log(f"szif_csv          = {cfg['szif_csv']}")
    log(f"parcel_scores_csv = {cfg['parcel_scores_csv']}")
    log(f"frost_dose_csv    = {cfg['frost_dose_csv']}")

    # ---------------------------------------------------------------- STEP 1
    header("STEP 1 - Load and verify S2 exports")
    ids, classes, aligned, nfiles = load_s2(cfg)

    # cross-check against results/04_validate_szif/parcel_scores.csv
    if not cfg["parcel_scores_csv"].exists():
        fail(f"Missing required input: {cfg['parcel_scores_csv']}")
    meta_raw = pd.read_csv(cfg["parcel_scores_csv"])
    need_meta = [idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "stable",
                 "label", "d_raw", "in_common"]
    missing = [c for c in need_meta if c not in meta_raw.columns]
    if missing:
        fail(f"parcel_scores.csv missing expected columns: {missing}.")
    if not meta_raw[idc].is_unique:
        fail(f"parcel_scores.csv: {idc} not unique.")
    if set(meta_raw[idc]) != set(ids):
        fail(f"parcel_scores.csv {idc} set differs from the S2 export {idc} set "
             f"(only in parcel_scores: {len(set(meta_raw[idc]) - set(ids))}, "
             f"only in S2: {len(set(ids) - set(meta_raw[idc]))}).")
    meta = meta_raw.set_index(idc).loc[ids].reset_index()
    assert (meta[idc].to_numpy() == ids).all()
    cls_mismatch = int((meta["KULTURANAZ"].to_numpy() != classes).sum())
    if cls_mismatch:
        fail(f"KULTURANAZ differs between S2 exports and parcel_scores.csv for "
             f"{cls_mismatch} parcels.")
    log(f"parcel_scores.csv: {idc} set identical to S2 export set (n={len(ids):,}); "
        f"KULTURANAZ identical: True")
    if meta[need_meta].drop(columns=[idc]).isna().any().any():
        fail("NaN found in required parcel_scores.csv columns "
             "(OKRES_KOD/VYSKA/SVAZITOST/stable/label/d_raw/in_common).")

    # cross-check SZIF ground truth directly (per spec: label = 1 if present)
    if not cfg["szif_csv"].exists():
        fail(f"Missing required input: {cfg['szif_csv']}")
    szif = pd.read_csv(cfg["szif_csv"])
    if "ID_DPB" not in szif.columns:
        fail(f"{cfg['szif_csv']} missing ID_DPB column.")
    if not szif["ID_DPB"].is_unique:
        fail(f"{cfg['szif_csv']}: ID_DPB not unique "
             f"({szif['ID_DPB'].duplicated().sum()} duplicates).")
    label_check = meta[idc].isin(szif["ID_DPB"]).astype(int).to_numpy()
    n_mismatch_label = int((label_check != meta["label"].to_numpy()).sum())
    if n_mismatch_label:
        fail(f"Independently-computed SZIF label (ID_DPB in {cfg['szif_csv'].name}) "
             f"disagrees with parcel_scores.csv 'label' column for {n_mismatch_label} "
             f"parcels.")
    log(f"SZIF ground truth: {len(szif):,} rows, ID_DPB unique; independently-computed "
        f"label matches parcel_scores.csv['label'] for all {len(meta):,} parcels "
        f"(n_damaged={int(meta['label'].sum()):,}).")

    # cross-check frost_dose_parcels.csv
    if not cfg["frost_dose_csv"].exists():
        fail(f"Missing required input: {cfg['frost_dose_csv']}")
    frost_dose = pd.read_csv(cfg["frost_dose_csv"])
    need_fd = [idc, "year", "tmi_fdd", "gdd"]
    missing = [c for c in need_fd if c not in frost_dose.columns]
    if missing:
        fail(f"frost_dose_parcels.csv missing expected columns: {missing}.")
    years_found = sorted(frost_dose["year"].unique().tolist())
    if years_found != cfg["years"]:
        fail(f"frost_dose_parcels.csv years = {years_found}, expected {cfg['years']}.")
    if set(frost_dose[idc]) != set(ids):
        fail(f"frost_dose_parcels.csv {idc} set differs from the S2 export {idc} set.")
    rows_per_parcel = frost_dose.groupby(idc).size()
    bad = rows_per_parcel[rows_per_parcel != len(cfg["years"])]
    if len(bad):
        fail(f"{len(bad)} parcel(s) in frost_dose_parcels.csv do not have exactly "
             f"{len(cfg['years'])} year-rows.")
    if frost_dose[["tmi_fdd", "gdd"]].isna().any().any():
        fail("NaN found in frost_dose_parcels.csv tmi_fdd/gdd.")
    log(f"frost_dose_parcels.csv: {idc} set identical to S2 export set; "
        f"exactly {len(cfg['years'])} year-rows per parcel; no NaN in tmi_fdd/gdd.")

    X, excl = build_exclusion_and_arrays(cfg, ids, classes, aligned)

    # ---------------------------------------------------------------- STEP 2
    SCORES_EVENT, SCORES_PSEUDO = run_step2(cfg, ids, classes, X, meta)

    # ---------------------------------------------------------------- STEP 3
    S2_auc, S2_pseudo = run_step3(cfg, ids, classes, SCORES_EVENT, SCORES_PSEUDO, meta)

    # ---------------------------------------------------------------- STEP 4
    D_dose = run_step4(cfg, ids, classes, SCORES_EVENT, SCORES_PSEUDO, meta, frost_dose)

    # ---------------------------------------------------------------- STEP 5
    make_figures(cfg, ids, classes, S2_auc, S2_pseudo, X, meta)

    header("DONE")
    log(f"Warnings raised during run: {len(WARNINGS_SEEN)}")
    for w in WARNINGS_SEEN:
        log("  " + w)
    _LOG.close()


if __name__ == "__main__":
    main()
