#!/usr/bin/env python
"""
12_aggregation_test.py

"Aggregation test" (AEF side), Part 4: distance-then-aggregate vs.
aggregate-then-distance, built on top of src/common/agg_eval.py (shared
numerics; never duplicated here) and src/common/embed_eval.py (never
modified). Mirrors src/tessera/t04_aggregation_test.py (TESSERA); the two
are deliberately NOT cross-imported (same convention t02_validate.py
already uses re. 04_validate_szif.py -- avoids one script's import
touching the other's run_log.txt as a side effect).

AEF GATE (2026-10-09): the zero-pixel parcel [redacted: parcel ID] (vinice) is handled by
src/11_aef_pixel_distances.py --parse (zero_pixel_parcels.csv), which writes
data/processed/agg/aef_pixel_distances.parquet; this script has been run
(results/12_aggregation_test/, 2026-10-09). v2-F9f: the former "has NOT been
run / parquet does not exist yet" note was stale and is removed.

Does NOT modify any existing script or any file in data/ or results/
outside results/12_aggregation_test/. Never deletes anything (no
rm/unlink). RNG seed 42 everywhere. The run log is opened INSIDE main()
only, append mode.

Score grid (orchards only)
---------------------------
"parcel_mean" (existing, from results/04_validate_szif/parcel_scores.csv's
loo_d_2019..loo_d_2023 / d_raw / z_parcel columns; D16: parcel level and
pixel level both use the v2-F3 common orchards) is the
single reference score: no V0/V1 variant.

Every pixel-aggregate score is named "{stat}_{variant}", stat in
{pmean, pmed, p90, exc}, variant in {V0, V1} (8 raw families total), each
computed per year 2019-2024 via agg_eval.aggregate(); its z-version is
named "{stat}_{variant}_z" (2024 only, via agg_eval.z_score()). Design
choice (logged below, not literal in the original spec, since its
cross-product notation does not literally apply to "parcel_mean" x
{V0,V1}): parcel_mean has no V0/V1 split -- it is the single existing
score, with both a raw (d_raw/loo_d_y) and z (z_parcel) version, and
cond. (2) of the decision rule's "contrast" step only applies to raw score
families (pseudo-years are not defined for a z-of-z).

Pixel-based orchard population for a given (variant, year): common orchards
(D16: data/processed/common_population.csv `in_common`, checked against
parcel_scores.csv; eligible districts checked against
data/processed/common_eligible_districts.csv) that (a) have >=1 row in
aef_pixel_distances.parquet
(AEF's own export has no excluded_t02-equivalent flag -- it is not a
TESSERA validity-filtered pipeline) and (b) have n_px >= 5 for that
specific (variant, year) cell (agg_eval.aggregate's own NaN rule). All
four stats (pmean/pmed/p90/exc) share the identical NaN pattern for a
given (variant, year) by construction -- see agg_eval.py's docstring for
why this makes every two-stage bootstrap draw for those four stats at
that (variant, year) automatically identical (bit-for-bit), without
needing to manually thread a shared `TwoStageDraws` object between call
sites.

Output files (results/12_aggregation_test/): AGG_auc.csv,
AGG_pseudo_years.csv, AGG_diff_vs_parcel_mean.csv, AGG_contrast.csv,
AGG_verdict.csv, AGG_descriptive.csv, tau.txt, run_log.txt, figures/.
(COMPARE_aggregation.csv is written by t04_aggregation_test.py, not here.)
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Repo-root-independent import of config.py (identical pattern to
# 01_lpis_national_to_ee.py / 11_aef_pixel_distances.py).
import os
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, str(Path(__file__).resolve().parent))  # src/ for common.*

from config import ALL_YEARS  # noqa: E402
from config import PROCESSED_DIR, RESULTS_DIR  # noqa: E402
from common import agg_eval, population  # noqa: E402
from common.embed_eval import stratified_auc  # noqa: E402

ROOT = Path(PROJECT_ROOT)

# =============================================================================
# CONFIG
# =============================================================================
YEARS = list(ALL_YEARS)
BASELINE_YEARS = YEARS[:-1]           # [2019..2023]
EVENT_YEAR = YEARS[-1]                # 2024
STATS = ["pmean", "pmed", "p90", "exc"]
VARIANTS = ["V0", "V1"]
PRIMARY_SCORE = "pmean_V0"
MIN_PER_CLASS = 20
N_BOOT = 2000
SEED = 42
DPI = 300

ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
DISTRICT_COL = "OKRES_KOD"
ORCHARD_LABEL = "ovocn\u00fd sad"

PIXEL_PARQUET = PROCESSED_DIR / "agg" / "aef_pixel_distances.parquet"
PARCEL_SCORES_CSV = RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
LPIS_GPKG = PROCESSED_DIR / "lpis_filtered_national.gpkg"
R2_STRATIFIED_AUC_CSV = RESULTS_DIR / "05_robustness" / "R2_stratified_auc.csv"
COMMON_POPULATION_CSV = PROCESSED_DIR / "common_population.csv"              # v2-F3 (04), D16
COMMON_DISTRICTS_CSV = PROCESSED_DIR / "common_eligible_districts.csv"       # v2-F3 (04), D16

OUT = RESULTS_DIR / "12_aggregation_test"
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)
# v2-F5 sensitivity (--exclude-east-of-18): the AEF pixel grid is EPSG:32633 for all
# of Czechia (11:167), so parcels with centroid east of 18 degE (UTM zone 34N) are
# dropped and the outputs go to OUT / SENS_SUBDIR. Default runs are unchanged.
EAST_LON_LIMIT = 18.0
SENS_SUBDIR = "sens_excl_east18"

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
# Logging -- opened inside main() ONLY. Append mode.
# =============================================================================
_LOG = None  # file handle; opened inside main() only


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
    header(f"STEP 0 - {agg_eval.DECISION_RULE_LABEL}; verbatim text, logged "
           "before loading any results")
    log(DECISION_RULE)
    log("v2-F4 (D8): conditions (1)-(3) are reported under both readings (point "
        "estimate and two-stage CI lower bound) in AGG_verdict.csv; no binary "
        "verdict is a primary result.")
    header("Methodology notes / design choices not literal in the original "
           "spec text (logged for auditability)")
    log("  - 'parcel_mean' has no V0/V1 split (it is the single existing "
        "scalar score per parcel/year): raw = d_raw/loo_d_Y, "
        "z = z_parcel, both from results/04_validate_szif/parcel_scores.csv.")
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
    log("  - D16 (plan section 1): every AUC/diff/contrast uses the v2-F3 "
        "common orchards (common_population.csv); the pixel-based orchard "
        "population is the common orchards with >=1 row in "
        "aef_pixel_distances.parquet. Pixel rows and the descriptive table "
        "are restricted to common parcels (all classes).")


# =============================================================================
# Step 1 - unit checks, then load everything
# =============================================================================
def step1_unit_checks() -> None:
    header("STEP 1 - Unit checks (agg_eval.run_unit_checks)")
    agg_eval.run_unit_checks(seed=SEED, n_boot=N_BOOT, log=log)
    log("  All three unit checks (a)/(b)/(c) PASSED.")


def step2_reproduction_gate(meta_orch: pd.DataFrame) -> None:
    """AEF reproduction gate: on the common AEF/TESSERA orchards (v2-F3,
    parcel_scores.csv `in_common`; 05 R2 uses the same set),
    embed_eval.stratified_auc of d_raw (2024) and loo_d_2019..loo_d_2023 must equal
    results/05_robustness/R2_stratified_auc.csv exactly (read from the CSV
    at runtime, never hardcoded). STOP on any mismatch. The pixel analysis
    itself uses the same common orchards (D16)."""
    header("STEP 2 - Reproduction gate (AEF; tolerance 1e-6)")
    meta_orch = meta_orch[meta_orch["in_common"]].reset_index(drop=True)  # v2-F3
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()

    r2 = pd.read_csv(R2_STRATIFIED_AUC_CSV)
    for _, row in r2.iterrows():
        col = row["score_used"]
        if col not in meta_orch.columns:
            fail(f"Column {col!r} (from {R2_STRATIFIED_AUC_CSV}) not found "
                 f"in {PARCEL_SCORES_CSV}.")
        ref_auc = float(row["stratified_auc"])
        computed, _lo, _hi, nelig, _share = stratified_auc(
            meta_orch[col].to_numpy(), label, district, MIN_PER_CLASS, N_BOOT, SEED)
        log(f"  {col} ({int(row['year'])}): computed={computed:.6f}  "
            f"reference(R2_stratified_auc.csv)={ref_auc:.6f}")
        assert abs(computed - ref_auc) < 1e-6, (
            f"REPRODUCTION GATE FAILED: {col} stratified AUC {computed} "
            f"!= R2_stratified_auc.csv {ref_auc}")
    log("\n  REPRODUCTION GATE: PASSED (all d_raw / loo_d_Y stratified AUC "
        "values match results/05_robustness/R2_stratified_auc.csv exactly).")


def load_all():
    header("STEP 1 (cont.) - Load pixel parquet, parcel metadata/labels, "
           "existing parcel-mean scores")
    if not PIXEL_PARQUET.exists():
        fail(f"{PIXEL_PARQUET} does not exist -- src/11_aef_pixel_distances.py "
             "--parse has not completed successfully yet (see this "
             "script's module docstring, 'AEF GATE', for the current "
             "blocker). Resolve that first; this script cannot run "
             "without it.")

    gdf = gpd.read_file(LPIS_GPKG)[[ID_COL, CLASS_COL, DISTRICT_COL]]
    log(f"  Loaded {len(gdf):,} parcels from {LPIS_GPKG} "
        f"({ID_COL}, {CLASS_COL}, {DISTRICT_COL}).")

    meta = pd.read_csv(PARCEL_SCORES_CSV)
    need = [ID_COL, CLASS_COL, DISTRICT_COL, "label",
            *[f"loo_d_{y}" for y in BASELINE_YEARS], "d_raw", "z_parcel", "in_common"]
    missing = [c for c in need if c not in meta.columns]
    if missing:
        fail(f"{PARCEL_SCORES_CSV}: missing expected columns {missing}.")
    log(f"  Loaded {PARCEL_SCORES_CSV.name}: {len(meta):,} rows "
        f"(all national parcels), {meta.shape[1]} columns.")

    # D16: v2-F3 common AEF/TESSERA population (plan section 1)
    cp = pd.read_csv(COMMON_POPULATION_CSV)
    common_ids = set(cp.loc[cp["in_common"], ID_COL])
    if common_ids != set(meta.loc[meta["in_common"], ID_COL]):
        fail(f"{COMMON_POPULATION_CSV} in_common set != {PARCEL_SCORES_CSV.name} in_common set.")
    n_all = len(meta)
    meta = meta[meta[ID_COL].isin(common_ids)].reset_index(drop=True)
    log(f"  D16: common population {len(meta):,} of {n_all:,} parcels "
        f"({COMMON_POPULATION_CSV.name}).")
    meta_orch = meta[meta[CLASS_COL] == ORCHARD_LABEL].reset_index(drop=True)
    n_damaged = int(meta_orch["label"].sum())
    log(f"  Common orchards: n={len(meta_orch):,} "
        f"({n_damaged} damaged / {len(meta_orch) - n_damaged} undamaged).")
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    population.assert_same_districts(
        population.eligible_districts(meta_orch["label"].to_numpy(),
                                      meta_orch[DISTRICT_COL].to_numpy(), MIN_PER_CLASS),
        common_codes, "AEF common orchards (12)")
    log(f"  Eligible districts on the common orchards = {COMMON_DISTRICTS_CSV.name} "
        f"({len(common_codes)}): True")

    pixels = pd.read_parquet(PIXEL_PARQUET)
    log(f"  Loaded {PIXEL_PARQUET.name}: {len(pixels):,} pixel rows, "
        f"{pixels[ID_COL].nunique():,} distinct parcels.")
    pixels = pixels.loc[pixels[ID_COL].isin(common_ids)].reset_index(drop=True)   # D16
    log(f"  D16: pixel rows of common parcels: {len(pixels):,} "
        f"({pixels[ID_COL].nunique():,} distinct parcels).")
    need_px = [ID_COL, *[f"d{y}" for y in YEARS], "edge_dist_m"]
    missing = [c for c in need_px if c not in pixels.columns]
    if missing:
        fail(f"{PIXEL_PARQUET}: missing expected columns {missing}.")

    orchard_ids = set(meta_orch[ID_COL])
    pixels_orch = pixels.loc[pixels[ID_COL].isin(orchard_ids)].reset_index(drop=True)
    log(f"  Pixel rows belonging to an orchard: {len(pixels_orch):,} "
        f"({pixels_orch[ID_COL].nunique():,} distinct orchards with >=1 "
        f"valid pixel).")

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
        f"Computed as the 95th percentile of all orchard pixel distances "
        f"(variant V0, i.e. unfiltered by edge_dist_m), pooled over "
        f"baseline years {BASELINE_YEARS} only (no label, no 2024 data).\n",
        encoding="utf-8")

    RAW: dict[str, pd.DataFrame] = {}   # key -> DataFrame(index=ID_DPB, columns=years)
    Z: dict[str, pd.Series] = {}        # key -> Series(index=ID_DPB)

    # --- parcel_mean (existing) ---------------------------------------------
    pm_wide = meta_orch.set_index(ID_COL)[
        [f"loo_d_{y}" for y in BASELINE_YEARS] + ["d_raw"]].copy()
    pm_wide.columns = [*BASELINE_YEARS, EVENT_YEAR]
    RAW["parcel_mean"] = pm_wide
    Z["parcel_mean_z"] = meta_orch.set_index(ID_COL)["z_parcel"]
    log(f"  parcel_mean: raw = loo_d_Y (Y in {BASELINE_YEARS}) + d_raw "
        f"({EVENT_YEAR}); z = z_parcel. n={pm_wide.shape[0]:,} "
        f"(common orchards).")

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
        has_contrast = score in contrasts.index
        zkey = f"{score}_z"
        has_z = zkey in zrows.index
        conds = agg_eval.decision_rule_conditions(   # v2-F4 (D8): both readings
            raw2024.loc[score, "auc"] if has_auc else np.nan,
            raw2024.loc[score, "ci_low_two_stage"] if has_auc else np.nan,
            contrasts.loc[score, "contrast"] if has_contrast else np.nan,
            contrasts.loc[score, "ci_low_two_stage"] if has_contrast else np.nan,
            zrows.loc[zkey, "auc"] if has_z else np.nan,
            zrows.loc[zkey, "ci_low_two_stage"] if has_z else np.nan)
        rows.append(dict(
            score=score, is_primary=(score == PRIMARY_SCORE), **conds,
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
    if len(prim):
        log(f"\n  Decision-rule conditions for the primary score {PRIMARY_SCORE} (AEF; "
            f"secondary, both readings): all_point={bool(prim.iloc[0]['all_point'])}, "
            f"all_ci_low={bool(prim.iloc[0]['all_ci_low'])}")
    else:
        log(f"\n  Primary score {PRIMARY_SCORE} could not be evaluated.")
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
    fig.suptitle("AEF: stratified AUC by year, pixel-aggregate scores vs. "
                 "parcel_mean (2024 = event year, dotted line)")
    fig.tight_layout()
    fig.savefig(FIG / "auc_by_year.png", dpi=DPI)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 6))
    pm_2024 = RAW["parcel_mean"][EVENT_YEAR].reindex(label_s.index)
    px_2024 = (RAW[PRIMARY_SCORE][EVENT_YEAR].reindex(label_s.index)
               if EVENT_YEAR in RAW[PRIMARY_SCORE].columns
               else pd.Series(np.nan, index=label_s.index))
    ok = pm_2024.notna() & px_2024.notna()
    colors = np.where(label_s[ok].to_numpy() == 1, "tab:red", "tab:blue")
    ax.scatter(pm_2024[ok], px_2024[ok], c=colors, alpha=0.5, s=12)
    ax.set_xlabel("parcel_mean d_raw (2024)")
    ax.set_ylabel(f"{PRIMARY_SCORE} (2024)")
    ax.set_title(f"AEF orchards: parcel_mean vs. {PRIMARY_SCORE} (2024)\n"
                 "red = damaged, blue = undamaged")
    fig.tight_layout()
    fig.savefig(FIG / "parcel_mean_vs_pmean_V0_scatter.png", dpi=DPI)
    plt.close(fig)
    log("  Saved figures/auc_by_year.png, "
        "figures/parcel_mean_vs_pmean_V0_scatter.png")


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG, OUT, FIG

    parser = argparse.ArgumentParser(description="AEF aggregation test (pixel level)")
    parser.add_argument("--exclude-east-of-18", action="store_true",
                        help="v2-F5 sensitivity: drop parcels with centroid lon > 18 degE; "
                             f"outputs to results/12_aggregation_test/{SENS_SUBDIR}/")
    args = parser.parse_args()
    if args.exclude_east_of_18:
        OUT = OUT / SENS_SUBDIR
        FIG = OUT / "figures"
        FIG.mkdir(parents=True, exist_ok=True)

    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")
    header(f"12_aggregation_test.py run started "
           f"{dt.datetime.now().isoformat(timespec='seconds')}"
           + (" [v2-F5 sensitivity: --exclude-east-of-18]" if args.exclude_east_of_18 else ""))
    t_start = time.time()

    step0_decision_rule()
    step1_unit_checks()

    gdf_full, meta_orch, pixels, pixels_orch = load_all()
    if args.exclude_east_of_18:
        g = gpd.read_file(LPIS_GPKG)[[ID_COL, "geometry"]]
        lon = g.geometry.centroid.to_crs(4326).x.to_numpy()      # centroid in the gpkg CRS (EPSG:5514)
        east = set(g.loc[lon > EAST_LON_LIMIT, ID_COL])
        n0 = (len(meta_orch), len(pixels), len(pixels_orch))
        meta_orch = meta_orch[~meta_orch[ID_COL].isin(east)].reset_index(drop=True)
        pixels = pixels[~pixels[ID_COL].isin(east)].reset_index(drop=True)
        pixels_orch = pixels_orch[~pixels_orch[ID_COL].isin(east)].reset_index(drop=True)
        gdf_full = gdf_full[~gdf_full[ID_COL].isin(east)].reset_index(drop=True)
        log(f"  v2-F5 sensitivity: {len(east)} parcels with centroid lon > {EAST_LON_LIMIT} dropped; "
            f"orchards {n0[0]} -> {len(meta_orch)}, pixel rows {n0[1]:,} -> {len(pixels):,}, "
            f"orchard pixel rows {n0[2]:,} -> {len(pixels_orch):,}. Reproduction gate skipped "
            f"(population differs from 05's R2).")
        # D16: the sensitivity population is a subset of the common orchards, so its
        # eligible districts must be a subset of the common eligible-district file.
        elig = population.eligible_districts(meta_orch["label"].to_numpy(),
                                             meta_orch[DISTRICT_COL].to_numpy(), MIN_PER_CLASS)
        common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
        extra = sorted(set(elig.tolist()) - set(common_codes.tolist()))
        if extra:
            fail(f"D16: eligible districts {extra} not in {COMMON_DISTRICTS_CSV.name}.")
        log(f"  D16: eligible districts after the east filter: {len(elig)} "
            f"(subset of {COMMON_DISTRICTS_CSV.name}; dropped "
            f"{sorted(set(common_codes.tolist()) - set(elig.tolist()))}).")
    else:
        step2_reproduction_gate(meta_orch)

    label_s = meta_orch.set_index(ID_COL)["label"]
    district_s = meta_orch.set_index(ID_COL)[DISTRICT_COL]
    log(f"\n  Orchard reference population for every AUC/diff/contrast "
        f"below: n={len(label_s):,} orchards "
        f"({int(label_s.sum())} damaged / {int((1 - label_s).sum())} "
        f"undamaged).")

    tau, RAW, Z = step3_build_scores(meta_orch, pixels_orch)
    auc_table = step4_auc_table(RAW, Z, label_s, district_s)
    step5a_diff_vs_parcel_mean(RAW, Z, label_s, district_s)
    contrast_table = step5b_contrast_vs_pseudo(RAW, label_s, district_s)
    raw_keys = list(RAW.keys())
    step6_verdict(auc_table, contrast_table, raw_keys)
    step7_descriptive(pixels, gdf_full, tau)
    step8_figures(auc_table, RAW, label_s)

    header("DONE")
    log(f"Runtime: {time.time() - t_start:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
