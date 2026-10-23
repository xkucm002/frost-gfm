#!/usr/bin/env python3
"""SZIF -> LPIS join completeness (Phase 3a, additional task b).

Independent re-implementation of the join described in claims C04 and in
01_inventory.md E.8 (key = ctverec | zkod_dpb with a trailing "/" stripped),
followed by a classification of every SZIF record that does not end up as a
labelled study parcel:

Record level (3,044 SZIF rows):
  matched                 key found in the national LPIS 2024-12-31 attribute table
  unmatched_leading_zero  key found only after left-padding the block number of
                          zkod_dpb with zeros (LPIS stores e.g. "0706")
  unmatched_ctverec_absent  the ctverec (square) does not occur in LPIS at all
  unmatched_absent_from_lpis  ctverec exists, but no zkod_dpb match (even with
                          zero padding / part-number variants)
Parcel level (unique matched ID_DPB):
  in_sample               ID_DPB present in the study gpkg (01 output)
  outside_three_classes   KULTURANAZ not in {vinice, ovocný sad, chmelnice}
  below_area_filter       in the three classes but geometric area (EPSG:5514,
                          after buffer(0) for invalid geometries) < 1000 m2
  other                   none of the above (reported with details)

Reads: data/raw/szif_jarni_mrazy_2024.csv, the LPIS shapefile (attributes only,
then geometry only for the few candidate parcels via an SQL where clause), the
study gpkg (ID_DPB only), and the pipeline's SZIF-by-DPB table for cross-checks.
No src/ import.

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/szif_join_check.py \
        --run runs/R1_20261023 [--csv out.csv]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

REPO = Path(__file__).resolve().parents[2]
SHP = REPO / "data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"
SZIF = REPO / "data/raw/szif_jarni_mrazy_2024.csv"
CLASSES = {"vinice", "ovocný sad", "chmelnice"}
MIN_AREA = 1000.0


def norm(s: pd.Series) -> pd.Series:
    """strip + remove trailing '/' (as stated for the pipeline's key)."""
    return s.astype(str).str.strip().str.rstrip("/")


def zero_variants(z: str) -> list[str]:
    """Candidate LPIS spellings of a zkod: block number left-padded to 4 digits,
    leading zeros removed, part number with/without leading zeros."""
    block, _, part = z.partition("/")
    out = set()
    for b in {block, block.zfill(4), block.lstrip("0") or "0"}:
        for p in ({part, part.lstrip("0") or "0"} if part else {""}):
            out.add(f"{b}/{p}" if p else b)
    out.discard(z)
    return sorted(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    run = REPO / a.run

    sz = pd.read_csv(SZIF, dtype={"ctverec": str, "zkod_dpb": str}, encoding="utf-8-sig")
    print(f"SZIF records: {len(sz)}; NaN ctverec {int(sz.ctverec.isna().sum())}, "
          f"NaN zkod_dpb {int(sz.zkod_dpb.isna().sum())}, NaN vymera_ha {int(sz.vymera_ha.isna().sum())}")
    sz["zk"] = norm(sz.zkod_dpb)
    sz["ct"] = sz.ctverec.astype(str).str.strip()
    sz["key"] = sz.ct + "|" + sz.zk
    print(f"records with trailing '/' normalised: {int((sz.zk != sz.zkod_dpb).sum())}; "
          f"duplicate SZIF keys (same ctverec|zkod in >1 row): {int(sz.key.duplicated().sum())}")

    lp = pyogrio.read_dataframe(SHP, read_geometry=False,
                                columns=["ID_DPB", "CTVEREC", "ZKOD_DPB", "KULTURANAZ", "VYMERA", "area"])
    lp["key"] = lp.CTVEREC.astype(str).str.strip() + "|" + norm(lp.ZKOD_DPB)
    print(f"LPIS features: {len(lp)}; duplicate keys: {int(lp.key.duplicated().sum())}; "
          f"ZKOD_DPB starting with '0': {int(lp.ZKOD_DPB.astype(str).str.startswith('0').sum())}")
    k2id = dict(zip(lp.key, lp.ID_DPB))
    cts = set(lp.CTVEREC.astype(str).str.strip())

    sz["ID_DPB"] = sz.key.map(k2id)
    sz["reason"] = np.where(sz.ID_DPB.notna(), "matched", "")
    sz["candidate_key"] = ""
    sz["candidate_ID_DPB"] = pd.NA
    for i in sz.index[sz.ID_DPB.isna()]:
        ct, zk = sz.at[i, "ct"], sz.at[i, "zk"]
        hit = [v for v in zero_variants(zk) if f"{ct}|{v}" in k2id]
        if hit:
            sz.at[i, "reason"] = "unmatched_leading_zero"
            sz.at[i, "candidate_key"] = f"{ct}|{hit[0]}"
            sz.at[i, "candidate_ID_DPB"] = k2id[f"{ct}|{hit[0]}"]
        elif ct not in cts:
            sz.at[i, "reason"] = "unmatched_ctverec_absent"
        else:
            sz.at[i, "reason"] = "unmatched_absent_from_lpis"
            # nearest spelling in the same square, for information
            same = lp.loc[lp.CTVEREC.astype(str).str.strip() == ct, "ZKOD_DPB"].astype(str)
            blk = zk.partition("/")[0].lstrip("0")
            near = sorted(z for z in same if z.partition("/")[0].lstrip("0") == blk)
            sz.at[i, "candidate_key"] = ("same block in LPIS: " + ", ".join(near[:6])) if near else "no LPIS block with this number in the square"
    print("\nRecord-level result:")
    print(sz.reason.value_counts().to_string())

    # Parcel level
    gp = pyogrio.read_dataframe(run / "data/processed/lpis_filtered_national.gpkg", read_geometry=False,
                                columns=["ID_DPB", "KULTURANAZ"])
    study = set(gp.ID_DPB.astype("int64"))
    ids = pd.Series(sorted(sz.loc[sz.ID_DPB.notna(), "ID_DPB"].astype("int64").unique()))
    print(f"\nUnique matched ID_DPB: {len(ids)}")
    pipe = pd.read_csv(run / "data/processed/szif_ground_truth_by_dpb.csv")
    print(f"pipeline szif_ground_truth_by_dpb.csv rows: {len(pipe)}; same ID set: {set(pipe.ID_DPB) == set(ids)}")
    attr = lp.set_index("ID_DPB").loc[ids.to_numpy()]
    par = pd.DataFrame({"ID_DPB": ids.to_numpy(), "KULTURANAZ": attr.KULTURANAZ.to_numpy(),
                        "VYMERA": attr.VYMERA.to_numpy(), "shp_area_field": attr["area"].to_numpy()})
    par["in_sample"] = par.ID_DPB.isin(study)
    par["in_classes"] = par.KULTURANAZ.isin(CLASSES)
    cand = par.loc[~par.in_sample & par.in_classes, "ID_DPB"].tolist()
    par["geom_area_m2"] = np.nan
    if cand:
        g = pyogrio.read_dataframe(SHP, columns=["ID_DPB"], where=f"ID_DPB IN ({','.join(map(str, cand))})")
        valid = g.geometry.is_valid
        g.loc[~valid, "geometry"] = g.loc[~valid, "geometry"].buffer(0)
        par = par.merge(pd.DataFrame({"ID_DPB": g.ID_DPB, "ga": g.geometry.area}), on="ID_DPB", how="left")
        par["geom_area_m2"] = par.pop("ga")
        print(f"geometry read for {len(g)} in-class non-sample parcels ({int((~valid).sum())} invalid fixed with buffer(0))")

    def preason(r: pd.Series) -> str:
        if r.in_sample:
            return "in_sample"
        if not r.in_classes:
            return "outside_three_classes"
        if r.geom_area_m2 < MIN_AREA:
            return "below_area_filter"
        return "other"

    par["reason"] = par.apply(preason, axis=1)
    print("\nParcel-level result (unique matched ID_DPB):")
    print(par.reason.value_counts().to_string())
    print("\nIn-sample parcels by class:")
    print(par[par.in_sample].KULTURANAZ.value_counts().to_string())
    print("\nOutside the three classes, by KULTURANAZ:")
    print(par[par.reason == "outside_three_classes"].KULTURANAZ.value_counts().to_string())
    print("\nBelow area filter / other (ID_DPB, class, geom_area_m2, VYMERA):")
    with pd.option_context("display.float_format", repr, "display.width", 200):
        print(par[par.reason.isin(["below_area_filter", "other"])][
            ["ID_DPB", "KULTURANAZ", "geom_area_m2", "VYMERA", "reason"]].to_string(index=False))

    # record counts per parcel reason
    sz = sz.merge(par[["ID_DPB", "reason"]].rename(columns={"reason": "parcel_reason"}), on="ID_DPB", how="left")
    print("\nRecords by parcel-level reason (matched records only):")
    print(sz.loc[sz.reason == "matched", "parcel_reason"].value_counts().to_string())

    print("\nUnmatched records (ctverec, zkod_dpb -> candidate):")
    um = sz[sz.reason != "matched"].copy()
    for _, r in um.iterrows():
        cid = r.candidate_ID_DPB
        extra = ""
        if pd.notna(cid):
            cid = int(cid)
            extra = (f" -> ID_DPB {cid} ({lp.loc[lp.ID_DPB == cid, 'KULTURANAZ'].iloc[0]}; "
                     f"in study sample: {cid in study})")
        print(f"  {r.ctverec} | {r.zkod_dpb} | {r.komodita} | {r.vymera_ha} | {r.reason} | {r.candidate_key}{extra}")
    if a.csv:
        um[["ctverec", "zkod_dpb", "komodita", "vymera_ha", "reason", "candidate_key", "candidate_ID_DPB"]].to_csv(
            a.csv, index=False)


if __name__ == "__main__":
    main()
