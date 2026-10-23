#!/usr/bin/env python
"""
09_s2_export.py

Extracts Sentinel-2 vegetation-index composites (NDVI, CIre) for all LPIS
parcels (vinice, ovocny sad, chmelnice) via Google Earth Engine, for four
phenological windows x six years (2019-2024), plus a per-pixel valid
observation count (NOBS) per window.

Reuse of 01_lpis_national_to_ee.py (per task spec, Step 1):
  - Same GEE project (config.GEE_PROJECT).
  - Same parcel source: data/processed/lpis_filtered_national.gpkg
    (18,718 parcels already filtered/prepared by 01 - NOT regenerated here).
  - Same chunked-upload mechanics: CHUNK_SIZE = 2000 parcels/chunk, EPSG:4326,
    geemap.geopandas_to_ee() per chunk.
  - Same upload semantics: geemap.geopandas_to_ee() builds a CLIENT-SIDE
    "literal" ee.FeatureCollection - geometries/properties are embedded
    directly in the API request body, this is NOT a persistent GEE table
    asset. 01 found empirically that merging more than ~5-6k such parcels
    into one collection trips the Earth Engine "Request payload size
    exceeds the limit: 10485760 bytes" error, so chunks are kept separate
    and exported per-chunk (see chunked_upload() / run_full_export() below).
  - Unlike 01 (which keeps several covariate columns), this script restricts
    uploaded properties to ID_DPB and KULTURANAZ only, per task spec.

This task has a GATE: the script always stops after the Step 3 smoke test
unless invoked with --full-export. Step 4 (full chunked export for all
years) only runs when that flag is passed, after explicit user confirmation.

Nothing under data/ or any existing src/ script is read for writing, and
nothing existing is modified - only data/processed/lpis_filtered_national.gpkg
is read (read-only).
"""

import argparse
import math
import os
import sys
from pathlib import Path

import ee
import geemap
import geopandas as gpd
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Repo-root-independent import of config.py
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import GEE_PROJECT, ALL_YEARS  # ALL_YEARS == [2019..2024], reused from 01's config
from config import PROCESSED_DIR, RESULTS_DIR

# =============================================================================
# CONFIG
# =============================================================================
GPKG_PATH = PROCESSED_DIR / "lpis_filtered_national.gpkg"
EXPECTED_N_PARCELS = 18718
ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
UPLOAD_PROPERTIES = [ID_COL, CLASS_COL]  # properties uploaded to EE - nothing else

CHUNK_SIZE = 2000  # same as 01_lpis_national_to_ee.py
RANDOM_SEED = 42
SMOKE_SAMPLE_SIZE = 20
SMOKE_TEST_YEAR = 2024

YEARS = ALL_YEARS  # [2019, 2020, 2021, 2022, 2023, 2024]

S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
CSP_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
QA_BAND = "cs_cdf"
CLEAR_THRESHOLD = 0.60
OPTICAL_BANDS = ["B4", "B5", "B8", "B8A"]
REFL_SCALE = 0.0001

# Bounding box covering Czechia with margin (lon_min, lat_min, lon_max, lat_max).
# Used both for the Step-2 collection-existence check and to filterBounds()
# the linked S2/CloudScore+ collection before building composites.
CZECHIA_BBOX = [12.0, 48.5, 19.0, 51.1]

# Window name -> (start MM-DD, end MM-DD), end date INCLUSIVE (handled via +1 day).
WINDOWS = {
    "PRE": ("03-15", "04-16"),
    "POST1": ("05-01", "05-31"),
    "POST2": ("06-01", "06-30"),
    "SUMMER": ("07-01", "08-15"),
}
BAND_ORDER = (
    [f"NDVI_{w}" for w in WINDOWS]
    + [f"CIre_{w}" for w in WINDOWS]
    + [f"NOBS_{w}" for w in WINDOWS]
)
SELECTORS = UPLOAD_PROPERTIES + BAND_ORDER  # no geometry

DRIVE_EXPORT_FOLDER = "frost_gfm_2026_s2"

OUT = RESULTS_DIR / "09_s2"
OUT.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Logging - everything printed is also written to run_log.txt
# =============================================================================
_LOG_FILE = None


def setup_logging():
    global _LOG_FILE
    _LOG_FILE = open(OUT / "run_log.txt", "w", encoding="utf-8")


def log(*args):
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG_FILE is not None:
        _LOG_FILE.write(msg + "\n")
        _LOG_FILE.flush()


def header(title):
    log("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def fail(msg):
    log("\n*** HARD CHECK FAILED - ABORTING ***")
    log(msg)
    if _LOG_FILE is not None:
        _LOG_FILE.close()
    sys.exit(1)


def close_log():
    if _LOG_FILE is not None:
        _LOG_FILE.close()


# =============================================================================
# Step 2 (pre-check): verify both EE asset IDs exist before anything else
# =============================================================================
def verify_collections():
    header("STEP 2a: Verify EE asset IDs exist (image count, Czechia, April 2024)")

    czechia = ee.Geometry.Rectangle(CZECHIA_BBOX)
    start, end = "2024-04-01", "2024-05-01"

    try:
        s2_count = (
            ee.ImageCollection(S2_COLLECTION)
            .filterBounds(czechia)
            .filterDate(start, end)
            .size()
            .getInfo()
        )
    except Exception as e:
        fail(f"Could not query collection '{S2_COLLECTION}': {e}")
    log(f"{S2_COLLECTION}: {s2_count} images (Czechia, April 2024)")
    if s2_count == 0:
        fail(f"{S2_COLLECTION} returned 0 images for Czechia/April 2024 - aborting.")

    try:
        csp_count = (
            ee.ImageCollection(CSP_COLLECTION)
            .filterBounds(czechia)
            .filterDate(start, end)
            .size()
            .getInfo()
        )
    except Exception as e:
        fail(f"Could not query collection '{CSP_COLLECTION}': {e}")
    log(f"{CSP_COLLECTION}: {csp_count} images (Czechia, April 2024)")
    if csp_count == 0:
        fail(f"{CSP_COLLECTION} returned 0 images for Czechia/April 2024 - aborting.")

    log("\nBoth asset IDs verified OK. Proceeding.")


# =============================================================================
# Step 1: load parcels (reuse 01's source / upload approach)
# =============================================================================
def load_parcels():
    header("STEP 1: Load parcels (reuse source + upload approach from 01_lpis_national_to_ee.py)")

    if not GPKG_PATH.exists():
        fail(f"Parcel source not found: {GPKG_PATH} (expected output of 01_lpis_national_to_ee.py)")

    gdf = gpd.read_file(GPKG_PATH)
    log(f"Loaded {len(gdf)} parcels from {GPKG_PATH}")
    if len(gdf) != EXPECTED_N_PARCELS:
        fail(f"Expected {EXPECTED_N_PARCELS} parcels, got {len(gdf)} - source file changed?")

    missing_cols = [c for c in UPLOAD_PROPERTIES if c not in gdf.columns]
    if missing_cols:
        fail(f"Parcel source is missing required columns: {missing_cols}")

    gdf = gdf[UPLOAD_PROPERTIES + ["geometry"]].copy()
    log(f"Restricted uploaded properties to: {UPLOAD_PROPERTIES} (per task spec)")

    assert gdf.crs is not None, "Parcel source has no CRS."
    if gdf.crs.to_epsg() != 4326:
        log(f"Reprojecting from {gdf.crs} to EPSG:4326 (same target CRS as 01).")
        gdf = gdf.to_crs(epsg=4326)
    assert gdf.crs.to_epsg() == 4326, "Reprojection to EPSG:4326 failed."
    log(f"CRS: {gdf.crs}")

    log("\nParcel counts by KULTURANAZ:")
    log(gdf[CLASS_COL].value_counts().to_string())

    log(
        "\nUpload method (identical to 01_lpis_national_to_ee.py): "
        "geemap.geopandas_to_ee() builds a CLIENT-SIDE literal ee.FeatureCollection "
        "(geometries + properties embedded directly in the API request body), NOT a "
        "persistent GEE table asset. This does not scale to all "
        f"{EXPECTED_N_PARCELS} parcels in one request - 01 found the Earth Engine "
        "~10 MB request-payload limit breaks around 5-6k parcels - so the full set "
        f"is uploaded in CHUNK_SIZE={CHUNK_SIZE}-parcel chunks, and (for the same "
        "reason) exports run per-chunk rather than merging chunks first."
    )

    return gdf


def stratified_sample(gdf, n_total, group_col, seed=RANDOM_SEED):
    """Stratified sample of n_total rows spread as evenly as possible across
    the groups in group_col, each group represented at least once.

    Copied verbatim (not imported) from 01_lpis_national_to_ee.py's
    stratified_sample(), to keep this script self-contained and avoid any
    coupling to 01's module (which is not otherwise imported/modified).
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
# Step 2: image collection + composites
# =============================================================================
def get_linked_collection():
    """COPERNICUS/S2_SR_HARMONIZED linked with its per-pixel CloudScore+
    quality band (cs_cdf), filtered to the Czechia bbox."""
    czechia = ee.Geometry.Rectangle(CZECHIA_BBOX)
    s2 = ee.ImageCollection(S2_COLLECTION).filterBounds(czechia)
    csp = ee.ImageCollection(CSP_COLLECTION).filterBounds(czechia)
    return s2.linkCollection(csp, [QA_BAND])


def mask_and_index(img):
    """Mask pixels with cs_cdf < CLEAR_THRESHOLD, scale reflectance by
    1/10000, and compute per-image NDVI and CIre bands."""
    mask = img.select(QA_BAND).gte(CLEAR_THRESHOLD)
    refl = img.select(OPTICAL_BANDS).multiply(REFL_SCALE).updateMask(mask)
    ndvi = refl.normalizedDifference(["B8", "B4"]).rename("NDVI")
    cire = refl.select("B8A").divide(refl.select("B5")).subtract(1).rename("CIre")
    return ee.Image.cat([ndvi, cire]).copyProperties(img, ["system:time_start"])


def window_composite(linked, year, window_name):
    """Median NDVI/CIre composite + valid-observation count (NOBS) for one
    year x window, named `<INDEX>_<WINDOW>` / `NOBS_<WINDOW>`."""
    mmdd_start, mmdd_end = WINDOWS[window_name]
    start = ee.Date(f"{year}-{mmdd_start}")
    end = ee.Date(f"{year}-{mmdd_end}").advance(1, "day")  # make end date inclusive
    coll = linked.filterDate(start, end).map(mask_and_index)

    idx = (
        coll.select(["NDVI", "CIre"])
        .median()
        .rename([f"NDVI_{window_name}", f"CIre_{window_name}"])
    )
    nobs = coll.select("NDVI").count().rename(f"NOBS_{window_name}")
    return idx.addBands(nobs)


def build_year_image(linked, year):
    """One ee.Image for `year` with the 12 bands in BAND_ORDER."""
    window_imgs = [window_composite(linked, year, w) for w in WINDOWS]
    year_img = ee.Image.cat(window_imgs)
    return year_img.select(BAND_ORDER)


# =============================================================================
# Step 3: smoke test
# =============================================================================
def run_smoke_test(gdf):
    header(
        f"STEP 3: Smoke test ({SMOKE_SAMPLE_SIZE} parcels, seed={RANDOM_SEED}, "
        f"year={SMOKE_TEST_YEAR})"
    )

    sample = stratified_sample(gdf, SMOKE_SAMPLE_SIZE, CLASS_COL, seed=RANDOM_SEED)
    log(f"Sample size: {len(sample)}")
    log(sample[CLASS_COL].value_counts().to_string())

    n_vinice = int((sample[CLASS_COL] == "vinice").sum())
    n_ovocny = int((sample[CLASS_COL] == "ovocn\u00fd sad").sum())
    log(f"\nvinice={n_vinice}, ovocny sad={n_ovocny}")
    if n_vinice < 5:
        fail(f"Smoke sample has only {n_vinice} vinice parcels, need >= 5.")
    if n_ovocny < 5:
        fail(f"Smoke sample has only {n_ovocny} ovocny sad parcels, need >= 5.")
    log("Constraint satisfied: >= 5 vinice and >= 5 ovocny sad.")

    log("\nUploading smoke-test sample via geemap.geopandas_to_ee() (in-memory literal FeatureCollection)...")
    sample_fc = geemap.geopandas_to_ee(sample)
    n_uploaded = sample_fc.size().getInfo()
    log(f"Uploaded {n_uploaded} features (expected {len(sample)})")
    if n_uploaded != len(sample):
        fail(f"Uploaded feature count ({n_uploaded}) != sample size ({len(sample)}).")

    linked = get_linked_collection()
    year_img = build_year_image(linked, SMOKE_TEST_YEAR)
    log(f"\nBuilt {SMOKE_TEST_YEAR} composite image, bands: {year_img.bandNames().getInfo()}")

    log("\nRunning reduceRegions() SYNCHRONOUSLY (.getInfo()); reducer=mean, scale=10, tileScale=4 ...")
    reduced = year_img.reduceRegions(
        collection=sample_fc, reducer=ee.Reducer.mean(), scale=10, tileScale=4
    )
    result = reduced.getInfo()
    features = result.get("features", [])
    if not features:
        fail("reduceRegions() returned no features - smoke test failed.")

    rows = [f["properties"] for f in features]
    df = pd.DataFrame(rows)

    missing_bands = [b for b in BAND_ORDER if b not in df.columns]
    if missing_bands:
        fail(f"reduceRegions() result is missing bands: {missing_bands}")

    display_cols = UPLOAD_PROPERTIES + BAND_ORDER
    log(f"\nSmoke test result table ({len(df)} rows):")
    log(df[display_cols].to_string())

    smoke_csv = OUT / "smoke_test_2024.csv"
    df[display_cols].to_csv(smoke_csv, index=False)
    log(f"\nSaved smoke test table to {smoke_csv}")

    log("\nShare of missing values per band:")
    for b in BAND_ORDER:
        n_missing = int(df[b].isna().sum())
        log(f"  {b:12s}: {n_missing}/{len(df)} missing ({100 * n_missing / len(df):.1f}%)")

    log("\nMin / median / max per band:")
    for b in BAND_ORDER:
        s = df[b]
        log(f"  {b:12s}: min={s.min():.4f}  median={s.median():.4f}  max={s.max():.4f}")

    log("\nMedian NOBS per window:")
    for w in WINDOWS:
        col = f"NOBS_{w}"
        log(f"  {w:8s}: median NOBS = {df[col].median():.2f}")

    return df


# =============================================================================
# Step 4: full export (only runs with --full-export)
# =============================================================================
def chunked_upload(gdf):
    """Chunked upload of the full parcel set, identical mechanics to 01's
    chunked_upload(): CHUNK_SIZE-parcel chunks, each a separate client-side
    literal ee.FeatureCollection via geemap.geopandas_to_ee() (not merged -
    see module docstring for why)."""
    header(f"STEP 4a: Chunked upload ({len(gdf)} parcels, chunk={CHUNK_SIZE})")

    n_chunks = math.ceil(len(gdf) / CHUNK_SIZE)
    chunk_fcs = []
    n_uploaded_total = 0
    for i in range(n_chunks):
        chunk = gdf.iloc[i * CHUNK_SIZE : (i + 1) * CHUNK_SIZE]
        chunk_fc = geemap.geopandas_to_ee(chunk)
        n_chunk_uploaded = chunk_fc.size().getInfo()
        if n_chunk_uploaded != len(chunk):
            fail(
                f"Chunk {i + 1}: uploaded feature count ({n_chunk_uploaded}) "
                f"!= chunk size ({len(chunk)})."
            )
        chunk_fcs.append(chunk_fc)
        n_uploaded_total += n_chunk_uploaded
        log(f"chunk {i + 1}/{n_chunks} uploaded & verified ({n_chunk_uploaded} parcels)")

    log(f"\nTotal uploaded across {n_chunks} chunks: {n_uploaded_total} (expected {len(gdf)})")
    if n_uploaded_total != len(gdf):
        fail(f"Total uploaded ({n_uploaded_total}) != parcel set size ({len(gdf)}).")

    return chunk_fcs


def run_full_export(gdf):
    chunk_fcs = chunked_upload(gdf)
    n_chunks = len(chunk_fcs)

    header(
        f"STEP 4b: Submitting exports for years {YEARS} x {n_chunks} chunks "
        f"= {len(YEARS) * n_chunks} tasks, folder '{DRIVE_EXPORT_FOLDER}'"
    )

    linked = get_linked_collection()
    task_ids = []
    for year in YEARS:
        year_img = build_year_image(linked, year)
        for i, chunk_fc in enumerate(chunk_fcs):
            chunk_no = i + 1
            reduced = year_img.reduceRegions(
                collection=chunk_fc, reducer=ee.Reducer.mean(), scale=10, tileScale=4
            )
            description = f"s2_{year}_chunk{chunk_no:02d}"
            task = ee.batch.Export.table.toDrive(
                collection=reduced,
                description=description,
                folder=DRIVE_EXPORT_FOLDER,
                fileNamePrefix=description,
                fileFormat="CSV",
                selectors=SELECTORS,
            )
            task.start()
            task_ids.append((description, task.id))
            log(f"  {description}: task.id={task.id}, status={task.status()['state']}")

    if len(task_ids) != len(YEARS) * n_chunks:
        fail("Not all year/chunk export tasks were submitted.")

    task_ids_path = OUT / "task_ids.txt"
    with open(task_ids_path, "w", encoding="utf-8") as f:
        for description, tid in task_ids:
            f.write(f"{description}\t{tid}\n")
    log(f"\nSaved {len(task_ids)} task IDs to {task_ids_path}")

    log(
        "\nAll tasks submitted and running in the background; this script does "
        "NOT wait for them to finish.\n"
        "Monitor at https://code.earthengine.google.com/tasks\n"
        f"Once complete, download CSVs from Google Drive folder "
        f"\"{DRIVE_EXPORT_FOLDER}\" - one CSV per (year, chunk); merge per-year "
        "chunks locally (e.g. pd.concat) before further analysis."
    )
    return task_ids


# =============================================================================
# main
# =============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="Extract Sentinel-2 NDVI/CIre composites for LPIS parcels via GEE."
    )
    parser.add_argument(
        "--full-export",
        action="store_true",
        help=(
            "After the Step-3 smoke test passes, also run Step 4: chunked upload "
            "of all parcels + submission of the full year x chunk export tasks to "
            "Google Drive. Without this flag the script stops after the smoke "
            "test (GATE - requires explicit confirmation before use)."
        ),
    )
    args = parser.parse_args()

    setup_logging()
    header("09_s2_export.py - Sentinel-2 index composites for LPIS parcels")
    log(f"GEE project: {GEE_PROJECT}")

    ee.Initialize(project=GEE_PROJECT)
    log("Earth Engine initialized.")

    verify_collections()

    gdf = load_parcels()

    run_smoke_test(gdf)

    if not args.full_export:
        header("GATE: stopping after Step 3 (smoke test)")
        log(
            "Smoke test completed successfully. Step 4 (full chunked export, "
            f"{len(YEARS)} years x {math.ceil(len(gdf) / CHUNK_SIZE)} chunks = "
            f"{len(YEARS) * math.ceil(len(gdf) / CHUNK_SIZE)} tasks) was NOT run.\n"
            "Re-run with --full-export after explicit confirmation to submit it."
        )
        close_log()
        return

    run_full_export(gdf)

    header("Done")
    close_log()


if __name__ == "__main__":
    main()
