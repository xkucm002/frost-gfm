"""v2-F5: AEF grid sensitivity, read-only Earth Engine probe (getInfo only).

200 orchards of the common AEF/TESSERA population (100 claimed, 100 unclaimed,
``numpy.random.default_rng(42)``), years 2019-2024. Parcel means of the 64 AEF bands:

* (a) as in src/01_lpis_national_to_ee.py:485-493: ``ImageCollection(AEF)
  .filter(calendarRange(y)).mosaic().reduceRegions(mean, scale=10)``, no crs, geometries
  via ``geemap.geopandas_to_ee`` from EPSG:4326 (EE default projection = EPSG:4326 grid);
* (b) the same with ``crs`` = the parcel's native UTM zone (EPSG:32633 for centroid
  lon < 18 degE, else EPSG:32634), scale 10.

Per parcel and grid: p_Y = cos(e_Y, c_-Y), m_Y = cos(e_2024, c_-Y), d_event_m = mean_Y m_Y
(v2-F1). Reported: Spearman rho of d_event_m and of p_Y (pooled over the five Y, and per Y)
between (a) and (b), max |diff|, and the agreement of (a) with the exported CSVs.
Decision (fixed in docs/prompts/03_v2_implement.md F5): pass if rho >= 0.99 for both
d_event_m and p_Y -> no re-export, documented as a limitation; otherwise stop and ask.
No AUC is computed; labels are used only to draw the sample.

EE calls: ``ee.Initialize`` + one ``ee.Dictionary(...).getInfo()`` per year (6), each
logged to <out-dir>/ee_calls.log. No export, no asset, no Drive write.

Usage (repo root)::

    .venv/bin/python -B tools/verify/ee_f5_grid_sensitivity.py --out-dir runs/F5_20261023 [--local-only]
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
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "src"))
from config import AEF_COLLECTION, EMB_BANDS, GEE_PROJECT, RAW_DIR  # noqa: E402
from common import population  # noqa: E402  (side-effect-free)

YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
BASE, EV = YEARS[:-1], YEARS[-1]
ORCHARD = "ovocný sad"
SEED = 42
N_PER_CLASS = 100
GPKG = REPO / "_frozen" / "2026-10-23" / "data" / "processed" / "lpis_filtered_national.gpkg"
LABELS = REPO / "runs" / "R1_20261023" / "data" / "processed" / "szif_ground_truth_by_dpb.csv"
TESSERA_DIR = REPO / "data" / "raw" / "tessera" / "v1.1_dclimate"


def log_call(path: Path, what: str) -> None:
    """Append one EE call record (UTC time, description)."""
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat()}\t{what}\n")


def select_sample() -> gpd.GeoDataFrame:
    """100 claimed + 100 unclaimed common orchards, seed 42 (labels only for sampling)."""
    g = gpd.read_file(GPKG)
    tv = population.load_tessera_validity(TESSERA_DIR, YEARS, [f"T{i:03d}" for i in range(128)])
    g = g.merge(tv, on="ID_DPB")
    claimed = set(pd.read_csv(LABELS)["ID_DPB"])
    o = g[(g["KULTURANAZ"] == ORCHARD) & g["tessera_valid"]].sort_values("ID_DPB").copy()
    o["label"] = o["ID_DPB"].isin(claimed).astype(int)
    rng = np.random.default_rng(SEED)
    pick = []
    for lab in (1, 0):
        ids = o.loc[o["label"] == lab, "ID_DPB"].to_numpy()
        pick += sorted(rng.choice(ids, N_PER_CLASS, replace=False).tolist())
    s = o[o["ID_DPB"].isin(pick)].copy()
    s["centroid_lon"] = s.geometry.centroid.to_crs(4326).x.values   # centroid in EPSG:5514
    s["utm_crs"] = np.where(s["centroid_lon"] < 18.0, "EPSG:32633", "EPSG:32634")
    return s


def csv_values(ids: list[int]) -> dict[int, pd.DataFrame]:
    """Exported parcel means (data/raw/gee_exports) for ``ids``, per year."""
    out = {}
    for y in YEARS:
        parts = []
        for f in sorted(glob.glob(str(RAW_DIR / "gee_exports" / f"aef_national_{y}_chunk*.csv"))):
            d = pd.read_csv(f, usecols=["ID_DPB", *EMB_BANDS])
            parts.append(d[d["ID_DPB"].isin(ids)])
        out[y] = pd.concat(parts).set_index("ID_DPB").sort_index()
    return out


def request_year(sample: gpd.GeoDataFrame, year: int):
    """ee.Dictionary with variant (a) and the two UTM groups of variant (b)."""
    import ee
    import geemap
    s4326 = sample.to_crs(epsg=4326)[["ID_DPB", "utm_crs", "geometry"]]
    fc = geemap.geopandas_to_ee(s4326)
    img = ee.ImageCollection(AEF_COLLECTION).filter(ee.Filter.calendarRange(year, year, "year")).mosaic()
    n = len(sample) + 10
    out = {"a": img.reduceRegions(collection=fc, reducer=ee.Reducer.mean(), scale=10).toList(n)}
    for crs in sorted(sample["utm_crs"].unique()):
        sub = fc.filter(ee.Filter.eq("utm_crs", crs))
        out[f"b_{crs}"] = img.reduceRegions(collection=sub, reducer=ee.Reducer.mean(), scale=10,
                                            crs=crs).toList(n)
    return ee.Dictionary(out)


def to_matrix(feats: list, ids: np.ndarray) -> np.ndarray:
    """Features -> (n, 64) array ordered like ``ids``."""
    d = {int(f["properties"]["ID_DPB"]): [f["properties"].get(b, np.nan) for b in EMB_BANDS] for f in feats}
    return np.array([d[i] for i in ids], dtype=float)


def cos_dist(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return 1 - np.einsum("ij,ij->i", a, b) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))


def scores(E: dict) -> tuple[dict, dict, np.ndarray]:
    Eb = np.stack([E[y] for y in BASE])
    s5 = Eb.sum(axis=0)
    p = {y: cos_dist(Eb[i], (s5 - Eb[i]) / 4) for i, y in enumerate(BASE)}
    m = {y: cos_dist(E[EV], (s5 - Eb[i]) / 4) for i, y in enumerate(BASE)}
    return p, m, np.column_stack([m[y] for y in BASE]).mean(axis=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--local-only", action="store_true")
    a = ap.parse_args()
    out = (REPO / a.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sample = select_sample()
    ids = sample["ID_DPB"].astype(int).to_numpy()
    sample[["ID_DPB", "label", "OKRES_KOD", "geom_area_m2", "centroid_lon", "utm_crs"]].to_csv(
        out / "f5_sample.csv", index=False)
    print(f"sample: {len(sample)} orchards ({int(sample['label'].sum())} claimed); "
          f"UTM groups {sample['utm_crs'].value_counts().to_dict()}")
    if a.local_only:
        return

    import ee
    calls = out / "ee_calls.log"
    log_call(calls, f"ee.Initialize(project={GEE_PROJECT}) [session setup] tools/verify/ee_f5_grid_sensitivity.py")
    ee.Initialize(project=GEE_PROJECT)
    raw, Ea, Eb = {}, {}, {}
    for y in YEARS:
        log_call(calls, f"ee.Dictionary(...).getInfo() [F5 year {y}; read-only; {len(ids)} parcels; "
                        f"variants a (no crs) and b (native UTM)]")
        res = request_year(sample, y).getInfo()
        log_call(calls, "  -> returned OK")
        raw[y] = res
        Ea[y] = to_matrix(res["a"], ids)
        feats_b = [f for k, v in res.items() if k.startswith("b_") for f in v]
        Eb[y] = to_matrix(feats_b, ids)
    (out / "f5_raw.json").write_text(json.dumps({str(k): v for k, v in raw.items()}), encoding="utf-8")

    csv = csv_values(ids.tolist())
    a_vs_csv = max(float(np.nanmax(np.abs(Ea[y] - csv[y].loc[ids, EMB_BANDS].to_numpy()))) for y in YEARS)
    n_nan = {k: int(sum(np.isnan(E[y]).any(axis=1).sum() for y in YEARS)) for k, E in (("a", Ea), ("b", Eb))}
    pa, ma, da = scores(Ea)
    pb, mb, db = scores(Eb)
    rows = [dict(quantity="d_event_m", rho=float(spearmanr(da, db).statistic),
                 max_abs_diff=float(np.max(np.abs(da - db))), n=len(da))]
    pa_all, pb_all = np.concatenate([pa[y] for y in BASE]), np.concatenate([pb[y] for y in BASE])
    rows.append(dict(quantity="p_Y pooled", rho=float(spearmanr(pa_all, pb_all).statistic),
                     max_abs_diff=float(np.max(np.abs(pa_all - pb_all))), n=len(pa_all)))
    for y in BASE:
        rows.append(dict(quantity=f"p_{y}", rho=float(spearmanr(pa[y], pb[y]).statistic),
                         max_abs_diff=float(np.max(np.abs(pa[y] - pb[y]))), n=len(pa[y])))
        rows.append(dict(quantity=f"m_{y}", rho=float(spearmanr(ma[y], mb[y]).statistic),
                         max_abs_diff=float(np.max(np.abs(ma[y] - mb[y]))), n=len(ma[y])))
    summ = pd.DataFrame(rows)
    summ.to_csv(out / "f5_summary.csv", index=False)
    rho_d = summ.loc[summ.quantity == "d_event_m", "rho"].iloc[0]
    rho_p = summ.loc[summ.quantity == "p_Y pooled", "rho"].iloc[0]
    rho_p_min = summ.loc[summ.quantity.str.match(r"p_\d"), "rho"].min()
    decision = "PASS (no re-export; limitation)" if (rho_d >= 0.99 and rho_p >= 0.99 and rho_p_min >= 0.99) \
        else "FAIL (stop and ask)"
    with pd.option_context("display.precision", 12, "display.width", 200):
        print(summ.to_string(index=False))
    print(f"(a) vs exported CSV max |diff| = {a_vs_csv!r}; parcels with NaN band values: {n_nan}")
    print(f"rho d_event_m = {rho_d!r}; rho p_Y pooled = {rho_p!r}; min rho p_Y per year = {rho_p_min!r}")
    print(f"decision: {decision}")
    (out / "f5_decision.txt").write_text(
        f"rho_d_event_m={rho_d!r}\nrho_p_pooled={rho_p!r}\nrho_p_min_year={rho_p_min!r}\n"
        f"a_vs_csv_max_abs={a_vs_csv!r}\nnan_rows={n_nan}\ndecision={decision}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
