"""
GATE krok: ověří, jestli lze SZIF 'DPB čtverec' + 'DPB kód' napojit
na LPIS shapefile přes CTVEREC + (NKOD_DPB nebo ZKOD_DPB).
Nic neukládá, jen reportuje shodu. Nepokračuj k joinu, dokud tohle
nevrátí jasný výsledek.
"""

import sys
from pathlib import Path

import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import LPIS_SHP  # noqa: E402

SHP_PATH = str(LPIS_SHP)

# Známé páry (čtverec, [DPB kódy]) přímo ze SZIF exportu - pro ruční ověření
KNOWN = {
    "[redacted: parcel ID]": ["2706/6", "2706/33", "3705/6", "2706/19", "2601/4", "2706/7"],
    "[redacted: parcel ID]": ["0706/10", "1804/11", "1703/33", "1703/31", "0802/3",
                 "0706/18", "0706/16", "1724/2", "1804/13", "0706/14",
                 "1724/1", "1703/41"],
}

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