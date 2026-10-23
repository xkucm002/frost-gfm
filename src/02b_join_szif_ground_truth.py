# src/02b_join_szif_ground_truth.py
"""
Napoji SZIF ground truth (jarni_mrazy_2024) na LPIS parcely pres
klic CTVEREC + ZKOD_DPB -> ID_DPB (stabilni klic, uz obsazeny
v lpis_filtered_national.gpkg).

Normalizace: nekterá zkod_dpb v SZIF exportu maji trailing "/" bez
cisla dilu (napr. "2402/" misto "2402") - LPIS je u jednodilovych
bloku uklada bez lomitka vubec. Obe strany se proto normalizuji
pres rstrip("/").
v2-F6: LPIS uklada ZKOD_DPB s uvodnimi nulami ("0706"), SZIF vetsinou bez
("706/"). Obe strany se proto normalizuji pres rstrip("/") a pak lstrip("0").
Nenapojene zaznamy se loguji s duvodem (ctverec v LPIS chybi / ctverec existuje,
ale kod DPB v nem chybi).

Vystup:
  data/processed/szif_ground_truth_by_dpb.csv
      - agregovano per ID_DPB (cely narodni scope, ne jen filtrovany)
  data/processed/lpis_filtered_national_with_szif.gpkg
      - tvuj filtrovany studijni dataset obohaceny
        o has_szif_damage / szif_* sloupce

Spoustej z korene projektu (~/frost-gfm), skript pouziva relativni cesty.
"""

import os
import sys
from pathlib import Path
import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import RAW_DIR, PROCESSED_DIR, LPIS_SHP  # noqa: E402

SHP_PATH = str(LPIS_SHP)
SZIF_CSV = str(RAW_DIR / "szif_jarni_mrazy_2024.csv")
FILTERED_GPKG = str(PROCESSED_DIR / "lpis_filtered_national.gpkg")

OUT_SZIF_BY_DPB = str(PROCESSED_DIR / "szif_ground_truth_by_dpb.csv")
OUT_JOINED_GPKG = str(PROCESSED_DIR / "lpis_filtered_national_with_szif.gpkg")

os.makedirs(PROCESSED_DIR, exist_ok=True)


def norm_zkod(series):
    """Sjednoti format kodu dilu DPB - odstrani trailing '/' bez cisla
    a uvodni nuly (v2-F6: LPIS "0706" == SZIF "706/")."""
    return series.astype(str).str.strip().str.rstrip("/").str.lstrip("0")


# --- 1. nacti SZIF data ---
szif = pd.read_csv(SZIF_CSV, dtype={"ctverec": str, "zkod_dpb": str}, encoding="utf-8-sig")
print(f"SZIF radky: {len(szif)}")

szif["zkod_dpb_norm"] = norm_zkod(szif["zkod_dpb"])
n_fixed = (szif["zkod_dpb_norm"] != szif["zkod_dpb"]).sum()
print(f"Normalizovano (trailing '/' nebo uvodni nuly odstraneny): {n_fixed} radku")

szif["join_key"] = szif["ctverec"].str.strip() + "|" + szif["zkod_dpb_norm"]

# --- 2. nacti CELY narodni shapefile, jen atributy potrebne pro klic ---
print("Nacitam atributy celeho narodniho shapefilu (bez geometrie)...")
attrs = gpd.read_file(SHP_PATH, ignore_geometry=True,
                       columns=["ID_DPB", "CTVEREC", "ZKOD_DPB", "KULTURANAZ"])
attrs["zkod_dpb_norm"] = norm_zkod(attrs["ZKOD_DPB"])
attrs["join_key"] = attrs["CTVEREC"].astype(str).str.strip() + "|" + attrs["zkod_dpb_norm"]

dup = attrs["join_key"].duplicated().sum()
print(f"Duplicitni join_key v narodnim shapefilu: {dup} "
      f"({'OK, klic je unikatni' if dup == 0 else 'POZOR - klic neni unikatni, zkontroluj'})")
if dup:
    # v2-F6: a non-unique key would duplicate SZIF rows in the merge below
    sys.exit(f"ABORT: {dup} duplicate join_key values after normalisation")

# --- 3. join SZIF -> ID_DPB pres cely narodni dataset ---
merged = szif.merge(attrs[["join_key", "ID_DPB", "KULTURANAZ"]],
                     on="join_key", how="left")

n_matched = merged["ID_DPB"].notna().sum()
n_total = len(merged)
print(f"\nSZIF radky napojene na LPIS (kdekoli v CR): {n_matched}/{n_total} "
      f"({100*n_matched/n_total:.1f} %)")

print("\nRozpad napojeni podle komodity:")
match_rate = merged.groupby("komodita").agg(
    n=("join_key", "size"),
    matched=("ID_DPB", lambda s: s.notna().sum())
)
match_rate["pct"] = (100 * match_rate["matched"] / match_rate["n"]).round(1)
print(match_rate.sort_values("n", ascending=False))

print("\nKULTURANAZ nalezenych DPB podle komodity (kontrola jahodniku/bobulovin):")
print(merged.dropna(subset=["ID_DPB"]).groupby(["komodita", "KULTURANAZ"]).size())

unmatched = merged[merged["ID_DPB"].isna()].copy()
print(f"\nSZIF matched: {n_matched}; unmatched: {len(unmatched)}")
if len(unmatched):
    # v2-F6: reason per unmatched record
    lpis_ctverec = set(attrs["CTVEREC"].astype(str).str.strip())
    unmatched["reason"] = [
        "ctverec_absent_from_lpis" if c not in lpis_ctverec else "zkod_dpb_absent_in_ctverec"
        for c in unmatched["ctverec"].str.strip()]
    print("Unmatched by reason:", unmatched["reason"].value_counts().to_dict())
    print(f"\nNENAPOJENE radky ({len(unmatched)}):")
    print(unmatched[["ctverec", "zkod_dpb", "komodita", "vymera_ha", "reason"]].to_string())

# --- 4. agreguj per ID_DPB (nektere DPB maji >1 komoditu/radek) ---
matched = merged.dropna(subset=["ID_DPB"]).copy()
matched["ID_DPB"] = matched["ID_DPB"].astype(attrs["ID_DPB"].dtype)

agg = matched.groupby("ID_DPB").agg(
    szif_vymera_ha_total=("vymera_ha", "sum"),
    szif_n_komodit=("komodita", "nunique"),
    szif_komodity=("komodita", lambda s: "; ".join(sorted(set(s)))),
    szif_n_zadatelu=("zadatel_kod_anon", "nunique"),
).reset_index()

agg.to_csv(OUT_SZIF_BY_DPB, index=False)
print(f"\nUlozeno: {OUT_SZIF_BY_DPB} ({len(agg)} unikatnich DPB se SZIF skodou)")

# --- 5. napoj na jiz filtrovany studijni dataset ---
study = gpd.read_file(FILTERED_GPKG)
print(f"\nStudijni dataset (filtrovany): {len(study)} parcel, "
      f"ID_DPB dtype={study['ID_DPB'].dtype}")

agg["ID_DPB"] = agg["ID_DPB"].astype(study["ID_DPB"].dtype)
study_joined = study.merge(agg, on="ID_DPB", how="left")
study_joined["has_szif_damage"] = study_joined["szif_vymera_ha_total"].notna()

n_in_study = study_joined["has_szif_damage"].sum()
print(f"\nZ {len(agg)} SZIF-DPB kolik spada do tveho filtrovaneho "
      f"studijniho datasetu: {n_in_study}")
print("\nRozpad has_szif_damage podle KULTURANAZ ve studijnim datasetu:")
print(study_joined.groupby("KULTURANAZ")["has_szif_damage"].agg(["sum", "size"]))

study_joined.to_file(OUT_JOINED_GPKG, driver="GPKG")
print(f"\nUlozeno: {OUT_JOINED_GPKG}")