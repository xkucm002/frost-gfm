"""Read-only Earth Engine probe for the Methods facts (phase 4a, user decision D24).

Each run makes exactly ONE ``getInfo()`` (D24 allows two in total), after an
``ee.Initialize`` logged as session setup. No export, no asset, no Drive write.
Every call is appended to ``runs/R2b_20261027/ee_calls_17.log``.

--call aef  (task 4a)
    Every ``GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`` image intersecting the Czechia bbox
    of src/11_aef_pixel_distances.py ([12.0, 48.5, 19.0, 51.1], 11:121; per-year filter
    ``calendarRange(y, y, "year")`` + ``filterBounds``, 11:261-268), years 2019-2024:
    system:index, year, DATASET_VERSION, MODEL_VERSION, CRS of band A00.
    -> docs/audit/09_evidence/aef_versions_cz.csv (+ aef_versions_cz_raw.json)

--call s2   (task 4b)
    Collections and image construction copied from src/09_s2_export.py:72-90, 249-288
    (linked S2_SR_HARMONIZED + Cloud Score+ cs_cdf, mask cs_cdf >= 0.60, x 0.0001,
    per-image NDVI / CIre, per-window median, 12-band year image). Three orchards of
    the M16 probe (docs/audit/02_methods_facts.md, M16 addendum: smallest 8573036,
    median-area 13824526, easternmost 13746605), uploaded as in 09:200-204, 382
    (EPSG:4326, ``geemap.geopandas_to_ee``). One ``ee.Dictionary`` holds:
      * projection + nominalScale of one 2024 S2 image's bands B4, B5, B8A, cs_cdf
        and of its per-image NDVI / CIre (the 2024 PRE-window image covering
        13824526 with the lowest CLOUDY_PIXEL_PERCENTAGE);
      * projection + nominalScale of the 2024 PRE composite bands (NDVI_PRE = first
        band of the year image, CIre_PRE), and ``projection().atScale(10)``;
      * 09's exact call, ``year_img.reduceRegions(mean, scale=10, tileScale=4)``, for
        comparison with data/raw/s2_exports/s2_2024_chunk*.csv;
      * ``CIre_PRE`` + ``pixelLonLat`` reduced with ``toList`` at scale 10 without crs
        (the grid 09 used) and with crs EPSG:32633 (native-UTM comparison): pixel-centre
        coordinates reveal the grid;
      * the single image's CIre on the default grid at scale 10 vs its native 20 m
        values (toList): every 10 m value being one of the native values indicates
        nearest-neighbour resampling.
    -> docs/audit/09_evidence/s2_grid_probe.json (raw result + local summary)

--summarise-only rebuilds the CSV / summary from the saved raw JSON without EE.
--build-only initializes EE and builds / serialises the request locally, no getInfo.

Usage (repo root):
    PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/ee_17_probe.py --call aef
    PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/ee_17_probe.py --call s2
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from config import AEF_COLLECTION, GEE_PROJECT, RAW_DIR  # noqa: E402

RUN_DIR = REPO / "runs" / "R2b_20261027"
CALL_LOG = RUN_DIR / "ee_calls_17.log"
GPKG = RUN_DIR / "data" / "processed" / "lpis_filtered_national.gpkg"
EVID = REPO / "docs" / "audit" / "09_evidence"
YEARS = list(range(2019, 2025))
CZECHIA_BBOX = [12.0, 48.5, 19.0, 51.1]                 # 11:121 (= 09:82)
PROBE_IDS = {"smallest": 8573036, "median_area": 13824526, "easternmost": 13746605}  # M16 addendum
DEG_10M = 10 / 111319.49079327357                       # EPSG:4326 degrees for 10 m at the equator

# src/09_s2_export.py:72-90
S2_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
CSP_COLLECTION = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
QA_BAND = "cs_cdf"
CLEAR_THRESHOLD = 0.60
OPTICAL_BANDS = ["B4", "B5", "B8", "B8A"]
REFL_SCALE = 0.0001
WINDOWS = {"PRE": ("03-15", "04-16"), "POST1": ("05-01", "05-31"),
           "POST2": ("06-01", "06-30"), "SUMMER": ("07-01", "08-15")}
BAND_ORDER = ([f"NDVI_{w}" for w in WINDOWS] + [f"CIre_{w}" for w in WINDOWS]
              + [f"NOBS_{w}" for w in WINDOWS])


def log_call(what: str) -> None:
    """Append one EE call record (UTC timestamp, description) to the call log."""
    CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
    with CALL_LOG.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\t{what}\n")


# ----------------------------------------------------------------------------- 4a
def aef_request():
    """FeatureCollection, one feature per AEF image in the bbox, years 2019-2024."""
    import ee
    bbox = ee.Geometry.Rectangle(CZECHIA_BBOX)
    col = (ee.ImageCollection(AEF_COLLECTION)
           .filter(ee.Filter.calendarRange(YEARS[0], YEARS[-1], "year")).filterBounds(bbox))

    def props(im):
        im = ee.Image(im)
        return ee.Feature(None, {
            "system_index": im.get("system:index"),
            "year": ee.Date(im.get("system:time_start")).get("year"),
            "time_start": im.get("system:time_start"),
            "time_end": im.get("system:time_end"),
            "DATASET_VERSION": im.get("DATASET_VERSION"),
            "MODEL_VERSION": im.get("MODEL_VERSION"),
            "crs_A00": im.select("A00").projection().crs(),
        })
    return col.map(props)


def aef_summarise(raw: dict) -> pd.DataFrame:
    rows = [f["properties"] for f in raw["features"]]
    df = pd.DataFrame(rows)
    for c in ["system_index", "year", "time_start", "time_end", "DATASET_VERSION", "MODEL_VERSION", "crs_A00"]:
        if c not in df:
            df[c] = None
    df = df[["year", "system_index", "DATASET_VERSION", "MODEL_VERSION", "crs_A00", "time_start", "time_end"]]
    df = df.sort_values(["year", "system_index"]).reset_index(drop=True)
    df.insert(0, "collection", AEF_COLLECTION)
    df.insert(1, "bbox_lon_min_lat_min_lon_max_lat_max", "12.0 48.5 19.0 51.1")
    return df


# ----------------------------------------------------------------------------- 4b
def probe_parcels():
    import geopandas as gpd
    g = gpd.read_file(GPKG)
    sel = g[g["ID_DPB"].isin(PROBE_IDS.values())].copy()
    if len(sel) != 3 or set(sel["KULTURANAZ"]) != {"ovocný sad"}:
        raise SystemExit("probe orchards not found in the R2b gpkg")
    return sel.to_crs(epsg=4326)[["ID_DPB", "KULTURANAZ", "geometry"]]   # 09:200-204, 63


def s2_request(sel4326):
    import ee
    import geemap

    def mask_and_index(img):                                     # 09:258-265
        mask = img.select(QA_BAND).gte(CLEAR_THRESHOLD)
        refl = img.select(OPTICAL_BANDS).multiply(REFL_SCALE).updateMask(mask)
        ndvi = refl.normalizedDifference(["B8", "B4"]).rename("NDVI")
        cire = refl.select("B8A").divide(refl.select("B5")).subtract(1).rename("CIre")
        return ee.Image.cat([ndvi, cire]).copyProperties(img, ["system:time_start"])

    def window_composite(linked, year, w):                       # 09:268-282
        start = ee.Date(f"{year}-{WINDOWS[w][0]}")
        end = ee.Date(f"{year}-{WINDOWS[w][1]}").advance(1, "day")
        coll = linked.filterDate(start, end).map(mask_and_index)
        idx = coll.select(["NDVI", "CIre"]).median().rename([f"NDVI_{w}", f"CIre_{w}"])
        return idx.addBands(coll.select("NDVI").count().rename(f"NOBS_{w}"))

    czechia = ee.Geometry.Rectangle(CZECHIA_BBOX)                # 09:249-255
    linked = (ee.ImageCollection(S2_COLLECTION).filterBounds(czechia)
              .linkCollection(ee.ImageCollection(CSP_COLLECTION).filterBounds(czechia), [QA_BAND]))
    year_img = ee.Image.cat([window_composite(linked, 2024, w) for w in WINDOWS]).select(BAND_ORDER)

    fc = geemap.geopandas_to_ee(sel4326)                         # 09:382
    med = sel4326[sel4326["ID_DPB"] == PROBE_IDS["median_area"]]
    med_geom = ee.Geometry(med.geometry.iloc[0].__geo_interface__)
    fc_med = fc.filter(ee.Filter.eq("ID_DPB", PROBE_IDS["median_area"]))
    pre_s, pre_e = ee.Date("2024-03-15"), ee.Date("2024-04-16").advance(1, "day")
    img0 = ee.Image(linked.filterDate(pre_s, pre_e).filterBounds(med_geom).sort("CLOUDY_PIXEL_PERCENTAGE").first())
    idx0 = ee.Image(mask_and_index(img0))      # copyProperties returns an Element (09 casts via map)

    def proj(image, band):
        p = image.select(band).projection()
        return {"projection": p, "nominalScale": p.nominalScale()}

    lonlat = year_img.select(["CIre_PRE"]).addBands(ee.Image.pixelLonLat())
    utm = ee.Projection("EPSG:32633")
    out = {
        "img0_system_index": img0.get("system:index"),
        "img0_time_start": img0.get("system:time_start"),
        "img0_cloudy_pixel_percentage": img0.get("CLOUDY_PIXEL_PERCENTAGE"),
        "img0_B4": proj(img0, "B4"), "img0_B5": proj(img0, "B5"), "img0_B8A": proj(img0, "B8A"),
        "img0_cs_cdf": proj(img0, QA_BAND),
        "img0_NDVI": proj(idx0, "NDVI"), "img0_CIre": proj(idx0, "CIre"),
        "comp_band_names": year_img.bandNames(),
        "comp_NDVI_PRE": proj(year_img, "NDVI_PRE"), "comp_CIre_PRE": proj(year_img, "CIre_PRE"),
        "comp_CIre_PRE_atScale10": year_img.select("CIre_PRE").projection().atScale(10),
        "reduce_mean_09": year_img.reduceRegions(collection=fc, reducer=ee.Reducer.mean(),
                                                 scale=10, tileScale=4).toList(10),
        "lonlat_default_grid": lonlat.reduceRegions(collection=fc, reducer=ee.Reducer.toList(),
                                                    scale=10, tileScale=4).toList(10),
        "lonlat_utm33_grid": lonlat.reduceRegions(collection=fc, reducer=ee.Reducer.toList(),
                                                  scale=10, crs=utm, tileScale=4).toList(10),
        "img0_cire_default_grid_10m": idx0.select("CIre").reduceRegions(
            collection=fc_med, reducer=ee.Reducer.toList(), scale=10, crs="EPSG:4326").toList(1),
        "img0_cire_native": idx0.select("CIre").reduceRegions(
            collection=fc_med.map(lambda f: f.buffer(30)), reducer=ee.Reducer.toList(),
            crs=idx0.select("CIre").projection()).toList(1),
    }
    return ee.Dictionary(out)


def lattice(vals: np.ndarray, step: float) -> dict:
    """Spacing and lattice fit of pixel-centre coordinates (degrees) for a candidate step."""
    u = np.unique(np.round(vals, 12))
    diffs = np.diff(u)
    k = vals / step - 0.5
    return {"n_unique": int(u.size), "min_positive_diff_deg": float(diffs[diffs > 0].min()) if diffs.size else None,
            "max_dev_from_lattice_in_steps": float(np.max(np.abs(k - np.round(k))))}


def s2_summarise(raw: dict, sel4326) -> dict:
    from pyproj import Geod
    geod = Geod(ellps="WGS84")
    by_id = lambda feats: {int(f["properties"]["ID_DPB"]): f["properties"] for f in feats}  # noqa: E731
    role = {v: k for k, v in PROBE_IDS.items()}
    summ = {"grid": {}, "reduce_mean_09_vs_export": {}, "img0_resampling": {}}
    dflt, utm = by_id(raw["lonlat_default_grid"]), by_id(raw["lonlat_utm33_grid"])
    areas = sel4326.to_crs(5514).set_index("ID_DPB").geometry.area
    for pid in PROBE_IDS.values():
        d, u = dflt[pid], utm[pid]
        lon, lat = np.asarray(d["longitude"], float), np.asarray(d["latitude"], float)
        lat0 = float(np.mean(lat))
        ew = geod.inv(0.0, lat0, DEG_10M, lat0)[2]
        ns = geod.inv(0.0, lat0 - DEG_10M / 2, 0.0, lat0 + DEG_10M / 2)[2]
        summ["grid"][str(pid)] = {
            "role": role[pid], "area_m2_epsg5514": float(areas[pid]),
            "n_pixel_centres_default_grid": int(lon.size), "n_pixel_centres_utm33_10m": len(u["longitude"]),
            "default_grid_lon": lattice(lon, DEG_10M), "default_grid_lat": lattice(lat, DEG_10M),
            "utm33_grid_lon_vs_degree_lattice": lattice(np.asarray(u["longitude"], float), DEG_10M),
            "pixel_size_m_if_degree_lattice_ew_ns": [ew, ns],
            "area_per_pixel_m2_default_grid": float(areas[pid]) / lon.size if lon.size else None,
        }
    files = sorted(glob.glob(str(RAW_DIR / "s2_exports" / "s2_2024_chunk*.csv")))
    csv = pd.concat([pd.read_csv(f, float_precision="round_trip") for f in files])
    csv = csv[csv["ID_DPB"].isin(PROBE_IDS.values())].set_index("ID_DPB")
    mean09 = by_id(raw["reduce_mean_09"])
    for pid in PROBE_IDS.values():
        diffs = {b: (None if mean09[pid].get(b) is None or pd.isna(csv.loc[pid, b])
                     else float(abs(mean09[pid][b] - csv.loc[pid, b]))) for b in BAND_ORDER}
        vals = [v for v in diffs.values() if v is not None]
        summ["reduce_mean_09_vs_export"][str(pid)] = {"abs_diff_by_band": diffs,
                                                     "max_abs_diff": max(vals) if vals else None}
    # single-band toList output is named "list" (reducer output name), not the band name
    ten = np.asarray(raw["img0_cire_default_grid_10m"][0]["properties"]["list"], float)
    nat = np.asarray(raw["img0_cire_native"][0]["properties"]["list"], float)
    summ["img0_resampling"] = {"parcel": PROBE_IDS["median_area"], "n_10m_values": int(ten.size),
                               "n_native_values": int(nat.size),
                               "n_10m_values_equal_to_a_native_value": int(np.isin(ten, nat).sum()),
                               "n_distinct_10m_values": int(np.unique(ten).size)}
    return summ


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--call", choices=["aef", "s2"], required=True)
    ap.add_argument("--summarise-only", action="store_true")
    ap.add_argument("--build-only", action="store_true",
                    help="Initialize and build/serialise the request locally; no getInfo")
    a = ap.parse_args()
    EVID.mkdir(parents=True, exist_ok=True)
    raw_path = EVID / ("aef_versions_cz_raw.json" if a.call == "aef" else "s2_grid_probe.json")
    sel = probe_parcels() if a.call == "s2" else None
    if a.summarise_only:
        saved = json.loads(raw_path.read_text(encoding="utf-8"))
        raw = saved if a.call == "aef" else saved["raw"]
    else:
        import ee
        log_call(f"ee.Initialize(project={GEE_PROJECT}) [session setup] by tools/verify/ee_17_probe.py --call {a.call}"
                 + (" --build-only (no getInfo)" if a.build_only else ""))
        ee.Initialize(project=GEE_PROJECT)
        req = aef_request() if a.call == "aef" else s2_request(sel)
        if a.build_only:
            print(f"request built and serialised locally ({len(ee.serializer.toJSON(req))} chars); no getInfo")
            return 0
        log_call(f"getInfo() [{a.call}; phase 4a task {'4a' if a.call == 'aef' else '4b'}, D24, read-only, "
                 "single compute call; no export/asset/Drive write]")
        raw = req.getInfo()
        log_call(f"getInfo() [{a.call}] returned")
        # save the raw result first, so a summary error never needs a second call
        raw_path.write_text(json.dumps(raw if a.call == "aef" else {"raw": raw}, indent=1, ensure_ascii=False),
                            encoding="utf-8")
    if a.call == "aef":
        df = aef_summarise(raw)
        df.to_csv(EVID / "aef_versions_cz.csv", index=False)
        print(df.groupby(["year", "DATASET_VERSION", "MODEL_VERSION"], dropna=False).size().to_string())
        print("crs:", df["crs_A00"].value_counts().to_dict())
        print("all 1.0 / 2.1:", bool(((df["DATASET_VERSION"].astype(str) == "1.0")
                                      & (df["MODEL_VERSION"].astype(str) == "2.1")).all()), "n images", len(df))
    else:
        import ee
        import geemap
        summ = s2_summarise(raw, sel)
        meta = {"probe": "tools/verify/ee_17_probe.py --call s2", "decision": "D24",
                "earthengine_api": getattr(ee, "__version__", None), "geemap": getattr(geemap, "__version__", None),
                "probe_ids": PROBE_IDS, "deg_10m": DEG_10M}
        raw_path.write_text(json.dumps({"meta": meta, "summary": summ, "raw": raw}, indent=1, ensure_ascii=False),
                            encoding="utf-8")
        print(json.dumps({k: raw[k] for k in raw if not k.startswith(("reduce_", "lonlat_", "img0_cire_"))},
                         indent=1))
        print(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
