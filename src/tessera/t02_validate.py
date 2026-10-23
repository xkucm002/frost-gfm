#!/usr/bin/env python
"""
t02_validate.py

TESSERA validation: parallel to src/04_validate_szif.py (AEF) and
src/07_dose_response.py (dose-response), but for TESSERA embeddings, plus a
three-way comparison against AEF and Sentinel-2 (results/10_s2/S2_auc.csv).

Does NOT modify any script outside src/tessera/ and src/common/, and never
writes to data/raw/ (Step 0's "transient vs. source nodata" recheck reads
the TESSERA zarr store fresh, over the network, straight into memory -- no
file under data/raw/ is touched).

Pipeline
--------
Step 1  - Load data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet
          (2019-2024), results/04_validate_szif/parcel_scores.csv and
          data/processed/frost_dose_parcels.csv; hard-check identical
          18,718-ID_DPB sets across all three; align everything to one
          sorted ID order.
v2-F3: the validity rule lives in src/common/population.py (shared with 04,
which applies it before this script runs); every analysis below uses the
common AEF/TESSERA population = TESSERA-valid AND parcel_scores.csv
`in_common` (the two must agree).
Step 0  - TESSERA validity filter (run right after Step 1's load, before any
          score/analysis): per-year NaN / n_pixels_weighted<1 report (with
          class, district, TESSERA tile); a fresh in-memory re-read of the
          affected tile-years (transient- vs. source-nodata check); the
          6-year validity rule; excluded_parcels.csv. Every analysis below
          uses valid parcels only.
Scores  - loo_d_y (y in 2019-2023), d_raw (2024 vs. 2019-2023 centroid),
          z_parcel, d_excess -- each under cosine (primary) and Euclidean
          (secondary) distance; d_mahal (Ledoit-Wolf-whitened, computed once
          -- it is inherently defined on raw difference vectors and has no
          separate cosine/Euclidean variant). tessera_parcel_scores.csv.
Shared  - src/common/embed_eval.stratified_auc (new function, added by this
          change; every other function in that module is untouched).
A   - T_auc.csv       -- orchards, stratified (primary) + pooled AUC, every
                         score x metric.
B   - T_pseudo_years.csv -- orchards, stratified AUC of label vs. loo_d_y /
                         d_raw, cosine.
C   - T_year_level.csv -- descriptive median/IQR of loo_d_y / d_raw per
                         class, cosine.
D   - T_dose_response.csv -- mixedlm dose-response, per class x year,
                         exactly as 07_dose_response.py's D1 (M0, M1), cosine.
E   - COMPARE_models.csv -- AEF vs. TESSERA (both metrics) vs. Sentinel-2
                         (read-only copy from results/10_s2/S2_auc.csv).
Figures - compare_stratified_auc.png, year_level_aef_vs_tessera.png.

Everything printed is also written to results/tessera/t02_validate/run_log.txt.
Methodology is fixed by the task spec; nothing here is tuned on the labels.
Any failed hard check aborts the run with a message (STOP-and-report).

Reuse note (why helper functions are copied, not imported, from 04/07/10)
--------------------------------------------------------------------------
v2-F0 (2026-10-23): no script opens its run log at import any more; this note
describes the v1 code and the copies are kept unchanged.
src/04_validate_szif.py, src/07_dose_response.py and src/10_s2_validate.py
all open their own results/*/run_log.txt at MODULE IMPORT time. Importing
any of them from here would touch (04/07: truncate; nothing in 10 is
reused anyway) their run logs as an import side effect. So the small set of
needed helpers (make_weights/weighted_auc/auc_point/boot_aucs/ci95 already
live in src/common/embed_eval.py -- imported from there, not copied again;
the mixedlm fit/degeneracy/AIC helpers from 07_dose_response.py's D1 are
copied verbatim below, exactly as 10_s2_validate.py already does for its own
dose-response step). Neither 04, 07 nor 10 is imported, executed, or edited
by this script.
"""
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from scipy.stats import chi2
from sklearn.covariance import LedoitWolf
import statsmodels.formula.api as smf

# src/ on sys.path so sibling packages (common, tessera) import cleanly
# regardless of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tessera import extract_lib  # noqa: E402
from common import population  # noqa: E402  (v2-F3)
from tessera.config_tessera import frost_config  # noqa: E402  (config.py paths)
from tessera.config_tessera import (  # noqa: E402
    ROOT,
    RAW_DIR,
    RESULTS_DIR,
    LPIS_GPKG,
    ID_COL,
    CLASS_COL,
    DISTRICT_COL,
    ORCHARD_LABEL,
    EMB_COLS,
    EMB_DIM,
    YEARS,
    NATIONAL_PARCEL_COUNT,
    DATASET_VERSION,
    DATASET_VARIANT,
)
from common.embed_eval import (  # noqa: E402
    cosine_distance,
    f10_scores,
    l2_normalise,
    make_weights,
    weighted_auc,
    auc_point,
    boot_aucs,
    ci95,
    stratified_auc,
)

# =============================================================================
# CONFIG
# =============================================================================
CONFIG = dict(
    tessera_dir=RAW_DIR,
    parcel_scores_csv=frost_config.RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv",
    frost_dose_csv=frost_config.PROCESSED_DIR / "frost_dose_parcels.csv",
    s2_auc_csv=frost_config.RESULTS_DIR / "10_s2" / "S2_auc.csv",
    out_dir=RESULTS_DIR / "t02_validate",
    id_col=ID_COL,
    class_col=CLASS_COL,
    district_col=DISTRICT_COL,
    orchard=ORCHARD_LABEL,
    years=list(YEARS),
    baseline_years=list(YEARS[:-1]),
    event_year=YEARS[-1],
    classes=["vinice", "ovocn\u00fd sad", "chmelnice"],
    expected_n_parcels=NATIONAL_PARCEL_COUNT,
    min_class_n_eligible=20,
    n_boot=2000,
    seed=42,
    dpi=300,
    parcel_buffer_m=extract_lib.PARCEL_BUFFER_M,
    max_retries=4,
    base_backoff_s=2.0,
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


def log_df(df):
    log(df.to_string(index=False))


# =============================================================================
# Step 1 - load + structural checks + alignment
# =============================================================================
def load_and_align():
    cfg = CONFIG
    idc = cfg["id_col"]

    header("STEP 1 - Load TESSERA / AEF parcel_scores / frost_dose_parcels; "
           "hard-check identical ID sets; align to one sorted ID order")

    # --- TESSERA, per year, raw (unaligned) ---------------------------------
    tessera_raw = {}
    for y in cfg["years"]:
        p = cfg["tessera_dir"] / f"tessera_{y}.parquet"
        if not p.exists():
            fail(f"Missing {p}.")
        df = pd.read_parquet(p)
        need = [idc, "n_pixels_weighted", *EMB_COLS]
        missing = [c for c in need if c not in df.columns]
        if missing:
            fail(f"{p}: missing expected columns {missing}.")
        if len(df) != cfg["expected_n_parcels"]:
            fail(f"{p}: {len(df)} rows, expected {cfg['expected_n_parcels']}.")
        if not df[idc].is_unique:
            fail(f"{p}: {idc} is not unique ({df[idc].duplicated().sum()} dups).")
        tessera_raw[y] = df
        log(f"  tessera_{y}.parquet: {len(df):,} rows, {idc} unique")

    # --- AEF parcel_scores.csv ----------------------------------------------
    aef = pd.read_csv(cfg["parcel_scores_csv"])
    need_aef = [idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "stable",
                "label", "d_raw", "z_parcel", "d_excess", "d_mahal", "tessera_valid", "in_common",
                "d_event_m", "z_m", "d_excess_m"]
    missing = [c for c in need_aef if c not in aef.columns]
    if missing:
        fail(f"{cfg['parcel_scores_csv']}: missing expected columns {missing}.")
    if not aef[idc].is_unique:
        fail(f"{cfg['parcel_scores_csv']}: {idc} not unique.")
    if len(aef) != cfg["expected_n_parcels"]:
        fail(f"{cfg['parcel_scores_csv']}: {len(aef)} rows, expected "
             f"{cfg['expected_n_parcels']}.")
    log(f"  parcel_scores.csv: {len(aef):,} rows, {idc} unique")

    # --- frost_dose_parcels.csv ----------------------------------------------
    fd = pd.read_csv(cfg["frost_dose_csv"])
    need_fd = [idc, "year", "tmi_fdd", "gdd"]
    missing = [c for c in need_fd if c not in fd.columns]
    if missing:
        fail(f"{cfg['frost_dose_csv']}: missing expected columns {missing}.")
    years_found = sorted(fd["year"].unique().tolist())
    if years_found != cfg["years"]:
        fail(f"{cfg['frost_dose_csv']}: years = {years_found}, expected {cfg['years']}.")
    rows_per_parcel = fd.groupby(idc).size()
    bad = rows_per_parcel[rows_per_parcel != len(cfg["years"])]
    if len(bad):
        fail(f"{cfg['frost_dose_csv']}: {len(bad)} parcel(s) without exactly "
             f"{len(cfg['years'])} year-rows.")
    n_fd_parcels = fd[idc].nunique()
    if n_fd_parcels != cfg["expected_n_parcels"]:
        fail(f"{cfg['frost_dose_csv']}: {n_fd_parcels} unique {idc}, expected "
             f"{cfg['expected_n_parcels']}.")
    log(f"  frost_dose_parcels.csv: {len(fd):,} rows, {n_fd_parcels:,} unique "
        f"{idc}, {len(cfg['years'])} years/parcel")

    # --- identical ID sets across all three, exactly 18,718 -----------------
    id_sets = {"tessera_" + str(y): set(tessera_raw[y][idc]) for y in cfg["years"]}
    id_sets["parcel_scores.csv"] = set(aef[idc])
    id_sets["frost_dose_parcels.csv"] = set(fd[idc])
    ref_name = "tessera_" + str(cfg["years"][0])
    ref_set = id_sets[ref_name]
    for name, s in id_sets.items():
        if s != ref_set:
            fail(f"{idc} set of {name!r} differs from {ref_name!r} "
                 f"(only in {name}: {len(s - ref_set)}, only in {ref_name}: "
                 f"{len(ref_set - s)}).")
    if len(ref_set) != cfg["expected_n_parcels"]:
        fail(f"Common {idc} set has {len(ref_set)} ids, expected "
             f"{cfg['expected_n_parcels']}.")
    log(f"  {idc} set identical across all {len(id_sets)} inputs: True "
        f"(n = {len(ref_set):,})")

    ids = np.array(sorted(ref_set))

    # --- align TESSERA embeddings + n_pixels_weighted to `ids` order --------
    E_all, npw_all = {}, {}
    for y in cfg["years"]:
        df = tessera_raw[y]
        order = pd.Index(df[idc]).get_indexer(ids)
        assert (order >= 0).all()
        E_all[y] = df[EMB_COLS].to_numpy(dtype=np.float64)[order]
        npw_all[y] = df["n_pixels_weighted"].to_numpy(dtype=np.float64)[order]
    log(f"  Aligned all {len(cfg['years'])} TESSERA years to the common sorted "
        f"{idc} order (n = {len(ids):,}, dim = {EMB_DIM}).")

    # --- align AEF parcel_scores.csv to `ids` order --------------------------
    order = pd.Index(aef[idc]).get_indexer(ids)
    assert (order >= 0).all()
    meta_all = aef.iloc[order].reset_index(drop=True)
    assert (meta_all[idc].to_numpy() == ids).all()

    # --- class counts sanity (same convention as 04/07/10) -------------------
    cc = meta_all["KULTURANAZ"].value_counts().to_dict()
    log(f"  Class counts (parcel_scores.csv, n={len(ids):,}): {cc}")
    if set(cc) != set(cfg["classes"]):
        fail(f"KULTURANAZ values {set(cc)} != expected {set(cfg['classes'])}.")

    return ids, E_all, npw_all, meta_all, fd


# =============================================================================
# Step 0a - per-year NaN / low-coverage report (class, district, tile)
# =============================================================================
def step0a_flag_report(ids, E_all, npw_all, meta_all):
    cfg = CONFIG
    idc = cfg["id_col"]
    header("STEP 0 - TESSERA validity filter")
    header("STEP 0a - Per-year parcels with NaN embedding or "
           "n_pixels_weighted < 1 (raw TESSERA, before any filtering)")

    gdf = gpd.read_file(LPIS_GPKG)
    if len(gdf) != cfg["expected_n_parcels"]:
        log(f"  WARNING: {LPIS_GPKG} has {len(gdf):,} rows, expected "
            f"{cfg['expected_n_parcels']:,}.")
    gdf_tiled, groups = extract_lib.group_parcels_by_tile(gdf)
    tile_lookup = gdf_tiled.set_index(idc)[["tile_lon", "tile_lat"]]
    missing_tile = set(ids) - set(tile_lookup.index)
    if missing_tile:
        fail(f"{len(missing_tile)} parcel(s) of the common ID set have no "
             f"TESSERA tile assignment (not found in {LPIS_GPKG}).")
    log(f"  Tile assignment resolved for all {len(ids):,} parcels via "
        f"extract_lib.group_parcels_by_tile ({LPIS_GPKG}).")

    meta_tiled = meta_all[[idc, "KULTURANAZ", "OKRES_KOD"]].merge(
        tile_lookup, left_on=idc, right_index=True, how="left")

    flag_frames = []
    affected_by_tile_year = {}   # (year, tile_lon, tile_lat) -> list of dict
    for y in cfg["years"]:
        nan_mask = np.isnan(E_all[y]).any(axis=1)
        low_mask = npw_all[y] < 1.0
        flag_mask = nan_mask | low_mask
        n_flag = int(flag_mask.sum())
        log(f"\n  Year {y}: {n_flag} parcel(s) flagged "
            f"(NaN embedding: {int(nan_mask.sum())}, "
            f"n_pixels_weighted<1: {int(low_mask.sum())})")
        if n_flag == 0:
            continue
        sub = meta_tiled.loc[flag_mask, [idc, "KULTURANAZ", "OKRES_KOD",
                                          "tile_lon", "tile_lat"]].copy()
        sub.insert(1, "year", y)
        sub["n_pixels_weighted"] = npw_all[y][flag_mask]
        sub["has_nan"] = nan_mask[flag_mask]
        log_df(sub)
        flag_frames.append(sub)
        for _, r in sub.iterrows():
            key = (y, float(r["tile_lon"]), float(r["tile_lat"]))
            affected_by_tile_year.setdefault(key, []).append(dict(
                ID_DPB=int(r[idc]),
                old_npw=float(r["n_pixels_weighted"]),
                old_nan=bool(r["has_nan"]),
            ))

    flags_all = (pd.concat(flag_frames, ignore_index=True) if flag_frames
                 else pd.DataFrame(columns=[idc, "year", "KULTURANAZ", "OKRES_KOD",
                                             "tile_lon", "tile_lat",
                                             "n_pixels_weighted", "has_nan"]))
    flags_all.to_csv(OUT / "step0_flagged_raw.csv", index=False)
    log(f"\n  Saved step0_flagged_raw.csv ({len(flags_all)} rows across "
        f"{len(affected_by_tile_year)} distinct tile-year(s))")
    return gdf_tiled, groups, affected_by_tile_year


# =============================================================================
# Step 0b - transient- vs. source-nodata: fresh in-memory re-read
# =============================================================================
def step0b_transient_recheck(groups, affected_by_tile_year):
    cfg = CONFIG
    idc = cfg["id_col"]
    header("STEP 0b - Transient vs. source nodata: fresh in-memory re-read "
           "of the affected tile-years (data/raw/ is never written to)")

    if not affected_by_tile_year:
        log("  No affected tile-years -- nothing to re-read.")
        return pd.DataFrame()

    tile_years = sorted(affected_by_tile_year.keys())
    log(f"  Affected tile-years to re-read fresh over the network "
        f"(NOT cached, NOT written to disk): {tile_years}")

    from geotessera.registry import zarr_store_url
    from geotessera.store import GeoTesseraZarr

    url = zarr_store_url(DATASET_VERSION.lstrip("v"), DATASET_VARIANT)
    gt, last_exc = None, None
    for attempt in range(cfg["max_retries"] + 1):
        try:
            log(f"  Opening TESSERA store: {url}"
                + (f" (retry {attempt}/{cfg['max_retries']})" if attempt else ""))
            gt = GeoTesseraZarr(url)
            break
        except Exception as e:
            last_exc = e
            if attempt < cfg["max_retries"]:
                backoff = cfg["base_backoff_s"] * (2 ** attempt)
                log(f"    open failed: {e}; retrying in {backoff:.1f}s")
                time.sleep(backoff)
    if gt is None:
        fail(f"Step 0b: could not open the TESSERA store after "
             f"{cfg['max_retries']} retries: {last_exc}")

    wkt_cache = {}
    rows = []
    any_disappeared = False
    for (year, tlon, tlat) in tile_years:
        grp = groups.get_group((tlon, tlat))
        df, last_exc = None, None
        for attempt in range(cfg["max_retries"] + 1):
            try:
                df, _timing = extract_lib.extract_tile_year(
                    gt, tlon, tlat, grp, year, wkt_cache,
                    buffer_m=cfg["parcel_buffer_m"])
                break
            except Exception as e:
                last_exc = e
                if attempt < cfg["max_retries"]:
                    backoff = cfg["base_backoff_s"] * (2 ** attempt)
                    log(f"    tile_year={year}_{extract_lib.tile_key(tlon, tlat)} "
                        f"attempt {attempt + 1} failed: {e}; retrying in "
                        f"{backoff:.1f}s")
                    time.sleep(backoff)
        if df is None:
            fail(f"Step 0b: could not re-extract tile_year="
                 f"{year}_{extract_lib.tile_key(tlon, tlat)}: {last_exc}")

        df = df.set_index(idc)
        for rec in affected_by_tile_year[(year, tlon, tlat)]:
            pid = rec["ID_DPB"]
            new_npw = float(df.loc[pid, "n_pixels_weighted"])
            new_nan = bool(np.isnan(df.loc[pid, EMB_COLS].to_numpy(dtype=float)).any())
            persists = new_nan or (new_npw < 1.0)
            if not persists:
                any_disappeared = True
            rows.append(dict(
                year=year, ID_DPB=pid, tile=extract_lib.tile_key(tlon, tlat),
                old_n_pixels_weighted=rec["old_npw"], old_has_nan=rec["old_nan"],
                new_n_pixels_weighted=new_npw, new_has_nan=new_nan,
                persists=persists,
            ))
        log(f"  Re-read tile_year={year}_{extract_lib.tile_key(tlon, tlat)}: "
            f"{len(grp)} parcel(s) in tile, "
            f"{len(affected_by_tile_year[(year, tlon, tlat)])} flagged parcel(s) checked")

    rc = pd.DataFrame(rows)
    rc.to_csv(OUT / "step0_transient_recheck.csv", index=False)
    log(f"\n  Saved step0_transient_recheck.csv ({len(rc)} rows)")
    log_df(rc)
    if any_disappeared:
        fail("Step 0b: NaN / low n_pixels_weighted DISAPPEARED on a fresh "
             "in-memory re-read for at least one affected parcel-year -- this "
             "looks like a TRANSIENT read error, not genuine source nodata. "
             "STOPPING per spec; see step0_transient_recheck.csv.")
    log("\n  RESULT: every affected parcel-year still shows NaN / low "
        "coverage on a fresh in-memory re-read -> confirmed SOURCE nodata "
        "(not a transient read error).")
    return rc


# =============================================================================
# Step 0c - 6-year validity rule, exclusion report, L2-norm before/after
# =============================================================================
def step0c_validity_filter(ids, E_all, npw_all, meta_all):
    cfg = CONFIG
    idc = cfg["id_col"]
    years = cfg["years"]
    header("STEP 0c - 6-year validity rule")
    log("  Rule: a parcel is VALID only if, in ALL six years, it has no NaN "
        "embedding AND n_pixels_weighted >= 0.5 x its own median "
        "n_pixels_weighted across the six years.")

    npw_mat = np.column_stack([npw_all[y] for y in years])          # (n, 6)
    nan_mat = np.column_stack([np.isnan(E_all[y]).any(axis=1) for y in years])
    valid_mask, low_mat, median_npw = population.tessera_validity(npw_mat, nan_mat)  # v2-F3
    invalid_mask = ~valid_mask
    if not np.array_equal(valid_mask, meta_all["tessera_valid"].to_numpy(dtype=bool)):
        fail("v2-F3: validity mask differs from parcel_scores.csv `tessera_valid` (04).")
    log("  v2-F3: validity mask identical to parcel_scores.csv `tessera_valid`: True")

    log(f"\n  L2-norm range per year, BEFORE the filter (n = {len(ids):,}):")
    for y in years:
        nr = np.linalg.norm(E_all[y], axis=1)
        log(f"    {y}: min={nr.min():.6f}  median={np.median(nr):.6f}  "
            f"max={nr.max():.6f}")

    n_excluded = int(invalid_mask.sum())
    log(f"\n  Excluded parcels: {n_excluded} / {len(ids):,} "
        f"({n_excluded / len(ids):.4%})")
    log("  Excluded parcels per class:")
    excl_by_class = meta_all.loc[invalid_mask, "KULTURANAZ"].value_counts()
    total_by_class = meta_all["KULTURANAZ"].value_counts()
    for cls in cfg["classes"]:
        n_e = int(excl_by_class.get(cls, 0))
        n_t = int(total_by_class.get(cls, 0))
        log(f"    {cls}: {n_e} / {n_t} excluded ({n_e / n_t:.4%})")

    log(f"\n  L2-norm range per year, AFTER the filter "
        f"(n = {int(valid_mask.sum()):,}):")
    for y in years:
        nr = np.linalg.norm(E_all[y][valid_mask], axis=1)
        log(f"    {y}: min={nr.min():.6f}  median={np.median(nr):.6f}  "
            f"max={nr.max():.6f}")

    excl_rows = []
    for i in np.flatnonzero(invalid_mask):
        yrs_nan = [str(y) for y, bad in zip(years, nan_mat[i]) if bad]
        yrs_low = [str(y) for y, bad in zip(years, low_mat[i]) if bad]
        excl_rows.append(dict(
            ID_DPB=int(ids[i]), KULTURANAZ=meta_all.loc[i, "KULTURANAZ"],
            OKRES_KOD=int(meta_all.loc[i, "OKRES_KOD"]),
            median_n_pixels_weighted=float(median_npw[i]),
            years_with_nan=",".join(yrs_nan), years_with_low_npw=",".join(yrs_low),
        ))
    excl_df = pd.DataFrame(excl_rows)
    excl_df.to_csv(OUT / "excluded_parcels.csv", index=False)
    log(f"\n  Saved excluded_parcels.csv ({len(excl_df)} rows)")
    if len(excl_df):
        log_df(excl_df)

    n_valid = int(valid_mask.sum())
    log(f"\n  Valid parcels carried forward into every analysis below: "
        f"{n_valid:,} / {len(ids):,}")
    return valid_mask


# =============================================================================
# TESSERA scores: loo_d_y, d_raw, z_parcel, d_excess (cosine + Euclidean),
# d_mahal (once)
# =============================================================================
def euclidean_distance(a, b):
    """Row-wise Euclidean distance ||a - b||_2."""
    return np.linalg.norm(a - b, axis=1)


DIST_FNS = {"cosine": cosine_distance, "euclidean": euclidean_distance}


def compute_deltas(E, base, ev):
    """Baseline leave-one-out change vectors and the event-year change
    vector, metric-independent (plain embedding differences)."""
    Eb = np.stack([E[y] for y in base])                 # (5, n, dim)
    sum5 = Eb.sum(axis=0)
    centroid5 = sum5 / len(base)                         # not renormalised
    cen_m, delta_b = {}, {}
    for i, y in enumerate(base):
        cen_m[y] = (sum5 - Eb[i]) / (len(base) - 1)
        delta_b[y] = Eb[i] - cen_m[y]
    delta_ev = E[ev] - centroid5
    return Eb, centroid5, cen_m, delta_b, delta_ev


def metric_scores(Eb, centroid5, cen_m, base, E_ev, dist_fn):
    """loo_d_y / d_raw / z_parcel / d_excess under one distance function, plus
    the v2-F1 matched scores m_d_y = dist(e_2024, c_-y), d_event_m = mean_y m_d_y,
    z_m and d_excess_m (same reference years as loo_d_y = p_y)."""
    loo_d = {y: dist_fn(Eb[i], cen_m[y]) for i, y in enumerate(base)}
    m_d = {y: dist_fn(E_ev, cen_m[y]) for y in base}
    d_raw = dist_fn(E_ev, centroid5)
    LOO = np.column_stack([loo_d[y] for y in base])
    loo_mean, loo_sd = LOO.mean(axis=1), LOO.std(axis=1, ddof=1)
    sd0 = loo_sd == 0
    z_parcel = np.full(len(d_raw), np.nan)
    z_parcel[~sd0] = (d_raw[~sd0] - loo_mean[~sd0]) / loo_sd[~sd0]
    d_excess = d_raw - loo_mean
    d_event_m = np.column_stack([m_d[y] for y in base]).mean(axis=1)
    z_m = np.full(len(d_raw), np.nan)
    z_m[~sd0] = (d_event_m[~sd0] - loo_mean[~sd0]) / loo_sd[~sd0]
    d_excess_m = d_event_m - loo_mean
    matched = dict(m_d=m_d, d_event_m=d_event_m, z_m=z_m, d_excess_m=d_excess_m)
    return loo_d, d_raw, z_parcel, d_excess, sd0, matched


def compute_tessera_scores(E, meta, base, ev):
    """Compute loo_d/d_raw/z_parcel/d_excess under both metrics plus the
    single (metric-independent) d_mahal. Returns a dict with everything
    needed by the Analyses below, plus the LedoitWolf shrinkage for the
    run log."""
    cfg = CONFIG
    header("SCORES - loo_d_y, d_raw, z_parcel, d_excess (cosine + Euclidean); "
           "d_mahal (once)")
    # v2-F8: Euclidean scores and d_mahal use L2-normalised parcel vectors (TESSERA
    # norms 4.45-28.61); cosine scores use the raw vectors.
    En = {y: l2_normalise(E[y]) for y in E}
    log("  v2-F8: Euclidean scores and d_mahal on L2-normalised parcel vectors; cosine on raw")
    parts = {"cosine": compute_deltas(E, base, ev), "euclidean": compute_deltas(En, base, ev)}
    ev_vec = {"cosine": E[ev], "euclidean": En[ev]}
    _Ebn, _c5n, _cmn, delta_b, delta_ev = parts["euclidean"]

    by_metric = {}
    for metric, dist_fn in DIST_FNS.items():
        Eb, centroid5, cen_m, _db, _de = parts[metric]
        loo_d, d_raw, z_parcel, d_excess, sd0, matched = metric_scores(
            Eb, centroid5, cen_m, base, ev_vec[metric], dist_fn)
        log(f"  [{metric}] parcels with sd(loo_d) == 0 (z_parcel -> NaN): "
            f"{int(sd0.sum())}")
        if not (d_raw > 0).all():
            fail(f"[{metric}] d_raw <= 0 for some valid parcel; "
                 "log(d_raw) would be undefined downstream (Analysis D).")
        by_metric[metric] = dict(loo_d=loo_d, d_raw=d_raw, z_parcel=z_parcel,
                                  d_excess=d_excess, sd0=sd0, **matched)

    is_orch = (meta["KULTURANAZ"] == cfg["orchard"]).to_numpy()
    X = np.vstack([delta_b[y][is_orch] for y in base])
    log(f"\n  Ledoit-Wolf fit on pooled valid-orchard baseline change vectors: "
        f"{X.shape[0]:,} x {X.shape[1]} ({int(is_orch.sum()):,} valid orchards x "
        f"{len(base)} years); labels not used")
    lw = LedoitWolf().fit(X)
    log(f"  LedoitWolf shrinkage = {lw.shrinkage_:.6f}")
    dc = delta_ev - lw.location_
    d_mahal = np.sqrt(np.einsum("ij,jk,ik->i", dc, lw.precision_, dc))
    if not np.isfinite(d_mahal).all():
        fail("Non-finite d_mahal.")
    by_metric["d_mahal"] = d_mahal
    by_metric["lw_shrinkage"] = float(lw.shrinkage_)
    # v2-F10: fd_Y, placebo-2023 and excl-2021 matched scores, cosine on raw vectors
    by_metric["f10_cosine"] = f10_scores(E, cosine_distance)
    log("  v2-F10: fd_Y, plc_* (event 2023) and x21_* (no 2021) cosine scores computed")
    return by_metric


def save_tessera_parcel_scores(ids, meta, scores, base, ev):
    cfg = CONFIG
    idc = cfg["id_col"]
    sc = meta[[idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "stable",
               "label"]].copy()
    for metric in ("cosine", "euclidean"):
        s = scores[metric]
        for y in base:
            sc[f"loo_d_{y}_{metric}"] = s["loo_d"][y]
        sc[f"d_raw_{metric}"] = s["d_raw"]
        sc[f"z_parcel_{metric}"] = s["z_parcel"]
        sc[f"d_excess_{metric}"] = s["d_excess"]
        for y in base:                                       # v2-F1
            sc[f"m_d_{y}_{metric}"] = s["m_d"][y]
        sc[f"d_event_m_{metric}"] = s["d_event_m"]
        sc[f"z_m_{metric}"] = s["z_m"]
        sc[f"d_excess_m_{metric}"] = s["d_excess_m"]
    sc["d_mahal"] = scores["d_mahal"]
    for k, v in scores["f10_cosine"].items():                # v2-F10
        sc[f"{k}_cosine"] = v
    sc.to_csv(OUT / "tessera_parcel_scores.csv", index=False)
    log(f"\n  Saved tessera_parcel_scores.csv ({len(sc):,} rows, "
        f"{sc.shape[1]} columns)")
    return sc


# =============================================================================
# Analysis A - orchards, stratified (primary) + pooled AUC, every score x metric
# =============================================================================
def analysis_a(meta, scores):
    cfg = CONFIG
    header("ANALYSIS A - Orchards: stratified (PRIMARY) + pooled AUC, "
           "every score x metric")
    is_orch = (meta["KULTURANAZ"] == cfg["orchard"]).to_numpy()
    label = meta.loc[is_orch, "label"].to_numpy()
    district = meta.loc[is_orch, "OKRES_KOD"].to_numpy()
    nd, nu = int(label.sum()), int((1 - label).sum())
    log(f"  Orchards: n={int(is_orch.sum()):,} ({nd} damaged, {nu} undamaged); "
        f"districts={pd.Series(district).nunique()}")
    common_csv = frost_config.PROCESSED_DIR / "common_eligible_districts.csv"   # v2-F3 (04)
    population.assert_same_districts(
        population.eligible_districts(label, district, cfg["min_class_n_eligible"]),
        pd.read_csv(common_csv)["OKRES_KOD"].to_numpy(), "TESSERA common orchards (t02)")
    log(f"  v2-F3: eligible districts equal {common_csv.name}: True")

    score_specs = []
    for metric in ("cosine", "euclidean"):
        s = scores[metric]
        for name in ("d_event_m", "z_m", "d_excess_m", "d_raw", "z_parcel", "d_excess"):  # v2-F1
            score_specs.append((name, metric, s[name][is_orch]))
    score_specs.append(("d_mahal", "mahalanobis", scores["d_mahal"][is_orch]))

    rows = []
    codes = pd.factorize(district)[0]
    n_districts_total = int(codes.max()) + 1
    W = make_weights(codes, cfg["n_boot"], cfg["seed"])
    for name, metric, arr in score_specs:
        if np.isnan(arr).any():
            fail(f"NaN in orchard score {name} ({metric}): "
                 f"{int(np.isnan(arr).sum())} parcel(s).")
        auc_s, lo_s, hi_s, nelig, share = stratified_auc(
            arr, label, district, cfg["min_class_n_eligible"], cfg["n_boot"], cfg["seed"])
        auc_p = auc_point(arr, label)
        lo_p, hi_p = ci95(boot_aucs(arr, label, W))
        rows.append(dict(
            score=name, metric=metric, n_damaged=nd, n_undamaged=nu,
            n_districts_total=n_districts_total,
            auc_stratified=auc_s, ci_low_stratified=lo_s, ci_high_stratified=hi_s,
            n_eligible_districts=nelig, share_covered_eligible=share,
            auc_pooled=auc_p, ci_low_pooled=lo_p, ci_high_pooled=hi_p,
        ))
    T_auc = pd.DataFrame(rows)
    T_auc.to_csv(OUT / "T_auc.csv", index=False)
    log(f"\n  Saved T_auc.csv ({len(T_auc)} rows)")
    log_df(T_auc)
    return T_auc


# =============================================================================
# Analysis B - pseudo-years, cosine, orchards
# =============================================================================
def analysis_b(meta, scores, base, ev):
    cfg = CONFIG
    header("ANALYSIS B - Orchards: stratified AUC, label vs. loo_d_y "
           "(y in baseline) and d_raw (2024), cosine")
    is_orch = (meta["KULTURANAZ"] == cfg["orchard"]).to_numpy()
    label = meta.loc[is_orch, "label"].to_numpy()
    district = meta.loc[is_orch, "OKRES_KOD"].to_numpy()
    s = scores["cosine"]

    rows = []
    for y in base:
        arr = s["loo_d"][y][is_orch]
        auc_s, lo, hi, nelig, share = stratified_auc(
            arr, label, district, cfg["min_class_n_eligible"], cfg["n_boot"], cfg["seed"])
        rows.append(dict(year=y, score_used=f"loo_d_{y}", auc_stratified=auc_s,
                          ci_low=lo, ci_high=hi, n_eligible_districts=nelig,
                          share_covered_eligible=share))
    arr = s["d_raw"][is_orch]
    auc_s, lo, hi, nelig, share = stratified_auc(
        arr, label, district, cfg["min_class_n_eligible"], cfg["n_boot"], cfg["seed"])
    rows.append(dict(year=ev, score_used="d_raw", auc_stratified=auc_s,
                      ci_low=lo, ci_high=hi, n_eligible_districts=nelig,
                      share_covered_eligible=share))

    T_pseudo = pd.DataFrame(rows)
    T_pseudo.to_csv(OUT / "T_pseudo_years.csv", index=False)
    log(f"\n  Saved T_pseudo_years.csv ({len(T_pseudo)} rows)")
    log_df(T_pseudo)
    return T_pseudo


# =============================================================================
# Analysis C - year-level descriptive pattern per class, cosine
# =============================================================================
def analysis_c(meta, scores, base, ev):
    cfg = CONFIG
    header("ANALYSIS C - Descriptive year-level pattern per class "
           "(median/IQR of loo_d_y, d_raw; cosine; no tests)")
    s = scores["cosine"]
    rows = []
    for cls in cfg["classes"]:
        m = (meta["KULTURANAZ"] == cls).to_numpy()
        n = int(m.sum())
        for y in base:
            v = s["loo_d"][y][m]
            q1, med, q3 = np.percentile(v, [25, 50, 75])
            rows.append(dict(KULTURANAZ=cls, year=y, variable="loo_d", n=n,
                              median=med, q25=q1, q75=q3, iqr=q3 - q1))
        v = s["d_raw"][m]
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        rows.append(dict(KULTURANAZ=cls, year=ev, variable="d_raw", n=n,
                          median=med, q25=q1, q75=q3, iqr=q3 - q1))
    T_year = pd.DataFrame(rows)
    T_year.to_csv(OUT / "T_year_level.csv", index=False)
    log(f"\n  Saved T_year_level.csv ({len(T_year)} rows)")
    log_df(T_year)
    return T_year


# =============================================================================
# Analysis D - dose-response, exactly 07_dose_response.py's D1, cosine
# (helpers copied verbatim from 07_dose_response.py; see module docstring)
# =============================================================================
def _is_degenerate(res):
    """See 07_dose_response.py's `_is_degenerate`: flags the statsmodels
    MixedLM boundary pathology (random-effects variance collapses to 0,
    llf blows up to +/-inf, NaN standard errors) -- not a usable MLE."""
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
            f"convergence warnings={len(conv_warn)}): retrying once with "
            f"method='lbfgs'")
        res2, w2 = _fit(method="lbfgs")
        for x in w2:
            _showwarning(x.message, x.category, x.filename, x.lineno)
        if not res2.converged:
            log(f"  [{label}] !!! STILL not converged after lbfgs retry.")
        if _is_degenerate(res2):
            degenerate_rejected = True
            log(f"  [{label}] !!! lbfgs retry produced a DEGENERATE fit "
                f"(llf={res2.llf}) -- REJECTED. Keeping the pre-retry fit "
                f"(llf={res.llf:.4f}, converged={res.converged}) instead; "
                f"flagged unreliable (degenerate_retry_rejected=True).")
        else:
            res = res2
    return res, retried, degenerate_rejected


def model_aic(res):
    aic = res.aic
    if np.isfinite(aic):
        return aic, False
    k = len(res.fe_params) + len(res.cov_re) + 1
    return -2.0 * res.llf + 2.0 * k, True


def analysis_d(meta, scores, fd, base, ev):
    cfg = CONFIG
    idc = cfg["id_col"]
    header("ANALYSIS D - Dose-response (exactly 07_dose_response.py's D1): "
           "per class x year, mixedlm groups=OKRES_KOD, reml=False, no VYSKA; "
           "M0: log(dist) ~ gdd_z + SVAZITOST_z; "
           "M1: M0 + tmi_fdd_z + gdd_z:tmi_fdd_z; cosine")

    ids = meta[idc].to_numpy()
    s = scores["cosine"]
    long_rows = []
    for y in base:
        long_rows.append(pd.DataFrame({idc: ids, "dist": s["loo_d"][y], "year": y}))
    long_rows.append(pd.DataFrame({idc: ids, "dist": s["d_raw"], "year": ev}))
    dist_long = pd.concat(long_rows, ignore_index=True)

    static = meta[[idc, "KULTURANAZ", "OKRES_KOD", "SVAZITOST"]].copy()
    fd_valid = fd[fd[idc].isin(set(ids))][[idc, "year", "tmi_fdd", "gdd"]].copy()
    if fd_valid[idc].nunique() != len(ids):
        fail("frost_dose_parcels.csv restricted to valid ids lost some parcels.")

    PY = fd_valid.merge(static, on=idc, how="left").merge(dist_long, on=[idc, "year"], how="left")
    if len(PY) != len(ids) * len(cfg["years"]):
        fail(f"Parcel-year table has {len(PY)} rows, expected "
             f"{len(ids) * len(cfg['years'])}.")
    if PY[["KULTURANAZ", "dist", "tmi_fdd", "gdd", "SVAZITOST"]].isna().any().any():
        fail("NaN introduced by the Analysis D parcel-year merge.")
    if not (PY["dist"] > 0).all():
        fail("Non-positive dist in the Analysis D parcel-year table; "
             "log(dist) undefined.")
    PY["log_dist"] = np.log(PY["dist"])
    log(f"  Parcel-year table: {len(PY):,} rows ({len(ids):,} valid parcels x "
        f"{len(cfg['years'])} years)")

    def z(x):
        return (x - x.mean()) / x.std(ddof=1)

    group = PY.groupby(["year", "KULTURANAZ"])
    for col in ("tmi_fdd", "gdd", "SVAZITOST"):
        PY[f"{col}_z"] = group[col].transform(z)
    for col in ("tmi_fdd_z", "gdd_z", "SVAZITOST_z"):
        if not np.isfinite(PY[col]).all():
            fail(f"Non-finite values in {col} after standardisation.")
    log("  Standardised within (year, KULTURANAZ), ddof=1: tmi_fdd_z, gdd_z, "
        "SVAZITOST_z")
    log("  NOTE: VYSKA is NOT included (per spec; tmi_fdd was itself "
        "interpolated via an elevation regression, see src/06_chmi_frost_dose.py).")

    rows = []
    for cls in cfg["classes"]:
        for year in cfg["years"]:
            sub = PY[(PY["KULTURANAZ"] == cls) & (PY["year"] == year)].copy()
            need = ["log_dist", "gdd_z", "SVAZITOST_z", "tmi_fdd_z", "OKRES_KOD"]
            if sub[need].isna().any().any():
                fail(f"NaN in Analysis D model inputs for class={cls!r}, year={year}.")
            n_obs = len(sub)
            n_districts = sub["OKRES_KOD"].nunique()

            lbl0 = f"{cls}/{year}/M0"
            res0, retried0, degen0 = fit_mixedlm(
                "log_dist ~ gdd_z + SVAZITOST_z", sub, "OKRES_KOD", lbl0)
            aic0, aic0_fb = model_aic(res0)
            log(f"  {lbl0}: n={n_obs}, districts={n_districts}, "
                f"converged={res0.converged}, lbfgs_retry={retried0}, "
                f"degenerate_retry_rejected={degen0}, llf={res0.llf:.4f}, "
                f"AIC={aic0:.4f}{' (fallback)' if aic0_fb else ''}")

            lbl1 = f"{cls}/{year}/M1"
            res1, retried1, degen1 = fit_mixedlm(
                "log_dist ~ gdd_z + tmi_fdd_z + gdd_z:tmi_fdd_z + SVAZITOST_z",
                sub, "OKRES_KOD", lbl1)
            aic1, aic1_fb = model_aic(res1)

            df_diff = len(res1.fe_params) - len(res0.fe_params)
            lrt_stat = 2.0 * (res1.llf - res0.llf)
            if degen0 or degen1:
                log(f"  NOTE [{lbl1}]: M0 and/or M1 required rejecting a "
                    f"degenerate lbfgs retry; treat this class/year as "
                    f"lower-confidence.")
            if lrt_stat < 0:
                log(f"  WARNING [{lbl1}]: negative LRT statistic "
                    f"({lrt_stat:.4f}); p-value set to NaN.")
                lrt_p = np.nan
            elif df_diff <= 0:
                lrt_p = np.nan
            else:
                lrt_p = float(chi2.sf(lrt_stat, df_diff))
            log(f"  {lbl1}: converged={res1.converged}, lbfgs_retry={retried1}, "
                f"degenerate_retry_rejected={degen1}, llf={res1.llf:.4f}, "
                f"AIC={aic1:.4f}{' (fallback)' if aic1_fb else ''}, "
                f"LRT vs M0: stat={lrt_stat:.4f}, df={df_diff}, p={lrt_p}")

            for model_name, res, aic, retried, degen in (
                ("M0", res0, aic0, retried0, degen0),
                ("M1", res1, aic1, retried1, degen1),
            ):
                ci = res.conf_int().loc[res.fe_params.index]
                for t in res.fe_params.index:
                    rows.append(dict(
                        KULTURANAZ=cls, year=year, model=model_name, term=t,
                        coef=res.fe_params[t], se=res.bse[t],
                        ci_low=ci.loc[t, 0], ci_high=ci.loc[t, 1], p=res.pvalues[t],
                        aic=aic, n_obs=n_obs, n_districts=n_districts,
                        converged=bool(res.converged), lbfgs_retry=bool(retried),
                        degenerate_retry_rejected=bool(degen),
                        lrt_stat=lrt_stat, lrt_df=df_diff, lrt_p=lrt_p,
                    ))

    T_dose = pd.DataFrame(rows)
    T_dose.to_csv(OUT / "T_dose_response.csv", index=False)
    log(f"\n  Saved T_dose_response.csv ({len(T_dose)} rows = "
        f"{len(cfg['classes'])} classes x {len(cfg['years'])} years x "
        f"(3 M0-terms + 5 M1-terms))")
    n_degen = int(T_dose["degenerate_retry_rejected"].sum())
    if n_degen:
        log(f"  NOTE: {n_degen} coefficient row(s) came from a fit where a "
            f"degenerate lbfgs retry was rejected.")
    return T_dose


# =============================================================================
# Analysis E - COMPARE_models.csv (AEF vs TESSERA vs Sentinel-2, orchards)
# =============================================================================
def analysis_e(meta, scores, T_auc):
    cfg = CONFIG
    header("ANALYSIS E - COMPARE_models.csv (orchards): AEF vs. TESSERA "
           "(stratified AUC recomputed on the identical valid-parcel set) "
           "vs. Sentinel-2 (own NOBS-based parcel set, read-only copy)")

    is_orch = (meta["KULTURANAZ"] == cfg["orchard"]).to_numpy()
    label = meta.loc[is_orch, "label"].to_numpy()
    district = meta.loc[is_orch, "OKRES_KOD"].to_numpy()
    n_orch, nd, nu = int(is_orch.sum()), int(label.sum()), int((1 - label).sum())
    note_valid = (f"TESSERA-valid orchards, n={n_orch} "
                  f"({nd} damaged / {nu} undamaged)")
    log(f"  Valid-orchard population for AEF/TESSERA rows: {note_valid}")

    rows = []
    aef_scores = {
        "d_event_m": ("cosine", meta.loc[is_orch, "d_event_m"].to_numpy()),    # v2-F1
        "z_m": ("cosine", meta.loc[is_orch, "z_m"].to_numpy()),
        "d_excess_m": ("cosine", meta.loc[is_orch, "d_excess_m"].to_numpy()),
        "d_raw": ("cosine", meta.loc[is_orch, "d_raw"].to_numpy()),
        "z_parcel": ("cosine", meta.loc[is_orch, "z_parcel"].to_numpy()),
        "d_excess": ("cosine", meta.loc[is_orch, "d_excess"].to_numpy()),
        "d_mahal": ("mahalanobis", meta.loc[is_orch, "d_mahal"].to_numpy()),
    }
    for score_name, (metric, arr) in aef_scores.items():
        if np.isnan(arr).any():
            fail(f"NaN in AEF score {score_name} on the valid-orchard subset.")
        auc_s, lo, hi, nelig, _share = stratified_auc(
            arr, label, district, cfg["min_class_n_eligible"], cfg["n_boot"], cfg["seed"])
        rows.append(dict(model="AEF", score=score_name, metric=metric,
                          auc_stratified=auc_s, ci_low=lo, ci_high=hi,
                          n_eligible_districts=nelig, parcel_set_note=note_valid))
        log(f"  AEF  {score_name:10s} ({metric:11s}): "
            f"auc_stratified={auc_s:.4f} [{lo:.4f}, {hi:.4f}], n_elig={nelig}")

    for _, r in T_auc.iterrows():
        rows.append(dict(model="TESSERA", score=r["score"], metric=r["metric"],
                          auc_stratified=r["auc_stratified"],
                          ci_low=r["ci_low_stratified"], ci_high=r["ci_high_stratified"],
                          n_eligible_districts=r["n_eligible_districts"],
                          parcel_set_note=note_valid))

    s2 = pd.read_csv(cfg["s2_auc_csv"])
    need_s2 = ["score", "index_name", "window", "n", "auc_stratified",
               "ci_low_stratified", "ci_high_stratified", "n_eligible_districts"]
    missing = [c for c in need_s2 if c not in s2.columns]
    if missing:
        fail(f"{cfg['s2_auc_csv']}: missing expected columns {missing}.")
    for _, r in s2.iterrows():
        note = (f"S2's own NOBS-based parcel set (n={int(r['n'])}, "
                f"window={r['window']}); not the TESSERA-valid parcel set "
                f"used by the AEF/TESSERA rows above.")
        rows.append(dict(model="Sentinel-2", score=r["score"], metric=r["index_name"],
                          auc_stratified=r["auc_stratified"], ci_low=r["ci_low_stratified"],
                          ci_high=r["ci_high_stratified"],
                          n_eligible_districts=r["n_eligible_districts"],
                          parcel_set_note=note))

    COMPARE = pd.DataFrame(rows)[["model", "score", "metric", "auc_stratified",
                                   "ci_low", "ci_high", "n_eligible_districts",
                                   "parcel_set_note"]]
    COMPARE.to_csv(OUT / "COMPARE_models.csv", index=False)
    log(f"\n  Saved COMPARE_models.csv ({len(COMPARE)} rows = {len(aef_scores)} AEF + "
        f"{len(T_auc)} TESSERA + {len(s2)} Sentinel-2)")
    log_df(COMPARE)
    return COMPARE


# =============================================================================
# Figures
# =============================================================================
def make_figures(COMPARE, meta, scores, base, ev):
    cfg = CONFIG
    header("FIGURES")

    # --- compare_stratified_auc.png -----------------------------------------
    model_colors = {"AEF": "tab:blue", "TESSERA": "tab:orange", "Sentinel-2": "tab:green"}
    n = len(COMPARE)
    fig, ax = plt.subplots(figsize=(9, max(4.0, 0.33 * n + 1.5)))
    for i, (_, r) in enumerate(COMPARE.iterrows()):
        c = model_colors.get(r["model"], "grey")
        lo_err = max(r["auc_stratified"] - r["ci_low"], 0.0)
        hi_err = max(r["ci_high"] - r["auc_stratified"], 0.0)
        ax.errorbar(r["auc_stratified"], i, xerr=[[lo_err], [hi_err]],
                    fmt="o", color=c, capsize=3, markersize=4)
    ax.axvline(0.5, color="grey", ls="--", lw=1)
    ax.set_yticks(range(n))
    ax.set_yticklabels([f"{r['model']}: {r['score']} ({r['metric']})"
                         for _, r in COMPARE.iterrows()], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("Stratified AUC (95% CI)")
    ax.set_title("Stratified AUC vs. SZIF frost-damage label, by model/score/metric\n"
                  "(orchards; AEF/TESSERA share the TESSERA-valid parcel set;\n"
                  "Sentinel-2 uses its own NOBS-based parcel set)", fontsize=10)
    handles = [Line2D([0], [0], marker="o", linestyle="", color=c, label=m)
               for m, c in model_colors.items()]
    ax.legend(handles=handles, loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "compare_stratified_auc.png", dpi=cfg["dpi"])
    plt.close(fig)

    # --- year_level_aef_vs_tessera.png --------------------------------------
    AEF_DIST = {y: meta[f"loo_d_{y}"].to_numpy() for y in base}
    AEF_DIST[ev] = meta["d_raw"].to_numpy()
    TES_DIST = dict(scores["cosine"]["loo_d"])
    TES_DIST[ev] = scores["cosine"]["d_raw"]
    years = base + [ev]

    fig, axes = plt.subplots(1, len(cfg["classes"]), figsize=(5.5 * len(cfg["classes"]), 5))
    for ax, cls in zip(axes, cfg["classes"]):
        m = (meta["KULTURANAZ"] == cls).to_numpy()
        aef_med = [np.median(AEF_DIST[y][m]) for y in years]
        tes_med = [np.median(TES_DIST[y][m]) for y in years]
        ax2 = ax.twinx()
        l1, = ax.plot(years, aef_med, "o-", color="tab:blue", label="AEF (cosine)")
        l2, = ax2.plot(years, tes_med, "s-", color="tab:orange", label="TESSERA (cosine)")
        ax.set_title(f"{cls} (n={int(m.sum()):,})")
        ax.set_xlabel("Year (2019-2023: loo_d; 2024: d_raw)")
        ax.set_ylabel("AEF median distance", color="tab:blue")
        ax2.set_ylabel("TESSERA median distance", color="tab:orange")
        ax.tick_params(axis="y", labelcolor="tab:blue")
        ax2.tick_params(axis="y", labelcolor="tab:orange")
        ax.set_xticks(years)
        ax.legend(handles=[l1, l2], loc="best", fontsize=8)
    fig.suptitle("Median year-level distance per class: AEF vs. TESSERA "
                 "(cosine; separate y-axes -- absolute scales differ)")
    fig.tight_layout()
    fig.savefig(FIG / "year_level_aef_vs_tessera.png", dpi=cfg["dpi"])
    plt.close(fig)

    log("  Saved compare_stratified_auc.png, year_level_aef_vs_tessera.png")


# =============================================================================
# MAIN
# =============================================================================
def main():
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    cfg = CONFIG
    base, ev = cfg["baseline_years"], cfg["event_year"]

    ids, E_all, npw_all, meta_all, fd = load_and_align()

    gdf_tiled, groups, affected = step0a_flag_report(ids, E_all, npw_all, meta_all)
    step0b_transient_recheck(groups, affected)
    valid_mask = step0c_validity_filter(ids, E_all, npw_all, meta_all)

    # v2-F3: common population = TESSERA-valid AND in_common (finite AEF)
    common_mask = valid_mask & meta_all["in_common"].to_numpy(dtype=bool)
    log(f"\n  v2-F3: common AEF/TESSERA population: {int(common_mask.sum()):,} parcels "
        f"(TESSERA-valid {int(valid_mask.sum()):,})")
    ids = ids[common_mask]
    E = {y: E_all[y][common_mask] for y in cfg["years"]}
    meta = meta_all.loc[common_mask].reset_index(drop=True)
    assert (meta[cfg["id_col"]].to_numpy() == ids).all()

    scores = compute_tessera_scores(E, meta, base, ev)
    save_tessera_parcel_scores(ids, meta, scores, base, ev)

    T_auc = analysis_a(meta, scores)
    analysis_b(meta, scores, base, ev)
    analysis_c(meta, scores, base, ev)
    analysis_d(meta, scores, fd, base, ev)
    COMPARE = analysis_e(meta, scores, T_auc)

    make_figures(COMPARE, meta, scores, base, ev)

    header("DONE")
    log(f"Warnings raised during run: {len(WARNINGS_SEEN)}")
    for w in WARNINGS_SEEN:
        log("  " + w)
    _LOG.close()


if __name__ == "__main__":
    main()
