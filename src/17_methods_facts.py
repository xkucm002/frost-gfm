#!/usr/bin/env python
"""
17_methods_facts.py  (user decision D23, 2026-11-16)

DESCRIPTIVE (Methods), NOT PART OF THE ANALYSIS PLAN. Tables that the Methods
section and Fig. 1-2 need and that no other step writes. No AUC, contrast,
bootstrap, model fit or p-value. Every output row carries
note = "descriptive (Methods), not part of the analysis plan".

Population and labels as in the run given by FROST_OUT (D25): the common
AEF/TESSERA population (data/processed/common_population.csv, in_common) and
label = ID_DPB in data/processed/szif_ground_truth_by_dpb.csv; class names
as in KULTURANAZ.

Outputs (results/17_methods_facts/):
  lpis_class_totals.csv     national 2024-12-31 shapefile, vinice / ovocný sad /
                            chmelnice: parcel count, geometric area (EPSG:5514)
                            and sum of VYMERA, all parcels and >= 1,000 m2
                            (filter as in src/01_lpis_national_to_ee.py:156-195)
  district_table.csv        per OKRES_KOD: common parcels by class, claimed /
                            unclaimed common orchards, eligibility, E1 weight
                            share (post hoc, results/15_district_influence)
  station_network.csv       per element x window x year: qualifying CHMI stations
                            (>= 90 % complete, 06:525-534) and their nearest-
                            neighbour spacing; parcel-centroid-to-nearest-station
                            distance by class
  event_by_class_claim.csv  2024 event window (17-27 Apr): TMI / TPM minima and
                            doses by class and, for orchards, by claim status
  season_by_year_class.csv  2019-2024: GDD, air-frost and ground-frost dose
                            (median, P25, P75) by class and all classes (Fig. 3)
  embedding_norms.csv       per year: AEF and TESSERA parcel-mean L2 norms
  run_log.txt
Numerics: src/common/methods_facts.py (quantiles: linear interpolation).

Reads (no EE, no network):
  data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp, data/raw/chmi/metadata/meta1.csv,
  data/raw/chmi/data/daily/temperature/ (file names only), data/raw/gee_exports/aef_national_*.csv
  (FROST_ROOT); and under FROST_OUT: data/processed/{lpis_filtered_national.gpkg,
  common_population.csv, common_eligible_districts.csv, szif_ground_truth_by_dpb.csv,
  frost_dose_parcels.csv, chmi_daily_2019_2024.parquet}, data/raw/tessera/v1.1_dclimate/
  tessera_{year}.parquet, results/06_chmi/interp_cv.csv, results/15_district_influence/
  district_weights.csv, and the run logs of 04 and t02 (reproduction gates of the norms).

Usage: FROST_OUT=runs/R2b_20261027 PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache \
       .venv/bin/python -B src/17_methods_facts.py
"""
from __future__ import annotations

import glob
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, str(Path(__file__).resolve().parent))  # src/ for common.*

from config import (ALL_YEARS, EMB_BANDS, FROST_OUT, LPIS_SHP, PROCESSED_DIR,  # noqa: E402
                    RAW_DIR, RESULTS_DIR)
from common import methods_facts as mf  # noqa: E402

# =============================================================================
# CONFIG (values as in the producing scripts; cited, not imported)
# =============================================================================
YEARS = list(ALL_YEARS)
EVENT_YEAR = YEARS[-1]
CLASSES = ["vinice", "ovocný sad", "chmelnice"]          # 01:72
ALL_CLASSES = "all classes"
ORCHARD = "ovocný sad"
MIN_AREA_M2 = 1000                                       # 01:74
MIN_PER_CLASS = 20                                       # population.py:84-98 (eligible districts)
NOTE = mf.NOTE

LPIS_GPKG = PROCESSED_DIR / "lpis_filtered_national.gpkg"
COMMON_POPULATION_CSV = PROCESSED_DIR / "common_population.csv"
COMMON_DISTRICTS_CSV = PROCESSED_DIR / "common_eligible_districts.csv"
SZIF_CSV = PROCESSED_DIR / "szif_ground_truth_by_dpb.csv"
FROST_DOSE_CSV = PROCESSED_DIR / "frost_dose_parcels.csv"
CHMI_DAILY_PARQUET = PROCESSED_DIR / "chmi_daily_2019_2024.parquet"
INTERP_CV_CSV = RESULTS_DIR / "06_chmi" / "interp_cv.csv"
DISTRICT_WEIGHTS_CSV = RESULTS_DIR / "15_district_influence" / "district_weights.csv"
AEF_LOG = RESULTS_DIR / "04_validate_szif" / "run_log.txt"
TESSERA_LOG = RESULTS_DIR / "tessera" / "t02_validate" / "run_log.txt"
CHMI_META1 = RAW_DIR / "chmi" / "metadata" / "meta1.csv"
CHMI_DAILY_DIR = RAW_DIR / "chmi" / "data" / "daily" / "temperature"
AEF_CSV_DIR = RAW_DIR / "gee_exports"
AEF_FILE_PATTERN = "aef_national_{year}_chunk*.csv"     # 04:54
AEF_N_CHUNKS = 10                                        # 04:53
# TESSERA extraction products follow FROST_OUT (src/tessera/config_tessera.py:28, 43-45)
TESSERA_DIR = FROST_OUT / "data" / "raw" / "tessera" / "v1.1_dclimate"
TESSERA_BANDS = [f"T{i:03d}" for i in range(128)]

# CHMI (src/06_chmi_frost_dose.py)
CHMI_ELEMENTS_WITH_FILES = ["TMI", "TMInoc", "TPM", "T"]   # 06:66 (station positions: 06:1057-1061)
DOSE_ELEMENTS = ["TMI", "TPM"]                             # 06:101 (nearest station: 06:844)
LAT_COL, LON_COL = "GEOGR2", "GEOGR1"                      # R2b 06 run_log.txt:37
COMPLETENESS = 0.90                                        # 06:85
FROST_WINDOW = ((4, 1), (5, 15))                           # 06:77-78
EVENT_WINDOW = ((4, 17), (4, 27))                          # 06:103-104
GDD_WINDOW = ((1, 1), (4, 16))                             # 06:79, 106
STATION_SPECS = (                                          # (field, element, window, years, start, end)
    [("tmi", "TMI", "primary", y, *FROST_WINDOW) for y in YEARS]
    + [("tpm", "TPM", "primary", y, *FROST_WINDOW) for y in YEARS]
    + [("tmi_ev", "TMI", "event", EVENT_YEAR, *EVENT_WINDOW),
       ("tpm_ev", "TPM", "event", EVENT_YEAR, *EVENT_WINDOW)]
    + [("gdd", "T", "gdd", y, *GDD_WINDOW) for y in YEARS]
)

OUT = RESULTS_DIR / "17_methods_facts"

# =============================================================================
# Logging -- opened inside main() ONLY.
# =============================================================================
_LOG = None


def log(*args) -> None:
    msg = " ".join(str(a) for a in args)
    print(msg, flush=True)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def fail(msg: str) -> None:
    log(f"FATAL: {msg}")
    raise SystemExit(1)


def save(df: pd.DataFrame, name: str) -> None:
    df.insert(0, "note", NOTE)
    df.to_csv(OUT / name, index=False)
    log(f"Saved {OUT / name} ({len(df)} rows)")


def md(t: tuple[int, int]) -> str:
    return f"{t[0]:02d}-{t[1]:02d}"


# =============================================================================
# Shared inputs
# =============================================================================
def load_population() -> pd.DataFrame:
    """Common population with D25 labels; gate against common_population.csv `label`."""
    cp = pd.read_csv(COMMON_POPULATION_CSV)
    szif = pd.read_csv(SZIF_CSV)
    if not cp["ID_DPB"].is_unique or not szif["ID_DPB"].is_unique:
        fail("ID_DPB not unique in common_population.csv or szif_ground_truth_by_dpb.csv")
    lab = cp["ID_DPB"].isin(set(szif["ID_DPB"])).astype(int)
    if not (lab.to_numpy() == cp["label"].to_numpy()).all():
        fail("label = ID_DPB in szif_ground_truth_by_dpb.csv differs from common_population.csv label")
    if cp.loc[lab == 1, "KULTURANAZ"].ne(ORCHARD).any():
        fail("a claimed parcel is not an orchard")
    cp["label"] = lab
    com = cp[cp["in_common"].astype(bool)].copy()
    log(f"Common population: {len(com):,} of {len(cp):,} parcels; by class "
        f"{com['KULTURANAZ'].value_counts().to_dict()}; claimed common orchards {int(com['label'].sum()):,}")
    log("D25 label (ID_DPB in szif_ground_truth_by_dpb.csv) equals common_population.csv label: True")
    return com


# =============================================================================
# a) LPIS class totals
# =============================================================================
def lpis_class_totals(gpkg) -> None:
    import geopandas as gpd
    log("\n== a) lpis_class_totals.csv")
    gdf = gpd.read_file(LPIS_SHP, columns=["ID_DPB", "KULTURANAZ", "VYMERA"])
    if gdf.crs is None or gdf.crs.to_epsg() != 5514:
        fail(f"{LPIS_SHP}: expected EPSG:5514, got {gdf.crs}")
    log(f"National shapefile {LPIS_SHP.name}: {len(gdf):,} parcels, CRS EPSG:5514")
    gdf = gdf[gdf["KULTURANAZ"].isin(CLASSES)].copy()
    n_invalid = int((~gdf.geometry.is_valid).sum())
    log(f"Three classes: {len(gdf):,} parcels; invalid geometries {n_invalid}")
    if n_invalid:                                                   # 01:162-172
        gdf["geometry"] = gdf.geometry.buffer(0)
        if (~gdf.geometry.is_valid).any():
            fail("buffer(0) left invalid geometries")
        log("  buffer(0) applied to all class rows, as 01:166")
    gdf["geom_area_m2"] = gdf.geometry.area
    n_vym_nan = int(gdf["VYMERA"].isna().sum())
    ratio = gdf["VYMERA"] * 1e4 / gdf["geom_area_m2"]
    keep = gdf["geom_area_m2"] >= MIN_AREA_M2

    # gate: the >= 1,000 m2 set is the study frame of the gpkg (01 output)
    kept = gdf[keep]
    if set(kept["ID_DPB"]) != set(gpkg["ID_DPB"]):
        fail(f"retained set differs from {LPIS_GPKG.name}: only shp {len(set(kept['ID_DPB']) - set(gpkg['ID_DPB']))}, "
             f"only gpkg {len(set(gpkg['ID_DPB']) - set(kept['ID_DPB']))}")
    a = kept.set_index("ID_DPB")["geom_area_m2"]
    b = gpkg.set_index("ID_DPB")["geom_area_m2"].reindex(a.index)
    log(f"Gate: >= {MIN_AREA_M2} m2 set equals the gpkg frame ({len(kept):,} parcels, by class "
        f"{kept['KULTURANAZ'].value_counts().to_dict()}); max |geom_area_m2 - gpkg| = {float((a - b).abs().max())!r} m2")

    rows = []
    for cls in CLASSES + ["all three classes"]:
        m_cls = gdf["KULTURANAZ"].isin(CLASSES if cls == "all three classes" else [cls])
        tot = gdf[m_cls]
        for subset, sub in (("all parcels", tot), (f"geom_area_m2 >= {MIN_AREA_M2}", tot[keep[m_cls]])):
            r = dict(KULTURANAZ=cls, subset=subset, n_parcels=len(sub),
                     area_geom_ha=float(sub["geom_area_m2"].sum() / 1e4),
                     area_vymera_sum=float(sub["VYMERA"].sum()), vymera_unit="ha (inferred from data; see "
                     "median_vymera_x1e4_over_geom_area)", n_vymera_nan=int(sub["VYMERA"].isna().sum()),
                     median_vymera_x1e4_over_geom_area=float(ratio[sub.index].median()))
            if subset != "all parcels":
                r.update(share_retained_count=len(sub) / len(tot),
                         share_retained_area_geom=float(sub["geom_area_m2"].sum() / tot["geom_area_m2"].sum()),
                         share_retained_area_vymera=float(sub["VYMERA"].sum() / tot["VYMERA"].sum()))
            rows.append(r)
            log(f"  {cls} [{subset}]: n={r['n_parcels']:,} geom {r['area_geom_ha']!r} ha, "
                f"sum VYMERA {r['area_vymera_sum']!r}")
    med_ratio = float(ratio.median())
    log(f"VYMERA unit check: median VYMERA*1e4/geom_area_m2 over the three classes = {med_ratio!r} "
        f"(NaN VYMERA {n_vym_nan}) -> VYMERA in ha")
    if not 0.95 <= med_ratio <= 1.05:
        fail("VYMERA unit inference failed (median ratio not near 1 for hectares)")
    save(pd.DataFrame(rows), "lpis_class_totals.csv")


# =============================================================================
# b) District table
# =============================================================================
def district_table(com: pd.DataFrame) -> None:
    log("\n== b) district_table.csv")
    elig = set(pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].astype(int))
    dw = pd.read_csv(DISTRICT_WEIGHTS_CSV, float_precision="round_trip")
    dw = dw[dw["estimand"] == "E1"].copy()
    dw["OKRES_KOD"] = dw["OKRES_KOD"].astype(int)
    aef = dw[dw["model"] == "AEF"].set_index("OKRES_KOD").sort_index()
    tes = dw[dw["model"] == "TESSERA"].set_index("OKRES_KOD").sort_index()
    if not (aef.index.equals(tes.index) and (aef["weight_share"] == tes["weight_share"]).all()):
        fail("E1 weight shares differ between AEF and TESSERA")
    if set(aef.index) != elig:
        fail("district_weights.csv E1 districts != common_eligible_districts.csv")

    rows = []
    for k, g in com.groupby("OKRES_KOD", sort=True):
        orch = g[g["KULTURANAZ"] == ORCHARD]
        n1, n0 = int(orch["label"].sum()), int((orch["label"] == 0).sum())
        e = k in elig
        if e != (n1 >= MIN_PER_CLASS and n0 >= MIN_PER_CLASS):
            fail(f"district {k}: eligibility in {COMMON_DISTRICTS_CSV.name} differs from the 20/20 rule")
        if e and (int(aef.loc[k, "n1"]) != n1 or int(aef.loc[k, "n0"]) != n0):
            fail(f"district {k}: n1/n0 differ from district_weights.csv")
        rows.append(dict(OKRES_KOD=int(k), district_name="",
                         n_common_all_classes=len(g),
                         n_common_vinice=int((g["KULTURANAZ"] == "vinice").sum()),
                         n_common_orchards=len(orch),
                         n_common_chmelnice=int((g["KULTURANAZ"] == "chmelnice").sum()),
                         n_claimed_orchards=n1, n_unclaimed_orchards=n0, eligible=e,
                         E1_weight_share_post_hoc=float(aef.loc[k, "weight_share"]) if e else np.nan))
    df = pd.DataFrame(rows)
    log(f"Districts with common parcels: {len(df)}; with common orchards: {int((df['n_common_orchards'] > 0).sum())}; "
        f"eligible: {int(df['eligible'].sum())}; sum E1 weight share {float(df['E1_weight_share_post_hoc'].sum())!r}")
    log(f"Totals: all {int(df['n_common_all_classes'].sum()):,}, orchards {int(df['n_common_orchards'].sum()):,} "
        f"({int(df['n_claimed_orchards'].sum()):,} claimed / {int(df['n_unclaimed_orchards'].sum()):,} unclaimed); "
        f"eligible-district orchards {int(df.loc[df['eligible'], 'n_common_orchards'].sum()):,}")
    log("district_name empty: no district boundary layer or name attribute under data/raw "
        "(shapefile fields hold OKRES_KOD only)")
    log("E1_weight_share_post_hoc: post hoc (D22), results/15_district_influence/district_weights.csv, "
        "estimand E1 (equal for AEF and TESSERA, checked)")
    save(df, "district_table.csv")


# =============================================================================
# c) Station network
# =============================================================================
def file_wsi() -> set[str]:
    """WSI with a daily file of any candidate element (06:348-358, 1057-1058)."""
    out = set()
    for el in CHMI_ELEMENTS_WITH_FILES:
        suffix = f"-{el}.csv"
        for f in glob.glob(str(CHMI_DAILY_DIR / f"dly-*-{el}.csv")):
            base = os.path.basename(f)
            if base.endswith(suffix):
                out.add(base[len("dly-"):-len(suffix)])
    return out


def station_network(com: pd.DataFrame, gpkg, fd: pd.DataFrame) -> None:
    import geopandas as gpd
    log("\n== c) station_network.csv")
    meta1 = pd.read_csv(CHMI_META1, low_memory=False)
    lat, lon = meta1[LAT_COL], meta1[LON_COL]
    if not (lat.between(45, 55).mean() > 0.99 and lon.between(10, 20).mean() > 0.99):
        fail("meta1 GEOGR2/GEOGR1 are not latitude/longitude as in the 06 log")
    wsi_files = file_wsi()
    stn = mf.resolve_station_positions(meta1, LAT_COL, LON_COL, wsi_files, YEARS[0], YEARS[-1])
    log(f"Stations with a daily file: {len(wsi_files)}; resolved positions: {len(stn)} "
        f"(R2b 06 run_log.txt:42 restricts meta1 to 710)")
    if len(stn) != len(wsi_files):
        fail("not every station with a daily file has a position")
    pts = gpd.GeoSeries(gpd.points_from_xy(stn["lon"], stn["lat"]), crs=4326).to_crs(5514)
    stn["x"], stn["y"] = pts.x.to_numpy(), pts.y.to_numpy()

    long_df = pd.read_parquet(CHMI_DAILY_PARQUET, columns=["WSI", "date", "element"])
    cv = pd.read_csv(INTERP_CV_CSV, float_precision="round_trip").set_index(["field", "year"])

    # parcel centroids (06:679-692) and the pipeline's nearest-station gate (06:841-848)
    g5514 = gpkg.to_crs(5514) if gpkg.crs.to_epsg() != 5514 else gpkg
    cen = g5514.geometry.centroid
    par = pd.DataFrame({"ID_DPB": gpkg["ID_DPB"].to_numpy(), "x": cen.x.to_numpy(), "y": cen.y.to_numpy()})
    used = sorted(long_df.loc[long_df["element"].isin(DOSE_ELEMENTS), "WSI"].astype(str).unique())
    near = mf.nearest_distances(stn.loc[stn.index.isin(used), ["x", "y"]].to_numpy(),
                                par[["x", "y"]].to_numpy()) / 1000.0
    pipe = fd[fd["year"] == EVENT_YEAR].set_index("ID_DPB")["nearest_station_km"].reindex(par["ID_DPB"])
    dmax = float(np.max(np.abs(near - pipe.to_numpy())))
    log(f"Gate: recomputed parcel -> nearest station (any {'/'.join(DOSE_ELEMENTS)} data 2019-2024, "
        f"{sum(stn.index.isin(used))} stations) vs frost_dose_parcels.csv nearest_station_km: max |diff| {dmax!r} km")
    if dmax > 1e-9:
        fail("parcel -> nearest station distance does not reproduce 06")
    par = par.merge(com[["ID_DPB", "KULTURANAZ"]], on="ID_DPB", how="inner")   # common population
    par_xy = par[["x", "y"]].to_numpy()
    probs = {"median_km": 0.5, "p10_km": 0.1, "p90_km": 0.9, "min_km": 0.0, "max_km": 1.0}

    def class_rows(dist_km: np.ndarray, base: dict) -> list[dict]:
        out = []
        for cls in CLASSES + [ALL_CLASSES]:
            m = np.ones(len(par), bool) if cls == ALL_CLASSES else (par["KULTURANAZ"] == cls).to_numpy()
            out.append({**base, "population": "common", "KULTURANAZ": cls,
                        **mf.quantile_summary(dist_km[m], probs)})
        return out

    rows = []
    pipe_common = fd[fd["year"] == EVENT_YEAR].set_index("ID_DPB")["nearest_station_km"].reindex(par["ID_DPB"])
    rows += class_rows(pipe_common.to_numpy(), dict(
        kind="parcel_to_nearest_station", station_set="stations with any TMI or TPM value 2019-2024 "
        "(06:841-848; frost_dose_parcels.csv nearest_station_km)", n_stations=int(sum(stn.index.isin(used)))))
    for field, el, window, year, start, end in STATION_SPECS:
        q, n_days = mf.qualifying_stations(long_df, el, year, start, end, COMPLETENESS)
        n_cv = int(cv.loc[(field, year), "n_qualifying_stations"])
        if len(q) != n_cv:
            fail(f"{field} {year}: {len(q)} qualifying stations, interp_cv.csv says {n_cv}")
        qs = stn[stn.index.isin(q)]
        nn = mf.nn_distances(qs[["x", "y"]].to_numpy()) / 1000.0
        base = dict(field=field, element=el, window=window, year=year,
                    window_start=f"{year}-{md(start)}", window_end=f"{year}-{md(end)}",
                    station_set=f">= {COMPLETENESS:.0%} complete in the window ({n_days} days)",
                    n_stations=len(q), n_stations_with_position=len(qs))
        rows.append({**base, "kind": "inter_station_nn", **mf.quantile_summary(nn, probs),
                     "n_zero_nn": int((nn == 0).sum())})
        log(f"  {field} {year}: {len(q)} qualifying (= interp_cv.csv), with position {len(qs)}; "
            f"NN median {rows[-1]['median_km']!r} km, P10 {rows[-1]['p10_km']!r}, P90 {rows[-1]['p90_km']!r}, "
            f"zero distances {rows[-1]['n_zero_nn']}")
        dq = mf.nearest_distances(qs[["x", "y"]].to_numpy(), par_xy) / 1000.0
        rows += class_rows(dq, {**base, "kind": "parcel_to_nearest_qualifying_station"})
    log("Gate: qualifying-station counts equal interp_cv.csv n_qualifying_stations for all "
        f"{len(STATION_SPECS)} field x year rows")
    df = pd.DataFrame(rows)
    cols = ["kind", "field", "element", "window", "year", "window_start", "window_end", "station_set",
            "n_stations", "n_stations_with_position", "n_zero_nn", "population", "KULTURANAZ", "n",
            "n_nan_dropped", "median_km", "p10_km", "p90_km", "min_km", "max_km"]
    df = df[cols].astype({c: "Int64" for c in ("year", "n_stations", "n_stations_with_position", "n_zero_nn",
                                               "n", "n_nan_dropped")})       # integers with empty cells
    save(df, "station_network.csv")


# =============================================================================
# d) Event window by class and claim status
# =============================================================================
def groups_by_class_claim(f: pd.DataFrame):
    for cls in CLASSES + [ALL_CLASSES]:
        yield cls, "all", (f if cls == ALL_CLASSES else f[f["KULTURANAZ"] == cls])
    orch = f[f["KULTURANAZ"] == ORCHARD]
    yield ORCHARD, "claimed", orch[orch["label"] == 1]
    yield ORCHARD, "unclaimed", orch[orch["label"] == 0]


def event_by_class_claim(com: pd.DataFrame, fd: pd.DataFrame) -> None:
    log("\n== d) event_by_class_claim.csv (2024, event window 17-27 Apr, common population)")
    f = fd[fd["year"] == EVENT_YEAR].merge(com[["ID_DPB", "KULTURANAZ", "label"]], on="ID_DPB", how="inner")
    if len(f) != len(com):
        fail("frost_dose_parcels.csv 2024 rows do not cover the common population")
    q3 = {"median": 0.5, "p10": 0.1, "p90": 0.9}
    rows = []
    for cls, claim, g in groups_by_class_claim(f):
        r = dict(year=EVENT_YEAR, window="event 2024-04-17..2024-04-27", population="common",
                 KULTURANAZ=cls, claim_status=claim, n=len(g))
        for var in ("tmi_min_ev", "tpm_min_ev"):
            s = mf.quantile_summary(g[var], q3)
            r.update({f"{var}_{k}": v for k, v in s.items() if k != "n"})
        for thr, tag in ((-2.0, "m2"), (-3.0, "m3")):
            r[f"share_tmi_min_ev_lt_{tag}"], _ = mf.share_below(g["tmi_min_ev"], thr)
        for var in ("tmi_fdd_ev", "tpm_fdd_ev"):
            s = mf.quantile_summary(g[var], {"median": 0.5})
            r[f"{var}_median"], r[f"{var}_n_nan_dropped"] = s["median"], s["n_nan_dropped"]
        rows.append(r)
        log(f"  {cls} / {claim}: n={len(g)} TMI min median {r['tmi_min_ev_median']!r} "
            f"[P10 {r['tmi_min_ev_p10']!r}, P90 {r['tmi_min_ev_p90']!r}]; TPM min median {r['tpm_min_ev_median']!r}; "
            f"share TMI min < -2 {r['share_tmi_min_ev_lt_m2']!r}, < -3 {r['share_tmi_min_ev_lt_m3']!r}; "
            f"NaN dropped TMI {r['tmi_min_ev_n_nan_dropped']}, TPM {r['tpm_min_ev_n_nan_dropped']}")
    save(pd.DataFrame(rows), "event_by_class_claim.csv")


# =============================================================================
# e) Season by year and class (Fig. 3)
# =============================================================================
def season_by_year_class(com: pd.DataFrame, fd: pd.DataFrame) -> None:
    log("\n== e) season_by_year_class.csv (common population)")
    f = fd.merge(com[["ID_DPB", "KULTURANAZ"]], on="ID_DPB", how="inner")
    q = {"median": 0.5, "p25": 0.25, "p75": 0.75}
    rows = []
    for year in YEARS:
        fy = f[f["year"] == year]
        for cls in CLASSES + [ALL_CLASSES]:
            g = fy if cls == ALL_CLASSES else fy[fy["KULTURANAZ"] == cls]
            for var, label in (("gdd", "GDD base 5 C, 1 Jan-16 Apr"),
                               ("tmi_fdd", "air-frost dose (TMI), 1 Apr-15 May"),
                               ("tpm_fdd", "ground-frost dose (TPM), 1 Apr-15 May")):
                rows.append(dict(year=year, population="common", KULTURANAZ=cls, variable=var,
                                 definition=label, unit="degC*d", **mf.quantile_summary(g[var], q)))
    df = pd.DataFrame(rows)
    nan_total = int(df["n_nan_dropped"].sum())
    log(f"Rows {len(df)}; NaN dropped in total {nan_total}")
    allp = fd.groupby("year")[["tmi_fdd", "tpm_fdd", "gdd"]].median()
    log("Cross-check (all 18,718 parcels, compare with R2b 06 run_log.txt:500-519): medians\n"
        + allp.to_string(float_format=lambda v: f"{v:.6f}"))
    save(df, "season_by_year_class.csv")


# =============================================================================
# f) Embedding norms
# =============================================================================
def aef_norms(year: int) -> pd.Series:
    files = sorted(glob.glob(str(AEF_CSV_DIR / AEF_FILE_PATTERN.format(year=year))))
    if len(files) != AEF_N_CHUNKS:
        fail(f"AEF {year}: {len(files)} chunk files, expected {AEF_N_CHUNKS}")
    parts = [pd.read_csv(f, usecols=["ID_DPB"] + EMB_BANDS) for f in files]
    df = pd.concat(parts, ignore_index=True)
    if not df["ID_DPB"].is_unique:
        fail(f"AEF {year}: ID_DPB not unique")
    e = df[EMB_BANDS].to_numpy(dtype=np.float64)
    return pd.Series(np.linalg.norm(e, axis=1), index=df["ID_DPB"].to_numpy())


def tessera_norms(year: int) -> pd.Series:
    df = pd.read_parquet(TESSERA_DIR / f"tessera_{year}.parquet", columns=["ID_DPB"] + TESSERA_BANDS)
    if not df["ID_DPB"].is_unique:
        fail(f"TESSERA {year}: ID_DPB not unique")
    e = df[TESSERA_BANDS].to_numpy(dtype=np.float64)                # as t02:283
    return pd.Series(np.linalg.norm(e, axis=1), index=df["ID_DPB"].to_numpy())


def logged_norms(path: Path, marker: str, pattern: str) -> dict[int, tuple[str, str, str]]:
    """year -> (min, median, max) strings from the six lines after ``marker`` in a run log."""
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, ln in enumerate(lines) if marker in ln), None)
    out = {}
    for line in ([] if start is None else lines[start + 1:start + 1 + len(YEARS)]):
        m = re.match(pattern, line)
        if m:
            out[int(m.group(1))] = (m.group(2), m.group(3), m.group(4))
    return out


def embedding_norms(com: pd.DataFrame) -> None:
    log("\n== f) embedding_norms.csv (parcel-mean L2 norms, common population)")
    ids = com["ID_DPB"].to_numpy()
    aef_log = logged_norms(AEF_LOG, "L2 norm per year", r"^\s+(\d{4}): (\S+) / (\S+) / (\S+)\s*$")
    tes_log = logged_norms(TESSERA_LOG, "AFTER the filter",
                           r"^\s+(\d{4}): min=(\S+)\s+median=(\S+)\s+max=(\S+)\s*$")
    if sorted(aef_log) != YEARS or sorted(tes_log) != YEARS:
        fail("could not parse the logged norms of 04 / t02")
    probs = {"min": 0.0, "p1": 0.01, "median": 0.5, "p99": 0.99, "max": 1.0}
    rows = []
    for year in YEARS:
        for model, fn, ref, ref_pop in (("AEF", aef_norms, aef_log, "frame"),
                                        ("TESSERA", tessera_norms, tes_log, "common")):
            s = fn(year)
            missing = np.setdiff1d(ids, s.index.to_numpy())
            if missing.size:
                fail(f"{model} {year}: {missing.size} common parcels missing")
            ref_vals = s if ref_pop == "frame" else s.reindex(ids)
            got = tuple(f"{v:.6f}" for v in (ref_vals.min(), ref_vals.median(), ref_vals.max()))
            if got != ref[year]:
                fail(f"{model} {year}: min/median/max {got} != logged {ref[year]}")
            rows.append(dict(model=model, year=year, population="common", vector="parcel mean (raw, "
                             "before any L2 normalisation)", **mf.quantile_summary(s.reindex(ids), probs)))
            r = rows[-1]
            log(f"  {model} {year}: n={r['n']} min {r['min']!r} P1 {r['p1']!r} median {r['median']!r} "
                f"P99 {r['p99']!r} max {r['max']!r}; NaN dropped {r['n_nan_dropped']}")
    log("Gate: min/median/max (6 decimals) equal the logged values: AEF frame of 18,718 parcels "
        "(04 run_log.txt 'L2 norm per year'), TESSERA common population (t02 run_log.txt 'AFTER the filter')")
    log("AEF pixel norms are not recomputed: cite results/11_aef_pixel_distances/run_log.txt:27")
    save(pd.DataFrame(rows), "embedding_norms.csv")


# =============================================================================
def main() -> None:
    global _LOG
    import geopandas as gpd
    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    log(f"17_methods_facts.py - {NOTE} (D23)")
    log(f"FROST_OUT = {FROST_OUT}")
    com = load_population()
    gpkg = gpd.read_file(LPIS_GPKG)
    fd = pd.read_csv(FROST_DOSE_CSV, float_precision="round_trip")
    if set(fd["ID_DPB"]) != set(gpkg["ID_DPB"]) or len(fd) != len(gpkg) * len(YEARS):
        fail("frost_dose_parcels.csv does not cover the gpkg frame x 6 years")
    lpis_class_totals(gpkg)
    district_table(com)
    station_network(com, gpkg, fd)
    event_by_class_claim(com, fd)
    season_by_year_class(com, fd)
    embedding_norms(com)
    log("\nDONE")
    _LOG.close()


if __name__ == "__main__":
    main()
