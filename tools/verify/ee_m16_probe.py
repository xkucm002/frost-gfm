"""M16 probe: projection, scale, weighting and pixel inclusion of 01's AEF parcel mean.

Reproduces the reduction of ``src/01_lpis_national_to_ee.py:485-493``
(``ImageCollection(AEF).filter(calendarRange(y)).mosaic().reduceRegions(
mean, scale=10)``, no crs, geometries via ``geemap.geopandas_to_ee`` from
EPSG:4326) for three orchards of the study gpkg, next to variants that
isolate the EE defaults:

* ``w_mean``  - exactly 01's call (default weighted ``Reducer.mean()``)
* ``uw_mean`` - ``Reducer.mean().unweighted()`` in the same projection
* ``w_sum1``  - weighted sum of a constant 1 masked like A00 (= sum of pixel weights)
* ``uw_cnt``  - unweighted count of that image (= pixels whose centre is inside)
* ``nat_mean``- weighted mean with ``crs`` = native tile projection, scale 10

Everything is evaluated with **one** ``getInfo()`` on a single ``ee.Dictionary``
(read-only: no export, no asset). FeatureCollections are wrapped in
``toList()`` because a FeatureCollection nested in a Dictionary comes back
from ``getInfo()`` as its schema only (first approved call, 2026-10-23;
``--call-tag`` keeps the outputs of each call apart). ``ee.Initialize`` is logged separately as
the session setup. Parcels (deterministic, no randomness):
smallest orchard by ``geom_area_m2``, orchard closest to the median area
(ties -> lowest ID_DPB), orchard with the easternmost centroid (> 18 degE,
UTM zone 34N).

Usage (repo root)::

    PYTHONDONTWRITEBYTECODE=1 python -B tools/verify/ee_m16_probe.py --out-dir runs/R1_20261023/preflight [--local-only]
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from config import AEF_COLLECTION, EMB_BANDS, GEE_PROJECT, PROCESSED_DIR, RAW_DIR  # noqa: E402

YEAR = 2024
ORCHARD = "ovocný sad"


def log_call(log_path: Path, what: str) -> None:
    """Append one EE call record (UTC timestamp, description) to the call log."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat()}\t{what}\n")


def select_parcels(gpkg: Path) -> gpd.GeoDataFrame:
    """Pick three orchards deterministically (see module docstring).

    Returns the rows in EPSG:5514 with an added ``probe_role`` column.
    """
    g = gpd.read_file(gpkg)
    o = g[g["KULTURANAZ"] == ORCHARD].sort_values("ID_DPB").copy()
    lon = o.to_crs(4326).geometry.centroid.x
    small = o.loc[o["geom_area_m2"].idxmin()]
    med_val = o["geom_area_m2"].median()
    med = o.loc[(o["geom_area_m2"] - med_val).abs().sort_values(kind="stable").index[0]]
    east = o.loc[lon.idxmax()]
    rows = pd.DataFrame([small, med, east])
    rows["probe_role"] = ["smallest", "median_area", "easternmost"]
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs=g.crs)
    out["centroid_lon"] = out.to_crs(4326).geometry.centroid.x.values
    return out


def csv_values(ids: list[int]) -> pd.DataFrame:
    """Read the exported 2024 parcel means for ``ids`` from data/raw/gee_exports."""
    files = sorted(glob.glob(str(RAW_DIR / "gee_exports" / f"aef_national_{YEAR}_chunk*.csv")))
    parts = []
    for f in files:
        d = pd.read_csv(f, usecols=["ID_DPB", *EMB_BANDS])
        parts.append(d[d["ID_DPB"].isin(ids)])
    return pd.concat(parts).set_index("ID_DPB")


def build_request(sel: gpd.GeoDataFrame):
    """Build the single ee.Dictionary that holds every probe quantity."""
    import ee
    import geemap

    sel4326 = sel.to_crs(epsg=4326)[["ID_DPB", "KULTURANAZ", "geometry"]]
    fc = geemap.geopandas_to_ee(sel4326)  # as 01:449
    col = ee.ImageCollection(AEF_COLLECTION).filter(ee.Filter.calendarRange(YEAR, YEAR, "year"))
    img = col.mosaic()  # as 01:485-489
    ones = img.select("A00").multiply(0).add(1).rename("one")

    out = {
        "mosaic_projection": img.select("A00").projection(),
        "mosaic_nominal_scale": img.select("A00").projection().nominalScale(),
        "ones_projection": ones.projection(),
        "w_mean": img.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), scale=10).toList(10),
        "uw_mean": img.reduceRegions(collection=fc, reducer=ee.Reducer.mean().unweighted(),
                                     scale=10).toList(10),
        "w_sum1": ones.reduceRegions(collection=fc, reducer=ee.Reducer.sum(), scale=10).toList(10),
        "uw_cnt": ones.reduceRegions(collection=fc, reducer=ee.Reducer.count(), scale=10).toList(10),
    }
    for _, r in sel4326.iterrows():
        pid = int(r["ID_DPB"])
        geom = ee.Geometry(r.geometry.__geo_interface__)
        tiles = col.filterBounds(geom)
        native = ee.Image(tiles.first()).select("A00").projection()
        feat = ee.FeatureCollection(fc.filter(ee.Filter.eq("ID_DPB", pid)))
        out[f"tiles_{pid}"] = tiles.aggregate_array("system:index")
        out[f"tile_crs_{pid}"] = tiles.map(
            lambda im: ee.Feature(None, {"crs": ee.Image(im).select("A00").projection().crs()})
        ).aggregate_array("crs")
        out[f"native_projection_{pid}"] = native
        out[f"nat_mean_{pid}"] = img.reduceRegions(
            collection=feat, reducer=ee.Reducer.mean(), scale=10, crs=native.crs()).toList(10)
    return ee.Dictionary(out)


def cos_dist(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine distance 1 - a.b / (|a||b|)."""
    return float(1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def summarise(res: dict, sel: gpd.GeoDataFrame, csv: pd.DataFrame) -> pd.DataFrame:
    """Per parcel: agreement of each variant with the exported CSV, weights, counts."""
    def by_id(feats: list) -> dict[int, dict]:
        return {int(f["properties"]["ID_DPB"]): f["properties"] for f in feats}

    w, uw = by_id(res["w_mean"]), by_id(res["uw_mean"])
    s1, c1 = by_id(res["w_sum1"]), by_id(res["uw_cnt"])
    rows = []
    for _, r in sel.iterrows():
        pid = int(r["ID_DPB"])
        v_csv = csv.loc[pid, EMB_BANDS].to_numpy(float)
        v_w = np.array([w[pid][b] for b in EMB_BANDS], float)
        v_uw = np.array([uw[pid][b] for b in EMB_BANDS], float)
        nat = by_id(res[f"nat_mean_{pid}"])[pid]
        v_nat = np.array([nat[b] for b in EMB_BANDS], float)
        rows.append(dict(
            ID_DPB=pid, role=r["probe_role"], geom_area_m2=float(r["geom_area_m2"]),
            centroid_lon=float(r["centroid_lon"]),
            maxabs_w_vs_csv=float(np.max(np.abs(v_w - v_csv))),
            maxabs_uw_vs_csv=float(np.max(np.abs(v_uw - v_csv))),
            maxabs_nat_vs_csv=float(np.max(np.abs(v_nat - v_csv))),
            cosdist_w_vs_csv=cos_dist(v_w, v_csv),
            cosdist_uw_vs_w=cos_dist(v_uw, v_w),
            cosdist_nat_vs_w=cos_dist(v_nat, v_w),
            sum_weights=float(s1[pid].get("sum", np.nan)),
            centre_count=float(c1[pid].get("count", np.nan)),
            tiles=res[f"tiles_{pid}"], tile_crs=res[f"tile_crs_{pid}"],
            native_crs=res[f"native_projection_{pid}"]["crs"],
        ))
    return pd.DataFrame(rows)


def main() -> None:
    """Select parcels, run the single EE request, save raw JSON and a summary."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--local-only", action="store_true", help="no EE: show parcels and CSV rows")
    ap.add_argument("--call-tag", default="call1", help="suffix of the output files")
    a = ap.parse_args()
    out = (REPO / a.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    call_log = out.parent / "ee_calls.log"

    sel = select_parcels(PROCESSED_DIR / "lpis_filtered_national.gpkg")
    csv = csv_values(sel["ID_DPB"].astype(int).tolist())
    print(sel[["ID_DPB", "probe_role", "geom_area_m2", "centroid_lon", "OKRES_KOD"]].to_string())
    print(f"CSV rows found: {len(csv)} of {len(sel)}")
    if a.local_only:
        return

    import ee
    log_call(call_log, f"ee.Initialize(project={GEE_PROJECT}) [session setup] by tools/verify/ee_m16_probe.py")
    ee.Initialize(project=GEE_PROJECT)
    req = build_request(sel)
    log_call(call_log, f"ee.Dictionary(...).getInfo() [{a.call_tag}; M16 probe, read-only, single compute call; "
                       f"parcels {sel['ID_DPB'].astype(int).tolist()}, year {YEAR}]")
    res = req.getInfo()
    log_call(call_log, "  -> returned OK")
    (out / f"m16_ee_probe_raw_{a.call_tag}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    summ = summarise(res, sel, csv)
    summ.to_csv(out / f"m16_ee_probe_summary_{a.call_tag}.csv", index=False)
    print("mosaic_projection:", json.dumps(res["mosaic_projection"]))
    print("mosaic_nominal_scale:", res["mosaic_nominal_scale"])
    print("ones_projection:", json.dumps(res["ones_projection"]))
    for pid_key in [k for k in res if k.startswith("native_projection_")]:
        print(pid_key, json.dumps(res[pid_key]))
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.precision", 12):
        print(summ.to_string())


if __name__ == "__main__":
    main()
