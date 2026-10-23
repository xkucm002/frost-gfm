"""
00b_test_parcel_geometry.py

Diagnostika velikosti a tvaru LPIS parcel (DPB) pro čtyři trvalé kultury.
Cíl: zjistit, jestli je bezpečné použít vnitřní buffer (-10 m = 1 pixel AEF)
před reduceRegion, nebo jestli je nutné jít cestou prostého prahu výměry.
Nic tady nezapisuje do GEE, jen lokální diagnostika nad shapefile.
"""

import os
import sys
from pathlib import Path
import geopandas as gpd
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import OUTPUTS_DIR  # noqa: E402

# ---------------------------------------------------------------------------
# 1. Načtení a základní kontrola CRS
# ---------------------------------------------------------------------------
SHP_PATH = "<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"

if not os.path.exists(SHP_PATH):
    raise FileNotFoundError(
        f"Soubor nenalezen:\n  {SHP_PATH}\n"
        f"Zkontroluj obsah složky pomocí:\n  ls -la \"{os.path.dirname(SHP_PATH)}\""
    )

gdf = gpd.read_file(SHP_PATH)

assert gdf.crs is not None, "Chybí CRS!"
assert gdf.crs.to_epsg() == 5514, f"Očekávám EPSG:5514, mám {gdf.crs}"
print(f"Načteno {len(gdf)} parcel, CRS = {gdf.crs}")

KULTURY = ["vinice", "ovocný sad", "chmelnice", "zalesněná půda"]
gdf = gdf[gdf["KULTURANAZ"].isin(KULTURY)].copy()
print(f"Po filtru na 4 kultury: {len(gdf)} parcel")
print(gdf["KULTURANAZ"].value_counts())

# ---------------------------------------------------------------------------
# 2. Oprava neplatných geometrií (klasický tichý zabiják bufferu)
# ---------------------------------------------------------------------------
n_invalid = (~gdf.geometry.is_valid).sum()
print(f"\nNeplatných geometrií: {n_invalid} / {len(gdf)}")
if n_invalid > 0:
    gdf["geometry"] = gdf.geometry.buffer(0)  # standardní GIS oprava
    n_invalid_after = (~gdf.geometry.is_valid).sum()
    print(f"Po opravě (buffer 0): {n_invalid_after} neplatných")

# ---------------------------------------------------------------------------
# 3. Křížová kontrola: geometrická plocha vs. atribut VYMERA
# ---------------------------------------------------------------------------
gdf["geom_area_m2"] = gdf.geometry.area
gdf["vymera_m2"] = gdf["VYMERA"] * 10_000  # VYMERA je v ha

gdf["area_diff_pct"] = (
    (gdf["geom_area_m2"] - gdf["vymera_m2"]).abs() / gdf["vymera_m2"] * 100
)

print("\n--- Shoda geometrie vs. atribut VYMERA ---")
mismatch = gdf[gdf["area_diff_pct"] > 20]
print(f"Parcel s rozdílem > 20 %: {len(mismatch)} / {len(gdf)} "
      f"({100*len(mismatch)/len(gdf):.1f} %)")
if len(mismatch) > 0:
    print("Ukázka problematických parcel:")
    print(mismatch[["ID_DPB", "KULTURANAZ", "geom_area_m2", "vymera_m2", "area_diff_pct"]]
          .sort_values("area_diff_pct", ascending=False).head(10))

# ---------------------------------------------------------------------------
# 4. Proxy na šířku parcely (2 * plocha / obvod)
#    U velmi úzkého pruhu se blíží skutečné šířce.
# ---------------------------------------------------------------------------
gdf["perimeter_m"] = gdf.geometry.length
gdf["width_proxy_m"] = 2 * gdf["geom_area_m2"] / gdf["perimeter_m"]

# ---------------------------------------------------------------------------
# 5. Test A — prostý práh výměry (bez bufferu)
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("TEST A: Retence podle prahu výměry (bez bufferu)")
print("=" * 70)

thresholds_m2 = [100, 500, 1000, 2000, 3000, 5000, 10000]
rows = []
for kultura in KULTURY:
    sub = gdf[gdf["KULTURANAZ"] == kultura]
    n_total = len(sub)
    if n_total == 0:
        continue
    for t in thresholds_m2:
        n_pass = (sub["geom_area_m2"] >= t).sum()
        rows.append({
            "kultura": kultura,
            "prah_m2": t,
            "n_pass": n_pass,
            "n_total": n_total,
            "pct_pass": round(100 * n_pass / n_total, 1),
        })

df_threshold = pd.DataFrame(rows)
print(df_threshold.pivot(index="prah_m2", columns="kultura", values="pct_pass"))

# ---------------------------------------------------------------------------
# 6. Test B — vnitřní buffer (simulace ztráty hraničních pixelů)
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("TEST B: Retence podle vnitřního bufferu (ztráta hraničního pixelu)")
print("=" * 70)

buffer_distances = [-5, -10, -15]
rows = []
for kultura in KULTURY:
    sub = gdf[gdf["KULTURANAZ"] == kultura]
    n_total = len(sub)
    if n_total == 0:
        continue
    for d in buffer_distances:
        core = sub.geometry.buffer(d)
        core_area = core.area
        n_pass = (core_area > 0).sum()
        median_core_ha = np.median(core_area[core_area > 0]) / 10_000 if n_pass > 0 else 0
        rows.append({
            "kultura": kultura,
            "buffer_m": d,
            "n_pass": n_pass,
            "n_total": n_total,
            "pct_pass": round(100 * n_pass / n_total, 1),
            "median_core_ha_prezivsich": round(median_core_ha, 3),
        })

df_buffer = pd.DataFrame(rows)
print(df_buffer.pivot(index="buffer_m", columns="kultura", values="pct_pass"))
print("\nMedián core plochy (ha) u přeživších parcel:")
print(df_buffer.pivot(index="buffer_m", columns="kultura", values="median_core_ha_prezivsich"))

# ---------------------------------------------------------------------------
# 7. Souhrnné statistiky tvaru (width proxy) — vysvětluje výsledky testu B
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("Souhrn: šířkový proxy podle kultury (m)")
print("=" * 70)
print(
    gdf.groupby("KULTURANAZ")["width_proxy_m"]
    .describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9])
    .round(1)
)

# ---------------------------------------------------------------------------
# 8. Export pro pozdější referenci
# ---------------------------------------------------------------------------
os.makedirs(OUTPUTS_DIR, exist_ok=True)
df_threshold.to_csv(OUTPUTS_DIR / "geometry_test_threshold.csv", index=False)
df_buffer.to_csv(OUTPUTS_DIR / "geometry_test_buffer.csv", index=False)
gdf[["ID_DPB", "KULTURANAZ", "geom_area_m2", "vymera_m2", "area_diff_pct",
     "width_proxy_m"]].to_csv(OUTPUTS_DIR / "geometry_diagnostic_full.csv", index=False)

print("\nHotovo. Výstupy uloženy do outputs/.")