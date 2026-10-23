#!/usr/bin/env python
"""
t03_pixel_distances.py

"Aggregation test" (TESSERA side), Part 2: compute the TESSERA cosine
distance PER PIXEL first (on the native UTM raster grid), then aggregate per
parcel afterwards with exactextract -- as opposed to t02_validate.py, which
averages the embedding over the parcel first (via extract_lib's
coverage-weighted mean) and only then computes one cosine distance per
parcel.

Definitions (identical to t02_validate.py's loo_d_y / d_raw convention, just
evaluated per pixel instead of after the parcel-mean/exactextract step):
    Years Y in {2019, ..., 2024}; baseline B = {2019, ..., 2023}.
    e(p, Y)  = TESSERA embedding (128-D, T000..T127) of pixel p in year Y.
    c(p, Y)  = mean of e(p, y) over y in B, y != Y            (Y in B, LOO, 4 years)
             = mean of e(p, y) over y in B                     (Y == 2024, 5 years)
    d(p, Y)  = 1 - cosine_similarity(e(p, Y), c(p, Y))          (cosine distance only)

Pixel set of a parcel: approximated with exactextract cell coverage >= 0.5
(coverage is stored, per spec).

Common validity mask: a pixel is kept only if all 128 bands are finite in
ALL SIX years (computed directly from the six yearly rasters, same spirit
as 11_aef_pixel_distances.py's common_mask -- see that script's module
docstring for why this must be derived from the raw per-year data and not
just from whatever masking the distance band math happens to propagate).

Reuse note (why some helpers are copied, not imported, from t01_extract.py)
----------------------------------------------------------------------------
v2-F0 (2026-10-23): no script opens its run log at import any more; this note
describes the v1 code and the copies are kept unchanged.
t01_extract.py opens its own results/tessera/t01_extract/run_log.txt at
MODULE IMPORT time (see its `_LOG = open(...)` at module level). Importing
anything from t01 would touch that file as an import side effect, which the
task spec explicitly forbids ("Do not import t01: it opens its log at
module level."). So this script imports ONLY from `extract_lib` and
`config_tessera` (both of which are side-effect-free to import), and copies
the small amount of t01-specific orchestration logic it still needs
(store-opening-with-retry, the per-tile-year retry wrapper, the ETA helper)
verbatim/adapted below, logging to *this* script's own run_log.txt instead.

Unlike t01_extract.py (whose resumable unit is one tile-YEAR, since band
means are computed independently per year), this script's distances mix all
six years together per pixel, so the resumable unit here is one tile
(across all six years at once):
    data/raw/tessera/v1.1_dclimate/pixel_parts/{tile}.parquet

CLI (same flags as t01_extract.py, per spec):
    --max-tiles N     Only process the first N tiles (sorted); TESTING ONLY.
                       Runs the pilot report + GATE afterwards and stops
                       (does not attempt the merge).
    --merge-only       Skip extraction; only attempt the merge + validation
                       + x_5514/y_5514/edge_dist_m/exclusion-flag step.

Everything printed is also written (append mode, like t01_extract.py, since
this script is meant to be invoked repeatedly, e.g. under nohup across
days) to results/tessera/t03_pixel_distances/run_log.txt, opened only
inside main() (importing this module must never touch the log).
"""
from __future__ import annotations

import argparse
import datetime as dt
import resource
import sys
import time
from pathlib import Path
from typing import Optional

import geopandas as gpd
import numpy as np
import pandas as pd
import psutil
import shapely
from pyproj import CRS, Transformer

# src/ on sys.path so sibling packages (common, tessera) import cleanly
# regardless of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tessera import extract_lib  # noqa: E402
from tessera.config_tessera import (  # noqa: E402
    DATASET_VERSION,
    DATASET_VARIANT,
    YEARS,
    EMB_DIM,
    RAW_DIR,
    PROCESSED_DIR,
    RESULTS_DIR,
    LPIS_GPKG,
    ID_COL,
    CLASS_COL,
    NATIONAL_PARCEL_COUNT,
)

# =============================================================================
# CONFIG
# =============================================================================
BASELINE_YEARS = list(YEARS[:-1])   # 2019-2023, same convention as t02_validate.py
EVENT_YEAR = YEARS[-1]              # 2024

PARTS_DIR = RAW_DIR / "pixel_parts"
OUT = RESULTS_DIR / "t03_pixel_distances"
MERGED_PATH = PROCESSED_DIR / "tessera_pixel_distances.parquet"
EXCLUDED_CSV = RESULTS_DIR / "t02_validate" / "excluded_parcels.csv"
EXPECTED_N_EXCLUDED = 85  # per spec: "the 85 parcels listed in ... excluded_parcels.csv"

PARCEL_BUFFER_M = extract_lib.PARCEL_BUFFER_M  # 20 m, same as t00/t01

MAX_RETRIES = 4          # per tile (and for opening the store itself); copied from t01
BASE_BACKOFF_S = 2.0      # exponential: 2, 4, 8, 16 s; copied from t01

MAX_PIXELS_PER_WINDOW = 1_000_000   # per spec step 5 (lowered from 4,000,000
                                     # on 2026-10-07 so the split path gets
                                     # real exercise during pilots; see
                                     # run_extraction()'s split-trigger log)
PIXEL_SIZE_ESTIMATE_M = 10.0         # pre-split estimate only; verified against the actual
                                     # read_region() shape afterwards (never trusted blindly)
COVERAGE_MIN = 0.5                   # per spec step 6
MAX_SPLIT_DEPTH = 10                 # safety cap against pathological recursion

OUT.mkdir(parents=True, exist_ok=True)
PARTS_DIR.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Logging -- append mode (resumable across days, like t01_extract.py), opened
# ONLY inside main() so importing this module never truncates the log.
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


class ShapeMismatchError(Exception):
    """Raised when the six years' read_region() windows at one tile/sub-
    group do not share an identical shape and affine transform."""


# =============================================================================
# Path helpers
# =============================================================================
def part_path(tile_lon: float, tile_lat: float) -> Path:
    return PARTS_DIR / f"{extract_lib.tile_key(tile_lon, tile_lat)}.parquet"


def _backfill_tile_split_column(tile_keys: list[tuple[float, float]]) -> int:
    """One-time migration for parts written before the `tile_split` column
    existed (the 6 earlier --max-tiles 3 / --pilot-largest 3 pilot parts):
    adds tile_split=False via a read + atomic-rewrite (os.replace), never a
    delete -- fully compliant with the "never delete files" hard rule, same
    pattern used earlier to fix the exactextract float64-vs-float32 dtype
    bug. False is correct for all pre-existing parts: every one of them was
    confirmed split_triggered=False in its original pilot run_log entry, so
    no raster data needs to be re-read to backfill this flag.

    Returns the number of parts backfilled (0 on a clean/already-migrated
    tree). Called at the start of both run_extraction() and run_merge() so
    the migration applies regardless of entry point.
    """
    n = 0
    for (tl, tla) in tile_keys:
        p = part_path(tl, tla)
        if not extract_lib.part_is_readable(p):
            continue
        pdf = pd.read_parquet(p)
        if "tile_split" in pdf.columns:
            continue
        pdf["tile_split"] = False
        extract_lib.atomic_write_parquet(pdf, p)
        log(f"  migration: backfilled tile_split=False into pre-existing part "
            f"{p.name} (written before this column existed; confirmed no "
            f"split occurred in its original run).")
        n += 1
    return n


def _eta(elapsed_s: float, i: int, total: int) -> float:
    if i <= 0:
        return float("nan")
    return (elapsed_s / i) * (total - i)


# =============================================================================
# Shared setup: load parcels, group by tile (identical logic to t01_extract.py,
# duplicated here per the module docstring's reuse note).
# =============================================================================
def load_tile_groups():
    gdf = gpd.read_file(LPIS_GPKG)
    if len(gdf) != NATIONAL_PARCEL_COUNT:
        log(f"  WARNING: {LPIS_GPKG} has {len(gdf):,} parcels, expected "
            f"{NATIONAL_PARCEL_COUNT:,} (NATIONAL_PARCEL_COUNT).")
    gdf, groups = extract_lib.group_parcels_by_tile(gdf)
    tile_keys = sorted(groups.groups.keys())
    return gdf, groups, tile_keys


# =============================================================================
# Store open, copied/adapted from t01_extract.py's _open_store_with_retry
# (not imported -- see module docstring).
# =============================================================================
def _open_store_with_retry():
    from geotessera.registry import zarr_store_url
    from geotessera.store import GeoTesseraZarr

    url = zarr_store_url(DATASET_VERSION.lstrip("v"), DATASET_VARIANT)
    last_exc = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            log(f"Opening TESSERA store: {url}"
                + (f" (retry {attempt}/{MAX_RETRIES})" if attempt else ""))
            gt = GeoTesseraZarr(url)
            log(f"  years in store = {gt.years}")
            return gt
        except Exception as e:
            last_exc = e
            if attempt < MAX_RETRIES:
                backoff = BASE_BACKOFF_S * (2 ** attempt)
                log(f"  open failed: {e}; retrying in {backoff:.1f}s "
                    f"({attempt + 1}/{MAX_RETRIES})")
                time.sleep(backoff)
    log(f"\nFATAL: could not open TESSERA store at {url} after "
        f"{MAX_RETRIES} retries: {last_exc}")
    sys.exit(1)


# =============================================================================
# Pixel-wise cosine distance (metric-independent of GEE; plain numpy)
# =============================================================================
def _cosine_distance_pixelwise(e: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Per-pixel cosine distance 1 - <e,c>/(|e||c|) for (h, w, 128) arrays.

    NaN at any pixel where either vector has zero norm (guards against
    silently producing +-inf there; such a pixel is already going to be
    excluded by the common validity mask in the typical case, but TESSERA's
    own nodata convention is NaN-based rather than GEE-style masking, so a
    literal zero vector is a theoretical possibility this guards against
    defensively, exactly like 11_aef_pixel_distances.py's
    cosine_distance_image divide-by-zero guard).
    """
    dot = np.einsum("hwc,hwc->hw", e, c)
    norm_e = np.sqrt(np.einsum("hwc,hwc->hw", e, e))
    norm_c = np.sqrt(np.einsum("hwc,hwc->hw", c, c))
    denom = norm_e * norm_c
    with np.errstate(divide="ignore", invalid="ignore"):
        d = 1.0 - dot / denom
    d = np.where(denom == 0, np.nan, d).astype(np.float32)
    return d


def _transforms_close(t1, t2, tol: float = 1e-6) -> bool:
    return all(
        abs(getattr(t1, a) - getattr(t2, a)) < tol for a in ("a", "b", "c", "d", "e", "f")
    )


def _read_all_years(ds_zone, bbox_utm: tuple, years: list[int]):
    """Read read_region(bbox_utm, y) for every y in `years`.

    Returns (mosaics: dict[year, (h,w,128) float32], transform, (h, w)).
    Raises ShapeMismatchError if the years' windows are not identical in
    shape and affine transform (per spec step 2).
    """
    mosaics = {}
    ref_shape, ref_transform = None, None
    for y in years:
        mosaic, transform = ds_zone.tessera.read_region(bbox_utm, y)
        shape = mosaic.shape[:2]
        if mosaic.shape[2] != EMB_DIM:
            raise ShapeMismatchError(
                f"year {y}: {mosaic.shape[2]} bands, expected {EMB_DIM}"
            )
        if ref_shape is None:
            ref_shape, ref_transform = shape, transform
        elif shape != ref_shape or not _transforms_close(transform, ref_transform):
            raise ShapeMismatchError(
                f"year {y}: shape={shape} transform={tuple(transform)[:6]} != "
                f"reference (year {years[0]}) shape={ref_shape} "
                f"transform={tuple(ref_transform)[:6]}"
            )
        mosaics[y] = mosaic
    return mosaics, ref_transform, ref_shape


def _estimate_window(ds_zone, grp: gpd.GeoDataFrame, buffer_m: float):
    """Estimate the read_region() window for `grp` at this zone, WITHOUT
    reading any raster data: just CRS resolution + parcel reprojection +
    bbox arithmetic. Used both by process_tile_group()'s pre-split check
    and by rank_tiles_by_estimated_size() (--pilot-largest).

    Returns (bbox_utm, crs_str, grp_utm, h_est, w_est).
    """
    crs_str = ds_zone.tessera.crs
    grp_utm = grp.to_crs(crs_str)
    minx, miny, maxx, maxy = grp_utm.total_bounds
    bbox_utm = (minx - buffer_m, miny - buffer_m, maxx + buffer_m, maxy + buffer_m)
    w_est = (bbox_utm[2] - bbox_utm[0]) / PIXEL_SIZE_ESTIMATE_M
    h_est = (bbox_utm[3] - bbox_utm[1]) / PIXEL_SIZE_ESTIMATE_M
    return bbox_utm, crs_str, grp_utm, h_est, w_est


def rank_tiles_by_estimated_size(
    gt, groups, tile_keys: list[tuple[float, float]], buffer_m: float = PARCEL_BUFFER_M,
) -> pd.DataFrame:
    """Pre-scan ALL `tile_keys` (no raster reads -- only CRS resolution and
    parcel reprojection, so this is fast even over all ~587 national tiles;
    GeoTesseraZarr caches zone datasets, and Czechia spans only 2 UTM
    zones) and rank them by estimated read-window pixel count (h_est *
    w_est from the parcel-group bbox + buffer), descending.

    Used by --pilot-largest to pick genuinely the largest windows
    nationally, as opposed to --max-tiles' "first N, sorted by
    (tile_lon, tile_lat)".
    """
    rows = []
    for (tile_lon, tile_lat) in tile_keys:
        grp = groups.get_group((tile_lon, tile_lat))
        ds_zone = gt.open_zone(lon=tile_lon)
        _bbox, _crs, _grp_utm, h_est, w_est = _estimate_window(ds_zone, grp, buffer_m)
        rows.append(dict(tile_lon=tile_lon, tile_lat=tile_lat, n_parcels=len(grp),
                          h_est=h_est, w_est=w_est, pixels_est=h_est * w_est))
    return pd.DataFrame(rows).sort_values("pixels_est", ascending=False).reset_index(drop=True)


# =============================================================================
# Per-(sub)group extraction: memory-aware recursive quadrant split (step 5),
# then validity mask + LOO distances (steps 3-4), then exactextract (step 6),
# then long-format rows (step 7, minus x_5514/y_5514/edge_dist_m, which are
# added once at merge time -- see run_merge()).
# =============================================================================
def process_tile_group(
    gt, tile_lon: float, tile_lat: float, grp: gpd.GeoDataFrame,
    wkt_cache: dict, buffer_m: float = PARCEL_BUFFER_M, depth: int = 0,
    split_events: Optional[list] = None,
) -> tuple[Optional[pd.DataFrame], bool, Optional[str]]:
    """Returns (long_df_or_None, skipped: bool, skip_reason_or_None).

    `split_events`, if given, is a mutable list that gets one dict appended
    to it every time the spatial-quadrant split actually triggers anywhere
    in this call's recursion tree (used by run_extraction() to log how
    often the split path is exercised, per tile and across the whole run).
    """
    ds_zone = gt.open_zone(lon=tile_lon)
    crs_str = ds_zone.tessera.crs
    if crs_str not in wkt_cache:
        wkt_cache[crs_str] = CRS.from_user_input(crs_str).to_wkt()
    wkt = wkt_cache[crs_str]

    bbox_utm, _crs_str, grp_utm, h_est, w_est = _estimate_window(ds_zone, grp, buffer_m)

    if w_est * h_est > MAX_PIXELS_PER_WINDOW and len(grp) > 1 and depth < MAX_SPLIT_DEPTH:
        cx = grp_utm.geometry.centroid.x
        cy = grp_utm.geometry.centroid.y
        mx, my = cx.median(), cy.median()
        quads = [
            grp[(cx <= mx) & (cy <= my)], grp[(cx <= mx) & (cy > my)],
            grp[(cx > mx) & (cy <= my)], grp[(cx > mx) & (cy > my)],
        ]
        quads = [q for q in quads if len(q) > 0]
        if len(quads) > 1:
            log(f"    [depth={depth}] estimated window {h_est:.0f}x{w_est:.0f} "
                f"= {h_est * w_est:,.0f}px > {MAX_PIXELS_PER_WINDOW:,} -- "
                f"splitting {len(grp)} parcel(s) into {len(quads)} quadrant(s)")
            log(f"WARNING: spatial quadrant-split triggered for tile="
                f"({tile_lon:.2f},{tile_lat:.2f}) at depth={depth} "
                f"(estimated window {h_est:.0f}x{w_est:.0f}px = "
                f"{h_est * w_est:,.0f}px exceeds MAX_PIXELS_PER_WINDOW="
                f"{MAX_PIXELS_PER_WINDOW:,}); this tile's part will be "
                f"flagged tile_split=True.")
            if split_events is not None:
                split_events.append(dict(
                    tile_lon=tile_lon, tile_lat=tile_lat, depth=depth,
                    h_est=h_est, w_est=w_est, pixels_est=h_est * w_est,
                    n_parcels=len(grp), n_quadrants=len(quads),
                ))
            frames, skip_reasons = [], []
            for q in quads:
                df_q, skipped_q, reason_q = process_tile_group(
                    gt, tile_lon, tile_lat, q, wkt_cache, buffer_m, depth + 1,
                    split_events=split_events)
                if df_q is not None:
                    frames.append(df_q)
                if skipped_q:
                    skip_reasons.append(reason_q)
            combined = pd.concat(frames, ignore_index=True) if frames else None
            return combined, bool(skip_reasons), ("; ".join(skip_reasons) if skip_reasons else None)
        log(f"    [depth={depth}] quadrant split degenerate (all {len(grp)} "
            f"parcel(s) fall in one quadrant) -- proceeding without further "
            "splitting.")

    try:
        mosaics, transform, (h, w) = _read_all_years(ds_zone, bbox_utm, YEARS)
    except ShapeMismatchError as e:
        return None, True, str(e)

    log(f"    [depth={depth}] window={h}x{w}px ({h * w:,} px), {len(grp)} parcel(s)"
        f"  [est. was {h_est:.0f}x{w_est:.0f}={h_est * w_est:,.0f}px]")

    # ---- Step 3: common 6-year validity mask (all 128 bands finite) ----
    valid = np.ones((h, w), dtype=bool)
    for y in YEARS:
        valid &= np.isfinite(mosaics[y]).all(axis=2)

    # ---- Steps 4-5: LOO distances, baseline sum computed once, year arrays
    # freed as soon as they are no longer needed ----
    sum_base = None
    for y in BASELINE_YEARS:
        e = mosaics[y].astype(np.float32, copy=False)
        sum_base = e.copy() if sum_base is None else sum_base + e

    dist = {}
    n_base = len(BASELINE_YEARS)
    for y in BASELINE_YEARS:
        c_y = (sum_base - mosaics[y]) / (n_base - 1)
        dist[y] = _cosine_distance_pixelwise(mosaics[y], c_y)
        del c_y
    for y in BASELINE_YEARS:
        del mosaics[y]  # free now that every LOO distance has used them

    c_event = sum_base / n_base
    del sum_base
    dist[EVENT_YEAR] = _cosine_distance_pixelwise(mosaics[EVENT_YEAR], c_event)
    del mosaics[EVENT_YEAR], c_event, mosaics

    for y in YEARS:
        dist[y] = np.where(valid, dist[y], np.nan).astype(np.float32)
    del valid

    # ---- Step 6: exactextract on the six distance rasters ----
    from exactextract import exact_extract
    from exactextract.raster import NumPyRasterSource

    px = transform.a
    xmin, ymax = transform.c, transform.f
    xmax = xmin + px * w
    ymin = ymax + transform.e * h

    sources = [
        NumPyRasterSource(
            np.ascontiguousarray(dist[y]), xmin, ymin, xmax, ymax,
            nodata=np.nan, name=f"d{y}", srs_wkt=wkt,
        )
        for y in YEARS
    ]
    del dist

    res = exact_extract(
        sources, grp_utm.reset_index(drop=True),
        ["values", "coverage", "center_x", "center_y"],
        include_cols=[ID_COL], output="pandas",
    )

    # ---- Step 6 (assertion): equal list lengths across the six rasters ----
    val_cols = [f"d{y}_values" for y in YEARS]
    cov_col, cx_col, cy_col = f"d{YEARS[0]}_coverage", f"d{YEARS[0]}_center_x", f"d{YEARS[0]}_center_y"
    for _, row in res.iterrows():
        lens = {c: len(row[c]) for c in val_cols}
        lens["coverage"] = len(row[cov_col])
        if len(set(lens.values())) != 1:
            fail(f"tile=({tile_lon:.2f},{tile_lat:.2f}) ID_DPB={row[ID_COL]}: "
                 f"unequal list lengths across the six distance rasters: {lens}")
        for y in YEARS[1:]:
            if not np.array_equal(row[f"d{y}_coverage"], row[cov_col]):
                fail(f"tile=({tile_lon:.2f},{tile_lat:.2f}) ID_DPB={row[ID_COL]}: "
                     f"coverage for year {y} differs from year {YEARS[0]} -- "
                     "the six rasters are not on the same grid as expected.")

    # ---- Step 7 (partial): explode to long format, coverage >= 0.5 ----
    frames = []
    for _, row in res.iterrows():
        cov = np.asarray(row[cov_col])
        keep = cov >= COVERAGE_MIN
        if not keep.any():
            continue
        rec = {
            ID_COL: row[ID_COL],
            "x_utm": np.asarray(row[cx_col])[keep],
            "y_utm": np.asarray(row[cy_col])[keep],
            "coverage": cov[keep],
        }
        for y in YEARS:
            rec[f"d{y}"] = np.asarray(row[f"d{y}_values"])[keep]
        n = int(keep.sum())
        frame = pd.DataFrame({
            ID_COL: np.full(n, rec[ID_COL]),
            "x_utm": rec["x_utm"], "y_utm": rec["y_utm"],
            "utm_crs": crs_str, "coverage": rec["coverage"],
            # exactextract's "values" op returns float64 regardless of the
            # NumPyRasterSource's input dtype -- cast back to float32 here
            # (the rasters were computed in float32, per spec step 4; also
            # keeps file size down for the national run, as in Part 1).
            **{f"d{y}": rec[f"d{y}"].astype(np.float32) for y in YEARS},
        })
        frames.append(frame)

    long_df = (
        pd.concat(frames, ignore_index=True) if frames else
        pd.DataFrame(columns=[ID_COL, "x_utm", "y_utm", "utm_crs", "coverage",
                               *[f"d{y}" for y in YEARS]])
    )
    return long_df, False, None


def _process_tile_with_retry(gt, tile_lon: float, tile_lat: float, grp, wkt_cache, split_events: list):
    """Retries process_tile_group on genuine (network/read) exceptions only
    -- a ShapeMismatchError is already a clean (non-exceptional) skip
    signal returned by process_tile_group itself, not retried here."""
    last_exc = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            return process_tile_group(gt, tile_lon, tile_lat, grp, wkt_cache,
                                       split_events=split_events)
        except Exception as e:
            last_exc = e
            if attempt < MAX_RETRIES:
                backoff = BASE_BACKOFF_S * (2 ** attempt)
                log(f"    tile={extract_lib.tile_key(tile_lon, tile_lat)} "
                    f"attempt {attempt + 1}/{MAX_RETRIES + 1} failed: {e}; "
                    f"retrying in {backoff:.1f}s")
                time.sleep(backoff)
    return None, True, f"network/read error after {MAX_RETRIES} retries: {last_exc}"


# =============================================================================
# Extraction loop
# =============================================================================
def run_extraction(max_tiles: Optional[int] = None, pilot_largest: Optional[int] = None):
    """Run the (possibly restricted) extraction loop.

    `max_tiles` and `pilot_largest` are mutually exclusive (enforced by the
    CLI parser): `max_tiles` takes the first N tiles sorted by
    (tile_lon, tile_lat); `pilot_largest` ranks ALL national tiles by
    estimated read-window size (no raster reads) and takes the N largest,
    to deliberately exercise the memory-aware quadrant-split path.
    """
    header(f"EXTRACTION -- max_tiles={max_tiles}  pilot_largest={pilot_largest}")
    log(f"Dataset: {DATASET_VERSION}/{DATASET_VARIANT}  parts dir: {PARTS_DIR}")
    log(f"Resumable unit: one tile across all {len(YEARS)} years "
        f"(years={YEARS}, baseline={BASELINE_YEARS}, event={EVENT_YEAR})")
    log(f"PARCEL_BUFFER_M={PARCEL_BUFFER_M}  COVERAGE_MIN={COVERAGE_MIN}  "
        f"MAX_PIXELS_PER_WINDOW={MAX_PIXELS_PER_WINDOW:,}  "
        f"(window-size pre-check uses PIXEL_SIZE_ESTIMATE_M={PIXEL_SIZE_ESTIMATE_M}, "
        "verified against the actual read_region() shape afterwards)")

    _gdf, groups, tile_keys = load_tile_groups()
    log(f"\n{LPIS_GPKG}: grouped into {len(tile_keys)} distinct 0.1-degree "
        f"TESSERA tiles nationally")

    n_backfilled = _backfill_tile_split_column(tile_keys)
    if n_backfilled:
        log(f"Migration: backfilled tile_split=False into {n_backfilled} "
            f"pre-existing part(s) (see lines above).")

    gt = None
    if pilot_largest is not None:
        gt = _open_store_with_retry()
        header(f"--pilot-largest {pilot_largest}: ranking all {len(tile_keys)} national "
               "tiles by estimated window size (no raster reads)")
        rank_df = rank_tiles_by_estimated_size(gt, groups, tile_keys, PARCEL_BUFFER_M)
        log(f"Estimated-size ranking, top {min(10, len(rank_df))} of "
            f"{len(rank_df)} tiles (full ranking kept in-memory only):")
        log_df(rank_df.head(10))
        top = rank_df.head(pilot_largest)
        tile_keys = list(zip(top["tile_lon"], top["tile_lat"]))
        log(f"\nSelected the {len(tile_keys)} LARGEST-estimated-window tile(s) "
            f"(TESTING ONLY): {[(round(tl,2), round(tla,2)) for tl, tla in tile_keys]}")
    elif max_tiles is not None:
        tile_keys = tile_keys[:max_tiles]
        log(f"--max-tiles {max_tiles}: restricting this run to "
            f"{len(tile_keys)} tile(s) (TESTING ONLY).")

    already = [extract_lib.part_is_readable(part_path(tl, tla)) for (tl, tla) in tile_keys]
    n_already = sum(already)
    log(f"{len(tile_keys)} tile(s) to consider; {n_already} part(s) already "
        f"present and readable (skipped); {len(tile_keys) - n_already} remaining")

    wkt_cache: dict = {}
    processed, skipped, timing_rows = [], [], []
    all_split_events: list = []
    t_start = time.time()

    for i, ((tile_lon, tile_lat), is_done) in enumerate(zip(tile_keys, already), start=1):
        elapsed_all = time.time() - t_start
        eta = _eta(elapsed_all, i, len(tile_keys))
        tag = f"[{i}/{len(tile_keys)}] tile=({tile_lon:6.2f},{tile_lat:6.2f})"

        if is_done:
            log(f"{tag}  SKIP (part exists)  elapsed={elapsed_all/60:6.2f}min  "
                f"ETA={eta/60:6.2f}min")
            processed.append((tile_lon, tile_lat))
            continue

        if gt is None:
            gt = _open_store_with_retry()

        grp = groups.get_group((tile_lon, tile_lat))
        ds_zone0 = gt.open_zone(lon=tile_lon)
        _bbox0, _crs0, _grp_utm0, h_est, w_est = _estimate_window(ds_zone0, grp, PARCEL_BUFFER_M)

        rss_before = psutil.Process().memory_info().rss
        t0 = time.time()
        tile_split_events: list = []
        long_df, was_skipped, reason = _process_tile_with_retry(
            gt, tile_lon, tile_lat, grp, wkt_cache, tile_split_events)
        tile_elapsed = time.time() - t0
        rss_after = psutil.Process().memory_info().rss
        peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0  # KB->MB (Linux)
        split_triggered = len(tile_split_events) > 0
        all_split_events.extend(tile_split_events)

        if was_skipped or long_df is None:
            skipped.append((tile_lon, tile_lat, reason))
            log(f"{tag}  SKIPPED: {reason}  tile_elapsed={tile_elapsed:.1f}s  "
                f"split_triggered={split_triggered} ({len(tile_split_events)} event(s))")
            continue

        long_df["tile_split"] = split_triggered  # per spec: parts must be flagged
        extract_lib.atomic_write_parquet(long_df, part_path(tile_lon, tile_lat))
        processed.append((tile_lon, tile_lat))
        timing_rows.append(dict(
            tile_lon=tile_lon, tile_lat=tile_lat, n_parcels=len(grp),
            h_est=round(h_est), w_est=round(w_est), pixels_est=round(h_est * w_est),
            n_px_rows=len(long_df), tile_elapsed_s=tile_elapsed,
            rss_before_mb=rss_before / 1e6, rss_after_mb=rss_after / 1e6,
            peak_rss_mb=peak_rss_mb, split_triggered=split_triggered,
            n_split_events=len(tile_split_events),
        ))
        elapsed_all = time.time() - t_start
        eta = _eta(elapsed_all, i, len(tile_keys))
        log(f"{tag}  OK  n_parcels={len(grp):5d}  est_window={h_est:.0f}x{w_est:.0f}"
            f"={h_est*w_est:,.0f}px  pixel_rows={len(long_df):7,d}  "
            f"tile_elapsed={tile_elapsed:6.2f}s  rss_after={rss_after/1e6:7.1f}MB  "
            f"peak_rss_so_far={peak_rss_mb:7.1f}MB  "
            f"split_triggered={split_triggered} ({len(tile_split_events)} event(s))  "
            f"elapsed={elapsed_all/60:6.2f}min  ETA={eta/60:6.2f}min")

    header("Extraction summary")
    n_tiles_split = len({(e["tile_lon"], e["tile_lat"]) for e in all_split_events})
    log(f"tiles considered: {len(tile_keys)}  already-done: {n_already}  "
        f"completed this run: {len(timing_rows)}  skipped this run: {len(skipped)}")
    log(f"Spatial quadrant-split triggered on {n_tiles_split} / {len(timing_rows)} "
        f"newly-processed tile(s) this run ({len(all_split_events)} total split "
        f"event(s) across all recursion depths; MAX_PIXELS_PER_WINDOW="
        f"{MAX_PIXELS_PER_WINDOW:,}).")
    if all_split_events:
        split_tile_ids = sorted({(e["tile_lon"], e["tile_lat"]) for e in all_split_events})
        log(f"\nWARNING: spatial quadrant-split triggered for {len(split_tile_ids)} "
            f"tile(s) this run -- their parts are flagged tile_split=True:")
        for (tl, tla) in split_tile_ids:
            log(f"  WARNING: tile=({tl:.2f},{tla:.2f})")
        log("\nFull split-event log (one row per recursion-depth split, not per tile):")
        log_df(pd.DataFrame(all_split_events))
    else:
        log("No split events this run -- no tile needed flagging.")
    if skipped:
        log("\nSKIPPED tiles (skipped-tiles list; re-running this script will "
            "retry these -- they are NOT marked done):")
        for tl, tla, reason in skipped:
            log(f"  tile=({tl:.2f},{tla:.2f}): {reason}")
    else:
        log("No skipped tiles this run.")
    return processed, skipped, timing_rows


# =============================================================================
# Pilot report (--max-tiles / --pilot-largest): time/RSS/window-size/split
# status already logged inline above; this table + the pixel-count-vs-area
# and distance-range diagnostics are the spec step 9 pilot deliverables.
# =============================================================================
def run_pilot_report(tile_keys_processed: list[tuple[float, float]], timing_rows: list[dict]):
    header("PILOT REPORT")

    if timing_rows:
        header("Per tile: estimated window size, whether the spatial split "
               "triggered, time, peak RSS (see also inline log lines above)")
        log_df(pd.DataFrame(timing_rows)[
            ["tile_lon", "tile_lat", "n_parcels", "h_est", "w_est", "pixels_est",
             "split_triggered", "n_split_events", "n_px_rows", "tile_elapsed_s",
             "rss_before_mb", "rss_after_mb", "peak_rss_mb"]
        ])
    else:
        log("No tiles were newly processed this run (all parts already existed).")

    frames = []
    for (tl, tla) in tile_keys_processed:
        p = part_path(tl, tla)
        if extract_lib.part_is_readable(p):
            frames.append(pd.read_parquet(p))
    if not frames:
        log("\nNo readable parts for the processed tiles -- nothing further to report.")
        return
    df = pd.concat(frames, ignore_index=True)
    log(f"\nPixel rows from {len(tile_keys_processed)} pilot tile(s): {len(df):,} "
        f"({df[ID_COL].nunique():,} distinct parcels)")

    header("Pixel counts vs. geom_area_m2 / 100 (pilot tiles only)")
    gdf = gpd.read_file(LPIS_GPKG)[[ID_COL, "geom_area_m2", CLASS_COL]]
    npx = df.groupby(ID_COL).size().rename("n_px").reset_index()
    npx = npx.merge(gdf, on=ID_COL, how="left")
    npx["n_px_per_100m2_area"] = npx["n_px"] / (npx["geom_area_m2"] / 100.0)
    log_df(npx)

    header("Distance ranges (pilot tiles only)")
    rows = []
    for y in YEARS:
        v = df[f"d{y}"].dropna().to_numpy()
        if len(v) == 0:
            rows.append(dict(year=y, n=0, d_min=np.nan, d_median=np.nan, d_max=np.nan))
            continue
        rows.append(dict(year=y, n=len(v), d_min=float(v.min()),
                          d_median=float(np.median(v)), d_max=float(v.max())))
    log_df(pd.DataFrame(rows))

    header("Coverage distribution (pilot tiles only)")
    cov = df["coverage"].to_numpy()
    log(f"coverage: min={cov.min():.4f}  median={np.median(cov):.4f}  max={cov.max():.4f}  "
        f"(all rows already filtered to coverage >= {COVERAGE_MIN})")


# =============================================================================
# Merge + validation + x_5514/y_5514/edge_dist_m + t02-exclusion flag
# =============================================================================
def run_merge():
    header("MERGE -- per-tile pixel_parts -> tessera_pixel_distances.parquet")

    _gdf, _groups, tile_keys = load_tile_groups()  # TRUE national tile set
    n_backfilled = _backfill_tile_split_column(tile_keys)
    if n_backfilled:
        log(f"Migration: backfilled tile_split=False into {n_backfilled} "
            f"pre-existing part(s) (see lines above).")
    expected_parts = [part_path(tl, tla) for (tl, tla) in tile_keys]
    existing = [p for p in expected_parts if extract_lib.part_is_readable(p)]
    log(f"{len(existing)}/{len(expected_parts)} tile part(s) present and readable.")
    if len(existing) < len(expected_parts):
        log("NOT merging -- run the full extraction (no --max-tiles) to "
            "completion first, then re-run with --merge-only.")
        return

    header("Loading + concatenating all tile parts")
    dfs = [pd.read_parquet(p) for p in existing]
    df = pd.concat(dfs, ignore_index=True)
    log(f"Concatenated {len(df):,} pixel rows from {len(existing)} tile parts "
        f"({df[ID_COL].nunique():,} distinct parcels).")

    present_ids = set(df[ID_COL].unique())
    all_ids = set(_gdf[ID_COL])
    missing_ids = sorted(all_ids - present_ids)
    log(f"ID_DPB present: {len(present_ids):,} / {NATIONAL_PARCEL_COUNT:,} expected.")
    if missing_ids:
        log(f"  MISSING {len(missing_ids)} ID_DPB (zero qualifying pixels in "
            f"every tile, e.g. always masked out): "
            f"{missing_ids[:50]}{' ...' if len(missing_ids) > 50 else ''}")

    header("STEP 7 (cont.) - Add x_5514 / y_5514 (pyproj, per utm_crs group)")
    x5514 = np.empty(len(df), dtype=np.float64)
    y5514 = np.empty(len(df), dtype=np.float64)
    x_arr, y_arr = df["x_utm"].to_numpy(), df["y_utm"].to_numpy()
    for crs_val, pos in df.groupby("utm_crs", sort=False).indices.items():
        tr = Transformer.from_crs(crs_val, 5514, always_xy=True)
        x5514[pos], y5514[pos] = tr.transform(x_arr[pos], y_arr[pos])
    df["x_5514"] = x5514
    df["y_5514"] = y5514
    log(f"utm_crs values present: {sorted(df['utm_crs'].unique())}")

    header("STEP 7 (cont.) - Add edge_dist_m (vectorised per parcel, shapely 2, EPSG:5514)")
    gdf_5514 = gpd.read_file(LPIS_GPKG).set_index(ID_COL)
    boundaries = gdf_5514.geometry.boundary
    missing_geom = present_ids - set(gdf_5514.index)
    if missing_geom:
        fail(f"{len(missing_geom)} ID_DPB in the pixel data have no parcel "
             f"geometry in {LPIS_GPKG}: {sorted(missing_geom)[:20]}")
    edge_dist = np.empty(len(df), dtype=np.float64)
    x5514_arr, y5514_arr = df["x_5514"].to_numpy(), df["y_5514"].to_numpy()
    for pid, pos in df.groupby(ID_COL, sort=False).indices.items():
        b = boundaries.loc[pid]
        pts = shapely.points(x5514_arr[pos], y5514_arr[pos])
        edge_dist[pos] = shapely.distance(pts, b)
    df["edge_dist_m"] = edge_dist
    log(f"edge_dist_m: min={edge_dist.min():.3f}  median={np.median(edge_dist):.3f}  "
        f"max={edge_dist.max():.3f}")

    header("STEP 8 - Flag the t02-excluded parcels (not dropped)")
    excl = pd.read_csv(EXCLUDED_CSV)
    excl_ids = set(excl[ID_COL])
    if len(excl_ids) != EXPECTED_N_EXCLUDED:
        log(f"  WARNING: expected {EXPECTED_N_EXCLUDED} excluded parcels from "
            f"t02_validate ({EXCLUDED_CSV}), found {len(excl_ids)}.")
    df["excluded_t02"] = df[ID_COL].isin(excl_ids)
    n_flagged_rows = int(df["excluded_t02"].sum())
    n_flagged_parcels = df.loc[df["excluded_t02"], ID_COL].nunique()
    log(f"  Flagged {n_flagged_rows:,} pixel row(s) belonging to "
        f"{n_flagged_parcels} / {len(excl_ids)} t02-excluded parcel(s) "
        f"(excluded_t02=True; rows are NOT dropped from this file).")

    header("STEP 8 (cont.) - tile_split summary (tiles where the memory-aware "
           "quadrant-split triggered during extraction)")
    n_split_rows = int(df["tile_split"].sum())
    split_tiles_df = df.loc[df["tile_split"]]
    n_split_parcels = split_tiles_df[ID_COL].nunique()
    if n_split_rows:
        log(f"  WARNING: {n_split_rows:,} pixel row(s) ({n_split_parcels} "
            f"parcel(s)) come from tile(s) where the spatial quadrant-split "
            f"triggered (tile_split=True); see "
            f"results/tessera/t03_pixel_distances/run_log.txt extraction "
            f"summary for the exact tile list.")
    else:
        log("  No tile triggered the spatial quadrant-split anywhere in the "
            "national run (tile_split=True nowhere).")

    header("Checks")
    out_cols = [ID_COL, "x_utm", "y_utm", "utm_crs", "coverage",
                *[f"d{y}" for y in YEARS], "x_5514", "y_5514", "edge_dist_m",
                "excluded_t02", "tile_split"]
    n_nan = int(df[[c for c in out_cols if c != "utm_crs"]].isna().to_numpy().sum())
    log(f"NaN cells in final table (excluding the string utm_crs column): {n_nan}")
    if n_nan:
        fail(f"{n_nan} NaN cell(s) found in the final pixel table -- aborting.")

    orch_ids = _gdf.loc[_gdf[CLASS_COL] == "ovocn\u00fd sad", ID_COL]
    log(f"Total pixel rows: {len(df):,}; orchard pixel rows: "
        f"{int(df[ID_COL].isin(orch_ids).sum()):,}")

    header("Save parquet")
    MERGED_PATH.parent.mkdir(parents=True, exist_ok=True)
    extract_lib.atomic_write_parquet(df[out_cols], MERGED_PATH)
    log(f"Saved {MERGED_PATH} ({len(df):,} rows, "
        f"{MERGED_PATH.stat().st_size / 1e6:.2f} MB)")


# =============================================================================
# CLI
# =============================================================================
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="National TESSERA PER-PIXEL distance extraction "
                    "(resumable, per-tile parts); same CLI as t01_extract.py, "
                    "plus --pilot-largest."
    )
    sel = ap.add_mutually_exclusive_group()
    sel.add_argument(
        "--max-tiles", type=int, default=None, metavar="N",
        help="Only process the first N tiles, sorted by (tile_lon, tile_lat); "
             "TESTING ONLY. Runs the pilot report + GATE afterwards and stops.",
    )
    sel.add_argument(
        "--pilot-largest", type=int, default=None, metavar="N",
        help="Rank ALL national tiles by estimated read-window size (h_est * "
             "w_est from the parcel-group bbox + buffer; no raster reads) and "
             "process only the N largest -- deliberately exercises the "
             "memory-aware quadrant-split path. TESTING ONLY, but parts are "
             "written to the same pixel_parts/ directory and are valid, "
             "reusable parts for the full national run. Runs the pilot "
             "report + GATE afterwards and stops.",
    )
    ap.add_argument(
        "--merge-only", action="store_true",
        help="Skip extraction; only attempt the merge + validation step.",
    )
    return ap.parse_args(argv)


def main(argv=None):
    global _LOG
    args = parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")

    header(f"t03_pixel_distances.py run started "
           f"{dt.datetime.now().isoformat(timespec='seconds')}")
    log(f"dataset: {DATASET_VERSION}/{DATASET_VARIANT}  parts dir: {PARTS_DIR}")
    log(f"args: max_tiles={args.max_tiles}  pilot_largest={args.pilot_largest}  "
        f"merge_only={args.merge_only}")

    if args.merge_only:
        log("--merge-only: skipping extraction loop.")
        run_merge()
    else:
        is_pilot = args.max_tiles is not None or args.pilot_largest is not None
        processed, skipped, timing_rows = run_extraction(args.max_tiles, args.pilot_largest)
        if is_pilot:
            run_pilot_report(processed, timing_rows)
            header("GATE: TESSERA pilot done - send run_log to supervisor")
            print("GATE: TESSERA pilot done - send run_log to supervisor")
        else:
            run_merge()

    header("DONE")
    _LOG.close()


if __name__ == "__main__":
    main()
