"""
GATE krok: ověří, jestli lze SZIF 'DPB čtverec' + 'DPB kód' napojit
na LPIS shapefile přes CTVEREC + (NKOD_DPB nebo ZKOD_DPB).
Nic neukládá, jen reportuje shodu. Nepokračuj k joinu, dokud tohle
nevrátí jasný výsledek.
"""

import csv
import sys
from pathlib import Path

import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import LPIS_SHP, RAW_DIR  # noqa: E402

SHP_PATH = str(LPIS_SHP)

# Známé páry (čtverec, [DPB kódy]) přímo ze SZIF exportu - pro ruční ověření.
# Release 2026-12-04: páry se čtou za běhu ze SZIF CSV (v kódu nejsou žádné kódy parcel):
# první dva čtverce v pořadí souboru a kódy jejich prvních 6 a 12 záznamů
# (totéž, co bylo dříve zapsáno ručně).
def _known_pairs(n_codes=(6, 12)):
    with open(RAW_DIR / "szif_jarni_mrazy_2024.csv", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    squares = list(dict.fromkeys(r["ctverec"].strip() for r in rows))[:len(n_codes)]
    return {sq: [r["zkod_dpb"].strip() for r in rows if r["ctverec"].strip() == sq][:k]
            for sq, k in zip(squares, n_codes)}


KNOWN = _known_pairs()

print("Nacitam atributy shapefilu (bez geometrie)...")
gdf = gpd.read_file(SHP_PATH, ignore_geometry=True,
                     columns=["CTVEREC", "NKOD_DPB", "ZKOD_DPB", "KULTURANAZ"])
print(f"Nacteno {len(gdf)} radku")
print("Ukazka hodnot CTVEREC v shapefilu:", gdf["CTVEREC"].dropna().unique()[:10])
print("Ukazka hodnot NKOD_DPB v shapefilu:", gdf["NKOD_DPB"].dropna().unique()[:10])
print("Ukazka hodnot ZKOD_DPB v shapefilu:", gdf["ZKOD_DPB"].dropna().unique()[:10])
print()

for ctverec, dpb_kody in KNOWN.items():
    print(f"--- CTVEREC = {ctverec!r} ---")
    subset = gdf[gdf["CTVEREC"].astype(str) == ctverec]
    if subset.empty:
        # zkus i bez oddelovace, nebo s vedoucimi nulami
        print(f"  ZADNA SHODA na presny format {ctverec!r}. "
              f"Zkousim normalizovane varianty...")
        for cand in gdf["CTVEREC"].dropna().astype(str).unique():
            if cand.replace("-", "") == ctverec.replace("-", ""):
                print(f"  mozna shoda: shapefile CTVEREC={cand!r}")
        continue

    print(f"  {len(subset)} parcel v tomto ctverci v shapefilu")
    for kod in dpb_kody:
        hit_n = subset[subset["NKOD_DPB"].astype(str) == kod]
        hit_z = subset[subset["ZKOD_DPB"].astype(str) == kod]
        print(f"  DPB kod {kod!r}: NKOD_DPB match={len(hit_n)}, "
              f"ZKOD_DPB match={len(hit_z)}"
              + (f", KULTURANAZ={hit_n['KULTURANAZ'].tolist() or hit_z['KULTURANAZ'].tolist()}"
                 if (len(hit_n) or len(hit_z)) else ""))