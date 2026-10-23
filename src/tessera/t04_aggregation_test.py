#!/usr/bin/env python
"""
t04_aggregation_test.py

"Aggregation test" (TESSERA side), Part 4: distance-then-aggregate vs.
aggregate-then-distance, built on top of src/common/agg_eval.py (shared
numerics; never duplicated here) and src/common/embed_eval.py (never
modified). Mirrors src/12_aggregation_test.py (AEF); the two are
deliberately NOT cross-imported (same convention t02_validate.py already
uses re. 04_validate_szif.py -- see that module's docstring "Reuse note" --
to avoid one script's import touching the other's run_log.txt as a side
effect).

Does NOT modify any existing script or any file in data/ or results/
outside results/tessera/t04_aggregation_test/ (and reads
results/12_aggregation_test/ read-only, for COMPARE_aggregation.csv, if it
exists). Never deletes anything (no rm/unlink). RNG seed 42 everywhere.
The run log is opened INSIDE main() only, append mode.

Score grid (orchards only)
---------------------------
"parcel_mean" (existing, from results/tessera/t02_validate/
tessera_parcel_scores.csv's *_cosine columns -- t02-VALID orchards only,
n=4792) is the single reference score: no V0/V1 variant.

Every pixel-aggregate score is named "{stat}_{variant}", stat in
{pmean, pmed, p90, exc}, variant in {V0, V1} (8 raw families total), each
computed per year 2019-2024 via agg_eval.aggregate(); its z-version is
named "{stat}_{variant}_z" (2024 only, via agg_eval.z_score()). Design
choice (logged below, not in the original spec verbatim, since the spec's
cross-product notation does not literally apply to "parcel_mean" x
{V0,V1}): parcel_mean has no V0/V1 split -- it is the single existing
score, with both a raw (d_raw/loo_d_y) and z (z_parcel_cosine) version, and
cond. (2) of the decision rule's "contrast" step only applies to raw score
families (pseudo-years are not defined for a z-of-z).

Pixel-based orchard population for a given (variant, year): parcels among
the t02-valid orchards (n=4792) that (a) have >=1 row in
tessera_pixel_distances.parquet with excluded_t02 == False, and (b) have
n_px >= 5 for that specific (variant, year) cell (agg_eval.aggregate's own
NaN rule). All four stats (pmean/pmed/p90/exc) share the identical NaN
pattern for a given (variant, year) by construction (agg_eval.aggregate
NaNs all four together) -- so agg_eval's deterministic, district-code-keyed
RNG seeding (see agg_eval.py docstring) makes every two-stage bootstrap
draw for those four stats AT THAT (variant, year) automatically identical
(bit-for-bit), without needing to manually thread a shared `TwoStageDraws`
object between call sites.

Output files (results/tessera/t04_aggregation_test/): AGG_auc.csv,
AGG_pseudo_years.csv, AGG_diff_vs_parcel_mean.csv, AGG_contrast.csv,
AGG_verdict.csv, AGG_descriptive.csv, tau.txt, run_log.txt, figures/,
COMPARE_aggregation.csv (if results/12_aggregation_test/ already has
AGG_verdict.csv; a WARNING is logged and this file is skipped otherwise).

CLI
---
--compare-only   Skip every other step; just read this script's OWN
                 already-written AGG_verdict.csv (from an earlier full run)
                 plus results/12_aggregation_test/AGG_verdict.csv, and
                 (re)write COMPARE_aggregation.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path
from typing import Optional

import geopandas as gpd
import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# src/ on sys.path so sibling packages (common, tessera) import cleanly
# regardless of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tessera.config_tessera import frost_config  # noqa: E402  (config.py paths)
from tessera.config_tessera import (  # noqa: E402
    ROOT, RAW_DIR, RESULTS_DIR, PROCESSED_DIR, LPIS_GPKG,
    ID_COL, CLASS_COL, DISTRICT_COL, ORCHARD_LABEL, EMB_COLS, YEARS,
)
from common import agg_eval  # noqa: E402
from common.embed_eval import stratified_auc  # noqa: E402

# =============================================================================
# CONFIG
# =============================================================================
BASELINE_YEARS = YEARS[:-1]           # [2019..2023]
EVENT_YEAR = YEARS[-1]                # 2024
STATS = ["pmean", "pmed", "p90", "exc"]
VARIANTS = ["V0", "V1"]
PRIMARY_SCORE = "pmean_V0"
MIN_PER_CLASS = 20
N_BOOT = 2000
SEED = 42
DPI = 300

PIXEL_PARQUET = PROCESSED_DIR / "tessera_pixel_distances.parquet"
T02_DIR = RESULTS_DIR / "t02_validate"
TESSERA_PARCEL_SCORES_CSV = T02_DIR / "tessera_parcel_scores.csv"
EXCLUDED_PARCELS_CSV = T02_DIR / "excluded_parcels.csv"
COMPARE_MODELS_CSV = T02_DIR / "COMPARE_models.csv"
T_PSEUDO_YEARS_CSV = T02_DIR / "T_pseudo_years.csv"
AEF_PARCEL_SCORES_CSV = frost_config.RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
AEF_OUT_DIR = frost_config.RESULTS_DIR / "12_aggregation_test"

OUT = RESULTS_DIR / "t04_aggregation_test"
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

DECISION_RULE = (
    "Primary score per model: pmean, V0. Pixel-first aggregation is "
    "considered to reveal a frost signal for a model only if ALL of the "
    "following hold for the primary score: (1) the 2024 stratified AUC "
    "two-stage CI lower bound is > 0.5; (2) the contrast 2024 - "
    "mean(pseudo-years) two-stage CI lower bound is > 0; (3) the z-version "
    "2024 stratified AUC two-stage CI lower bound is > 0.5. Secondary "
    "scores (pmed, p90, exc, V1) are exploratory: they are reported in "
    "full but cannot change the conclusion on their own. All scores are "
    "reported; none is dropped."
)

# =============================================================================
# Logging -- opened inside main() ONLY. Append mode (consistent with
# t01_extract.py / t03_pixel_distances.py's rationale: safe to invoke
# repeatedly, e.g. --compare-only after a full run).
# =============================================================================
_LOG = None  # type: Optional[object]


def log(*args) -> None:
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def header(t: str) -> None:
    log("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


def fail(msg: str) -> None:
    log("\n*** HARD CHECK FAILED - ABORTING ***")
    log(msg)
    if _LOG is not None:
        _LOG.close()
    sys.exit(1)


def log_df(df: pd.DataFrame) -> None:
    log(df.to_string(index=False))


# =============================================================================
# Step 0 - decision rule (verbatim, BEFORE loading any results)
# =============================================================================
def step0_decision_rule() -> None:
    header("STEP 0 - PRE-DECLARED DECISION RULE (verbatim; written before "
           "loading any results)")
    log(DECISION_RULE)
    header("Methodology notes / design choices not literal in the original "
           "spec text (logged for auditability)")
    log("  - 'parcel_mean' has no V0/V1 split (it is the single existing "
        "scalar score per parcel/year): raw = d_raw/loo_d_Y (cosine), "
        "z = z_parcel_cosine, both from tessera_parcel_scores.csv.")
    log("  - Pixel-aggregate scores are named '{stat}_{variant}' (raw, "
        "2019-2024) and '{stat}_{variant}_z' (z, 2024 only); "
        f"stat in {STATS}, variant in {VARIANTS}.")
    log("  - diff_vs_parcel_mean compares raw-vs-raw and z-vs-z at 2024 "
        "only (parcel_mean's natural comparison point).")
    log("  - contrast_vs_pseudo is computed for every RAW score family "
        "only (z-scores have no pseudo-year analogue by construction).")
    log("  - AGG_descriptive.csv reports both V0 and V1 (the spec does not "
        "name a variant for the descriptive step; both are included for "
        "completeness, nothing dropped).")


# =============================================================================
# Part C (2026-10-09 follow-up) - TESSERA 112-missing-pixel-parcel diagnostic
# =============================================================================
def part_c_missing_pixel_parcels(gdf: pd.DataFrame) -> None:
    """Diagnose the parcels with zero rows in tessera_pixel_distances.parquet
    (no valid pixel in any of the six years). Read-only; these parcels stay
    excluded from every pixel-based analysis below -- this function only
    logs the diagnostic requested in Part C of the 2026-10-09 follow-up.
    Uses t01's merged per-year parquet files and t02's excluded_parcels.csv
    flags -- never re-reads the TESSERA Zarr store.
    """
    header("PART C - TESSERA parcels with NO valid pixel in any of the six "
           "years (not in tessera_pixel_distances.parquet at all)")

    tp_ids = pd.read_parquet(PIXEL_PARQUET, columns=[ID_COL])[ID_COL]
    present = set(tp_ids.unique())
    universe = set(gdf[ID_COL])
    missing = sorted(universe - present)
    log(f"  Universe (national parcel set): {len(universe):,}")
    log(f"  Present in tessera_pixel_distances.parquet (>=1 valid pixel in "
        f">=1 year): {len(present):,}")
    log(f"  MISSING (zero valid pixels in all six years): {len(missing)}")
    if not missing:
        log("  (none -- nothing further to report for Part C.)")
        return

    miss_meta = gdf.loc[gdf[ID_COL].isin(missing),
                         [ID_COL, CLASS_COL, DISTRICT_COL]].copy()

    # --- class x label breakdown ------------------------------------------
    ps_cols = pd.read_csv(AEF_PARCEL_SCORES_CSV, usecols=[ID_COL, "label"])
    miss_meta = miss_meta.merge(ps_cols, on=ID_COL, how="left")
    if miss_meta["label"].isna().any():
        log("  WARNING: some missing parcels have no 'label' in "
            "parcel_scores.csv (unexpected -- parcel_scores.csv should "
            "cover all 18,718 national parcels).")
    header("Part C - class x label breakdown")
    log_df(miss_meta.groupby([CLASS_COL, "label"], dropna=False).size()
           .rename("n").reset_index())

    # --- OKRES_KOD counts ---------------------------------------------------
    header("Part C - OKRES_KOD (district) counts")
    log_df(miss_meta[DISTRICT_COL].value_counts().rename("n")
           .rename_axis(DISTRICT_COL).reset_index())

    # --- overlap with t02's excluded_parcels.csv ----------------------------
    exc = pd.read_csv(EXCLUDED_PARCELS_CSV)
    exc_ids = set(exc[ID_COL])
    overlap = sorted(set(missing) & exc_ids)
    header("Part C - overlap with t02's excluded_parcels.csv "
           f"({len(exc)} rows)")
    log(f"  {len(overlap)} / {len(missing)} of the missing parcels are "
        f"ALSO in excluded_parcels.csv (NaN embedding OR low "
        f"n_pixels_weighted criterion, from the merged per-year "
        f"embeddings -- a related but distinct criterion from 'zero "
        f"qualifying raw pixels in t03').")
    log(f"  {len(missing) - len(overlap)} / {len(missing)} are missing "
        f"from t03's pixel table but were NOT flagged by t02 (i.e. their "
        f"t01 merged/aggregated embedding was still usable even though "
        f"t03's stricter per-pixel coverage>=0.5 extraction found nothing).")

    # --- which years are invalid, per missing parcel ------------------------
    header("Part C - which of the six years are 'invalid' "
           "(NaN embedding OR n_pixels_weighted < 0.5 x own 6-year median), "
           "per missing parcel -- t02's rows reused where available, "
           "t01's merged per-year parquet files used (identical formula) "
           "for the rest; Zarr is never re-read")
    exc_lookup = exc.set_index(ID_COL)[["years_with_nan", "years_with_low_npw"]]

    need_fresh = sorted(set(missing) - set(exc_lookup.index))
    fresh_rows = {}
    if need_fresh:
        fresh_ids = np.array(need_fresh)   # fixed order, used to align every year below
        E = {}
        npw = {}
        for y in YEARS:
            p = RAW_DIR / f"tessera_{y}.parquet"
            df = pd.read_parquet(p, columns=[ID_COL, "n_pixels_weighted", *EMB_COLS])
            df = df.set_index(ID_COL)
            missing_this_year = set(fresh_ids) - set(df.index)
            if missing_this_year:
                log(f"  WARNING: {len(missing_this_year)} of the "
                    f"'need_fresh' ID_DPB are absent from {p.name} "
                    f"(unexpected -- t02 asserts an identical 18,718-id "
                    f"set across all 6 years); treating as NaN/invalid "
                    f"for that year.")
            sub = df.reindex(fresh_ids)
            E[y] = sub[EMB_COLS].to_numpy(dtype=np.float64)
            npw[y] = sub["n_pixels_weighted"].to_numpy(dtype=np.float64)
        npw_mat = np.column_stack([npw[y] for y in YEARS])
        nan_mat = np.column_stack([np.isnan(E[y]).any(axis=1) for y in YEARS])
        median_npw = np.nanmedian(npw_mat, axis=1)
        low_mat = npw_mat < 0.5 * median_npw[:, None]
        for i, pid in enumerate(fresh_ids):
            yrs_nan = [str(y) for y, bad in zip(YEARS, nan_mat[i]) if bad]
            yrs_low = [str(y) for y, bad in zip(YEARS, low_mat[i]) if bad]
            fresh_rows[int(pid)] = (",".join(yrs_nan), ",".join(yrs_low))

    rows = []
    for pid in missing:
        if pid in exc_lookup.index:
            yrs_nan = exc_lookup.loc[pid, "years_with_nan"]
            yrs_low = exc_lookup.loc[pid, "years_with_low_npw"]
            source = "t02_excluded_parcels.csv"
        elif pid in fresh_rows:
            yrs_nan, yrs_low = fresh_rows[pid]
            source = "t01_merged_parquet (fresh, same 0.5xmedian formula)"
        else:
            yrs_nan, yrs_low = "", ""
            source = "NOT FOUND (unexpected)"
        rows.append(dict(ID_DPB=pid, years_with_nan=yrs_nan,
                          years_with_low_npw=yrs_low, source=source))
    years_df = pd.DataFrame(rows)
    log_df(years_df)
    years_df.to_csv(OUT / "part_c_missing_pixel_parcels_years.csv", index=False)
    log(f"\n  Saved part_c_missing_pixel_parcels_years.csv "
        f"({len(years_df)} rows).")
    log("\n  These 112 parcels stay EXCLUDED from every pixel-based "
        "analysis below (no new extraction attempted, per instruction).")


# =============================================================================
# Step 1 - unit checks, then load everything
# =============================================================================
def step1_unit_checks() -> None:
    header("STEP 1 - Unit checks (agg_eval.run_unit_checks)")
    agg_eval.run_unit_checks(seed=SEED, n_boot=N_BOOT, log=log)
    log("  All three unit checks (a)/(b)/(c) PASSED.")


def step2_reproduction_gate(meta_orch: pd.DataFrame) -> None:
    """TESSERA reproduction gate: on t02-valid orchards (n=4792), d_raw_cosine
    must equal COMPARE_models.csv's TESSERA row; loo_d_Y_cosine must equal
    T_pseudo_years.csv. Values are read from the CSVs at runtime (never
    hardcoded). STOP on any mismatch."""
    header("STEP 2 - Reproduction gate (TESSERA; tolerance 1e-6)")
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()

    cm = pd.read_csv(COMPARE_MODELS_CSV)
    ref_row = cm[(cm["model"] == "TESSERA") & (cm["score"] == "d_raw")
                 & (cm["metric"] == "cosine")]
    if len(ref_row) != 1:
        fail(f"Expected exactly 1 TESSERA/d_raw/cosine row in "
             f"{COMPARE_MODELS_CSV}, found {len(ref_row)}.")
    ref_auc = float(ref_row.iloc[0]["auc_stratified"])
    computed, _lo, _hi, nelig, _share = stratified_auc(
        meta_orch["d_raw_cosine"].to_numpy(), label, district, MIN_PER_CLASS, N_BOOT, SEED)
    log(f"  d_raw_cosine (2024): computed={computed:.6f}  "
        f"reference(COMPARE_models.csv)={ref_auc:.6f}")
    assert abs(computed - ref_auc) < 1e-6, (
        f"REPRODUCTION GATE FAILED: d_raw_cosine stratified AUC {computed} "
        f"!= COMPARE_models.csv {ref_auc}")

    tpy = pd.read_csv(T_PSEUDO_YEARS_CSV)
    for y in BASELINE_YEARS:
        ref_row = tpy[tpy["year"] == y]
        if len(ref_row) != 1:
            fail(f"Expected exactly 1 row for year={y} in {T_PSEUDO_YEARS_CSV}, "
                 f"found {len(ref_row)}.")
        ref_auc = float(ref_row.iloc[0]["auc_stratified"])
        computed, _lo, _hi, _nelig, _share = stratified_auc(
            meta_orch[f"loo_d_{y}_cosine"].to_numpy(), label, district,
            MIN_PER_CLASS, N_BOOT, SEED)
        log(f"  loo_d_{y}_cosine: computed={computed:.6f}  "
            f"reference(T_pseudo_years.csv)={ref_auc:.6f}")
        assert abs(computed - ref_auc) < 1e-6, (
            f"REPRODUCTION GATE FAILED: loo_d_{y}_cosine stratified AUC "
            f"{computed} != T_pseudo_years.csv {ref_auc}")
    log("\n  REPRODUCTION GATE: PASSED (all d_raw_cosine / loo_d_Y_cosine "
        "values match the existing, already-validated results exactly).")


def load_all(gdf: pd.DataFrame):
    header("STEP 1 (cont.) - Load pixel parquet, parcel metadata/labels, "
           "existing parcel-mean scores")
    log(f"  Using the already-loaded {len(gdf):,}-parcel national set from "
        f"{LPIS_GPKG} ({ID_COL}, {CLASS_COL}, {DISTRICT_COL}).")

    meta = pd.read_csv(TESSERA_PARCEL_SCORES_CSV)
    log(f"  Loaded {TESSERA_PARCEL_SCORES_CSV.name}: {len(meta):,} rows "
        f"(t02-valid parcels, all classes), {meta.shape[1]} columns.")
    meta_orch = meta[meta[CLASS_COL] == ORCHARD_LABEL].reset_index(drop=True)
    n_damaged = int(meta_orch["label"].sum())
    log(f"  t02-valid orchards: n={len(meta_orch):,} "
        f"({n_damaged} damaged / {len(meta_orch) - n_damaged} undamaged).")

    pixels = pd.read_parquet(PIXEL_PARQUET)
    log(f"  Loaded {PIXEL_PARQUET.name}: {len(pixels):,} pixel rows, "
        f"{pixels[ID_COL].nunique():,} distinct parcels.")
    need = [ID_COL, *[f"d{y}" for y in YEARS], "edge_dist_m", "excluded_t02"]
    missing = [c for c in need if c not in pixels.columns]
    if missing:
        fail(f"{PIXEL_PARQUET}: missing expected columns {missing}.")

    n_excl_rows = int(pixels["excluded_t02"].sum())
    pixels = pixels.loc[~pixels["excluded_t02"]].reset_index(drop=True)
    log(f"  Dropped {n_excl_rows:,} pixel row(s) flagged excluded_t02=True "
        f"(parcels excluded by t02's 6-year validity rule); "
        f"{len(pixels):,} pixel rows remain.")

    orchard_ids = set(meta_orch[ID_COL])
    pixels_orch = pixels.loc[pixels[ID_COL].isin(orchard_ids)].reset_index(drop=True)
    log(f"  Pixel rows belonging to a t02-valid orchard: {len(pixels_orch):,} "
        f"({pixels_orch[ID_COL].nunique():,} distinct orchards with >=1 "
        f"valid, non-excluded pixel).")

    return gdf, meta_orch, pixels, pixels_orch


# =============================================================================
# Step 3 - tau, aggregates (V0/V1), z-versions
# =============================================================================
def step3_build_scores(meta_orch: pd.DataFrame, pixels_orch: pd.DataFrame):
    header("STEP 3 - tau, pixel aggregates (V0/V1), z-versions (orchards)")
    orchard_ids = meta_orch[ID_COL].to_numpy()

    tau = agg_eval.tau_from_pseudo_years(
        pixels_orch, orchard_ids, BASELINE_YEARS, id_col=ID_COL)
    log(f"  tau (95th pct of orchard V0 pixel distances, pooled over "
        f"{BASELINE_YEARS}) = {tau:.6f}")
    (OUT / "tau.txt").write_text(
        f"tau = {tau!r}\n"
        f"Computed as the 95th percentile of all t02-valid-orchard pixel "
        f"distances (variant V0, i.e. unfiltered by edge_dist_m), pooled "
        f"over baseline years {BASELINE_YEARS} only (no label, no 2024 "
        f"data).\n", encoding="utf-8")

    RAW: dict[str, pd.DataFrame] = {}   # key -> DataFrame(index=ID_DPB, columns=years)
    Z: dict[str, pd.Series] = {}        # key -> Series(index=ID_DPB)

    # --- parcel_mean (existing) ---------------------------------------------
    pm_wide = meta_orch.set_index(ID_COL)[
        [f"loo_d_{y}_cosine" for y in BASELINE_YEARS] + ["d_raw_cosine"]].copy()
    pm_wide.columns = [*BASELINE_YEARS, EVENT_YEAR]
    RAW["parcel_mean"] = pm_wide
    Z["parcel_mean_z"] = meta_orch.set_index(ID_COL)["z_parcel_cosine"]
    log(f"  parcel_mean: raw = loo_d_Y_cosine (Y in {BASELINE_YEARS}) + "
        f"d_raw_cosine ({EVENT_YEAR}); z = z_parcel_cosine. "
        f"n={pm_wide.shape[0]:,} (full t02-valid-orchard population).")

    # --- pixel aggregates (V0, V1) ------------------------------------------
    for variant in VARIANTS:
        agg_long = agg_eval.aggregate(pixels_orch, tau, variant, YEARS, id_col=ID_COL)
        n_px_summary = agg_long.groupby("year")["n_px"].agg(["count", "median"])
        log(f"\n  variant={variant}: aggregate() produced "
            f"{agg_long['ID_DPB'].nunique():,} distinct parcel(s) across "
            f"{len(YEARS)} years. n_px per (parcel,year) -- count/median:")
        log_df(n_px_summary.reset_index())

        for stat in STATS:
            wide = agg_long.pivot(index=ID_COL, columns="year", values=stat)
            key = f"{stat}_{variant}"
            RAW[key] = wide
            n_nan_2024 = int(wide[EVENT_YEAR].isna().sum()) if EVENT_YEAR in wide.columns else -1
            log(f"    {key}: {wide.shape[0]:,} parcel(s) have >=1 non-NaN "
                f"year; {n_nan_2024} have NaN at {EVENT_YEAR} "
                f"(n_px < 5 that year).")

            z_df, n_sd0 = agg_eval.z_score(agg_long, stat, BASELINE_YEARS, EVENT_YEAR, id_col=ID_COL)
            Z[f"{key}_z"] = z_df.set_index(ID_COL)["z"]
            log(f"    {key}_z: sd(baseline)==0 for {n_sd0} parcel(s) (z -> NaN there).")

    return tau, RAW, Z


# =============================================================================
# Step 4 - AUC table (per score x year/variant)
# =============================================================================
def step4_auc_table(RAW, Z, label_s, district_s):
    header("STEP 4 - Stratified AUC (two-stage), every score x year")
    rows = []
    for key, df in RAW.items():
        for y in YEARS:
            if y not in df.columns:
                rows.append(dict(score=key, kind="raw", year=y, n=0, n_damaged=0,
                                  auc=np.nan, ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                                  ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                                  n_eligible_districts=0))
                continue
            s = df[y].reindex(label_s.index)
            ok = s.notna().to_numpy()
            n = int(ok.sum())
            if n == 0:
                rows.append(dict(score=key, kind="raw", year=y, n=0, n_damaged=0,
                                  auc=np.nan, ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                                  ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                                  n_eligible_districts=0))
                continue
            arr = s.to_numpy()[ok]
            lab = label_s.to_numpy()[ok]
            dist = district_s.to_numpy()[ok]
            res = agg_eval.stratified_auc_two_stage(
                arr, lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
            rows.append(dict(score=key, kind="raw", year=y, n=n, n_damaged=int(lab.sum()),
                              auc=res["auc"], ci_low_fixed=res["ci_low_fixed"],
                              ci_high_fixed=res["ci_high_fixed"],
                              ci_low_two_stage=res["ci_low_two_stage"],
                              ci_high_two_stage=res["ci_high_two_stage"],
                              n_eligible_districts=res["n_eligible"]))

    for key, s0 in Z.items():
        s = s0.reindex(label_s.index)
        ok = s.notna().to_numpy()
        n = int(ok.sum())
        if n == 0:
            rows.append(dict(score=key, kind="z", year=EVENT_YEAR, n=0, n_damaged=0,
                              auc=np.nan, ci_low_fixed=np.nan, ci_high_fixed=np.nan,
                              ci_low_two_stage=np.nan, ci_high_two_stage=np.nan,
                              n_eligible_districts=0))
            continue
        arr = s.to_numpy()[ok]
        lab = label_s.to_numpy()[ok]
        dist = district_s.to_numpy()[ok]
        res = agg_eval.stratified_auc_two_stage(arr, lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
        rows.append(dict(score=key, kind="z", year=EVENT_YEAR, n=n, n_damaged=int(lab.sum()),
                          auc=res["auc"], ci_low_fixed=res["ci_low_fixed"],
                          ci_high_fixed=res["ci_high_fixed"],
                          ci_low_two_stage=res["ci_low_two_stage"],
                          ci_high_two_stage=res["ci_high_two_stage"],
                          n_eligible_districts=res["n_eligible"]))

    auc_table = pd.DataFrame(rows)
    auc_table.to_csv(OUT / "AGG_auc.csv", index=False)
    log(f"  Saved AGG_auc.csv ({len(auc_table)} rows).")
    log_df(auc_table)

    pseudo = auc_table[(auc_table["kind"] == "raw") & (auc_table["year"] != EVENT_YEAR)]
    pseudo.to_csv(OUT / "AGG_pseudo_years.csv", index=False)
    log(f"\n  Saved AGG_pseudo_years.csv ({len(pseudo)} rows).")
    return auc_table


# =============================================================================
# Step 5a - diff vs. parcel_mean (2024 only, raw-vs-raw and z-vs-z)
# =============================================================================
def step5a_diff_vs_parcel_mean(RAW, Z, label_s, district_s):
    header("STEP 5a - Paired diff vs. parcel_mean (2024 only)")
    lab = label_s.to_numpy()
    dist = district_s.to_numpy()
    pm_raw = RAW["parcel_mean"][EVENT_YEAR].reindex(label_s.index).to_numpy()
    pm_z = Z["parcel_mean_z"].reindex(label_s.index).to_numpy()

    rows = []
    for key, df in RAW.items():
        if key == "parcel_mean":
            continue
        a = (df[EVENT_YEAR].reindex(label_s.index).to_numpy()
             if EVENT_YEAR in df.columns else np.full(len(label_s), np.nan))
        res = agg_eval.stratified_diff(a, pm_raw, lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
        rows.append(dict(score=key, kind="raw", compared_to="parcel_mean", **res))
    for key, s in Z.items():
        if key == "parcel_mean_z":
            continue
        a = s.reindex(label_s.index).to_numpy()
        res = agg_eval.stratified_diff(a, pm_z, lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
        rows.append(dict(score=key, kind="z", compared_to="parcel_mean_z", **res))

    diff_table = pd.DataFrame(rows)
    diff_table.to_csv(OUT / "AGG_diff_vs_parcel_mean.csv", index=False)
    log(f"  Saved AGG_diff_vs_parcel_mean.csv ({len(diff_table)} rows).")
    log_df(diff_table)
    return diff_table


# =============================================================================
# Step 5b - contrast vs. pseudo-years (raw score families only)
# =============================================================================
def step5b_contrast_vs_pseudo(RAW, label_s, district_s):
    header("STEP 5b - contrast_vs_pseudo (2024 - mean(pseudo-years)); raw "
           "score families only")
    lab = label_s.to_numpy()
    dist = district_s.to_numpy()
    years_needed = [*BASELINE_YEARS, EVENT_YEAR]

    rows = []
    for key, df in RAW.items():
        if not all(y in df.columns for y in years_needed):
            rows.append(dict(score=key, contrast=np.nan, auc_event=np.nan,
                              auc_pseudo_mean=np.nan, ci_low_fixed=np.nan,
                              ci_high_fixed=np.nan, ci_low_two_stage=np.nan,
                              ci_high_two_stage=np.nan, n=0, n_damaged=0,
                              n_eligible_districts=0))
            continue
        scores_by_year = {y: df[y].reindex(label_s.index).to_numpy() for y in years_needed}
        res = agg_eval.contrast_vs_pseudo(
            scores_by_year, lab, dist, BASELINE_YEARS, EVENT_YEAR,
            MIN_PER_CLASS, N_BOOT, SEED)
        rows.append(dict(score=key, **res))

    contrast_table = pd.DataFrame(rows)
    contrast_table.to_csv(OUT / "AGG_contrast.csv", index=False)
    log(f"  Saved AGG_contrast.csv ({len(contrast_table)} rows).")
    log_df(contrast_table)
    return contrast_table


# =============================================================================
# Step 6 - verdict table
# =============================================================================
def step6_verdict(auc_table, contrast_table, raw_keys):
    header("STEP 6 - Verdict table (decision rule applied to every score)")
    raw2024 = auc_table[(auc_table["kind"] == "raw")
                         & (auc_table["year"] == EVENT_YEAR)].set_index("score")
    zrows = auc_table[auc_table["kind"] == "z"].set_index("score")
    contrasts = contrast_table.set_index("score")

    rows = []
    for score in raw_keys:
        has_auc = score in raw2024.index
        cond1 = bool(has_auc and raw2024.loc[score, "ci_low_two_stage"] > 0.5)
        has_contrast = score in contrasts.index and pd.notna(contrasts.loc[score, "ci_low_two_stage"])
        cond2 = bool(has_contrast and contrasts.loc[score, "ci_low_two_stage"] > 0)
        zkey = f"{score}_z"
        has_z = zkey in zrows.index and pd.notna(zrows.loc[zkey, "ci_low_two_stage"])
        cond3 = bool(has_z and zrows.loc[zkey, "ci_low_two_stage"] > 0.5)
        rows.append(dict(
            score=score, is_primary=(score == PRIMARY_SCORE),
            cond1_auc2024_ci_low_gt_0p5=cond1,
            cond2_contrast_ci_low_gt_0=cond2,
            cond3_z_auc2024_ci_low_gt_0p5=cond3,
            all_conditions_hold=bool(cond1 and cond2 and cond3),
            auc_2024=raw2024.loc[score, "auc"] if has_auc else np.nan,
            auc_2024_ci_low_two_stage=raw2024.loc[score, "ci_low_two_stage"] if has_auc else np.nan,
            auc_2024_ci_high_two_stage=raw2024.loc[score, "ci_high_two_stage"] if has_auc else np.nan,
            contrast=contrasts.loc[score, "contrast"] if score in contrasts.index else np.nan,
            contrast_ci_low_two_stage=contrasts.loc[score, "ci_low_two_stage"] if score in contrasts.index else np.nan,
            z_auc_2024=zrows.loc[zkey, "auc"] if zkey in zrows.index else np.nan,
            z_auc_2024_ci_low_two_stage=zrows.loc[zkey, "ci_low_two_stage"] if zkey in zrows.index else np.nan,
        ))
    verdict = pd.DataFrame(rows)
    verdict.to_csv(OUT / "AGG_verdict.csv", index=False)
    log(f"  Saved AGG_verdict.csv ({len(verdict)} rows).")
    log_df(verdict)

    prim = verdict[verdict["is_primary"]]
    if len(prim) and bool(prim.iloc[0]["all_conditions_hold"]):
        log("\n  CONCLUSION (per the pre-declared decision rule): pixel-"
            f"first aggregation ({PRIMARY_SCORE}) IS considered to reveal a "
            "frost signal for TESSERA.")
    else:
        log("\n  CONCLUSION (per the pre-declared decision rule): pixel-"
            f"first aggregation ({PRIMARY_SCORE}) is NOT considered to "
            "reveal a frost signal for TESSERA (>=1 condition failed, or "
            "the primary score could not be evaluated).")
    return verdict


# =============================================================================
# Step 7 - descriptive table (no tests), all 3 classes, V0 and V1
# =============================================================================
def step7_descriptive(pixels: pd.DataFrame, gdf: pd.DataFrame, tau: float):
    header("STEP 7 - Descriptive: medians of pmean/p90/exc by class x year "
           "(V0 and V1; no tests)")
    cls_lookup = gdf.set_index(ID_COL)[CLASS_COL]
    rows = []
    for variant in VARIANTS:
        agg_long = agg_eval.aggregate(pixels, tau, variant, YEARS, id_col=ID_COL)
        agg_long["KULTURANAZ"] = agg_long[ID_COL].map(cls_lookup)
        for cls, g in agg_long.groupby("KULTURANAZ"):
            for y, gy in g.groupby("year"):
                for stat in ("pmean", "p90", "exc"):
                    v = gy[stat].dropna()
                    rows.append(dict(variant=variant, KULTURANAZ=cls, year=y,
                                      stat=stat, n=len(v),
                                      median=float(v.median()) if len(v) else np.nan))
    desc = pd.DataFrame(rows)
    desc.to_csv(OUT / "AGG_descriptive.csv", index=False)
    log(f"  Saved AGG_descriptive.csv ({len(desc)} rows).")
    return desc


# =============================================================================
# Step 8 - figures
# =============================================================================
def step8_figures(auc_table, RAW, label_s):
    header("STEP 8 - Figures")
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
    for ax, variant in zip(axes, VARIANTS):
        for stat in STATS:
            key = f"{stat}_{variant}"
            sub = auc_table[(auc_table["score"] == key) & (auc_table["kind"] == "raw")]
            sub = sub.sort_values("year")
            if sub["auc"].isna().all():
                continue
            lo_err = (sub["auc"] - sub["ci_low_two_stage"]).clip(lower=0)
            hi_err = (sub["ci_high_two_stage"] - sub["auc"]).clip(lower=0)
            ax.errorbar(sub["year"], sub["auc"], yerr=[lo_err, hi_err],
                        marker="o", capsize=3, label=stat)
        pm = auc_table[(auc_table["score"] == "parcel_mean") & (auc_table["kind"] == "raw")]
        pm = pm.sort_values("year")
        ax.errorbar(pm["year"], pm["auc"],
                     yerr=[(pm["auc"] - pm["ci_low_two_stage"]).clip(lower=0),
                           (pm["ci_high_two_stage"] - pm["auc"]).clip(lower=0)],
                     marker="s", color="black", ls="--", capsize=3, label="parcel_mean")
        ax.axvline(EVENT_YEAR, color="grey", ls=":", lw=1)
        ax.axhline(0.5, color="grey", ls="--", lw=0.8)
        ax.set_title(f"variant {variant}")
        ax.set_xlabel("year")
    axes[0].set_ylabel("stratified AUC (two-stage 95% CI)")
    axes[0].legend(fontsize=8, loc="best")
    fig.suptitle("TESSERA: stratified AUC by year, pixel-aggregate scores vs. "
                 "parcel_mean (2024 = event year, dotted line)")
    fig.tight_layout()
    fig.savefig(FIG / "auc_by_year.png", dpi=DPI)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 6))
    pm_2024 = RAW["parcel_mean"][EVENT_YEAR].reindex(label_s.index)
    px_2024 = RAW[PRIMARY_SCORE][EVENT_YEAR].reindex(label_s.index) if EVENT_YEAR in RAW[PRIMARY_SCORE].columns else pd.Series(np.nan, index=label_s.index)
    ok = pm_2024.notna() & px_2024.notna()
    colors = np.where(label_s[ok].to_numpy() == 1, "tab:red", "tab:blue")
    ax.scatter(pm_2024[ok], px_2024[ok], c=colors, alpha=0.5, s=12)
    ax.set_xlabel("parcel_mean d_raw_cosine (2024)")
    ax.set_ylabel(f"{PRIMARY_SCORE} (2024)")
    ax.set_title(f"TESSERA orchards: parcel_mean vs. {PRIMARY_SCORE} (2024)\n"
                 "red = damaged, blue = undamaged")
    fig.tight_layout()
    fig.savefig(FIG / "parcel_mean_vs_pmean_V0_scatter.png", dpi=DPI)
    plt.close(fig)
    log("  Saved figures/auc_by_year.png, "
        "figures/parcel_mean_vs_pmean_V0_scatter.png")


# =============================================================================
# COMPARE_aggregation.csv (combine AEF + TESSERA verdict tables)
# =============================================================================
def write_compare_aggregation(tessera_verdict: pd.DataFrame) -> Optional[pd.DataFrame]:
    header("COMPARE_aggregation.csv (AEF vs. TESSERA verdict tables)")
    aef_verdict_path = AEF_OUT_DIR / "AGG_verdict.csv"
    if not aef_verdict_path.exists():
        log(f"  WARNING: {aef_verdict_path} not found -- AEF results do not "
            f"exist yet. Skipping COMPARE_aggregation.csv (TESSERA-only "
            f"outputs are still saved).")
        return None
    aef_verdict = pd.read_csv(aef_verdict_path)
    aef_verdict.insert(0, "model", "AEF")
    tes = tessera_verdict.copy()
    tes.insert(0, "model", "TESSERA")
    combined = pd.concat([aef_verdict, tes], ignore_index=True)
    combined.to_csv(OUT / "COMPARE_aggregation.csv", index=False)
    log(f"  Saved COMPARE_aggregation.csv ({len(combined)} rows = "
        f"{len(aef_verdict)} AEF + {len(tes)} TESSERA).")
    log_df(combined)
    return combined


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG

    parser = argparse.ArgumentParser(
        description="TESSERA aggregation test runner (Part 4 of the "
                    "aggregation test).")
    parser.add_argument("--compare-only", action="store_true",
                         help="Only (re)write COMPARE_aggregation.csv from "
                              "this script's own already-written "
                              "AGG_verdict.csv plus "
                              "results/12_aggregation_test/AGG_verdict.csv.")
    args = parser.parse_args()

    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")
    header(f"t04_aggregation_test.py run started "
           f"{dt.datetime.now().isoformat(timespec='seconds')}  "
           f"mode={'compare-only' if args.compare_only else 'full'}")
    t_start = time.time()

    if args.compare_only:
        own_path = OUT / "AGG_verdict.csv"
        if not own_path.exists():
            fail(f"--compare-only requires {own_path} to already exist "
                 "(run a full t04_aggregation_test.py pass first).")
        own_verdict = pd.read_csv(own_path)
        write_compare_aggregation(own_verdict)
        header("DONE (compare-only)")
        log(f"Runtime: {time.time() - t_start:.1f} s")
        _LOG.close()
        return

    step0_decision_rule()
    step1_unit_checks()

    gdf_full = gpd.read_file(LPIS_GPKG)[[ID_COL, CLASS_COL, DISTRICT_COL]]
    part_c_missing_pixel_parcels(gdf_full)

    gdf, meta_orch, pixels, pixels_orch = load_all(gdf_full)
    step2_reproduction_gate(meta_orch)

    label_s = meta_orch.set_index(ID_COL)["label"]
    district_s = meta_orch.set_index(ID_COL)[DISTRICT_COL]
    log(f"\n  Orchard reference population for every AUC/diff/contrast "
        f"below: n={len(label_s):,} t02-valid orchards "
        f"({int(label_s.sum())} damaged / {int((1 - label_s).sum())} "
        f"undamaged).")

    tau, RAW, Z = step3_build_scores(meta_orch, pixels_orch)
    auc_table = step4_auc_table(RAW, Z, label_s, district_s)
    step5a_diff_vs_parcel_mean(RAW, Z, label_s, district_s)
    contrast_table = step5b_contrast_vs_pseudo(RAW, label_s, district_s)
    raw_keys = list(RAW.keys())
    verdict = step6_verdict(auc_table, contrast_table, raw_keys)
    step7_descriptive(pixels, gdf_full, tau)
    step8_figures(auc_table, RAW, label_s)

    write_compare_aggregation(verdict)

    header("DONE")
    log(f"Runtime: {time.time() - t_start:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
