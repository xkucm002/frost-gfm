#!/usr/bin/env python3
"""Sanity checks on the rerun outputs (Phase 3a, task 3).

Reads rerun tables and raw extracted embeddings only (no src/ import). Prints a
plain-text report; every number is printed with repr() precision.

Checks
  1  parcel counts per class (gpkg, AEF parcel scores, TESSERA scores, S2 scores, frost dose)
  2  unique parcel IDs and no duplicate parcel-year rows (AEF CSVs, TESSERA parquets,
     frost dose, pixel parquets per (ID, pixel))
  3  claimed-orchard count; labels outside orchards
  4  AEF and TESSERA parcel-vector L2 norms per year (min, p1, median, p99, max);
     AEF per-pixel norms are not available locally (distances only)
  5  NaN counts per column and year
  6  geometry CRS of the gpkgs
  7  year coverage; TESSERA validity filter recomputed from its definition
     (02_methods_facts.md M06) and compared with excluded_parcels.csv
  8  cosine distances within [0, 2]
  9  AUC orientation (pooled Mann-Whitney AUC of d_raw, label 1 = positive, equals A_auc.csv)
 10  bootstrap reproducibility (see blind_recompute.py and the run comparison)
 11  district eligibility counts and label prevalence per district (orchards)

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/sanity_checks.py --run runs/R1_20261023
"""
from __future__ import annotations

import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyogrio
from scipy.stats import rankdata

REPO = Path(__file__).resolve().parents[2]
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
ORCH = "ovocný sad"


def q(x: np.ndarray) -> str:
    """min / p1 / median / p99 / max with full precision."""
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return "all non-finite"
    p = np.percentile(x, [0, 1, 50, 99, 100])
    return "min={!r} p1={!r} median={!r} p99={!r} max={!r} (n={})".format(*map(float, p), len(x))


def rc(p: Path, **kw) -> pd.DataFrame:
    return pd.read_csv(p, float_precision="round_trip", low_memory=False, **kw)


def mw_auc(score: np.ndarray, label: np.ndarray) -> float:
    r = rankdata(score)
    n1, n0 = int(label.sum()), int((1 - label).sum())
    return float((r[label == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    run = REPO / ap.parse_args().run

    gp = pyogrio.read_dataframe(run / "data/processed/lpis_filtered_national.gpkg",
                                columns=["ID_DPB", "KULTURANAZ", "OKRES_KOD", "geom_area_m2"])
    ps = rc(run / "results/04_validate_szif/parcel_scores.csv")
    ts = rc(run / "results/tessera/t02_validate/tessera_parcel_scores.csv")
    s2 = rc(run / "results/10_s2/s2_parcel_scores.csv")
    fd = rc(run / "data/processed/frost_dose_parcels.csv")

    print("== 1 parcel counts per class")
    for name, df in [("gpkg", gp), ("04 parcel_scores", ps), ("t02 tessera_parcel_scores", ts),
                     ("10 s2_parcel_scores", s2)]:
        print(f"  {name}: n={len(df)} {df.KULTURANAZ.value_counts().to_dict()}")
    fdc = fd.merge(gp[["ID_DPB", "KULTURANAZ"]], on="ID_DPB", how="left")
    print(f"  frost_dose_parcels: rows={len(fd)}, IDs={fd.ID_DPB.nunique()}, years={sorted(fd.year.unique())}, "
          f"per-year class counts={fdc[fdc.year == 2024].KULTURANAZ.value_counts().to_dict()}, "
          f"IDs not in gpkg={int(fdc.KULTURANAZ.isna().sum())}")
    print(f"  min geom_area_m2 in gpkg: {float(gp.geom_area_m2.min())!r}")

    print("\n== 2 uniqueness")
    for name, df in [("gpkg", gp), ("parcel_scores", ps), ("tessera_parcel_scores", ts), ("s2_parcel_scores", s2)]:
        print(f"  {name}: duplicate ID_DPB={int(df.ID_DPB.duplicated().sum())}")
    print(f"  frost_dose: duplicate (ID_DPB, year)={int(fd.duplicated(['ID_DPB', 'year']).sum())}")
    print(f"  ID sets equal gpkg == parcel_scores == s2 == frost_dose: "
          f"{set(gp.ID_DPB) == set(ps.ID_DPB) == set(s2.ID_DPB) == set(fd.ID_DPB)}; "
          f"tessera ⊂ gpkg: {set(ts.ID_DPB) <= set(gp.ID_DPB)} (missing {len(set(gp.ID_DPB) - set(ts.ID_DPB))})")
    bands = [f"A{i:02d}" for i in range(64)]
    aef_norm, aef_ids = {}, {}
    for y in YEARS:
        files = sorted(glob.glob(str(REPO / f"data/raw/gee_exports/aef_national_{y}_chunk*.csv")))
        x = pd.concat([rc(Path(f), usecols=["ID_DPB"] + bands) for f in files])
        aef_ids[y] = x.ID_DPB
        v = x[bands].to_numpy(float)
        aef_norm[y] = np.linalg.norm(v, axis=1)
        print(f"  AEF {y}: files={len(files)} rows={len(x)} unique IDs={x.ID_DPB.nunique()} "
              f"NaN cells={int(np.isnan(v).sum())} rows with any NaN={int(np.isnan(v).any(axis=1).sum())}")
    print(f"  AEF ID sets identical across years and equal to gpkg: "
          f"{all(set(aef_ids[y]) == set(gp.ID_DPB) for y in YEARS)}")
    tcols = [f"T{i:03d}" for i in range(128)]
    tes_norm, tes = {}, {}
    for y in YEARS:
        x = pd.read_parquet(run / f"data/raw/tessera/v1.1_dclimate/tessera_{y}.parquet")
        v = x[tcols].to_numpy(np.float64)
        tes[y] = x[["ID_DPB", "n_pixels_weighted"]].assign(has_nan=np.isnan(v).any(axis=1))
        tes_norm[y] = np.linalg.norm(v, axis=1)
        print(f"  TESSERA {y}: rows={len(x)} unique IDs={x.ID_DPB.nunique()} NaN cells={int(np.isnan(v).sum())} "
              f"rows with NaN={int(np.isnan(v).any(axis=1).sum())} dtype={x[tcols[0]].dtype} "
              f"n_pixels_weighted<1: {int((x.n_pixels_weighted < 1).sum())} NaN npw: {int(x.n_pixels_weighted.isna().sum())}")
    for name, p, cols in [("AEF pixel", run / "data/processed/agg/aef_pixel_distances.parquet", ["ID_DPB", "lon", "lat"]),
                          ("TESSERA pixel", run / "data/processed/tessera/tessera_pixel_distances.parquet",
                           ["ID_DPB", "x_utm", "y_utm", "utm_crs"])]:
        x = pd.read_parquet(p, columns=cols)
        print(f"  {name}: rows={len(x)} parcels={x.ID_DPB.nunique()} duplicate (ID, pixel)={int(x.duplicated().sum())}")

    print("\n== 3 labels")
    for name, df in [("parcel_scores", ps), ("tessera_parcel_scores", ts), ("s2_parcel_scores", s2)]:
        print(f"  {name}: label values {sorted(df.label.unique().tolist())}; claimed by class "
              f"{df.groupby('KULTURANAZ').label.sum().to_dict()}; orchard prevalence "
              f"{float(df[df.KULTURANAZ == ORCH].label.mean())!r}; NaN labels {int(df.label.isna().sum())}")
    sz = rc(run / "data/processed/szif_ground_truth_by_dpb.csv")
    print(f"  SZIF-by-DPB: {len(sz)} IDs; in gpkg {int(sz.ID_DPB.isin(gp.ID_DPB).sum())}; label==1 IDs == SZIF∩gpkg: "
          f"{set(ps.loc[ps.label == 1, 'ID_DPB']) == set(sz.ID_DPB) & set(gp.ID_DPB)}")

    print("\n== 4 vector norms")
    for y in YEARS:
        print(f"  AEF {y}: {q(aef_norm[y])}")
    for y in YEARS:
        print(f"  TESSERA {y}: {q(tes_norm[y])}")

    print("\n== 5 NaN counts per column (non-zero only)")
    for name, df in [("parcel_scores", ps), ("tessera_parcel_scores", ts), ("s2_parcel_scores", s2)]:
        nn = df.isna().sum()
        nn = nn[nn > 0]
        print(f"  {name}: {nn.to_dict() if len(nn) else 'none'}")
        if name == "parcel_scores" or name == "s2_parcel_scores":
            o = df[df.KULTURANAZ == ORCH].isna().sum()
            o = o[o > 0]
            print(f"    orchards only: {o.to_dict() if len(o) else 'none'}")
    for y in YEARS:
        nn = fd[fd.year == y].isna().sum()
        nn = nn[nn > 0]
        print(f"  frost_dose {y}: {nn.to_dict() if len(nn) else 'none'}")
    for name, p in [("AEF pixel", run / "data/processed/agg/aef_pixel_distances.parquet"),
                    ("TESSERA pixel", run / "data/processed/tessera/tessera_pixel_distances.parquet")]:
        x = pd.read_parquet(p, columns=[f"d{y}" for y in YEARS] + ["edge_dist_m"])
        print(f"  {name}: NaN per column {x.isna().sum().to_dict()}")

    print("\n== 6 CRS")
    for p in [run / "data/processed/lpis_filtered_national.gpkg", run / "data/processed/lpis_filtered_national_with_szif.gpkg",
              REPO / "data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"]:
        info = pyogrio.read_info(p)
        print(f"  {p.relative_to(REPO)}: crs={info['crs']} features={info['features']} geometry_type={info['geometry_type']}")
    g = pyogrio.read_dataframe(run / "data/processed/lpis_filtered_national.gpkg", columns=["ID_DPB"])
    print(f"  gpkg geometries: invalid={int((~g.geometry.is_valid).sum())} empty={int(g.geometry.is_empty.sum())} "
          f"null={int(g.geometry.isna().sum())}; area<1000: {int((g.geometry.area < 1000).sum())}")

    print("\n== 7 year coverage and TESSERA validity filter")
    print(f"  AEF CSV years present: {[y for y in YEARS if len(glob.glob(str(REPO / f'data/raw/gee_exports/aef_national_{y}_chunk*.csv'))) == 10]}")
    print(f"  S2 CSV files per year: {[len(glob.glob(str(REPO / f'data/raw/s2_exports/s2_{y}_chunk*.csv'))) for y in YEARS]}")
    npw = pd.concat([tes[y].set_index("ID_DPB")["n_pixels_weighted"].rename(y) for y in YEARS], axis=1)
    nanm = pd.concat([tes[y].set_index("ID_DPB")["has_nan"].rename(y) for y in YEARS], axis=1)
    med = npw.median(axis=1)
    low = npw.lt(0.5 * med, axis=0)
    invalid = (nanm | low).any(axis=1)
    exc = rc(run / "results/tessera/t02_validate/excluded_parcels.csv")
    mine = set(invalid[invalid].index)
    print(f"  recomputed invalid (NaN in any year or npw < 0.5 x own 6-year median in any year): {len(mine)}; "
          f"excluded_parcels.csv: {len(exc)}; identical sets: {mine == set(exc.ID_DPB)}")
    print(f"    by class: {gp[gp.ID_DPB.isin(mine)].KULTURANAZ.value_counts().to_dict()}; "
          f"by reason: NaN only {int((nanm.any(axis=1) & ~low.any(axis=1)).sum())}, low-npw only "
          f"{int((~nanm.any(axis=1) & low.any(axis=1)).sum())}, both {int((nanm.any(axis=1) & low.any(axis=1)).sum())}")
    print(f"    invalid flags per year (NaN | low): {{{', '.join(f'{y}: {int((nanm[y] | low[y]).sum())}' for y in YEARS)}}}")
    print(f"    tessera_parcel_scores = gpkg minus excluded: {set(ts.ID_DPB) == set(gp.ID_DPB) - set(exc.ID_DPB)}")

    print("\n== 8 cosine distance range [0, 2]")
    for name, df, cols in [("parcel_scores", ps, [c for c in ps.columns if c.startswith("loo_d_")] + ["d_raw"]),
                           ("tessera cosine", ts, [c for c in ts.columns if c.endswith("_cosine") and ("loo_d" in c or "d_raw" in c)])]:
        v = df[cols].to_numpy(float)
        print(f"  {name}: min={float(np.nanmin(v))!r} max={float(np.nanmax(v))!r} outside=[0,2]: "
              f"{int(((v < 0) | (v > 2)).sum())} negative: {int((v < 0).sum())}")
    for name, p in [("AEF pixel", run / "data/processed/agg/aef_pixel_distances.parquet"),
                    ("TESSERA pixel", run / "data/processed/tessera/tessera_pixel_distances.parquet")]:
        x = pd.read_parquet(p, columns=[f"d{y}" for y in YEARS]).to_numpy(np.float64)
        print(f"  {name}: min={float(np.nanmin(x))!r} max={float(np.nanmax(x))!r} outside=[0,2]: "
              f"{int(((x < 0) | (x > 2)).sum())} (negative {int((x < 0).sum())})")

    print("\n== 9 AUC orientation")
    o = ps[ps.KULTURANAZ == ORCH]
    a = rc(run / "results/04_validate_szif/A_auc.csv")
    for s in ["d_raw", "z_parcel", "d_excess", "d_mahal"]:
        mine = mw_auc(o[s].to_numpy(float), o.label.to_numpy(int))
        ref = a[(a.subset == "all") & (a.score == s)].auc
        print(f"  pooled orchard AUC {s}: mine={mine!r} A_auc.csv={float(ref.iloc[0]) if len(ref) else 'n/a'!r} "
              f"1-mine={1 - mine!r}")

    print("\n== 11 district eligibility and prevalence (orchards, AEF population)")
    g = o.groupby("OKRES_KOD").label.agg(n="size", n1="sum")
    g["n0"] = g.n - g.n1
    g["prev"] = g.n1 / g.n
    g["eligible"] = (g.n1 >= 20) & (g.n0 >= 20)
    print(f"  districts with orchards: {len(g)}; with >=1 claimed: {int((g.n1 > 0).sum())}; "
          f"n1>=20: {int((g.n1 >= 20).sum())}; n0>=20: {int((g.n0 >= 20).sum())}; eligible: {int(g.eligible.sum())}; "
          f"orchards in eligible: {int(g[g.eligible].n.sum())} of {int(g.n.sum())} = {float(g[g.eligible].n.sum() / g.n.sum())!r}; "
          f"claimed in eligible: {int(g[g.eligible].n1.sum())} of {int(g.n1.sum())}")
    print("  eligible districts (OKRES_KOD n n1 n0 prevalence):")
    for k, r in g[g.eligible].iterrows():
        print(f"    {k} {int(r.n)} {int(r.n1)} {int(r.n0)} {float(r.prev)!r}")
    ne = g[~g.eligible & (g.n1 > 0)]
    print(f"  ineligible districts with claims: {len(ne)}; their claimed orchards: {int(ne.n1.sum())}; "
          f"largest: {ne.sort_values('n1', ascending=False).head(5)[['n', 'n1', 'n0']].to_dict('index')}")
    print(f"  prevalence across eligible districts: min={float(g[g.eligible].prev.min())!r} "
          f"max={float(g[g.eligible].prev.max())!r}")
    ot = ts[ts.KULTURANAZ == ORCH].groupby("OKRES_KOD").label.agg(n="size", n1="sum")
    ot["n0"] = ot.n - ot.n1
    el_t = set(ot[(ot.n1 >= 20) & (ot.n0 >= 20)].index)
    print(f"  TESSERA population: eligible {len(el_t)}; same district set as AEF: {el_t == set(g[g.eligible].index)}")


if __name__ == "__main__":
    main()
