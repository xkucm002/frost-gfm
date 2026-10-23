#!/usr/bin/env python
"""
t01_extract.py

National TESSERA extraction (resumable), all 18,718 parcels of
``data/processed/lpis_filtered_national.gpkg``, years 2019-2024.

Reuses the exact extraction logic validated in ``t00_pilot.py`` Step 4 --
moved into ``extract_lib.py`` and imported unchanged here: group parcels by
the 0.1-degree TESSERA tile containing their centroid, read each tile-year
window with ``GeoTesseraZarr.open_zone(...).tessera.read_region`` (native
UTM, dequantised internally), and compute per-parcel coverage-weighted band
means (+ ``n_pixels_weighted``) with ``exactextract``.

Resumability
------------
One part file per tile-year is written to
``data/raw/tessera/v1.1_dclimate/parts/{year}_{tile}.parquet``
(``tile`` = ``extract_lib.tile_key(tile_lon, tile_lat)``, e.g.
``"16.45_48.85"``). A part already on disk and readable (a valid parquet
file, per ``extract_lib.part_is_readable``) is skipped without touching the
network, so interrupting and rerunning this script (e.g. under ``nohup``
across days) resumes exactly where it left off. Parts are written
atomically (temp file, then ``os.replace``), so a crash mid-write can never
leave a corrupt part that would be mistaken for a complete one.

Network robustness
-------------------
Opening the store and each tile-year extraction get up to 4 retries with
exponential backoff (2s, 4s, 8s, 16s). A tile-year that still fails after
all retries is logged and skipped; the run continues with the next
tile-year and prints a final list of all failed tile-years (rerun the same
command to retry just those -- everything else is skipped as already done).

Merge
-----
Once *all* tile-year parts for a year exist, that year's parts are merged
into ``data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet`` (columns
``ID_DPB``, ``n_pixels_weighted``, ``T000`` .. ``T127``, embedding + weight
columns cast to float32) and validated: 18,718 rows, unique ``ID_DPB``,
identical ``ID_DPB`` sets across every merged year currently on disk, no
NaN, ``n_pixels_weighted >= 1``. The merge/validation step always checks
against the *true* national tile set (ignores ``--max-tiles``), so a
partial/test run correctly reports "not all parts present yet" instead of
merging an incomplete year.

Everything printed is also written (appended -- this script is designed to
be invoked repeatedly) to ``results/tessera/t01_extract/run_log.txt``.

CLI
---
    --years YEAR [YEAR ...]   Years to process (default: all of
                               config_tessera.YEARS, i.e. 2019-2024).
    --max-tiles N              Only process the first N tiles (sorted by
                               (tile_lon, tile_lat)); for testing only.
    --merge-only                Skip extraction; only attempt the merge +
                               validation step for --years.
"""
import argparse
import datetime as dt
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

# src/ on sys.path so sibling packages (common, tessera) import cleanly
# regardless of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tessera import extract_lib  # noqa: E402
from tessera.config_tessera import (  # noqa: E402
    DATASET_VERSION,
    DATASET_VARIANT,
    YEARS,
    EMB_COLS,
    RAW_DIR,
    RESULTS_DIR,
    LPIS_GPKG,
    ID_COL,
    NATIONAL_PARCEL_COUNT,
)

# =============================================================================
# CONFIG
# =============================================================================
PARTS_DIR = RAW_DIR / "parts"
OUT = RESULTS_DIR / "t01_extract"
PARCEL_BUFFER_M = extract_lib.PARCEL_BUFFER_M  # 20 m, same as t00_pilot.py

MAX_RETRIES = 4          # per tile-year (and for opening the store itself)
BASE_BACKOFF_S = 2.0      # exponential: 2, 4, 8, 16 s

OUT.mkdir(parents=True, exist_ok=True)
PARTS_DIR.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Logging -- append mode: this script is meant to be stopped/resumed (e.g.
# under nohup, across days), so each run's log is appended, not overwritten.
# =============================================================================
_LOG = None  # file handle; opened inside main() only (v2-F0: no write at import)


def log(*args):
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def header(t):
    log("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


# =============================================================================
# Path helpers
# =============================================================================
def part_path(year: int, tile_lon: float, tile_lat: float) -> Path:
    return PARTS_DIR / f"{year}_{extract_lib.tile_key(tile_lon, tile_lat)}.parquet"


def merged_path(year: int) -> Path:
    return RAW_DIR / f"tessera_{year}.parquet"


def _eta(elapsed_s: float, i: int, total: int) -> float:
    """Simple linear ETA from progress so far (index i of total, 1-based)."""
    if i <= 0:
        return float("nan")
    return (elapsed_s / i) * (total - i)


# =============================================================================
# Shared setup: load parcels, group by tile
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
# Store open / extraction, with retry + exponential backoff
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


def _extract_with_retry(gt, tile_lon, tile_lat, grp, year, wkt_cache):
    """extract_lib.extract_tile_year with up to MAX_RETRIES retries.

    Returns (df, timing, None) on success, or (None, None, last_exception)
    if every attempt failed.
    """
    last_exc = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            df, timing = extract_lib.extract_tile_year(
                gt, tile_lon, tile_lat, grp, year, wkt_cache,
                buffer_m=PARCEL_BUFFER_M,
            )
            return df, timing, None
        except Exception as e:
            last_exc = e
            if attempt < MAX_RETRIES:
                backoff = BASE_BACKOFF_S * (2 ** attempt)
                log(f"    tile_year={year}_{extract_lib.tile_key(tile_lon, tile_lat)} "
                    f"attempt {attempt + 1}/{MAX_RETRIES + 1} failed: {e}; "
                    f"retrying in {backoff:.1f}s")
                time.sleep(backoff)
    return None, None, last_exc


# =============================================================================
# Extraction loop
# =============================================================================
def run_extraction(years: list[int], max_tiles: int | None) -> list[tuple[int, float, float]]:
    header(f"EXTRACTION -- years={years}  max_tiles={max_tiles}")

    _gdf, groups, tile_keys = load_tile_groups()
    log(f"  {LPIS_GPKG}: grouped into {len(tile_keys)} distinct 0.1-degree "
        f"TESSERA tiles nationally")
    if max_tiles is not None:
        tile_keys = tile_keys[:max_tiles]
        log(f"  --max-tiles {max_tiles}: restricting this run to "
            f"{len(tile_keys)} tile(s) (TESTING ONLY -- do not use for the "
            f"full extraction)")

    tasks = [(y, tl, tla) for y in years for (tl, tla) in tile_keys]
    total = len(tasks)
    already = [
        extract_lib.part_is_readable(part_path(y, tl, tla)) for (y, tl, tla) in tasks
    ]
    n_already = sum(already)
    log(f"  {total} tile-years to consider; {n_already} part(s) already "
        f"present and readable (will be skipped); {total - n_already} "
        f"remaining")

    failed: list[tuple[int, float, float]] = []
    gt = None
    wkt_cache: dict[str, str] = {}
    t_start = time.time()
    n_ok = 0

    for i, ((year, tile_lon, tile_lat), is_done) in enumerate(zip(tasks, already), start=1):
        elapsed = time.time() - t_start
        eta = _eta(elapsed, i, total)
        tag = f"[{i}/{total}] year={year} tile=({tile_lon:6.2f},{tile_lat:6.2f})"

        if is_done:
            log(f"{tag}  SKIP (part exists)  "
                f"elapsed={elapsed/60:7.2f}min  ETA={eta/60:7.2f}min")
            continue

        if gt is None:
            gt = _open_store_with_retry()

        grp = groups.get_group((tile_lon, tile_lat))
        df, timing, exc = _extract_with_retry(gt, tile_lon, tile_lat, grp, year, wkt_cache)

        elapsed = time.time() - t_start
        eta = _eta(elapsed, i, total)
        if df is None:
            failed.append((year, tile_lon, tile_lat))
            log(f"{tag}  FAILED after {MAX_RETRIES} retries: {exc}  "
                f"elapsed={elapsed/60:7.2f}min  ETA={eta/60:7.2f}min")
            continue

        extract_lib.atomic_write_parquet(df, part_path(year, tile_lon, tile_lat))
        n_ok += 1
        log(f"{tag}  OK  n_parcels={timing['n_parcels']:5d}  "
            f"window={timing['height']}x{timing['width']}px  "
            f"read={timing['t_read_s']:6.2f}s  "
            f"extract={timing['t_exactextract_s']:5.2f}s  "
            f"elapsed={elapsed/60:7.2f}min  ETA={eta/60:7.2f}min")

    header("Extraction summary")
    log(f"total tile-years considered: {total}")
    log(f"  already done (skipped):    {n_already}")
    log(f"  completed this run:        {n_ok}")
    log(f"  failed this run:           {len(failed)}")
    if failed:
        log("\nFAILED tile-years (rerun this script to retry -- everything "
            "else will be skipped as already done):")
        for year, tl, tla in failed:
            log(f"  {year} tile=({tl:.2f},{tla:.2f})  "
                f"part={part_path(year, tl, tla).name}")
    else:
        log("No failed tile-years this run.")
    return failed


# =============================================================================
# Merge + validation
# =============================================================================
def run_merge(years: list[int]):
    header("MERGE -- per-tile-year parts -> tessera_{year}.parquet")

    _gdf, _groups, tile_keys = load_tile_groups()  # TRUE national tile set
    n_expected_tiles = len(tile_keys)

    for year in years:
        expected_parts = [part_path(year, tl, tla) for (tl, tla) in tile_keys]
        existing = [p for p in expected_parts if extract_lib.part_is_readable(p)]
        if len(existing) < len(expected_parts):
            log(f"  {year}: {len(existing)}/{len(expected_parts)} tile parts "
                f"present -- NOT merging (run the full extraction, i.e. "
                f"without --max-tiles, to complete this year).")
            continue

        log(f"  {year}: all {n_expected_tiles} tile parts present -- merging")
        dfs = [pd.read_parquet(p) for p in existing]
        df = pd.concat(dfs, ignore_index=True)
        df = df[[ID_COL, "n_pixels_weighted", *EMB_COLS]].copy()
        for c in ["n_pixels_weighted", *EMB_COLS]:
            df[c] = df[c].astype(np.float32)
        out_path = merged_path(year)
        extract_lib.atomic_write_parquet(df, out_path)
        log(f"    wrote {out_path} ({len(df):,} rows, "
            f"{out_path.stat().st_size / 1e6:.2f} MB)")

    # -------------------------------------------------------------------
    # Validation -- over ALL tessera_{year}.parquet files present on disk
    # (cumulative across runs, not just the years processed this run), so
    # the "identical ID sets across years" check is meaningful as soon as
    # 2+ years have been fully merged, however many separate invocations
    # that took.
    # -------------------------------------------------------------------
    header("VALIDATION -- all tessera_{year}.parquet files present on disk")
    present_years = sorted(
        int(p.stem.split("_", 1)[1]) for p in RAW_DIR.glob("tessera_*.parquet")
    )
    if not present_years:
        log("  No merged tessera_{year}.parquet files on disk yet.")
        return

    all_dfs: dict[int, pd.DataFrame] = {y: pd.read_parquet(merged_path(y)) for y in present_years}
    id_sets: dict[int, set] = {}
    all_ok = True
    for year, df in all_dfs.items():
        n = len(df)
        n_unique = int(df[ID_COL].nunique())
        n_nan = int(df.isna().to_numpy().sum())
        n_low = int((df["n_pixels_weighted"] < 1).sum())
        ok_rows = n == NATIONAL_PARCEL_COUNT
        ok_unique = n_unique == n
        ok_nan = n_nan == 0
        ok_npw = n_low == 0
        ok = ok_rows and ok_unique and ok_nan and ok_npw
        all_ok &= ok
        id_sets[year] = set(df[ID_COL].tolist())
        log(f"  {year}: rows={n:,} (expect {NATIONAL_PARCEL_COUNT:,}) "
            f"[{'OK' if ok_rows else 'MISMATCH'}]  "
            f"unique ID_DPB={n_unique:,} [{'OK' if ok_unique else 'DUPLICATES'}]  "
            f"NaN cells={n_nan} [{'OK' if ok_nan else 'HAS NaN'}]  "
            f"n_pixels_weighted<1: {n_low} [{'OK' if ok_npw else 'FAIL'}]")

    if len(id_sets) >= 2:
        years_sorted = sorted(id_sets)
        ref_year = years_sorted[0]
        ref_ids = id_sets[ref_year]
        mismatched = [y for y in years_sorted[1:] if id_sets[y] != ref_ids]
        if mismatched:
            all_ok = False
            log(f"  **FAIL**: ID_DPB set differs from {ref_year} for year(s): "
                f"{mismatched}")
        else:
            log(f"  OK: identical ID_DPB sets across all {len(id_sets)} "
                f"merged years ({years_sorted})")
    else:
        log(f"  Only {len(id_sets)} year(s) merged so far ({sorted(id_sets)}); "
            f"cross-year ID_DPB consistency check needs >= 2 merged years -- "
            f"skipping for now.")

    header("L2 norm of parcel-mean embedding vectors, per merged year")
    for year, df in all_dfs.items():
        vecs = df[EMB_COLS].to_numpy()
        norms = np.linalg.norm(vecs, axis=1)
        log(f"  {year}: min={norms.min():.6f}  median={np.median(norms):.6f}  "
            f"max={norms.max():.6f}")

    log(f"\nAll merged-year checks passed: {all_ok}")


# =============================================================================
# CLI
# =============================================================================
def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="National TESSERA extraction (resumable, per-tile-year parts).",
    )
    ap.add_argument(
        "--years", type=int, nargs="+", default=list(YEARS),
        help=f"Years to extract/merge (default: all -- {YEARS}).",
    )
    ap.add_argument(
        "--max-tiles", type=int, default=None, metavar="N",
        help="Only process the first N tiles (sorted); TESTING ONLY.",
    )
    ap.add_argument(
        "--merge-only", action="store_true",
        help="Skip extraction; only attempt the merge + validation step.",
    )
    return ap.parse_args(argv)


def main(argv=None):
    global _LOG
    args = parse_args(argv)
    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")

    header(f"t01_extract.py run started {dt.datetime.now().isoformat(timespec='seconds')}")
    log(f"dataset: {DATASET_VERSION}/{DATASET_VARIANT}  "
        f"parts dir: {PARTS_DIR}")
    log(f"args: years={args.years}  max_tiles={args.max_tiles}  "
        f"merge_only={args.merge_only}")

    failed = []
    if args.merge_only:
        log("--merge-only: skipping extraction loop.")
    else:
        failed = run_extraction(args.years, args.max_tiles)

    run_merge(args.years)

    header("DONE")
    if failed:
        log(f"{len(failed)} tile-year(s) failed this run -- rerun the same "
            f"command to retry just those (completed parts are skipped).")
    _LOG.close()


if __name__ == "__main__":
    main()
