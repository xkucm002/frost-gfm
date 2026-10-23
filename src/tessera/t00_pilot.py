#!/usr/bin/env python
"""
t00_pilot.py

TESSERA pilot (Steps 3-5 of the "set up a TESSERA workspace and run a pilot"
task):

  Step 3 - Report the dataset versions/variants geotessera knows about.
           Document the original v1.1/cambridge coverage probe (which failed
           for Czechia and is why DATASET_VARIANT was changed to 'dclimate',
           see config_tessera.py and README.md). Probe TESSERA coverage for
           Czechia under v1.1/{DATASET_VARIANT} ('dclimate') and v2.0's
           default variant, using the library's own GeoTesseraZarr.probe().
           HARD GATE: v1.1/{DATASET_VARIANT} must be 'valid' at all 4 probe
           points for every year 2019-2024 (24/24 pairs); otherwise STOP.

  Step 4 - Pilot extraction for OKRES_KOD == 3704, years 2023-2024: group
           parcels by TESSERA 0.1-degree tile, read each tile-year window
           (parcel bbox + 20 m) with GeoTesseraZarr.open_zone(...).tessera.
           read_region (native UTM, already dequantised), reproject parcels
           to that CRS, and compute per-parcel coverage-weighted band means
           (+ n_pixels_weighted = sum of coverage fractions) with
           exactextract.

  Step 5 - Pilot report: wall time and decoded bytes per tile-year/parcel-
           year, extrapolation to the national parcel set, n_pixels_weighted
           diagnostics, L2-norm/unit-normalisation check, within-parcel
           2023-vs-2024 distance by class, and a one-district SZIF-label AUC
           sanity check using common/embed_eval.auc_point.

Everything printed is also written to results/tessera/t00_pilot/run_log.txt.
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

# src/ on sys.path so sibling packages (common, tessera) import cleanly
# regardless of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.embed_eval import cosine_distance, auc_point  # noqa: E402
from tessera import extract_lib  # noqa: E402
from tessera.config_tessera import (  # noqa: E402
    DATASET_VERSION,
    DATASET_VARIANT,
    YEARS,
    EMB_COLS,
    RAW_DIR,
    RESULTS_DIR,
    LPIS_GPKG,
    SZIF_CSV,
    ID_COL,
    CLASS_COL,
    DISTRICT_COL,
    ORCHARD_LABEL,
    NATIONAL_PARCEL_COUNT,
)

# =============================================================================
# CONFIG (pilot-specific; dataset identity and paths come from config_tessera)
# =============================================================================
PILOT_OKRES_KOD = 3704
PILOT_YEARS = [2023, 2024]
# Original 3 Czech probe points, plus a 4th inside the South Moravian
# vineyards (requested when the gate was extended after switching to
# dclimate).
PROBE_POINTS = [
    ("P1", 16.60, 48.85),
    ("P2", 14.45, 50.10),
    ("P3", 17.25, 49.60),
    ("P4", 16.80, 48.80),
]
CAMBRIDGE_UK_POINT = ("Cambridge_UK", 0.12, 52.20)  # sanity point for the doc probe
V2_PROBE_VERSION = "2.0"   # default variant resolved from the library itself
# Shared extraction logic (tile grouping, read_region+exactextract, the bbox
# buffer) lives in extract_lib.py, reused unchanged by t01_extract.py.
PARCEL_BUFFER_M = extract_lib.PARCEL_BUFFER_M  # 20 m, per spec

OUT = RESULTS_DIR / "t00_pilot"
OUT.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)
PILOT_PARQUET = RAW_DIR / "pilot_okres3704.parquet"

# =============================================================================
# Logging (everything printed is also written to run_log.txt)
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


def fail(msg):
    log("\n*** GATE FAILED - STOPPING (per task spec: report, do not work around it) ***")
    log(msg)
    if _LOG is not None:
        _LOG.close()
    sys.exit(1)


# =============================================================================
# Step 3 - versions and coverage
# =============================================================================
def step3_versions_and_coverage():
    import geotessera
    from geotessera import registry as greg
    from geotessera.store import GeoTesseraZarr

    header("STEP 3 - Dataset versions/variants")
    log(f"geotessera version: {geotessera.__version__}")
    log("\nDataset versions/variants reported by geotessera.registry.DATASETS:")
    for ds in greg.DATASETS:
        log(f"  v{ds.version} / {ds.variant:12s}  formats={ds.formats()}  "
            f"({ds.description})")

    # ------------------------------------------------------------------
    # Documentation probe: v1.1/cambridge (the ORIGINAL spec'd variant).
    # Kept here, unchanged from the first pilot run, as the record of why
    # DATASET_VARIANT was switched to 'dclimate'. Not gated -- informational.
    # ------------------------------------------------------------------
    header("STEP 3 (documentation) - original v1.1/cambridge probe (why the "
           "variant was changed)")
    cam_url = greg.zarr_store_url("1.1", "cambridge")
    t0 = time.time()
    gt_cam = GeoTesseraZarr(cam_url)
    log(f"v1.1/cambridge: url={cam_url}")
    log(f"  open time = {time.time() - t0:.2f}s; years in store = {gt_cam.years}")
    cam_rows = []
    for name, lon, lat in PROBE_POINTS[:3]:   # original 3 points only
        for y in YEARS:
            _vec, status = gt_cam.probe(lon, lat, y)
            cam_rows.append(dict(point=name, year=y, status=status))
    cam_df = pd.DataFrame(cam_rows)
    log(cam_df.pivot(index="point", columns="year", values="status").to_string())
    name, lon, lat = CAMBRIDGE_UK_POINT
    _vec, status = gt_cam.probe(lon, lat, 2023)
    log(f"  Sanity check -- probe at an actual Cambridge, UK point "
        f"({lon},{lat}), 2023: {status}")
    log("  -> v1.1/cambridge ('Cambridge test run' per DATASETS above) is a "
        "small regional test dataset with no coverage in Czechia for any "
        "year. DATASET_VARIANT was changed to 'dclimate' (the complete "
        "global v1.1 run) as a result; see README.md.")

    # ------------------------------------------------------------------
    # Hard gate: v1.1/{DATASET_VARIANT} ('dclimate') must cover all 4 probe
    # points for all of 2019-2024.
    # ------------------------------------------------------------------
    header(f"STEP 3 - Coverage probe (GATE): v{DATASET_VERSION.lstrip('v')}/"
           f"{DATASET_VARIANT} vs v2.0 (default variant), Czechia")
    targets = [
        (DATASET_VERSION.lstrip("v"), DATASET_VARIANT),  # "1.1", "dclimate"
        (V2_PROBE_VERSION, None),                        # "2.0", default variant
    ]
    stores, rows = {}, []
    for version, variant in targets:
        url = greg.zarr_store_url(version, variant)
        resolved_variant = variant or greg.default_variant(version, "stream")
        label = f"v{version}/{resolved_variant}"
        t0 = time.time()
        try:
            gt = GeoTesseraZarr(url)
        except Exception as e:
            fail(f"Could not open TESSERA store for {label} at {url}: {e}")
        log(f"\n{label}: url={url}")
        log(f"  open time = {time.time() - t0:.2f}s; years in store = {gt.years}")
        stores[label] = gt

        points = PROBE_POINTS if label.startswith(f"v{targets[0][0]}") else PROBE_POINTS[:3]
        for name, lon, lat in points:
            for y in YEARS:
                t0 = time.time()
                try:
                    _vec, status = gt.probe(lon, lat, y)
                except Exception as e:
                    status = f"ERROR:{e}"
                rows.append(dict(store=label, point=name, lon=lon, lat=lat,
                                  year=y, status=status, probe_s=time.time() - t0))

    cov = pd.DataFrame(rows)
    cov_csv = OUT / "coverage_probe.csv"
    cov.to_csv(cov_csv, index=False)

    log("\nYear x version coverage table (probe status; 'valid' = covered):")
    for label in stores:
        log(f"\n{label}:")
        piv = cov[cov["store"] == label].pivot(index="point", columns="year",
                                                values="status")
        log(piv.to_string())
    log(f"\nFull probe table saved to {cov_csv}")

    # ------------------------------------------------------------------
    # Registry description / model info for the dataset actually in use,
    # verbatim from the library (per request: cite the exact dataset).
    # ------------------------------------------------------------------
    header("STEP 3 - dclimate dataset record (verbatim from geotessera.registry)")
    main_label = f"v{targets[0][0]}/{targets[0][1]}"
    gt_main = stores[main_label]
    ds_record = greg.find_dataset(targets[0][0], targets[0][1])
    log(f"geotessera.registry.Dataset record: {ds_record}")
    log(f"  description (verbatim): {ds_record.description!r}")
    log(f"  zarr path: {ds_record.zarr}")
    log(f"  icechunk repository: {ds_record.icechunk}")
    log(f"  tile_registry: {ds_record.tile_registry}")
    log(f"GeoTesseraZarr.model_version: {gt_main.model_version!r}")
    log(f"GeoTesseraZarr.build_version: {gt_main.build_version!r}")
    log(f"GeoTesseraZarr.n_bands: {gt_main.n_bands}")
    log(f"GeoTesseraZarr.depths: {gt_main.depths}")
    log(f"GeoTesseraZarr.years: {gt_main.years}")

    # --------------------------------------------------------------- gate
    header("STEP 3 GATE")
    v_cov = cov[cov["store"] == main_label]
    pairs = v_cov[["point", "year"]].drop_duplicates()
    valid_pairs = v_cov[v_cov["status"] == "valid"][["point", "year"]].drop_duplicates()
    n_total, n_valid = len(pairs), len(valid_pairs)
    n_missing = n_total - n_valid
    log(f"{main_label}: {n_valid}/{n_total} (point, year) pairs valid for "
        f"Czechia, {YEARS[0]}-{YEARS[-1]} (4 points, including the South "
        "Moravian vineyard point).")

    if n_missing > 0:
        log(f"\n{main_label} per-point/year status:")
        log(v_cov.pivot(index="point", columns="year", values="status").to_string())
        fail(
            f"HARD GATE: {main_label} lacks coverage for {n_missing}/{n_total} "
            f"(point, year) combinations required for Czechia "
            f"{YEARS[0]}-{YEARS[-1]}. DATASET_VARIANT={DATASET_VARIANT!r} "
            "(config_tessera.py) is not usable for this study area. See "
            "results/tessera/t00_pilot/run_log.txt."
        )

    log(f"\n{main_label} covers all 4 points for all of "
        f"{YEARS[0]}-{YEARS[-1]} ({n_valid}/{n_total}). Gate passed; "
        "proceeding to Step 4.")
    return gt_main


# =============================================================================
# Step 4 - pilot extraction
# =============================================================================
def step4_extract(gt):
    header(f"STEP 4 - Pilot extraction: OKRES_KOD == {PILOT_OKRES_KOD}, "
           f"years {PILOT_YEARS}")

    log(f"Reading parcels from {LPIS_GPKG}")
    gdf = gpd.read_file(LPIS_GPKG)
    log(f"  national parcel count = {len(gdf):,} (CRS={gdf.crs})")
    sub = gdf[gdf[DISTRICT_COL] == PILOT_OKRES_KOD].reset_index(drop=True)
    log(f"  {DISTRICT_COL} == {PILOT_OKRES_KOD}: {len(sub):,} parcels")
    counts = sub[CLASS_COL].value_counts()
    log(f"  counts per {CLASS_COL}:\n{counts.to_string()}")

    # --- group parcels by the 0.1-degree TESSERA tile containing their
    # centroid (shared helper; identical logic to t01_extract.py).
    sub, tile_groups = extract_lib.group_parcels_by_tile(sub)
    log(f"  grouped into {tile_groups.ngroups} distinct 0.1-degree TESSERA tiles")

    all_recs = []       # per parcel-year output rows
    timing_rows = []    # per tile-year timing/bytes
    wkt_cache = {}

    for (tile_lon, tile_lat), grp in tile_groups:
        for year in PILOT_YEARS:
            try:
                df, timing = extract_lib.extract_tile_year(
                    gt, tile_lon, tile_lat, grp, year, wkt_cache,
                    buffer_m=PARCEL_BUFFER_M,
                )
            except Exception as e:
                fail(f"extraction (read_region/exactextract) failed for tile "
                     f"({tile_lon},{tile_lat}) year {year}: {e}")

            df.insert(1, "year", year)  # -> [ID_COL, year, n_pixels_weighted, *EMB_COLS]
            all_recs.append(df)

            timing_rows.append(dict(tile_lon=tile_lon, tile_lat=tile_lat,
                                     year=year, **timing))
            log(f"  tile ({tile_lon:6.2f},{tile_lat:6.2f}) year {year}: "
                f"n_parcels={timing['n_parcels']:5d}  "
                f"window={timing['height']}x{timing['width']}px  "
                f"decoded={timing['decoded_bytes']/1e6:8.1f}MB  "
                f"read={timing['t_read_s']:6.2f}s  "
                f"extract={timing['t_exactextract_s']:5.2f}s  "
                f"total={timing['t_tile_year_s']:6.2f}s")

    pilot_df = pd.concat(all_recs, ignore_index=True)
    pilot_df.to_parquet(PILOT_PARQUET, index=False)
    log(f"\nSaved {PILOT_PARQUET} ({len(pilot_df):,} rows, "
        f"{PILOT_PARQUET.stat().st_size / 1e6:.2f} MB on disk)")

    timing_df = pd.DataFrame(timing_rows)
    timing_csv = OUT / "tile_year_timing.csv"
    timing_df.to_csv(timing_csv, index=False)
    log(f"Saved per-tile-year timing to {timing_csv}")

    return sub, pilot_df, timing_df


# =============================================================================
# Step 5 - pilot report
# =============================================================================
def step5_report(sub, pilot_df, timing_df):
    header("STEP 5 - Pilot report")

    n_parcels_pilot = sub[ID_COL].nunique()
    n_years_pilot = len(PILOT_YEARS)
    n_parcel_years = n_parcels_pilot * n_years_pilot

    # --- timing ----------------------------------------------------------
    total_time = timing_df["t_tile_year_s"].sum()
    total_bytes = timing_df["decoded_bytes"].sum()
    mean_tile_year_s = timing_df["t_tile_year_s"].mean()
    mean_parcel_year_s = total_time / n_parcel_years
    log(f"Wall time per tile-year: mean={mean_tile_year_s:.2f}s, "
        f"min={timing_df['t_tile_year_s'].min():.2f}s, "
        f"max={timing_df['t_tile_year_s'].max():.2f}s "
        f"(n={len(timing_df)} tile-years)")
    log(f"Wall time per parcel-year: {mean_parcel_year_s * 1000:.2f} ms "
        f"(total {total_time:.1f}s / {n_parcel_years:,} parcel-years)")
    log(f"Bytes read (decoded float32 array size; the network bytes actually "
        f"transferred are smaller since the store holds int8-quantised, "
        f"compressed chunks -- not exposed by the public API): "
        f"{total_bytes / 1e6:,.1f} MB total, "
        f"{total_bytes / n_parcel_years / 1e3:.1f} KB/parcel-year")
    disk_bytes = PILOT_PARQUET.stat().st_size
    log(f"Disk used: {PILOT_PARQUET.name} = {disk_bytes / 1e6:.2f} MB "
        f"({disk_bytes / n_parcel_years:.1f} bytes/parcel-year). No local "
        f"tile cache was used (GeoTesseraZarr reads directly over HTTP).")

    # --- extrapolation to the national parcel set -------------------------
    scale = (NATIONAL_PARCEL_COUNT / n_parcels_pilot) * (len(YEARS) / n_years_pilot)
    log(f"\nExtrapolation to {NATIONAL_PARCEL_COUNT:,} parcels x {len(YEARS)} "
        f"years (scale factor = {scale:.2f}x this pilot's "
        f"{n_parcels_pilot:,} parcels x {n_years_pilot} years):")
    log(f"  time: {total_time * scale / 60:.1f} minutes "
        f"({total_time * scale / 3600:.2f} hours)")
    log(f"  disk: {disk_bytes * scale / 1e9:.2f} GB (parquet, same schema)")
    log(f"  decoded bytes read: {total_bytes * scale / 1e9:.2f} GB")

    # --- n_pixels_weighted diagnostics ------------------------------------
    header("n_pixels_weighted diagnostics")
    merged = pilot_df.merge(sub[[ID_COL, CLASS_COL]], on=ID_COL, how="left")
    rows = []
    for cls, g in merged.groupby(CLASS_COL):
        npw = g["n_pixels_weighted"]
        rows.append(dict(KULTURANAZ=cls, n=len(g), min=npw.min(),
                          p10=npw.quantile(0.10), median=npw.median()))
    npw_df = pd.DataFrame(rows)
    log(npw_df.to_string(index=False))
    n_low = int((merged["n_pixels_weighted"] < 1).sum())
    n_low_parcels = merged.loc[merged["n_pixels_weighted"] < 1, ID_COL].nunique()
    log(f"\nparcel-years with n_pixels_weighted < 1: {n_low} "
        f"(out of {len(merged):,}); distinct parcels affected: {n_low_parcels}")

    # --- L2 norm / unit-normalisation check --------------------------------
    header("L2 norm of parcel-mean vectors (is TESSERA unit-normalised?)")
    for year in PILOT_YEARS:
        vecs = pilot_df.loc[pilot_df["year"] == year, EMB_COLS].to_numpy()
        norms = np.linalg.norm(vecs, axis=1)
        log(f"  {year}: min={norms.min():.6f}  median={np.median(norms):.6f}  "
            f"max={norms.max():.6f}")
    log("  (norms far from 1.0 => TESSERA embeddings are NOT unit-normalised "
        "in this store, unlike AlphaEarth.)")

    # --- 2023 vs 2024 cosine/Euclidean distance -----------------------------
    header("2023 vs 2024 distance per parcel, by KULTURANAZ")
    wide = pilot_df.pivot(index=ID_COL, columns="year", values=EMB_COLS)
    y0, y1 = PILOT_YEARS
    a = wide.xs(y0, axis=1, level=1)[EMB_COLS].to_numpy()
    b = wide.xs(y1, axis=1, level=1)[EMB_COLS].to_numpy()
    ids_wide = wide.index.to_numpy()
    cos_d = cosine_distance(a, b)
    euc_d = np.linalg.norm(a - b, axis=1)
    dist_df = pd.DataFrame({ID_COL: ids_wide, "cosine_distance": cos_d,
                             "euclidean_distance": euc_d})
    dist_df = dist_df.merge(sub[[ID_COL, CLASS_COL]], on=ID_COL, how="left")
    rows = []
    for cls, g in dist_df.groupby(CLASS_COL):
        for col in ["cosine_distance", "euclidean_distance"]:
            q1, med, q3 = np.percentile(g[col], [25, 50, 75])
            rows.append(dict(KULTURANAZ=cls, n=len(g), metric=col,
                              median=med, iqr=q3 - q1))
    log(pd.DataFrame(rows).to_string(index=False))

    # --- orchard AUC sanity check (one district, NOT a result) ------------
    header("Orchard SZIF-label AUC sanity check (one district -- NOT a result)")
    szif = pd.read_csv(SZIF_CSV)
    orch_ids = set(sub.loc[sub[CLASS_COL] == ORCHARD_LABEL, ID_COL])
    orch = dist_df[dist_df[CLASS_COL] == ORCHARD_LABEL].copy()
    orch["label"] = orch[ID_COL].isin(szif[ID_COL]).astype(int)
    n_dam, n_undam = int(orch["label"].sum()), int((1 - orch["label"]).sum())
    log(f"Orchards in district {PILOT_OKRES_KOD}: n={len(orch)}, "
        f"damaged(label=1)={n_dam}, undamaged={n_undam}")
    if n_dam == 0 or n_undam == 0:
        log("Cannot compute AUC: one class only in this single district "
            "(expected for a one-district pilot -- this is exactly why it "
            "is a sanity check, not a result).")
    else:
        auc = auc_point(orch["cosine_distance"].to_numpy(), orch["label"].to_numpy())
        log(f"AUC(2023-2024 cosine distance, SZIF label) = {auc:.4f} "
            f"(one-district sanity check; NOT a result -- see "
            "src/04_validate_szif.py for the full, spatially-bootstrapped "
            "national analysis methodology to apply once the national "
            "TESSERA extraction exists).")


def main():
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    gt_main = step3_versions_and_coverage()
    sub, pilot_df, timing_df = step4_extract(gt_main)
    step5_report(sub, pilot_df, timing_df)

    header("DONE")
    _LOG.close()


if __name__ == "__main__":
    main()
