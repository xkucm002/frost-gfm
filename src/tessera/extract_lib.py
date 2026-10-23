"""
tessera/extract_lib.py

Shared TESSERA extraction logic, factored out of ``t00_pilot.py`` Step 4 so
``t00_pilot.py`` (one-district pilot) and ``t01_extract.py`` (national,
resumable extraction) call *exactly* the same code for the numerically
important part of the pipeline:

  1. Group parcels by the 0.1-degree TESSERA tile containing their centroid
     (``geotessera.registry.tile_from_world``).
  2. Per tile-year: open the tile's UTM zone (``GeoTesseraZarr.open_zone``),
     read a buffered bbox window around the tile's parcels with
     ``.tessera.read_region`` (native UTM grid; dequantisation from the
     stored int8 + per-pixel scale factors happens *inside* ``read_region``,
     see ``geotessera.store.TesseraAccessor.dequantise`` -- nothing is
     re-dequantised or re-scaled here).
  3. Coverage-weighted per-parcel band means in that native UTM CRS via
     ``exactextract`` (``NumPyRasterSource`` + ``exact_extract(..., ["mean",
     "count"])``); ``n_pixels_weighted`` is the ``count`` output (sum of
     per-pixel coverage fractions), read off band 0 (all bands share one
     coverage mask).

Do not change the numerics in this file without re-validating against
``t00_pilot.py``'s pilot results (``results/tessera/t00_pilot/run_log.txt``).
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS

from .config_tessera import EMB_COLS, EMB_DIM, ID_COL

# Metres added to a tile-group's parcel bbox before reading the window, so
# edge parcels are not clipped by the raster window. Matches the value
# validated in t00_pilot.py Step 4.
PARCEL_BUFFER_M = 20.0


def group_parcels_by_tile(
    gdf: gpd.GeoDataFrame,
) -> tuple[gpd.GeoDataFrame, "pd.core.groupby.generic.DataFrameGroupBy"]:
    """Group parcels by the 0.1-degree TESSERA tile containing their centroid.

    Parameters
    ----------
    gdf : gpd.GeoDataFrame
        Parcels in any CRS (geometry's native CRS is used to compute
        centroids, which are then reprojected to EPSG:4326 to resolve the
        containing tile).

    Returns
    -------
    gdf_tiled : gpd.GeoDataFrame
        Copy of `gdf` with two added columns, ``tile_lon`` and ``tile_lat``
        -- the 0.1-degree TESSERA tile-center coordinates from
        ``geotessera.registry.tile_from_world`` (tiles are centered at
        0.05-degree offsets, e.g. 16.45, 48.85).
    groups : DataFrameGroupBy
        ``gdf_tiled.groupby(["tile_lon", "tile_lat"])``.
    """
    from geotessera.registry import tile_from_world

    gdf = gdf.copy()
    centroids_native = gdf.geometry.centroid
    centroids_4326 = gpd.GeoSeries(centroids_native, crs=gdf.crs).to_crs(4326)
    tiles = [
        tile_from_world(lon, lat)
        for lon, lat in zip(centroids_4326.x.values, centroids_4326.y.values)
    ]
    gdf["tile_lon"] = [t[0] for t in tiles]
    gdf["tile_lat"] = [t[1] for t in tiles]
    return gdf, gdf.groupby(["tile_lon", "tile_lat"])


def tile_key(tile_lon: float, tile_lat: float) -> str:
    """Filesystem-safe string key for a 0.1-degree tile.

    e.g. ``tile_key(16.45, 48.85) == "16.45_48.85"``. Rounds to 2 decimals
    first so float repr noise (e.g. 16.450000000000003) cannot produce two
    different keys for the same tile.
    """
    return f"{round(tile_lon, 2):.2f}_{round(tile_lat, 2):.2f}"


def extract_tile_year(
    gt,
    tile_lon: float,
    tile_lat: float,
    grp: gpd.GeoDataFrame,
    year: int,
    wkt_cache: dict[str, str],
    *,
    buffer_m: float = PARCEL_BUFFER_M,
) -> tuple[pd.DataFrame, dict]:
    """Extract one tile-year: read_region + exactextract coverage-weighted mean.

    Reproduces exactly the per-tile-year body validated in ``t00_pilot.py``
    Step 4: open the tile's UTM zone, read a buffered bbox window, and
    compute per-parcel coverage-weighted band means with ``exactextract``.

    Parameters
    ----------
    gt : geotessera.store.GeoTesseraZarr
        Open TESSERA store handle (any version/variant). Zone datasets are
        cached inside `gt`, so calling this repeatedly for the same
        `tile_lon` (e.g. once per year) does not re-open the zone over the
        network.
    tile_lon, tile_lat : float
        0.1-degree tile-center coordinates (from
        ``geotessera.registry.tile_from_world`` / `group_parcels_by_tile`).
        Only `tile_lon` is used to resolve the UTM zone
        (``gt.open_zone(lon=tile_lon)``); `tile_lat` is accepted for a
        symmetric, self-documenting call signature and for callers that
        want to log/key on the pair.
    grp : gpd.GeoDataFrame
        Parcels assigned to this tile, in any CRS (reprojected internally
        to the zone's native UTM CRS).
    year : int
        Embedding year to read.
    wkt_cache : dict
        Mutable ``{crs_string: wkt}`` cache, shared across calls (e.g.
        across the years of one tile, or across tiles sharing a UTM zone)
        to avoid repeated `pyproj` CRS-to-WKT conversions.
    buffer_m : float
        Metres added to the parcel-group bbox before reading the window.

    Returns
    -------
    df : pd.DataFrame
        One row per parcel, columns ``[ID_COL, "n_pixels_weighted",
        *EMB_COLS]`` (``T000`` .. ``T127``).
    timing : dict
        ``n_parcels``, ``width``, ``height``, ``n_pixels_decoded``,
        ``decoded_bytes``, ``t_read_s``, ``t_build_sources_s``,
        ``t_exactextract_s``, ``t_tile_year_s`` -- mirrors the per-tile-year
        timing rows logged by `t00_pilot.py`.
    """
    from exactextract import exact_extract
    from exactextract.raster import NumPyRasterSource

    t_tile0 = time.time()
    ds_zone = gt.open_zone(lon=tile_lon)
    crs_str = ds_zone.tessera.crs
    if crs_str not in wkt_cache:
        wkt_cache[crs_str] = CRS.from_user_input(crs_str).to_wkt()
    wkt = wkt_cache[crs_str]

    grp_utm = grp.to_crs(crs_str)
    minx, miny, maxx, maxy = grp_utm.total_bounds
    bbox_utm = (
        minx - buffer_m,
        miny - buffer_m,
        maxx + buffer_m,
        maxy + buffer_m,
    )

    t0 = time.time()
    mosaic, transform = ds_zone.tessera.read_region(bbox_utm, year)
    t_read = time.time() - t0
    h, w, b = mosaic.shape
    assert b == EMB_DIM, f"expected {EMB_DIM} bands, got {b}"

    px = transform.a
    xmin, ymax = transform.c, transform.f
    xmax = xmin + px * w
    ymin = ymax + transform.e * h

    t0 = time.time()
    sources = [
        NumPyRasterSource(
            np.ascontiguousarray(mosaic[:, :, bi]),
            xmin, ymin, xmax, ymax,
            nodata=np.nan, name=f"T{bi:03d}", srs_wkt=wkt,
        )
        for bi in range(EMB_DIM)
    ]
    t_build = time.time() - t0

    t0 = time.time()
    res = exact_extract(
        sources, grp_utm.reset_index(drop=True),
        ["mean", "count"], include_cols=[ID_COL], output="pandas",
    )
    t_extract = time.time() - t0

    # Band count rasters are nearly identical (same coverage mask for all
    # bands); band 0's count is n_pixels_weighted. Built as one dict -> one
    # DataFrame to avoid per-column fragmentation.
    rec_data = {
        ID_COL: res[ID_COL].to_numpy(),
        "n_pixels_weighted": res["T000_count"].to_numpy(),
    }
    for bi, col in enumerate(EMB_COLS):
        rec_data[col] = res[f"T{bi:03d}_mean"].to_numpy()
    df = pd.DataFrame(rec_data)

    t_total = time.time() - t_tile0
    timing = dict(
        n_parcels=len(grp), width=w, height=h,
        n_pixels_decoded=h * w, decoded_bytes=mosaic.nbytes,
        t_read_s=t_read, t_build_sources_s=t_build,
        t_exactextract_s=t_extract, t_tile_year_s=t_total,
    )
    return df, timing


def atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    """Write `df` to `path` atomically (temp file in the same dir, then rename).

    A reader can never observe a partially-written file at `path`: either
    the previous version (not yet replaced) or the fully-written new one.
    Safe to interrupt (e.g. Ctrl-C, OOM-kill, network loss) at any point.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp{os.getpid()}")
    df.to_parquet(tmp_path, index=False)
    os.replace(tmp_path, path)  # atomic on POSIX, same filesystem


def part_is_readable(path: Path) -> bool:
    """True if `path` exists and is a complete, readable parquet file.

    Used to decide whether a tile-year part can be skipped (resumability).
    Checking the parquet footer (via `pyarrow`) is enough to reject a file
    truncated by a crash mid-write; `atomic_write_parquet` above makes that
    scenario impossible going forward, but this guards against parts
    written by some other means or a pre-existing partial file.
    """
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        import pyarrow.parquet as pq

        pq.ParquetFile(path)
        return True
    except Exception:
        return False
