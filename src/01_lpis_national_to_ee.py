"""
01_lpis_national_to_ee.py

Zpracování celostátního LPIS DPB shapefile pro tři trvalé kultury
(vinice, ovocný sad, chmelnice), nahrání do Google Earth Engine a spuštění
dávkového exportu AEF embeddingů (GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL)
pro roky 2019-2024 do Google Drive.

Postup (viz jednotlivé sekce níže):
  1. Načtení shapefile + základní filtr na kultury a opravu geometrií
  2. Plocha, tvar (width proxy) a filtr na MIN_AREA_M2
  3. Diagnostika stability kultury (stability_flag) - pouze do properties,
     NEFILTRUJE se podle ní
  4. Výběr kovariátů/regionálních atributů, zahození zbytku sloupců
  5. Lokální uložení (audit trail) do GeoPackage, ještě v EPSG:5514
  6. Reprojekce do EPSG:4326
  7. Smoke test (20 parcel) - synchronní reduceRegions pro rok 2024
  8. Chunkovaný upload celé sady do ee.FeatureCollection      (--full-upload)
  9. Dávkový export pro každý rok 2019-2024 do Google Drive   (--full-upload)
  10. Závěrečný souhrn                                        (--full-upload)

Kroky 8-10 se spustí POUZE s přepínačem --full-upload. Bez něj skript
skončí po smoke testu (krok 7), aby bylo možné výsledek zkontrolovat
před tím, než se spustí celostátní upload a export.

POZOR k krokům 8-9: geemap.geopandas_to_ee() vytváří klientskou "literal"
FeatureCollection, jejíž geometrie se vkládají přímo do těla API requestu.
Sloučení chunků do jedné společné kolekce (jak by naivní čtení zadání
navrhovalo) empiricky spadne na limitu Earth Engine API "Request payload
size exceeds the limit: 10485760 bytes." už kolem 5-6 tisíc parcel. Proto
export v kroku 9 běží PER CHUNK (6 let x N chunků úloh), ne 1 úloha/rok -
podrobnosti viz komentář u chunked_upload().
"""

import argparse
import math
import os
import shutil
import sys

import ee
import geemap
import numpy as np
import pandas as pd
import geopandas as gpd

# ---------------------------------------------------------------------------
# Cesta k repu / import config.py (nezávisle na tom, odkud se skript spouští)
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import (
    GEE_PROJECT,
    AEF_COLLECTION,
    EMB_BANDS,
    BASELINE_YEARS,
    EVENT_YEAR,
    ALL_YEARS,
)

# ---------------------------------------------------------------------------
# Konstanty skriptu
# ---------------------------------------------------------------------------
SHP_PATH_LOCAL = os.path.join(
    PROJECT_ROOT, "data", "raw", "DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"
)
SHP_PATH_SOURCE = (
    "<windows-data>/"
    "DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/"
    "DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"
)

GPKG_PATH = os.path.join(PROJECT_ROOT, "data", "processed", "lpis_filtered_national.gpkg")
GEE_EXPORT_DIR_HINT = os.path.join(PROJECT_ROOT, "data", "raw", "gee_exports")

KULTURY = ["vinice", "ovocný sad", "chmelnice"]

MIN_AREA_M2 = 1000  # pevný práh výměry parcely (m2), snadno upravitelný

STABLE_CUTOFF = pd.Timestamp("2019-01-01")

FINAL_COLUMNS = [
    "ID_DPB",
    "KULTURANAZ",
    "geom_area_m2",
    "width_proxy_m",
    "VYMERA",
    "VYSKA",
    "SVAZITOST",
    "KU_KOD",
    "OKRES_KOD",
    "PRISL_OPZL",
    "stability_flag",
]

SMOKE_SAMPLE_SIZE = 20
SMOKE_TEST_YEAR = 2024

CHUNK_SIZE = 2000

DRIVE_EXPORT_FOLDER = "frost_gfm_2026_exports"

RANDOM_SEED = 42


# ---------------------------------------------------------------------------
# Krok 0: zajisti lokální kopii shapefile
# ---------------------------------------------------------------------------
def ensure_shapefile_local():
    print("=" * 78)
    print("KROK 0: Kontrola lokální kopie shapefile")
    print("=" * 78)

    if os.path.exists(SHP_PATH_LOCAL):
        print(f"Shapefile už existuje lokálně: {SHP_PATH_LOCAL}")
        return

    if not os.path.exists(SHP_PATH_SOURCE):
        raise FileNotFoundError(
            f"Lokální shapefile chybí a zdrojový soubor také nenalezen:\n"
            f"  {SHP_PATH_SOURCE}"
        )

    dst_dir = os.path.dirname(SHP_PATH_LOCAL)
    os.makedirs(dst_dir, exist_ok=True)

    src_dir = os.path.dirname(SHP_PATH_SOURCE)
    src_stem = os.path.splitext(os.path.basename(SHP_PATH_SOURCE))[0]
    sidecar_files = sorted(f for f in os.listdir(src_dir) if f.startswith(src_stem))
    assert sidecar_files, (
        f"Nenalezeny žádné soubory se základem '{src_stem}' ve zdrojové složce {src_dir}"
    )

    print(f"Lokální shapefile chybí, kopíruji {len(sidecar_files)} souborů z:")
    print(f"  {src_dir}")
    print(f"do:\n  {dst_dir}")
    for fname in sidecar_files:
        shutil.copy2(os.path.join(src_dir, fname), os.path.join(dst_dir, fname))
        print(f"  zkopírováno: {fname}")

    assert os.path.exists(SHP_PATH_LOCAL), "Kopírování proběhlo, ale .shp chybí - zkontroluj zdroj."
    print("Kopírování dokončeno.")


# ---------------------------------------------------------------------------
# Krok 1: načtení a základní filtr
# ---------------------------------------------------------------------------
def load_and_filter_kultury():
    print("\n" + "=" * 78)
    print("KROK 1: Načtení shapefile a základní filtr na kultury")
    print("=" * 78)

    gdf = gpd.read_file(SHP_PATH_LOCAL)
    print(f"Načteno {len(gdf)} parcel z {SHP_PATH_LOCAL}")

    assert gdf.crs is not None, "Shapefile nemá definované CRS!"
    assert gdf.crs.to_epsg() == 5514, f"Očekávám EPSG:5514, mám {gdf.crs}"
    print(f"CRS ověřeno: {gdf.crs}")

    n_before_kultura = len(gdf)
    gdf = gdf[gdf["KULTURANAZ"].isin(KULTURY)].copy()
    print(f"Filtr KULTURANAZ in {KULTURY}: {n_before_kultura} -> {len(gdf)} parcel")
    assert len(gdf) > 0, "Po filtru na kultury nezbyla žádná parcela - zkontroluj hodnoty KULTURANAZ."
    print(gdf["KULTURANAZ"].value_counts())

    n_invalid = int((~gdf.geometry.is_valid).sum())
    print(f"\nNeplatných geometrií před opravou: {n_invalid} / {len(gdf)}")
    if n_invalid > 0:
        gdf["geometry"] = gdf.geometry.buffer(0)
        n_invalid_after = int((~gdf.geometry.is_valid).sum())
        print(f"Po opravě (buffer 0): {n_invalid_after} neplatných zbývá")
        assert n_invalid_after == 0, (
            f"Buffer(0) nezachránil {n_invalid_after} geometrií - je třeba je vyšetřit ručně."
        )
    else:
        print("Žádná neplatná geometrie, buffer(0) není potřeba.")

    return gdf


# ---------------------------------------------------------------------------
# Krok 2: plocha a tvar, filtr na MIN_AREA_M2
# ---------------------------------------------------------------------------
def compute_area_and_filter(gdf):
    print("\n" + "=" * 78)
    print("KROK 2: Plocha, tvar (width proxy) a filtr na MIN_AREA_M2")
    print("=" * 78)

    gdf["geom_area_m2"] = gdf.geometry.area
    perimeter_m = gdf.geometry.length
    assert (perimeter_m > 0).all(), "Nalezena parcela s nulovým obvodem - dělení nulou při width_proxy_m."
    gdf["width_proxy_m"] = 2 * gdf["geom_area_m2"] / perimeter_m

    print("Počet parcel podle kultury PŘED filtrem na MIN_AREA_M2:")
    counts_before = gdf["KULTURANAZ"].value_counts()
    print(counts_before)
    n_before = len(gdf)

    gdf = gdf[gdf["geom_area_m2"] >= MIN_AREA_M2].copy()

    n_after = len(gdf)
    print(f"\nFiltr geom_area_m2 >= {MIN_AREA_M2} m2: {n_before} -> {n_after} parcel "
          f"({100 * n_after / n_before:.1f} % zachováno)")
    print("\nPočet parcel podle kultury PO filtru na MIN_AREA_M2:")
    counts_after = gdf["KULTURANAZ"].value_counts()
    print(counts_after)

    for kultura in KULTURY:
        b = int(counts_before.get(kultura, 0))
        a = int(counts_after.get(kultura, 0))
        pct = 100 * a / b if b > 0 else float("nan")
        print(f"  {kultura:12s}: {b:7d} -> {a:7d}  ({pct:.1f} % zachováno)")

    assert n_after > 0, "Po filtru na MIN_AREA_M2 nezbyla žádná parcela."
    return gdf


# ---------------------------------------------------------------------------
# Krok 3: diagnostika stability kultury (NEFILTRUJE)
# ---------------------------------------------------------------------------
def add_stability_diagnostics(gdf):
    print("\n" + "=" * 78)
    print("KROK 3: Diagnostika stability kultury (stability_flag) - pouze informativní")
    print("=" * 78)

    platnyod = pd.to_datetime(gdf["PLATNYOD"], errors="coerce")
    kulturaod = pd.to_datetime(gdf["KULTURAOD"], errors="coerce")

    n_nat_platnyod = int(platnyod.isna().sum())
    n_nat_kulturaod = int(kulturaod.isna().sum())
    print(f"PLATNYOD:  {n_nat_platnyod} / {len(gdf)} chybějících hodnot (NaT) po parsování")
    print(f"KULTURAOD: {n_nat_kulturaod} / {len(gdf)} chybějících hodnot (NaT) po parsování")

    both_known = platnyod.notna() & kulturaod.notna()
    stable = both_known & (platnyod <= STABLE_CUTOFF) & (kulturaod <= STABLE_CUTOFF)
    unknown = platnyod.isna() | kulturaod.isna()
    changed = both_known & ~stable

    stability_flag = pd.Series("unknown", index=gdf.index, dtype="object")
    stability_flag[stable] = "stable"
    stability_flag[changed] = "changed_after_2019"
    stability_flag[unknown] = "unknown"
    gdf["stability_flag"] = stability_flag

    assert set(gdf["stability_flag"].unique()) <= {"stable", "changed_after_2019", "unknown"}, (
        "Neočekávaná hodnota ve stability_flag."
    )
    assert gdf["stability_flag"].isna().sum() == 0, "stability_flag obsahuje NaN, což nemá."

    print("\nCelkový rozpis stability_flag:")
    total_counts = gdf["stability_flag"].value_counts()
    total_pct = 100 * total_counts / len(gdf)
    for flag in ["stable", "changed_after_2019", "unknown"]:
        n = int(total_counts.get(flag, 0))
        p = float(total_pct.get(flag, 0.0))
        print(f"  {flag:20s}: {n:7d}  ({p:5.1f} %)")

    print("\nRozpis stability_flag podle kultury:")
    for kultura in KULTURY:
        sub = gdf[gdf["KULTURANAZ"] == kultura]
        n_total = len(sub)
        print(f"\n  -- {kultura} (n={n_total}) --")
        if n_total == 0:
            print("    (žádné parcely)")
            continue
        counts = sub["stability_flag"].value_counts()
        for flag in ["stable", "changed_after_2019", "unknown"]:
            n = int(counts.get(flag, 0))
            p = 100 * n / n_total
            print(f"    {flag:20s}: {n:7d}  ({p:5.1f} %)")

    return gdf


# ---------------------------------------------------------------------------
# Krok 4: výběr kovariátů, zahození zbytku sloupců
# ---------------------------------------------------------------------------
def select_final_columns(gdf):
    print("\n" + "=" * 78)
    print("KROK 4: Výběr kovariátů a regionálních atributů")
    print("=" * 78)

    missing_cols = [c for c in FINAL_COLUMNS if c not in gdf.columns]
    assert not missing_cols, f"Ve shapefile chybí očekávané sloupce: {missing_cols}"

    n_cols_before = len(gdf.columns)
    gdf = gdf[FINAL_COLUMNS + ["geometry"]].copy()
    print(f"Sloupců před výběrem: {n_cols_before}, po výběru: {len(gdf.columns)}")
    print(f"Ponechané sloupce: {list(gdf.columns)}")

    return gdf


# ---------------------------------------------------------------------------
# Krok 5: lokální uložení (audit trail), ještě v EPSG:5514
# ---------------------------------------------------------------------------
def save_local_gpkg(gdf):
    print("\n" + "=" * 78)
    print("KROK 5: Lokální uložení (audit trail) - EPSG:5514")
    print("=" * 78)

    assert gdf.crs.to_epsg() == 5514, f"Očekávám EPSG:5514 před uložením, mám {gdf.crs}"

    os.makedirs(os.path.dirname(GPKG_PATH), exist_ok=True)
    gdf.to_file(GPKG_PATH, driver="GPKG")
    assert os.path.exists(GPKG_PATH), f"Uložení selhalo, soubor neexistuje: {GPKG_PATH}"
    print(f"Uloženo {len(gdf)} parcel do {GPKG_PATH}")


# ---------------------------------------------------------------------------
# Krok 6: reprojekce do EPSG:4326
# ---------------------------------------------------------------------------
def reproject_to_wgs84(gdf):
    print("\n" + "=" * 78)
    print("KROK 6: Reprojekce do EPSG:4326")
    print("=" * 78)

    gdf_4326 = gdf.to_crs(epsg=4326)
    assert gdf_4326.crs.to_epsg() == 4326, "Reprojekce selhala."
    print(f"Reprojekce OK, {len(gdf_4326)} parcel v {gdf_4326.crs}")
    return gdf_4326


# ---------------------------------------------------------------------------
# Krok 7: smoke test na 20 parcelách
# ---------------------------------------------------------------------------
def stratified_sample(gdf, n_total, group_col, seed=RANDOM_SEED):
    """Vezme n_total parcel rozdělených co nejrovnoměrněji napříč skupinami
    v group_col, tak aby byla zastoupena každá skupina."""
    groups = sorted(gdf[group_col].unique())
    n_groups = len(groups)
    base_n = n_total // n_groups
    remainder = n_total % n_groups

    parts = []
    for i, g in enumerate(groups):
        sub = gdf[gdf[group_col] == g]
        n = base_n + (1 if i < remainder else 0)
        n = min(n, len(sub))
        parts.append(sub.sample(n=n, random_state=seed))
    return pd.concat(parts)


def run_smoke_test(gdf_4326):
    print("\n" + "=" * 78)
    print(f"KROK 7: Smoke test na {SMOKE_SAMPLE_SIZE} parcelách (rok {SMOKE_TEST_YEAR})")
    print("=" * 78)

    sample = stratified_sample(gdf_4326, SMOKE_SAMPLE_SIZE, "KULTURANAZ")
    print(f"Náhodný vzorek: {len(sample)} parcel")
    print(sample["KULTURANAZ"].value_counts())
    assert set(sample["KULTURANAZ"].unique()) == set(
        k for k in KULTURY if (gdf_4326["KULTURANAZ"] == k).any()
    ), "Vzorek pro smoke test nepokrývá všechny přítomné kultury."

    print(f"\nInicializace Earth Engine (project={GEE_PROJECT})...")
    ee.Initialize(project=GEE_PROJECT)

    print("Nahrávám vzorek přes geemap.geopandas_to_ee()...")
    sample_fc = geemap.geopandas_to_ee(sample)
    n_uploaded = sample_fc.size().getInfo()
    print(f"Nahráno {n_uploaded} feature do ee.FeatureCollection (očekáváno {len(sample)})")
    assert n_uploaded == len(sample), (
        f"Počet feature v GEE ({n_uploaded}) neodpovídá velikosti vzorku ({len(sample)})."
    )

    print(f"\nNačítám {AEF_COLLECTION}, rok {SMOKE_TEST_YEAR}...")
    # POZOR: kolekce je pro daný rok složena z tisíců dlaždic (tiles), které
    # dohromady pokrývají celou Zemi. .first() bez prostorového filtru by
    # vrátil jen jednu libovolnou dlaždici, která parcely v ČR většinou vůbec
    # nepokrývá (ověřeno smoke testem - viz komentář u run_batch_exports).
    # Proto se roční obraz skládá přes .mosaic() ze všech dlaždic daného roku.
    img = (
        ee.ImageCollection(AEF_COLLECTION)
        .filter(ee.Filter.calendarRange(SMOKE_TEST_YEAR, SMOKE_TEST_YEAR, "year"))
        .mosaic()
    )

    print("Spouštím reduceRegions() SYNCHRONNĚ (.getInfo())...")
    reduced = img.reduceRegions(collection=sample_fc, reducer=ee.Reducer.mean(), scale=10)
    result = reduced.getInfo()

    features = result.get("features", [])
    assert features, "reduceRegions() nevrátil žádné feature - smoke test selhal."

    rows = [f["properties"] for f in features]
    df_smoke = pd.DataFrame(rows)

    print(f"\nVýsledek smoke testu ({len(df_smoke)} řádků):")
    display_cols = [c for c in ["ID_DPB", "KULTURANAZ", "stability_flag"] if c in df_smoke.columns]
    display_cols += [b for b in EMB_BANDS[:3]]
    print(df_smoke[display_cols].to_string())

    present_bands = [b for b in EMB_BANDS if b in df_smoke.columns]
    if len(present_bands) < len(EMB_BANDS):
        missing_bands = [b for b in EMB_BANDS if b not in present_bands]
        print(f"\nCHYBA: v odpovědi chybí {len(missing_bands)} pásem: {missing_bands}")
        raise SystemExit(
            "Smoke test SELHAL: reduceRegions() nevrátil všechna očekávaná pásma A00-A63. "
            "Nepokračuji ke kroku 8. Zkontroluj AEF_COLLECTION / EMB_BANDS v config.py."
        )

    all_missing_mask = df_smoke[present_bands].isna().all(axis=1)
    n_all_missing = int(all_missing_mask.sum())
    print(f"\nŘádků se VŠEMI pásmy A00-A63 chybějícími: {n_all_missing} / {len(df_smoke)}")

    if n_all_missing > 0:
        print("CHYBA: následující parcely mají všechna embedding pásma prázdná "
              "(pravděpodobně špatné souřadnice/reprojekce):")
        print(df_smoke.loc[all_missing_mask, display_cols].to_string())
        raise SystemExit(
            "Smoke test SELHAL: nalezeny parcely s kompletně chybějícími embedding hodnotami. "
            "Nepokračuji ke kroku 8. Zkontroluj reprojekci / souřadnice / AEF_COLLECTION."
        )

    print("\nSmoke test OK: žádný řádek nemá všechna pásma A00-A63 chybějící.")
    return df_smoke


# ---------------------------------------------------------------------------
# Krok 8: chunkovaný upload celé sady
# ---------------------------------------------------------------------------
def chunked_upload(gdf_4326):
    """Rozdělí celou sadu na chunky po CHUNK_SIZE parcelách a nahraje každý
    chunk zvlášť přes geemap.geopandas_to_ee().

    POZOR - odchylka od "naivní" verze zadání: chunky se NEmergují do jedné
    společné ee.FeatureCollection. geemap.geopandas_to_ee() vytváří klientskou
    "literal" kolekci, jejíž geometrie se vkládají přímo do těla každého
    API requestu (getInfo/reduceRegions/export). Ověřeno empiricky: sloučení
    už 3 chunků (6000 parcel) překročí limit Earth Engine API "Request
    payload size exceeds the limit: 10485760 bytes." Jediná dvě funkční
    řešení jsou (a) nahrát tabulku jako opravdový GEE asset přes Cloud
    Storage, nebo (b) exportovat po chuncích samostatně - zde je zvoleno (b),
    protože nevyžaduje žádnou další infrastrukturu (bucket/gcloud). Export
    se tedy dělá per chunk v run_batch_exports(), zde chunky jen vytváříme
    a ověřujeme jejich velikost.
    """
    print("\n" + "=" * 78)
    print(f"KROK 8: Chunkovaný upload celé sady ({len(gdf_4326)} parcel, chunk={CHUNK_SIZE})")
    print("=" * 78)

    n_chunks = math.ceil(len(gdf_4326) / CHUNK_SIZE)
    chunk_fcs = []
    n_uploaded_total = 0
    for i in range(n_chunks):
        chunk = gdf_4326.iloc[i * CHUNK_SIZE:(i + 1) * CHUNK_SIZE]
        chunk_fc = geemap.geopandas_to_ee(chunk)
        n_chunk_uploaded = chunk_fc.size().getInfo()
        assert n_chunk_uploaded == len(chunk), (
            f"Chunk {i + 1}: počet feature v GEE ({n_chunk_uploaded}) "
            f"neodpovídá velikosti chunku ({len(chunk)})."
        )
        chunk_fcs.append(chunk_fc)
        n_uploaded_total += n_chunk_uploaded
        print(f"chunk {i + 1}/{n_chunks} nahrán a ověřen ({n_chunk_uploaded} parcel)")

    print(f"\nCelkem nahráno do GEE (napříč {n_chunks} chunky): {n_uploaded_total} feature "
          f"(očekáváno {len(gdf_4326)})")
    assert n_uploaded_total == len(gdf_4326), (
        f"Součet feature v GEE ({n_uploaded_total}) neodpovídá velikosti vstupu ({len(gdf_4326)})."
    )

    return chunk_fcs


# ---------------------------------------------------------------------------
# Krok 9: dávkový export pro každý rok (per chunk, viz komentář u chunked_upload)
# ---------------------------------------------------------------------------
def run_batch_exports(chunk_fcs):
    n_chunks = len(chunk_fcs)
    print("\n" + "=" * 78)
    print(
        f"KROK 9: Dávkový export pro roky {ALL_YEARS} do Google Drive/{DRIVE_EXPORT_FOLDER} "
        f"({n_chunks} chunků/rok = {len(ALL_YEARS) * n_chunks} úloh celkem)"
    )
    print("=" * 78)

    tasks = {}
    for year in ALL_YEARS:
        # Stejně jako u smoke testu (krok 7): kolekce je pro daný rok tvořena
        # tisíci dlaždic pokrývajících celou Zemi, .first() by vzal jen jednu
        # z nich. .mosaic() složí roční obraz pokrývající celé území ČR.
        img = (
            ee.ImageCollection(AEF_COLLECTION)
            .filter(ee.Filter.calendarRange(year, year, "year"))
            .mosaic()
        )

        for i, chunk_fc in enumerate(chunk_fcs):
            chunk_no = i + 1
            reduced = img.reduceRegions(collection=chunk_fc, reducer=ee.Reducer.mean(), scale=10)

            description = f"aef_national_{year}_chunk{chunk_no:02d}"
            task = ee.batch.Export.table.toDrive(
                collection=reduced,
                description=description,
                folder=DRIVE_EXPORT_FOLDER,
                fileNamePrefix=description,
                fileFormat="CSV",
            )
            task.start()
            tasks[(year, chunk_no)] = task

            print(f"  rok {year}, chunk {chunk_no}/{n_chunks}: task.id = {task.id}, "
                  f"status = {task.status()['state']}")

    assert len(tasks) == len(ALL_YEARS) * n_chunks, "Nebyly spuštěny úlohy pro všechny roky/chunky."
    return tasks


# ---------------------------------------------------------------------------
# Krok 10: závěrečný souhrn
# ---------------------------------------------------------------------------
def print_final_summary(gdf_4326, tasks):
    print("\n" + "=" * 78)
    print("KROK 10: Závěrečný souhrn")
    print("=" * 78)

    print(f"Celkový počet nahraných parcel: {len(gdf_4326)}")

    print("\nRozpis podle kultury:")
    print(gdf_4326["KULTURANAZ"].value_counts())

    print("\nRozpis podle stability_flag:")
    print(gdf_4326["stability_flag"].value_counts())

    print(f"\nSpuštěné task ID ({len(tasks)}):")
    for (year, chunk_no), task in tasks.items():
        print(f"  {year} / chunk {chunk_no:02d}: {task.id}")

    print(
        "\nÚlohy běží na pozadí. Stav lze sledovat na "
        "https://code.earthengine.google.com/tasks\n"
        f"Po dokončení stáhni CSV soubory ze složky Google Drive "
        f"\"{DRIVE_EXPORT_FOLDER}\" ručně do:\n"
        f"  {GEE_EXPORT_DIR_HINT}/\n"
        "Pozor: export běžel per chunk (viz komentář v chunked_upload), takže pro "
        "každý rok existuje víc CSV souborů (aef_national_<rok>_chunk01.csv, "
        "..._chunk02.csv, ...) - před dalším zpracováním je nutné je pro každý "
        "rok lokálně sloučit (např. pd.concat)."
    )


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Zpracování LPIS DPB a export AEF embeddingů do Google Drive přes GEE."
    )
    parser.add_argument(
        "--full-upload",
        action="store_true",
        help=(
            "Po úspěšném smoke testu (krok 7) pokračovat i v chunkovaném uploadu "
            "celé sady a dávkovém exportu (kroky 8-10). Bez tohoto přepínače "
            "skript skončí po kroku 7."
        ),
    )
    args = parser.parse_args()

    ensure_shapefile_local()

    gdf = load_and_filter_kultury()
    gdf = compute_area_and_filter(gdf)
    gdf = add_stability_diagnostics(gdf)
    gdf = select_final_columns(gdf)

    save_local_gpkg(gdf)

    gdf_4326 = reproject_to_wgs84(gdf)

    run_smoke_test(gdf_4326)

    if not args.full_upload:
        print("\n" + "=" * 78)
        print(
            "Smoke test proběhl v pořádku. Kroky 8-10 (chunkovaný upload celé sady "
            f"({len(gdf_4326)} parcel) a dávkový export pro roky {ALL_YEARS}) se "
            "NESPOUŠTĚJÍ automaticky."
        )
        print("Pro jejich spuštění potvrď a spusť skript znovu s přepínačem --full-upload.")
        print("=" * 78)
        return

    chunk_fcs = chunked_upload(gdf_4326)
    tasks = run_batch_exports(chunk_fcs)
    print_final_summary(gdf_4326, tasks)


if __name__ == "__main__":
    main()
