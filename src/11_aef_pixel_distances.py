#!/usr/bin/env python
"""
11_aef_pixel_distances.py

"Aggregation test" (AEF side), Part 1: compute the AEF cosine distance
PER PIXEL first, then aggregate per parcel afterwards -- as opposed to the
existing pipeline (src/04_validate_szif.py), which averages the embedding
over the parcel first and then computes one cosine distance per parcel.

Definitions (identical to 04_validate_szif.py's loo_d_Y / d_raw convention,
just evaluated at the pixel level instead of after a parcel-mean reducer):
    Years Y in {2019, ..., 2024}; baseline B = {2019, ..., 2023}.
    e(p, Y)  = AEF embedding (64-D, A00..A63) of pixel p in year Y.
    c(p, Y)  = mean of e(p, y) over y in B, y != Y            (Y in B, LOO, 4 years)
             = mean of e(p, y) over y in B                     (Y == 2024, 5 years)
    d(p, Y)  = 1 - cosine_similarity(e(p, Y), c(p, Y))          (cosine distance only)

Pixel set of a parcel = pixels whose centre lies inside the parcel polygon
(GEE's default unweighted reduceRegions semantics).

Common validity mask: a pixel is kept only if it is valid (unmasked, and --
see the comment in build_distance_stack() -- implicitly finite, since GEE
never produces IEEE NaN other than via masking) in ALL SIX years. This mask
is derived directly from the six yearly embedding images (not just from
whatever masking the band math happens to propagate) and is forced onto
every one of the six distance bands *before* they are stacked, so that:
  (a) the per-parcel pixel lists for all 8 exported bands (d2019..d2024,
      longitude, latitude) are guaranteed to have equal length, and
  (b) the literal spec step "updateMask with the AND of all six distance
      masks" is simultaneously satisfied (trivially, since by construction
      all six distance bands already share that exact mask) AND equivalent
      to the stricter "valid in all six years" rule from the task spec
      (which the natural mask propagation of the band math alone would NOT
      guarantee: e.g. d_2019's LOO centroid is built from 2020-2023 only
      and never touches 2024, so a 2024-only masked pixel would otherwise
      leak through d_2019 unmasked).

CLI modes (mutually exclusive, run in this order -- see task spec Section 6):
    --smoke   Synchronous getInfo() on 20 parcels (stratified by
              KULTURANAZ, seed 42). Prints a GATE and stops. No export.
    --export  Starts one ee.batch.Export.table.toDrive task per parcel
              chunk (chunks of --chunk-size parcels, default 1000) to
              Google Drive folder DRIVE_EXPORT_FOLDER. Logs task ids to
              results/11_aef_pixel_distances/task_ids.txt. Does not wait
              for completion; download the CSVs by hand into
              data/raw/gee_exports_pixel/ before running --parse.
    --parse   Reads every CSV in data/raw/gee_exports_pixel/, explodes the
              per-parcel pixel lists to long format, adds x_5514/y_5514 and
              edge_dist_m, runs the checks from the spec, and writes
              data/processed/agg/aef_pixel_distances.parquet.

NOTE on CZECHIA_BBOX: 01_lpis_national_to_ee.py (the file this task's
Section 0 asked us to read for GEE conventions) does NOT filter the AEF
collection spatially before .mosaic() -- it relies on mosaic() over the
whole world plus per-feature reduceRegions. This script instead adds a
.filterBounds() to keep the server-side mosaic cheap. There is no bbox
constant in config.py or in 01; the value used below
(CZECHIA_BBOX = [12.0, 48.5, 19.0, 51.1], lon_min/lat_min/lon_max/lat_max)
is copied verbatim from the existing, already-reviewed constant of the same
name in src/09_s2_export.py (which filterBounds()'s the exact same way
before building its own yearly Czechia mosaics, reusing 01's conventions).
Not a guess: it is an established repo convention for this exact purpose,
re-used here instead of re-derived. Flagged explicitly for the supervisor.

Every script in this repo opens its run log inside main(), never at module
import time, so that importing this module never truncates
results/11_aef_pixel_distances/run_log.txt. See `_LOG` / `log()` below.
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import glob
import os
import sys
import time
from pathlib import Path
from typing import Optional

import ee
import geemap
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from scipy.stats import spearmanr

# ---------------------------------------------------------------------------
# Repo-root-independent import of config.py (identical pattern to
# 01_lpis_national_to_ee.py / 09_s2_export.py).
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import (  # noqa: E402
    GEE_PROJECT,
    AEF_COLLECTION,
    EMB_BANDS,
    BASELINE_YEARS,
    EVENT_YEAR,
    ALL_YEARS,
)
from config import RAW_DIR, PROCESSED_DIR, RESULTS_DIR  # noqa: E402

ROOT = Path(PROJECT_ROOT)

# =============================================================================
# CONFIG
# =============================================================================
GPKG_PATH = PROCESSED_DIR / "lpis_filtered_national.gpkg"
OUT = RESULTS_DIR / "11_aef_pixel_distances"
CSV_DIR = RAW_DIR / "gee_exports_pixel"
PARQUET_OUT = PROCESSED_DIR / "agg" / "aef_pixel_distances.parquet"
PARCEL_SCORES_CSV = RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
TASK_IDS_PATH = OUT / "task_ids.txt"

# See module docstring "NOTE on CZECHIA_BBOX" above: copied from
# src/09_s2_export.py's CZECHIA_BBOX, not present in 01 or config.py.
CZECHIA_BBOX = [12.0, 48.5, 19.0, 51.1]  # lon_min, lat_min, lon_max, lat_max

CHUNK_SIZE = 1000  # per spec: "chunks of CHUNK_SIZE, starting at 1000"
DRIVE_EXPORT_FOLDER = "frost_gfm_2026_pixel_exports"
FILE_PREFIX = "aef_pixel_national_chunk"

# --retry-failed (2026-10-07 follow-up): some national chunks can hit GEE's
# "Computation timed out" error (state=FAILED). This recovery mode
# re-exports ONLY the originally-FAILED chunks (auto-detected via
# ee.data.getTaskStatus against results/11_aef_pixel_distances/task_ids.txt
# -- never guessed/hardcoded), splitting them into smaller sub-chunks (and
# isolating any geometry outlier into its own single-parcel task) at a
# higher tileScale, then recursively halving any sub-chunk that fails
# again, down to a floor below which we stop and escalate rather than
# keep guessing.
SUB_CHUNK_SIZE = 250          # per spec step 2
MIN_SUB_CHUNK_SIZE = 25       # per spec step 3 floor
RETRY_TILESCALE = 8           # per spec step 2 (vs. REDUCE_TILESCALE=4 for the main export)
POLL_INTERVAL_S = 30          # ee.data.getTaskStatus polling cadence while
                               # waiting for a retry-export task to finish

# Outlier rule for "flag any single parcel that is an outlier" (step 1).
# LPIS parcel area / vertex-count distributions are heavily right-skewed
# (a smooth continuum of larger/more-complex fields -- NOT a bulk of
# small/simple parcels plus one isolated freak), so a generic fence like
# Tukey's Q3+3*IQR flags dozens of parcels per 1000-parcel chunk (verified
# empirically: ~60/1000 in both failed chunks) -- i.e. it fails to single
# out anything, it just re-describes the skew. A genuine SINGLE outlier
# must instead be ISOLATED from the rest of the top of the distribution:
# the single largest value has to (a) be far from the bulk (>=
# OUTLIER_MEDIAN_RATIO x the chunk median) AND (b) have a real gap below
# it (the runner-up is <= value / OUTLIER_GAP_RATIO) -- otherwise the
# ranking just decays smoothly and no single parcel can be blamed.
OUTLIER_GAP_RATIO = 1.5       # top value must be >= 1.5x the 2nd-highest
OUTLIER_MEDIAN_RATIO = 3.0    # top value must also be >= 3x the chunk median

SMOKE_SAMPLE_SIZE = 20
RANDOM_SEED = 42

# src/04_validate_szif.py CONFIG['expected_rows'] / config_tessera.py's
# NATIONAL_PARCEL_COUNT -- same national parcel count, not redefined there
# in a way this script can import without pulling in 04's own module-level
# log file (04 opened results/04_validate_szif/run_log.txt at import time
# before v2-F0).
EXPECTED_N_PARCELS = 18718
EXPECTED_ORCHARD_PARCELS = 4800  # src/04_validate_szif.py expected_classes

REDUCE_SCALE_M = 10
REDUCE_CRS = "EPSG:32633"
REDUCE_TILESCALE = 4

DIST_BANDS = [f"d{y}" for y in ALL_YEARS]
SELECTORS = ["ID_DPB", *DIST_BANDS, "longitude", "latitude"]

# =============================================================================
# Logging -- opened inside main() ONLY (hard rule: importing this module must
# never truncate the log). Append mode, like t01_extract.py, because this
# script is explicitly meant to be invoked multiple times across the
# --smoke / --export / --parse stages (and --export may be re-run with a
# smaller --chunk-size if a task fails on memory -- see run_export()).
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
# Parcel loading / sampling
# =============================================================================
def load_parcels_4326() -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Read the national LPIS parcel set and reproject to EPSG:4326.

    Returns
    -------
    gdf_5514 : gpd.GeoDataFrame
        Raw parcels as stored on disk (EPSG:5514), columns unchanged.
    gdf_4326 : gpd.GeoDataFrame
        Same rows, geometry reprojected to EPSG:4326 (for GEE upload).
    """
    gdf = gpd.read_file(GPKG_PATH)
    log(f"Loaded {len(gdf):,} parcels from {GPKG_PATH} (CRS={gdf.crs})")
    if gdf.crs is None or gdf.crs.to_epsg() != 5514:
        fail(f"{GPKG_PATH}: expected EPSG:5514, got {gdf.crs}.")
    if len(gdf) != EXPECTED_N_PARCELS:
        fail(f"{GPKG_PATH}: {len(gdf)} rows, expected {EXPECTED_N_PARCELS}.")
    gdf_4326 = gdf.to_crs(epsg=4326)
    log(f"Reprojected to EPSG:4326 ({len(gdf_4326):,} parcels).")
    return gdf, gdf_4326


def stratified_sample(
    gdf: gpd.GeoDataFrame, n_total: int, group_col: str, seed: int = RANDOM_SEED
) -> gpd.GeoDataFrame:
    """Take `n_total` rows spread as evenly as possible across `group_col`.

    Identical logic to 01_lpis_national_to_ee.py's `stratified_sample`
    (duplicated here rather than imported, since 01 is a standalone script
    not meant to be imported as a library and has no module-level log to
    worry about either way -- duplicating keeps this script self-contained).
    """
    groups = sorted(gdf[group_col].unique())
    n_groups = len(groups)
    base_n = n_total // n_groups
    remainder = n_total % n_groups

    parts = []
    for i, g in enumerate(groups):
        sub = gdf[gdf[group_col] == g]
        n = base_n + (1 if i < remainder else 0)
        n = min(n, len(sub))
        parts.append(sub.sample(n=n, random_state=seed))
    return pd.concat(parts)


# =============================================================================
# Server-side GEE image construction
# =============================================================================
def build_year_image(year: int) -> ee.Image:
    """E_y: AEF annual embedding mosaic for `year`, Czechia bbox, 64 bands."""
    bbox = ee.Geometry.Rectangle(CZECHIA_BBOX)
    return (
        ee.ImageCollection(AEF_COLLECTION)
        .filter(ee.Filter.calendarRange(year, year, "year"))
        .filterBounds(bbox)
        .mosaic()
        .select(EMB_BANDS)
    )


def cosine_distance_image(img_e: ee.Image, img_c: ee.Image) -> ee.Image:
    """Per-pixel cosine distance 1 - <e,c>/(|e||c|) between two 64-band images.

    Masks out (does not just leave undefined) any pixel where the
    denominator is exactly zero, so a degenerate zero-norm pixel can never
    silently produce NaN/Inf downstream.
    """
    dot = img_e.multiply(img_c).reduce(ee.Reducer.sum())
    norm_e = img_e.pow(2).reduce(ee.Reducer.sum()).sqrt()
    norm_c = img_c.pow(2).reduce(ee.Reducer.sum()).sqrt()
    denom = norm_e.multiply(norm_c)
    d = ee.Image(1).subtract(dot.divide(denom))
    return d.updateMask(denom.neq(0))


def build_distance_stack() -> tuple[ee.Image, ee.Image]:
    """Build the 8-band (d2019..d2024, longitude, latitude) server-side image.

    Returns
    -------
    stack : ee.Image
        8 bands: d2019..d2024 as int32 micro-units (round(d * 1e6)),
        longitude/latitude as doubles. All 8 bands share one mask (see
        module docstring).
    common_mask : ee.Image
        The 1-band "valid in all six years" mask, for diagnostics/logging.
    """
    E = {y: build_year_image(y) for y in ALL_YEARS}

    # "Valid in all six years": derived straight from the six raw yearly
    # embedding images (NOT from whatever the distance band math happens to
    # propagate -- see module docstring for why that would be insufficient).
    valid_per_year = [E[y].mask().reduce(ee.Reducer.min()) for y in ALL_YEARS]
    common_mask = functools.reduce(lambda a, b: a.And(b), valid_per_year)

    sum_base = functools.reduce(lambda a, b: a.add(b), (E[y] for y in BASELINE_YEARS))
    n_base = len(BASELINE_YEARS)

    d_bands = {}
    for y in BASELINE_YEARS:
        c_y = sum_base.subtract(E[y]).divide(n_base - 1)  # 4-year LOO mean
        d_bands[y] = (
            cosine_distance_image(E[y], c_y).rename(f"d{y}").updateMask(common_mask)
        )
    c_event = sum_base.divide(n_base)  # 5-year mean
    d_bands[EVENT_YEAR] = (
        cosine_distance_image(E[EVENT_YEAR], c_event)
        .rename(f"d{EVENT_YEAR}")
        .updateMask(common_mask)
    )

    lonlat = ee.Image.pixelLonLat().rename(["longitude", "latitude"])
    stack = ee.Image.cat([d_bands[y] for y in ALL_YEARS] + [lonlat])

    # Literal spec step: "updateMask with the AND of all six distance masks,
    # so all bands share one mask." By construction (each d_bands[y] above
    # already got updateMask(common_mask)) this AND is exactly common_mask,
    # so this step is a no-op in principle and a defensive confirmation in
    # practice (it also catches the rare pixel where cosine_distance_image's
    # own divide-by-zero guard masked one single year but not the others).
    and_mask = functools.reduce(
        lambda a, b: a.And(b), (stack.select(f"d{y}").mask() for y in ALL_YEARS)
    )
    stack = stack.updateMask(and_mask)

    micro = stack.select(DIST_BANDS).multiply(1e6).round().toInt32()
    out = micro.addBands(stack.select(["longitude", "latitude"]))
    return out, common_mask


# =============================================================================
# --smoke
# =============================================================================
def run_smoke() -> None:
    header("MODE: --smoke")
    log(f"Czechia bbox (see module docstring): {CZECHIA_BBOX}")

    gdf_5514, gdf_4326 = load_parcels_4326()
    sample = stratified_sample(gdf_4326, SMOKE_SAMPLE_SIZE, "KULTURANAZ", RANDOM_SEED)
    log(f"\nStratified sample: {len(sample)} parcels, seed={RANDOM_SEED}")
    log(sample["KULTURANAZ"].value_counts().to_string())
    if len(sample) != SMOKE_SAMPLE_SIZE:
        fail(f"Stratified sample has {len(sample)} rows, expected {SMOKE_SAMPLE_SIZE}.")

    log(f"\nInitialising Earth Engine (project={GEE_PROJECT})...")
    ee.Initialize(project=GEE_PROJECT)

    # Upload only ID_DPB (+ geometry), per spec step 7.
    sample_min = sample[["ID_DPB", "geometry"]].reset_index(drop=True)
    sample_fc = geemap.geopandas_to_ee(sample_min)
    n_uploaded = sample_fc.size().getInfo()
    log(f"Uploaded sample FeatureCollection: {n_uploaded} features "
        f"(expected {len(sample_min)}); properties carried: ID_DPB only")
    if n_uploaded != len(sample_min):
        fail(f"Uploaded {n_uploaded} features, expected {len(sample_min)}.")

    stack, common_mask = build_distance_stack()

    # --------------------------------------------------------------- (a)
    header("(a) Band data type + L2 norm of E_2024 at 200 random pixels")
    e2024 = build_year_image(EVENT_YEAR)
    dtype_info = e2024.select(EMB_BANDS[0]).getInfo()["bands"][0]["data_type"]
    log(f"AEF band data type ({EVENT_YEAR}, band {EMB_BANDS[0]}): {dtype_info}")

    sample_geom = sample_fc.geometry()
    px_fc = e2024.sample(
        region=sample_geom, scale=REDUCE_SCALE_M, numPixels=200,
        seed=RANDOM_SEED, geometries=False, tileScale=REDUCE_TILESCALE,
    )
    px_info = px_fc.getInfo()
    px_feats = px_info["features"]
    if len(px_feats) == 0:
        fail("ee.Image.sample() returned 0 pixels for the L2-norm check.")
    arr = np.array(
        [[f["properties"][b] for b in EMB_BANDS] for f in px_feats], dtype=np.float64
    )
    norms = np.linalg.norm(arr, axis=1)
    log(f"n sampled pixels = {len(px_feats)} (requested 200; GEE's .sample() "
        f"can return fewer if the region is small)")
    log(f"L2 norm of E_2024: min={norms.min():.6f}  median={np.median(norms):.6f}  "
        f"max={norms.max():.6f}  (expected approx. 1.0)")

    # --------------------------------------------------------------- reduce
    header("Synchronous reduceRegions() on the 20 sample parcels")
    log(f"Reduce parameters: crs={REDUCE_CRS}  scale={REDUCE_SCALE_M} m  "
        f"tileScale={REDUCE_TILESCALE}  (sample has no chunking)")
    reduced = stack.reduceRegions(
        collection=sample_fc, reducer=ee.Reducer.toList(),
        scale=REDUCE_SCALE_M, crs=REDUCE_CRS, tileScale=REDUCE_TILESCALE,
    )
    result = reduced.getInfo()
    feats = result.get("features", [])
    if len(feats) != SMOKE_SAMPLE_SIZE:
        fail(f"reduceRegions() returned {len(feats)} features, "
             f"expected {SMOKE_SAMPLE_SIZE}.")

    meta_by_id = sample.set_index("ID_DPB")
    band_names = DIST_BANDS + ["longitude", "latitude"]

    rows = []
    all_d = {y: [] for y in ALL_YEARS}
    per_parcel_mean_d2024 = {}
    for f in feats:
        props = f["properties"]
        pid = int(props["ID_DPB"])
        lens = [len(props.get(b, [])) for b in band_names]

        # ------------------------------------------------------------- (b)
        if len(set(lens)) != 1:
            fail(f"Parcel {pid}: the 8 band lists have UNEQUAL lengths: "
                 f"{dict(zip(band_names, lens))}")
        n_px = lens[0]
        area = float(meta_by_id.loc[pid, "geom_area_m2"])
        kult = meta_by_id.loc[pid, "KULTURANAZ"]
        ratio = n_px / (area / 100.0) if area > 0 else np.nan
        rows.append(dict(ID_DPB=pid, KULTURANAZ=kult, n_px=n_px,
                          geom_area_m2=area, n_px_per_100m2_area=ratio))

        for y in ALL_YEARS:
            all_d[y].extend(props[f"d{y}"])
        per_parcel_mean_d2024[pid] = float(np.mean(props["d2024"])) / 1e6

    header("(b) Per-parcel pixel counts / expected-density ratio")
    b_df = pd.DataFrame(rows)
    log_df(b_df)

    # --------------------------------------------------------------- (c)
    header("(c) min / median / max of d, per year, across all sample pixels")
    c_rows = []
    for y in ALL_YEARS:
        vals = np.array(all_d[y], dtype=np.float64) / 1e6
        c_rows.append(dict(year=y, n_px=len(vals), d_min=vals.min(),
                            d_median=np.median(vals), d_max=vals.max()))
    c_df = pd.DataFrame(c_rows)
    log_df(c_df)

    # --------------------------------------------------------------- (d)
    header("(d) Spearman correlation vs. existing parcel-mean d_raw "
           "(report only, NOT a gate)")
    if not PARCEL_SCORES_CSV.exists():
        log(f"  {PARCEL_SCORES_CSV} not found -- skipping (d).")
    else:
        parcel_scores = pd.read_csv(PARCEL_SCORES_CSV)[["ID_DPB", "d_raw"]]
        d_df = pd.DataFrame(
            {"ID_DPB": list(per_parcel_mean_d2024.keys()),
             "pixel_mean_d2024": list(per_parcel_mean_d2024.values())}
        ).merge(parcel_scores, on="ID_DPB", how="left")
        n_missing = int(d_df["d_raw"].isna().sum())
        log(f"  Sample parcels found in parcel_scores.csv: "
            f"{len(d_df) - n_missing} / {len(d_df)} (missing: {n_missing})")
        d_df_ok = d_df.dropna(subset=["d_raw"])
        if len(d_df_ok) >= 3:
            rho, p = spearmanr(d_df_ok["pixel_mean_d2024"], d_df_ok["d_raw"])
            log(f"  Spearman rho = {rho:.4f} (p={p:.4g}, n={len(d_df_ok)})")
        else:
            log(f"  Not enough non-missing pairs ({len(d_df_ok)}) for a "
                "meaningful Spearman correlation.")
        log_df(d_df)

    header("GATE: AEF smoke test done - send run_log to supervisor")
    print("GATE: AEF smoke test done - send run_log to supervisor")


# =============================================================================
# --export
# =============================================================================
def run_export(chunk_size: int) -> None:
    header(f"MODE: --export (chunk_size={chunk_size})")
    log("NOTE: if a task later shows a memory-related failure in "
        "https://code.earthengine.google.com/tasks, re-run this script with "
        "a smaller --chunk-size (e.g. half of the current value) and log it "
        "here manually before re-running.")

    gdf_5514, gdf_4326 = load_parcels_4326()
    log(f"\nInitialising Earth Engine (project={GEE_PROJECT})...")
    ee.Initialize(project=GEE_PROJECT)

    stack, _common_mask = build_distance_stack()

    n_chunks = -(-len(gdf_4326) // chunk_size)  # ceil div
    log(f"\nReduce parameters used for every chunk's reduceRegions() below "
        f"(needed for the methods section):")
    log(f"  crs        = {REDUCE_CRS}")
    log(f"  scale      = {REDUCE_SCALE_M} m")
    log(f"  tileScale  = {REDUCE_TILESCALE}")
    log(f"  chunk_size = {chunk_size} parcels/chunk")
    log(f"\n{len(gdf_4326):,} parcels -> {n_chunks} chunks of up to "
        f"{chunk_size} parcels")
    log(f"Selectors: {SELECTORS}")
    log(f"Drive folder: {DRIVE_EXPORT_FOLDER}")

    OUT.mkdir(parents=True, exist_ok=True)
    run_tag = dt.datetime.now().isoformat(timespec="seconds")
    tasks = []
    with open(TASK_IDS_PATH, "a", encoding="utf-8") as tf:
        tf.write(f"\n# run {run_tag} chunk_size={chunk_size}\n")
        for i in range(n_chunks):
            chunk = gdf_4326.iloc[i * chunk_size:(i + 1) * chunk_size][
                ["ID_DPB", "geometry"]
            ].reset_index(drop=True)
            chunk_fc = geemap.geopandas_to_ee(chunk)
            n_uploaded = chunk_fc.size().getInfo()
            if n_uploaded != len(chunk):
                fail(f"Chunk {i + 1}: uploaded {n_uploaded} features, "
                     f"expected {len(chunk)}.")

            reduced = stack.reduceRegions(
                collection=chunk_fc, reducer=ee.Reducer.toList(),
                scale=REDUCE_SCALE_M, crs=REDUCE_CRS, tileScale=REDUCE_TILESCALE,
            )
            description = f"{FILE_PREFIX}{i + 1:02d}"
            task = ee.batch.Export.table.toDrive(
                collection=reduced,
                description=description,
                folder=DRIVE_EXPORT_FOLDER,
                fileNamePrefix=description,
                fileFormat="CSV",
                selectors=SELECTORS,
            )
            task.start()
            tasks.append((description, task.id))
            tf.write(f"{description}\t{task.id}\n")
            tf.flush()
            log(f"  chunk {i + 1}/{n_chunks} ({len(chunk)} parcels): "
                f"description={description}  task.id={task.id}  "
                f"status={task.status()['state']}")

    log(f"\nStarted {len(tasks)} export tasks (logged to {TASK_IDS_PATH}).")
    log("Monitor at https://code.earthengine.google.com/tasks")
    log(f"Once complete, download the CSVs from Google Drive folder "
        f"\"{DRIVE_EXPORT_FOLDER}\" into:\n  {CSV_DIR}/")
    log(f"Expected file names: {FILE_PREFIX}01.csv .. {FILE_PREFIX}{n_chunks:02d}.csv")


# =============================================================================
# --retry-failed (2026-10-07 follow-up): diagnose + re-export ONLY the
# chunks whose original --export task is in GEE state FAILED/CANCELLED,
# splitting into smaller sub-chunks (+ isolating any geometry outlier) at
# a higher tileScale, then recursively halving any sub-chunk that fails
# again down to MIN_SUB_CHUNK_SIZE, where we stop and escalate instead of
# guessing further. Never touches already-successful chunks.
# =============================================================================
def _vertex_count(geom) -> int:
    """Total ring-vertex count of a (Multi)Polygon, summed across all parts
    and holes (a cheap, geometry-only proxy for how expensive a single
    feature is for GEE's server-side reduceRegions())."""
    if geom is None or geom.is_empty:
        return 0
    if geom.geom_type == "Polygon":
        return len(geom.exterior.coords) + sum(len(r.coords) for r in geom.interiors)
    if geom.geom_type == "MultiPolygon":
        return sum(_vertex_count(g) for g in geom.geoms)
    return len(getattr(geom, "coords", []))  # defensive fallback, not expected for parcels


def diagnose_chunk(
    gdf_4326_sub: gpd.GeoDataFrame, gdf_5514_sub: gpd.GeoDataFrame, label: str,
) -> list[int]:
    """Step 1 of the retry spec: log n parcels, total/max geom_area_m2, max
    vertex count, and spatial spread (bbox, both EPSG:4326 degrees and
    EPSG:5514 metres) for one failed chunk's parcels. Flags a genuinely
    ISOLATED single outlier parcel (see OUTLIER_GAP_RATIO /
    OUTLIER_MEDIAN_RATIO module docstring comment for why a generic
    Tukey-fence was tried first and rejected -- it flagged ~6% of every
    chunk, i.e. it only re-describes normal right-skew, not a real
    standout) by area and/or vertex count.

    Returns the sorted list of outlier ID_DPB (0 or more; expected to
    usually be empty or length 1 given the strictness of the rule).
    """
    header(f"DIAGNOSE {label}: {len(gdf_4326_sub)} parcel(s)")

    areas = gdf_5514_sub["geom_area_m2"].to_numpy(dtype=np.float64)
    vcounts = np.array([_vertex_count(g) for g in gdf_5514_sub.geometry], dtype=np.int64)
    ids = gdf_5514_sub["ID_DPB"].to_numpy()

    log(f"n_parcels          = {len(gdf_4326_sub):,}")
    log(f"geom_area_m2: total = {areas.sum():,.1f}  max = {areas.max():,.1f}  "
        f"(ID_DPB={int(ids[int(areas.argmax())])})")
    log(f"vertex_count: max   = {int(vcounts.max()):,}  "
        f"(ID_DPB={int(ids[int(vcounts.argmax())])})")

    minx4, miny4, maxx4, maxy4 = gdf_4326_sub.total_bounds
    log(f"bbox EPSG:4326 (lon/lat): [{minx4:.4f}, {miny4:.4f}, {maxx4:.4f}, {maxy4:.4f}]  "
        f"width={maxx4 - minx4:.4f} deg  height={maxy4 - miny4:.4f} deg")
    minx5, miny5, maxx5, maxy5 = gdf_5514_sub.total_bounds
    log(f"bbox EPSG:5514 (metres): [{minx5:.1f}, {miny5:.1f}, {maxx5:.1f}, {maxy5:.1f}]  "
        f"width={maxx5 - minx5:,.1f} m  height={maxy5 - miny5:,.1f} m")

    def _isolated_top_outlier(values: np.ndarray) -> Optional[int]:
        """Returns the positional index of the top value IFF it is a
        genuinely isolated outlier (gap from the runner-up AND far from
        the chunk median), else None. See OUTLIER_GAP_RATIO/
        OUTLIER_MEDIAN_RATIO above."""
        order = np.argsort(values)[::-1]
        top, second = values[order[0]], values[order[1]]
        med = np.median(values)
        gap_ratio = top / second if second > 0 else np.inf
        median_ratio = top / med if med > 0 else np.inf
        is_outlier = gap_ratio >= OUTLIER_GAP_RATIO and median_ratio >= OUTLIER_MEDIAN_RATIO
        log(f"  top={top:,.1f}  2nd={second:,.1f}  gap_ratio={gap_ratio:.3f} "
            f"(need >={OUTLIER_GAP_RATIO})  median={med:,.1f}  "
            f"median_ratio={median_ratio:.3f} (need >={OUTLIER_MEDIAN_RATIO})  "
            f"-> {'ISOLATED OUTLIER' if is_outlier else 'no isolated outlier (smooth decay)'}")
        return int(order[0]) if is_outlier else None

    log("\nIsolated-outlier check on geom_area_m2:")
    area_idx = _isolated_top_outlier(areas)
    log("Isolated-outlier check on vertex_count:")
    vcount_idx = _isolated_top_outlier(vcounts)

    outlier_pos = sorted({i for i in (area_idx, vcount_idx) if i is not None})
    outlier_ids = sorted(int(x) for x in ids[outlier_pos])

    if outlier_ids:
        diag_df = pd.DataFrame({
            "ID_DPB": ids[outlier_pos], "geom_area_m2": areas[outlier_pos],
            "vertex_count": vcounts[outlier_pos],
        })
        log(f"\nFLAGGED {len(outlier_ids)} isolated outlier parcel(s): {outlier_ids}")
        log_df(diag_df)
    else:
        log(f"\nNo isolated outlier parcel in {label}: both area and "
            f"vertex-count rankings decay smoothly from their max down to "
            f"the runner-up (no parcel is disproportionately extreme). "
            f"The timeout is more likely attributable to the aggregate "
            f"server-side cost of reduceRegions() over {len(gdf_4326_sub)} "
            f"parcels x 8 bands at scale={REDUCE_SCALE_M}m than to one "
            f"specific problematic geometry -- consistent with smaller "
            f"sub-chunks + higher tileScale being the right remedy here.")
    return outlier_ids


def _append_task_id(description: str, task_id: str, extra_meta: str = "") -> None:
    with open(TASK_IDS_PATH, "a", encoding="utf-8") as tf:
        tf.write(f"{description}\t{task_id}" + (f"\t# {extra_meta}" if extra_meta else "") + "\n")
        tf.flush()


def _mark_superseded(description: str, reason: str) -> None:
    with open(TASK_IDS_PATH, "a", encoding="utf-8") as tf:
        tf.write(f"# superseded {description} ({reason})\n")
        tf.flush()


def _already_superseded(description: str) -> bool:
    """True if _mark_superseded(description, ...) was already written to
    TASK_IDS_PATH by a previous --retry-failed run (its lines always start
    with exactly "# superseded <description> (")."""
    if not TASK_IDS_PATH.exists():
        return False
    marker_prefix = f"# superseded {description} ("
    return any(
        line.strip().startswith(marker_prefix)
        for line in TASK_IDS_PATH.read_text(encoding="utf-8").splitlines()
    )


def find_failed_original_chunks() -> list[tuple[str, str, int]]:
    """Scan every (description, task_id) pair logged by run_export() in
    TASK_IDS_PATH, query ee.data.getTaskStatus for their CURRENT state (not
    guessed/hardcoded), and return the ones in state FAILED or CANCELLED
    that have not already been marked `# superseded` by a previous
    --retry-failed run.

    Returns a list of (description, task_id, chunk_index_1based).
    """
    if not TASK_IDS_PATH.exists():
        return []
    pairs = []
    for line in TASK_IDS_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        desc, tid = parts[0], parts[1]
        # Only original per-chunk export tasks look like "<FILE_PREFIX>NN"
        # (two digits, no _sub/_outlier/_h suffix) -- retry-replacement
        # tasks are never themselves candidates for find_failed_original_chunks().
        suffix = desc[len(FILE_PREFIX):]
        if suffix.isdigit():
            pairs.append((desc, tid, int(suffix)))

    if not pairs:
        return []
    ids = [tid for _desc, tid, _i in pairs]
    statuses = {s["id"]: s for s in ee.data.getTaskStatus(ids)}
    failed = []
    for desc, tid, i in pairs:
        if _already_superseded(desc):
            continue
        state = statuses.get(tid, {}).get("state")
        if state in ("FAILED", "CANCELLED"):
            failed.append((desc, tid, i))
    return failed


def _submit_export_task(stack: ee.Image, parcels: gpd.GeoDataFrame, description: str,
                         tilescale: int, depth: int) -> str:
    """Submit one replacement export task (ID_DPB+geometry only), log it to
    TASK_IDS_PATH immediately (so it is never lost even if this process
    dies mid-run), and return its GEE task id. Does NOT wait/poll -- see
    run_retry_pool() for the concurrent submit-then-poll-the-whole-pool
    design (submitting one task at a time and blocking on each before
    submitting the next would badly under-use GEE's task concurrency, as
    observed with the original 19-chunk --export run, which completed
    with multiple tasks RUNNING simultaneously).
    """
    log(f"  SUBMIT {description}: n_parcels={len(parcels)}  tileScale={tilescale}  depth={depth}")
    fc = geemap.geopandas_to_ee(parcels[["ID_DPB", "geometry"]].reset_index(drop=True))
    n_uploaded = fc.size().getInfo()
    if n_uploaded != len(parcels):
        fail(f"{description}: uploaded {n_uploaded} features, expected {len(parcels)}.")

    reduced = stack.reduceRegions(
        collection=fc, reducer=ee.Reducer.toList(),
        scale=REDUCE_SCALE_M, crs=REDUCE_CRS, tileScale=tilescale,
    )
    task = ee.batch.Export.table.toDrive(
        collection=reduced, description=description, folder=DRIVE_EXPORT_FOLDER,
        fileNamePrefix=description, fileFormat="CSV", selectors=SELECTORS,
    )
    task.start()
    _append_task_id(description, task.id,
                     extra_meta=f"tileScale={tilescale} n_parcels={len(parcels)} retry_depth={depth}")
    log(f"    task.id={task.id}  status={task.status()['state']}")
    return task.id


def build_replacement_plan(
    stack: ee.Image, gdf_4326: gpd.GeoDataFrame, gdf_5514: gpd.GeoDataFrame,
    description: str, chunk_index_1based: int, chunk_size: int, sub_chunk_size: int,
) -> list[tuple[str, gpd.GeoDataFrame]]:
    """Steps 1-2 of the retry spec for ONE failed original chunk: diagnose
    (log-only, no GEE calls) + isolate any outlier parcel into its own
    single-parcel plan entry + split the rest into sub_chunk_size groups.
    Returns [(sub_description, parcels_gdf), ...] -- NOT yet submitted.
    """
    i0 = (chunk_index_1based - 1) * chunk_size
    i1 = i0 + chunk_size
    sub4326 = gdf_4326.iloc[i0:i1][["ID_DPB", "geometry"]].reset_index(drop=True)
    sub5514 = gdf_5514.iloc[i0:i1].reset_index(drop=True)
    if list(sub4326["ID_DPB"]) != list(sub5514["ID_DPB"]):
        fail(f"{description}: EPSG:4326 and EPSG:5514 parcel row order diverged "
             f"-- cannot safely identify this chunk's parcels. Aborting.")

    outlier_ids = diagnose_chunk(sub4326, sub5514, description)

    outlier_mask = sub4326["ID_DPB"].isin(outlier_ids)
    outliers = sub4326[outlier_mask].reset_index(drop=True)
    remaining = sub4326[~outlier_mask].reset_index(drop=True)

    header(f"RE-EXPORT PLAN for {description} "
           f"({len(sub4326)} parcels -> {len(outliers)} outlier task(s) + "
           f"{-(-len(remaining) // sub_chunk_size)} sub-chunk task(s))")

    plan = []
    for k in range(len(outliers)):
        od = f"{description}_outlier" + (f"{k + 1}" if len(outliers) > 1 else "")
        plan.append((od, outliers.iloc[[k]].reset_index(drop=True)))
    n_sub = -(-len(remaining) // sub_chunk_size)
    for k in range(n_sub):
        sd = f"{description}_sub{k + 1}"
        part = remaining.iloc[k * sub_chunk_size:(k + 1) * sub_chunk_size].reset_index(drop=True)
        plan.append((sd, part))

    for d, g in plan:
        log(f"  {d}: n_parcels={len(g)}")
    return plan


def run_retry_pool(
    stack: ee.Image, plan_by_origin: dict[str, list[tuple[str, gpd.GeoDataFrame]]],
    tilescale: int, min_size: int, poll_interval: float = POLL_INTERVAL_S,
) -> dict[str, bool]:
    """Submit EVERY planned task for EVERY failed origin chunk up front
    (so they all run concurrently on GEE's backend, like the original
    19-chunk --export run did), then poll the WHOLE pool together with one
    batched ee.data.getTaskStatus() call per round. Any task that
    FAILS/CANCELS is immediately halved (per spec step 3) and its two
    replacement halves are submitted right away and added to the same
    pool -- down to `min_size`, where it is logged as an ESCALATION and
    left unresolved (never silently retried past the floor).

    Returns {origin_description: True iff every leaf descendant of that
    origin ultimately COMPLETED}.
    """
    active: dict[str, dict] = {}
    for origin, tasks in plan_by_origin.items():
        for desc, parcels in tasks:
            tid = _submit_export_task(stack, parcels, desc, tilescale, depth=0)
            active[desc] = dict(task_id=tid, parcels=parcels, depth=0, origin=origin)

    escalated_by_origin: dict[str, list[str]] = {o: [] for o in plan_by_origin}
    completed_by_origin: dict[str, list[str]] = {o: [] for o in plan_by_origin}

    header(f"RETRY POOL: {len(active)} task(s) submitted concurrently across "
           f"{len(plan_by_origin)} origin chunk(s); polling every {poll_interval:.0f}s")
    t_start = time.time()
    round_n = 0
    while active:
        round_n += 1
        time.sleep(poll_interval)
        ids = [v["task_id"] for v in active.values()]
        statuses = {s["id"]: s for s in ee.data.getTaskStatus(ids)}
        elapsed = time.time() - t_start
        log(f"\n[retry-pool poll round {round_n}, t={elapsed / 60:.1f}min] "
            f"{len(active)} task(s) outstanding")

        for desc in list(active.keys()):
            info = active[desc]
            st = statuses.get(info["task_id"], {})
            state = st.get("state")
            if state not in ("COMPLETED", "FAILED", "CANCELLED"):
                log(f"    {desc}: state={state}")
                continue

            del active[desc]
            origin, parcels, depth = info["origin"], info["parcels"], info["depth"]
            if state == "COMPLETED":
                log(f"    {desc}: COMPLETED (n_parcels={len(parcels)}, depth={depth})")
                completed_by_origin[origin].append(desc)
                continue

            err = st.get("error_message")
            log(f"    {desc}: state={state} ({err})  n_parcels={len(parcels)}  depth={depth}")
            if len(parcels) <= min_size:
                log(f"    ESCALATION: {desc} failed at/below MIN_SUB_CHUNK_SIZE="
                    f"{min_size} -- NOT retrying further. Manual investigation "
                    f"required. Candidate culprit ID_DPB(s): "
                    f"{parcels['ID_DPB'].tolist()}")
                escalated_by_origin[origin].append(desc)
                continue

            half = len(parcels) // 2
            g1 = parcels.iloc[:half].reset_index(drop=True)
            g2 = parcels.iloc[half:].reset_index(drop=True)
            d1, d2 = f"{desc}_h1", f"{desc}_h2"
            log(f"    RETRY-LOG: halving {desc} ({len(parcels)} -> "
                f"{len(g1)} + {len(g2)}) -> submitting {d1}, {d2}")
            for d, g in [(d1, g1), (d2, g2)]:
                tid = _submit_export_task(stack, g, d, tilescale, depth=depth + 1)
                active[d] = dict(task_id=tid, parcels=g, depth=depth + 1, origin=origin)

    results = {}
    for origin in plan_by_origin:
        ok = len(escalated_by_origin[origin]) == 0
        results[origin] = ok
        log(f"\n{origin}: {len(completed_by_origin[origin])} leaf task(s) "
            f"COMPLETED, {len(escalated_by_origin[origin])} ESCALATED "
            f"(unresolved) -- {'FULLY RESOLVED' if ok else 'NOT fully resolved'}")
    return results


def run_retry_failed(sub_chunk_size: int, min_sub_chunk_size: int, tilescale: int) -> None:
    header(f"MODE: --retry-failed (sub_chunk_size={sub_chunk_size}  "
           f"min_sub_chunk_size={min_sub_chunk_size}  tileScale={tilescale})")
    log("This mode NEVER re-runs or overwrites a chunk whose original task "
        "is not FAILED/CANCELLED, and never touches already-downloaded "
        f"CSVs in {CSV_DIR} -- it only submits NEW export tasks.")

    chunk_size = _last_export_chunk_size()
    if chunk_size is None:
        fail("Could not determine the original --export chunk_size from "
             f"{TASK_IDS_PATH} -- cannot locate failed chunks' parcel rows. "
             "Ask the supervisor before guessing.")
    log(f"Original export chunk_size = {chunk_size}")

    log(f"\nInitialising Earth Engine (project={GEE_PROJECT})...")
    ee.Initialize(project=GEE_PROJECT)

    failed = find_failed_original_chunks()
    if not failed:
        log("\nNo FAILED/CANCELLED original chunks found (or all already "
            "marked superseded by a previous --retry-failed run). Nothing to do.")
        return
    log(f"\nFound {len(failed)} failed original chunk(s) to re-export: "
        f"{[d for d, _tid, _i in failed]}")

    gdf_5514, gdf_4326 = load_parcels_4326()
    stack, _common_mask = build_distance_stack()

    header("STEP 1 - Diagnose every failed chunk (no GEE export calls yet)")
    plan_by_origin = {}
    for description, _tid, chunk_index in failed:
        plan_by_origin[description] = build_replacement_plan(
            stack, gdf_4326, gdf_5514, description, chunk_index, chunk_size, sub_chunk_size,
        )

    run_tag = dt.datetime.now().isoformat(timespec="seconds")
    with open(TASK_IDS_PATH, "a", encoding="utf-8") as tf:
        tf.write(f"\n# run {run_tag} chunk_size={sub_chunk_size} "
                 f"tileScale={tilescale} mode=retry-failed "
                 f"target={','.join(plan_by_origin)}\n")

    header("STEPS 2-3 - Submit + poll + recursively retry (concurrent pool)")
    results = run_retry_pool(stack, plan_by_origin, tilescale, min_sub_chunk_size)

    header("RETRY-FAILED SUMMARY")
    for d, ok in results.items():
        if ok:
            _mark_superseded(d, reason="Computation timed out; replaced by the "
                                        "sub-chunk/outlier tasks above (see "
                                        "run_log for full lineage)")
        log(f"  {d}: {'FULLY RESOLVED (superseded)' if ok else 'STILL UNRESOLVED -- see ESCALATION above'}")
    log(f"\nOnce all replacement CSVs are downloaded into {CSV_DIR}/, "
        "run --parse as usual -- it already globs every "
        f"'{FILE_PREFIX}*.csv' file, original and replacement alike.")


# =============================================================================
# --parse
# =============================================================================
def parse_list_cell(s: str) -> np.ndarray:
    """Parse a GEE CSV list cell such as "[1,2,3]" into a float64 ndarray."""
    s = s.strip()
    if not (s.startswith("[") and s.endswith("]")):
        raise ValueError(f"Expected a bracketed list cell, got: {s[:80]!r}")
    inner = s[1:-1].strip()
    if not inner:
        return np.array([], dtype=np.float64)
    return np.fromstring(inner, sep=",")


def _all_export_run_markers() -> list[dict]:
    """Parse every `# run <timestamp> key=value key=value ...` marker line
    written to TASK_IDS_PATH by run_export() and run_retry_failed() (one
    per invocation). Returns a list of dicts (one per marker, in file
    order), each with at least {"timestamp"} plus whatever key=value
    tokens were present on that line (e.g. chunk_size, tileScale, mode,
    target) -- tolerant of older marker lines that only have chunk_size,
    since run_export()'s original format didn't log tileScale/mode.
    """
    if not TASK_IDS_PATH.exists():
        return []
    markers = []
    for line in TASK_IDS_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("# run "):
            continue
        rest = line[len("# run "):]
        tokens = rest.split()
        d = {"timestamp": tokens[0] if tokens else "unknown"}
        for tok in tokens[1:]:
            if "=" in tok:
                k, v = tok.split("=", 1)
                d[k] = v
        markers.append(d)
    return markers


def _last_export_chunk_size() -> Optional[int]:
    """Best-effort read of the chunk_size used by the most recent plain
    --export run (mode != retry-failed), for backward-compat call sites.
    Returns None if unavailable."""
    chunk_size = None
    for d in _all_export_run_markers():
        if d.get("mode") == "retry-failed":
            continue
        if "chunk_size" in d:
            try:
                chunk_size = int(d["chunk_size"])
            except ValueError:
                pass
    return chunk_size


def _parse_task_ids_file() -> list[tuple[str, str]]:
    """All (description, task_id) pairs ever appended to TASK_IDS_PATH
    (comment/`# run .../# superseded ...` lines and blank lines skipped).
    A description can appear more than once (e.g. a halved sub-chunk
    retried again) -- every logged attempt is returned, in file order.
    """
    if not TASK_IDS_PATH.exists():
        return []
    pairs = []
    for line in TASK_IDS_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            pairs.append((parts[0], parts[1]))
    return pairs


def verify_pixel_csv_inputs() -> None:
    """Part A of the 2026-10-09 follow-up spec: READ-ONLY verification of
    the AEF pixel-export inputs (never moves, copies, or deletes anything
    -- the user did the move manually; this only checks and logs).
    """
    header("PART A - Verify AEF pixel CSV inputs (read-only; nothing moved/copied)")

    # ---- A.1: the 60 original parcel-mean CSVs (unrelated to pixel export) ---
    header("A.1 - Original parcel-mean CSVs in data/raw/gee_exports/ "
           "(10 per year, 2019-2024)")
    pm_dir = RAW_DIR / "gee_exports"
    total_pm = 0
    all_ok = True
    for y in ALL_YEARS:
        files = sorted(glob.glob(str(pm_dir / f"aef_national_{y}_chunk*.csv")))
        total_pm += len(files)
        ok = len(files) == 10
        all_ok &= ok
        log(f"  {y}: {len(files)} file(s)  [{'OK' if ok else 'MISMATCH'}]")
        if not ok:
            log(f"    WARNING: expected 10, found {len(files)}: {files}")
    log(f"  Total: {total_pm} file(s) across {len(ALL_YEARS)} years "
        f"(expected {10 * len(ALL_YEARS)}).")
    if all_ok and total_pm == 10 * len(ALL_YEARS):
        log("  OK: all 60 original parcel-mean CSVs are present, 10 per year.")

    # ---- A.2: task_ids.txt COMPLETED tasks vs. files on disk -----------------
    header("A.2 - Cross-check: every COMPLETED task in task_ids.txt has "
           "exactly one file in data/raw/gee_exports_pixel/")
    pairs = _parse_task_ids_file()
    log(f"  {len(pairs)} (description, task_id) pair(s) logged in {TASK_IDS_PATH}.")
    log(f"\n  Initialising Earth Engine (project={GEE_PROJECT})...")
    ee.Initialize(project=GEE_PROJECT)
    all_ids = [tid for _d, tid in pairs]
    statuses = {}
    for i in range(0, len(all_ids), 500):   # getTaskStatus batch-size safety margin
        for s in ee.data.getTaskStatus(all_ids[i:i + 500]):
            statuses[s["id"]] = s
    completed_descs = sorted({
        d for d, tid in pairs if statuses.get(tid, {}).get("state") == "COMPLETED"
    })
    log(f"  {len(completed_descs)} / {len(pairs)} logged task(s) have state=COMPLETED.")

    disk_files = sorted(Path(f).stem for f in glob.glob(str(CSV_DIR / f"{FILE_PREFIX}*.csv")))
    disk_set, completed_set = set(disk_files), set(completed_descs)

    missing_on_disk = sorted(completed_set - disk_set)
    extra_on_disk = sorted(disk_set - completed_set)
    log(f"\n  COMPLETED tasks WITHOUT a matching file on disk: {len(missing_on_disk)}")
    for d in missing_on_disk:
        log(f"    MISSING FILE for completed task: {d}")
    log(f"  File(s) on disk WITHOUT a matching COMPLETED task: {len(extra_on_disk)}")
    for d in extra_on_disk:
        log(f"    UNEXPECTED FILE (no COMPLETED task of this description): {d}")
    if not missing_on_disk and not extra_on_disk:
        log(f"\n  OK: {len(completed_set)} COMPLETED task(s) <-> "
            f"{len(disk_set)} file(s) on disk, exactly 1:1.")
    log(f"\n  (Expected per the 2026-10-09 message: 26 files = 17 original "
        f"chunks + chunk06_sub1..4 + chunk16_sub1..4 + chunk16_outlier; "
        f"found {len(disk_set)} file(s) on disk.)")

    # ---- A.3: the outlier parcel exported alone from chunk16 ------------------
    header("A.3 - The outlier parcel exported alone from chunk16 "
           "(aef_pixel_national_chunk16_outlier)")
    outlier_desc = "aef_pixel_national_chunk16_outlier"
    outlier_csv = CSV_DIR / f"{outlier_desc}.csv"
    if not outlier_csv.exists():
        log(f"  WARNING: {outlier_csv} not found -- cannot verify the outlier "
            f"parcel (expected present per the 2026-10-09 message).")
        return
    odf = pd.read_csv(outlier_csv)
    if len(odf) != 1:
        log(f"  WARNING: {outlier_csv.name} has {len(odf)} row(s), expected "
            f"exactly 1 (one isolated outlier parcel).")
    pid = int(odf.iloc[0]["ID_DPB"])
    log(f"  {outlier_csv.name}: ID_DPB = {pid}")

    gdf = gpd.read_file(GPKG_PATH)
    row = gdf.loc[gdf["ID_DPB"] == pid]
    if len(row) != 1:
        log(f"  WARNING: expected exactly 1 row for ID_DPB={pid} in "
            f"{GPKG_PATH}, found {len(row)}.")
    else:
        r = row.iloc[0]
        geom = r.geometry
        vcount = _vertex_count(geom)
        log(f"  ID_DPB         = {pid}")
        log(f"  KULTURANAZ     = {r['KULTURANAZ']}")
        log(f"  geom_area_m2   = {float(r['geom_area_m2']):,.3f}")
        log(f"  vertex_count   = {vcount}")
        log(f"  geometry type  = {geom.geom_type}")
        log(f"  geometry valid (shapely is_valid) = {geom.is_valid}")

    ps = pd.read_csv(PARCEL_SCORES_CSV)
    prow = ps.loc[ps["ID_DPB"] == pid]
    if len(prow) == 0:
        log(f"\n  ID_DPB={pid} NOT found in {PARCEL_SCORES_CSV}.")
    else:
        log(f"\n  Row in {PARCEL_SCORES_CSV.relative_to(ROOT)}:")
        log_df(prow)


def run_parse() -> None:
    header("MODE: --parse")

    verify_pixel_csv_inputs()

    log("Reduce parameters the CSVs being parsed were produced with "
        "(needed for the methods section). crs/scale/selectors/reducer are "
        "identical for every chunk, incl. retried sub-chunks; chunk_size "
        "and tileScale can differ for the retried chunks, so every "
        f"'# run ...' marker in {TASK_IDS_PATH.name} is listed below:")
    log(f"  crs       = {REDUCE_CRS}  (every chunk)")
    log(f"  scale     = {REDUCE_SCALE_M} m  (every chunk)")
    markers = _all_export_run_markers()
    if not markers:
        log("  No '# run ...' markers found in task_ids.txt -- chunk_size/"
            "tileScale provenance unknown.")
    for d in markers:
        mode = d.get("mode", "export")
        log(f"  run {d.get('timestamp')}: mode={mode}  "
            f"chunk_size={d.get('chunk_size', 'unknown')}  "
            f"tileScale={d.get('tileScale', REDUCE_TILESCALE if mode == 'export' else 'unknown')}"
            + (f"  target={d['target']}" if "target" in d else ""))

    files = sorted(glob.glob(str(CSV_DIR / f"{FILE_PREFIX}*.csv")))
    log(f"\nCSV dir: {CSV_DIR}")
    log(f"Found {len(files)} chunk file(s) (original + any _sub/_outlier/_h "
        f"retry-replacement files are all picked up by the same "
        f"'{FILE_PREFIX}*.csv' glob).")
    if not files:
        fail(f"No files matching {FILE_PREFIX}*.csv in {CSV_DIR}.")
    n_original = sum(1 for f in files if Path(f).stem[len(FILE_PREFIX):].isdigit())
    n_replacement = len(files) - n_original
    log(f"  {n_original} original chunk file(s) + {n_replacement} "
        f"retry-replacement file(s) (sub/outlier/halved).")
    for f in files:
        log(f"  {f}")

    need_cols = SELECTORS
    dfs = []
    for f in files:
        df = pd.read_csv(f)
        missing = [c for c in need_cols if c not in df.columns]
        if missing:
            fail(f"{f}: missing expected columns {missing}.")
        dfs.append(df[need_cols])
    raw = pd.concat(dfs, ignore_index=True)
    log(f"\nConcatenated {len(raw):,} parcel rows (one row per parcel per "
        f"chunk file).")

    if not raw["ID_DPB"].is_unique:
        n_dup = int(raw["ID_DPB"].duplicated().sum())
        fail(f"ID_DPB is not unique across chunk files ({n_dup} duplicates) "
             "-- did the same chunk get exported/downloaded twice?")

    # gdf_5514 is needed from here on (zero-pixel-parcel logging just below,
    # plus edge_dist_m / the final checks later) -- loaded once, up front.
    gdf_5514 = gpd.read_file(GPKG_PATH).set_index("ID_DPB")
    never_in_any_csv = set(raw["ID_DPB"]) - set(gdf_5514.index)
    if never_in_any_csv:
        fail(f"{len(never_in_any_csv)} ID_DPB appear in a downloaded chunk "
             f"CSV but have no parcel geometry in {GPKG_PATH}: "
             f"{sorted(never_in_any_csv)[:20]}")

    # ------------------------------------------------------------ Step 1
    header("STEP 1 - Parse list columns, assert equal lengths per row")
    list_cols = [*DIST_BANDS, "longitude", "latitude"]
    parsed = {c: raw[c].map(parse_list_cell) for c in list_cols}
    lens = pd.DataFrame({c: parsed[c].map(len) for c in list_cols})
    ref_len = lens[list_cols[0]]
    mismatched = lens[~lens.eq(ref_len, axis=0).all(axis=1)]
    if len(mismatched):
        bad_ids = raw.loc[mismatched.index, "ID_DPB"].tolist()
        fail(f"{len(mismatched)} parcel(s) have unequal list lengths across "
             f"the 8 bands; ID_DPB examples: {bad_ids[:20]}")
    n_px_per_parcel = ref_len
    log(f"All {len(raw):,} parcels: equal list length across all 8 bands. "
        f"n_px per parcel: min={n_px_per_parcel.min()}, "
        f"median={n_px_per_parcel.median()}, max={n_px_per_parcel.max()}")

    # ------------------------------------------------------------ Step 1b
    # General rule (2026-10-09 follow-up, replaces the earlier hardcoded-ID
    # exception): a parcel absent from every chunk CSV, or with mismatched
    # list lengths across bands (just asserted above -- the common 6-year
    # validity mask makes a row all-or-nothing, so a per-band length
    # mismatch can never legitimately happen) is a HARD FAIL. A parcel that
    # legitimately has an empty ([]), equal-length list in all 8 columns --
    # i.e. zero qualifying pixels in every one of the six years, same
    # length by construction, so already covered by the assertion above --
    # is ALLOWED: logged with class/area/width_proxy_m, saved to
    # zero_pixel_parcels.csv, and excluded from the parquet (there is
    # nothing to explode for a 0-length list, so this happens automatically
    # at Step 2 below -- this step only logs *why*).
    header("STEP 1b - Zero-pixel parcels (empty lists in all six years; "
           "allowed, logged, excluded from the parquet)")
    zero_px_ids = raw.loc[n_px_per_parcel == 0, "ID_DPB"]
    zero_px_id_set = set(zero_px_ids)
    if len(zero_px_ids):
        zpx_df = gdf_5514.loc[zero_px_ids.to_numpy(),
                              ["KULTURANAZ", "geom_area_m2", "width_proxy_m"]].reset_index()
        log_df(zpx_df)
        zpx_df.to_csv(OUT / "zero_pixel_parcels.csv", index=False)
        log(f"\nSaved zero_pixel_parcels.csv ({len(zpx_df)} row(s)) -- these "
            f"parcels have zero qualifying pixels in every one of the 6 "
            f"years (no pixel centre falls inside the polygon at 10m "
            f"resolution, typically because the parcel is narrower than "
            f"the pixel grid -- see width_proxy_m above). They are "
            f"excluded from the exploded pixel table and the final "
            f"parquet.")
    else:
        log("No zero-pixel parcels: every parcel has >=1 qualifying pixel "
            "in all 6 years.")

    # ------------------------------------------------------------ Step 2
    header("STEP 2 - Explode to long format")
    id_rep = np.repeat(raw["ID_DPB"].to_numpy(), n_px_per_parcel.to_numpy())
    long_df = pd.DataFrame({"ID_DPB": id_rep})
    for c in list_cols:
        long_df[c] = np.concatenate(parsed[c].to_numpy())
    long_df = long_df.rename(columns={"longitude": "lon", "latitude": "lat"})
    for y in ALL_YEARS:
        long_df[f"d{y}"] = (long_df[f"d{y}"] / 1e6).astype(np.float32)
    log(f"Exploded to {len(long_df):,} pixel rows "
        f"({long_df['ID_DPB'].nunique():,} distinct parcels).")

    # ------------------------------------------------------------ Step 3
    header("STEP 3 - Add x_5514 / y_5514 (pyproj, from lon/lat)")
    transformer = Transformer.from_crs(4326, 5514, always_xy=True)
    x5514, y5514 = transformer.transform(
        long_df["lon"].to_numpy(), long_df["lat"].to_numpy()
    )
    long_df["x_5514"] = x5514
    long_df["y_5514"] = y5514
    log("Added x_5514, y_5514.")

    # ------------------------------------------------------------ Step 4
    header("STEP 4 - Add edge_dist_m (vectorised per parcel, shapely 2, EPSG:5514)")
    # gdf_5514 already loaded (just before Step 1, so Step 1b's zero-pixel
    # logging could use it too); every ID_DPB in long_df is a subset of
    # raw["ID_DPB"], already hard-checked against gdf_5514's index above.
    boundaries = gdf_5514.geometry.boundary

    x_arr = long_df["x_5514"].to_numpy()
    y_arr = long_df["y_5514"].to_numpy()
    edge_dist = np.empty(len(long_df), dtype=np.float64)
    grouped_positions = long_df.groupby("ID_DPB", sort=False).indices
    for pid, pos in grouped_positions.items():
        b = boundaries.loc[pid]
        pts = shapely.points(x_arr[pos], y_arr[pos])
        edge_dist[pos] = shapely.distance(pts, b)
    long_df["edge_dist_m"] = edge_dist
    log(f"edge_dist_m: min={edge_dist.min():.3f}  median={np.median(edge_dist):.3f}  "
        f"max={edge_dist.max():.3f}")

    # ------------------------------------------------------------ Step 5
    header("STEP 5 - Checks")
    present_ids = set(long_df["ID_DPB"].unique())
    all_ids = set(gdf_5514.index)
    missing_ids = sorted(all_ids - present_ids)
    log(f"ID_DPB present in exploded pixel data: {len(present_ids):,} / "
        f"{EXPECTED_N_PARCELS:,} expected national parcels "
        f"({len(zero_px_id_set)} zero-pixel exclusion(s) accounted for -- "
        f"see zero_pixel_parcels.csv / STEP 1b above).")

    # Sanity check: every zero-pixel parcel from Step 1b must be exactly
    # the set of ids absent from the exploded data (it has nowhere else to
    # go -- a 0-length list explodes to 0 rows); and vice versa, every
    # "missing" id not accounted for by Step 1b is genuinely unexplained
    # (never appeared, with any pixel count, in any downloaded CSV).
    unexpected_zero = sorted(zero_px_id_set - set(missing_ids))
    if unexpected_zero:
        fail(f"{len(unexpected_zero)} ID_DPB were flagged zero-pixel in "
             f"STEP 1b but are NOT missing from the exploded data -- "
             f"internal inconsistency, aborting: {unexpected_zero[:20]}")
    never_exported = sorted(set(missing_ids) - zero_px_id_set)
    if never_exported:
        # Per spec (2026-10-07 retry follow-up, refined 2026-10-09): any
        # ID_DPB genuinely absent from every downloaded CSV (not just a
        # zero-pixel-list parcel, which is allowed per STEP 1b) is a hard
        # check, not just a warning -- the retry-failed machinery exists
        # to actually fix this kind of gap (missing chunk06/16 CSVs,
        # undownloaded sub-chunks, etc.) rather than silently accepting an
        # incomplete national dataset. List with class + area before
        # stopping everything.
        miss_df = gdf_5514.loc[never_exported, ["KULTURANAZ", "geom_area_m2"]].reset_index()
        header("STOP: never-exported ID_DPB (class + area)")
        log_df(miss_df if len(miss_df) <= 200 else miss_df.head(200))
        if len(miss_df) > 200:
            log(f"  ... ({len(miss_df) - 200} more row(s) not shown; see "
                "the full table logic in run_parse() if needed)")
        fail(f"{len(never_exported)} ID_DPB are absent from every "
             f"downloaded chunk CSV entirely (not a zero-pixel-list "
             f"parcel -- see the class/area table just above). If these "
             "belong to a chunk still being retried (see --retry-failed), "
             "download its replacement CSVs first. STOPPING EVERYTHING "
             "per the explicit instruction -- --parse writes no parquet "
             "in this state.")
    log(f"  No never-exported ID_DPB: the only {len(missing_ids)} id(s) "
        f"absent from the exploded data are exactly the "
        f"{len(zero_px_id_set)} zero-pixel exclusion(s) from STEP 1b "
        f"(expected, allowed).")

    total_px = len(long_df)
    log(f"\nTotal pixel count: {total_px:,} (spec expects approx. 3.2 million; "
        f"TESSERA's merged pixel table has 3,215,843 total pixel rows, for "
        f"comparison -- see results/tessera/t03_pixel_distances/run_log.txt).")
    orch_ids = gdf_5514.index[gdf_5514["KULTURANAZ"] == "ovocn\u00fd sad"]
    orch_px = int(long_df["ID_DPB"].isin(orch_ids).sum())
    log(f"Orchard pixel count: {orch_px:,} (spec expects approx. 1.2 million; "
        f"TESSERA has 1,212,835 orchard pixel rows, for comparison).")

    header("Quantiles of n_px / (geom_area_m2 / 100), per class")
    npx_per_parcel = long_df.groupby("ID_DPB").size()
    area_by_id = gdf_5514["geom_area_m2"]
    class_by_id = gdf_5514["KULTURANAZ"]
    dens = pd.DataFrame({
        "ID_DPB": npx_per_parcel.index,
        "n_px": npx_per_parcel.to_numpy(),
    })
    dens["geom_area_m2"] = dens["ID_DPB"].map(area_by_id)
    dens["KULTURANAZ"] = dens["ID_DPB"].map(class_by_id)
    dens["ratio"] = dens["n_px"] / (dens["geom_area_m2"] / 100.0)
    q_rows = []
    for cls, g in dens.groupby("KULTURANAZ"):
        q10, q25, q50, q75, q90 = np.percentile(g["ratio"], [10, 25, 50, 75, 90])
        q_rows.append(dict(KULTURANAZ=cls, n=len(g), q10=q10, q25=q25,
                            q50=q50, q75=q75, q90=q90))
    q_df = pd.DataFrame(q_rows)
    log_df(q_df)

    out_cols = ["ID_DPB", "lon", "lat", *DIST_BANDS, "x_5514", "y_5514", "edge_dist_m"]
    n_nan = int(long_df[out_cols].isna().to_numpy().sum())
    log(f"\nNaN cells in final table: {n_nan}")
    if n_nan:
        fail(f"{n_nan} NaN cell(s) found in the final pixel table -- aborting.")

    # ------------------------------------------------------------ Step 6
    header("STEP 6 - Save parquet")
    PARQUET_OUT.parent.mkdir(parents=True, exist_ok=True)
    long_df[out_cols].to_parquet(PARQUET_OUT, index=False)
    log(f"Saved {PARQUET_OUT} ({len(long_df):,} rows, "
        f"{PARQUET_OUT.stat().st_size / 1e6:.2f} MB)")


# =============================================================================
# main
# =============================================================================
def main() -> None:
    global _LOG

    parser = argparse.ArgumentParser(
        description="AEF per-pixel cosine-distance computation and parcel-"
                    "level pixel export (Part 1 of the aggregation test)."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--smoke", action="store_true",
                        help="Synchronous getInfo() smoke test on 20 parcels. "
                             "Stops after printing a GATE message.")
    group.add_argument("--export", action="store_true",
                        help="Start the national batch export to Google Drive.")
    group.add_argument("--parse", action="store_true",
                        help="Parse downloaded CSVs into the pixel parquet.")
    group.add_argument("--retry-failed", action="store_true",
                        help="Diagnose + re-export ONLY chunks whose original "
                             "--export task is FAILED/CANCELLED in GEE "
                             "(auto-detected), splitting into smaller "
                             "sub-chunks/outlier tasks and recursively "
                             "halving any that fail again.")
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE,
                         help=f"Parcels per export chunk (default {CHUNK_SIZE}; "
                              "halve this if a task fails on memory).")
    parser.add_argument("--sub-chunk-size", type=int, default=SUB_CHUNK_SIZE,
                         help=f"[--retry-failed] parcels per replacement "
                              f"sub-chunk (default {SUB_CHUNK_SIZE}).")
    parser.add_argument("--min-sub-chunk-size", type=int, default=MIN_SUB_CHUNK_SIZE,
                         help=f"[--retry-failed] floor below which a failing "
                              f"sub-chunk is escalated instead of halved "
                              f"further (default {MIN_SUB_CHUNK_SIZE}).")
    parser.add_argument("--retry-tilescale", type=int, default=RETRY_TILESCALE,
                         help=f"[--retry-failed] tileScale for every "
                              f"replacement task (default {RETRY_TILESCALE}).")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")

    mode = ("smoke" if args.smoke else "export" if args.export
            else "retry_failed" if args.retry_failed else "parse")
    header(f"11_aef_pixel_distances.py run started "
           f"{dt.datetime.now().isoformat(timespec='seconds')}  mode={mode}")

    if args.smoke:
        run_smoke()
    elif args.export:
        run_export(args.chunk_size)
    elif args.retry_failed:
        run_retry_failed(args.sub_chunk_size, args.min_sub_chunk_size, args.retry_tilescale)
    else:
        run_parse()

    header("DONE")
    _LOG.close()


if __name__ == "__main__":
    main()
