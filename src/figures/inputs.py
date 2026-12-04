"""Input locations for the manuscript figures (read-only).

Every figure reads archived outputs of the final run ``runs/R2b_20261027``
(docs/audit/STATUS.md, row "3c": "Manuscript numbers come from R2b") plus two
raw CHMI files for station positions. Nothing here writes outside ``figures/``.

This module only defines paths and small loaders; it never imports pipeline
code (several pipeline modules have import-time side effects, CLAUDE.md).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
RUN_ID = "R2b_20261027"
RUN = REPO / "runs" / RUN_ID
RAW = REPO / "data" / "raw"
FIG_DIR = REPO / "figures"

YEARS_BASE = [2019, 2020, 2021, 2022, 2023]
YEAR_EVENT = 2024
YEARS = YEARS_BASE + [YEAR_EVENT]

# LPIS class names as stored in the data -> English labels used in the figures.
CLASSES = {"vinice": "Vineyards", "ovocný sad": "Orchards", "chmelnice": "Hop gardens"}
ORCHARD = "ovocný sad"

# Archived inputs. Keys are short names used by the figure scripts.
P: dict[str, Path] = {
    # populations and geometry
    "common_population": RUN / "data/processed/common_population.csv",
    "eligible_districts": RUN / "data/processed/common_eligible_districts.csv",
    "lpis_gpkg": RUN / "data/processed/lpis_filtered_national.gpkg",
    # CHMI
    "chmi_daily": RUN / "data/processed/chmi_daily_2019_2024.parquet",
    "chmi_meta1": RAW / "chmi/metadata/meta1.csv",
    "interp_cv": RUN / "results/06_chmi/interp_cv.csv",
    "frost_dose": RUN / "data/processed/frost_dose_parcels.csv",
    "season": RUN / "results/17_methods_facts/season_by_year_class.csv",
    # AUC tables (two-stage bootstrap, B = 2,000, seed 42)
    "aef_main": RUN / "results/13_controls_ci/MAIN_auc_two_stage.csv",
    "tes_main": RUN / "results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv",
    "aef_agg": RUN / "results/12_aggregation_test/AGG_auc.csv",
    "tes_agg": RUN / "results/tessera/t04_aggregation_test/AGG_auc.csv",
    "aef_s2": RUN / "results/13_controls_ci/MAIN_s2_paired.csv",
    "tes_s2": RUN / "results/tessera/t05_controls_ci/MAIN_s2_paired.csv",
    "aef_a1_profile": RUN / "results/13_controls_ci/A1_event_time_profile.csv",
    "tes_a1_profile": RUN / "results/tessera/t05_controls_ci/A1_event_time_profile.csv",
    "aef_a1": RUN / "results/13_controls_ci/A1_positive_control.csv",
    "tes_a1": RUN / "results/tessera/t05_controls_ci/A1_positive_control.csv",
    "district_weights": RUN / "results/15_district_influence/district_weights.csv",
    # parcel-level scores (descriptive medians only)
    "aef_scores": RUN / "results/04_validate_szif/parcel_scores.csv",
    "tes_scores": RUN / "results/tessera/t02_validate/tessera_parcel_scores.csv",
    "aef_desc": RUN / "results/04_validate_szif/descriptive_by_class.csv",
    "tes_desc": RUN / "results/tessera/t02_validate/T_year_level.csv",
}

# District (okres), region (kraj) and state boundaries for Fig. 1: RÚIAN, © ČÚZK,
# CC BY 4.0, downloaded 2026-11-25 with the user's approval into data/external/ruian/
# (provenance and checksums: data/external/ruian/PROVENANCE.md). Read with cp1250.
RUIAN = REPO / "data/external/ruian"
RUIAN_ENCODING = "cp1250"
BOUNDARIES: dict[str, Path | None] = {
    "districts": RUIAN / "1/OKRESY_P.shp",   # KOD = LPIS OKRES_KOD; KOD 9999 = Prague (pseudo-okres)
    "regions": RUIAN / "1/VUSC_P.shp",       # KOD 19 = Hlavní město Praha (Prague boundary for drawing)
    "country": RUIAN / "1/STATY_P.shp",      # Czechia outline
}
RUIAN_SHA256 = {
    "1.zip": "e4bfcaba96c9253469641bdc43fc8602c870fec3d4b2a57f0a1c17a7ac42394c",
    "1/OKRESY_P.shp": "9b00bf4f3d8236aa1cf723b735bf9638783d44c57a47add3a282583ee8ef936a",
    "1/OKRESY_P.dbf": "7cb74a0c933553ab998cc631d3d2089d03e867d89423c294f5827fa2d951444f",
    "1/VUSC_P.shp": "8e2b3e9a2bddc6687aede921a36704b9aa99c1faf236cfef99d9974627cbdccb",
    "1/VUSC_P.dbf": "55eb07ff91c9425d42c1eee0f0878a1c7a47eb459e9cbbc0bcd1c2b19cc41a0e",
    "1/STATY_P.shp": "ce701eed2b24661adfaa60f5c68391ccac92fe0a5e6f561d822ac5cb6c9284d3",
    "1/STATY_P.dbf": "4f770c04e5a61396c35c623cdc3392994009dcd96cd3af9157be77a66c427b29",
}
PRAGUE_OKRES_KOD = 9999
PRAGUE_VUSC_KOD = 19

# Checksum records written when the run was archived.
MANIFESTS = [
    (RUN / "manifest.csv", RUN),               # step outputs of R2b
    (RUN / "staged_inputs.csv", RUN),          # staged inputs (paths relative to the run dir)
    (REPO / "docs/audit/00_manifest_original.csv", REPO),  # phase-0 freeze (data/raw)
]


def read_csv(path: Path, **kw) -> pd.DataFrame:
    """pd.read_csv with round-trip float parsing, so plotted values equal the archived digits bit for bit."""
    kw.setdefault("float_precision", "round_trip")
    return pd.read_csv(path, **kw)


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    """Return the hex sha256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def recorded_sha256(path: Path) -> tuple[str | None, str | None]:
    """Look up the archived sha256 of ``path``; return (sha256, manifest name) or (None, None)."""
    try:
        key = path.resolve().relative_to(RUIAN.resolve()).as_posix()
        if key in RUIAN_SHA256:
            return RUIAN_SHA256[key], "data/external/ruian/PROVENANCE.md"
    except ValueError:
        pass
    for manifest, base in MANIFESTS:
        if not manifest.exists():
            continue
        df = read_csv(manifest, dtype=str)
        try:
            rel = path.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
        hit = df[df["path"].str.strip('"') == rel]
        if len(hit):
            return hit["sha256"].iloc[-1], manifest.relative_to(REPO).as_posix()
    return None, None


def rel(path: Path) -> str:
    """Path relative to the repository root, for tables and logs."""
    return path.resolve().relative_to(REPO.resolve()).as_posix()


def load_common() -> pd.DataFrame:
    """Common AEF/TESSERA population (in_common == True) with class, district and claim label."""
    cp = read_csv(P["common_population"])
    return cp[cp["in_common"].astype(bool)].copy()


def load_eligible() -> list[int]:
    """OKRES_KOD of the 19 eligible districts (>= 20 claimed and >= 20 unclaimed common orchards)."""
    return read_csv(P["eligible_districts"])["OKRES_KOD"].astype(int).tolist()


def qualifying_tmi_stations(year: int = YEAR_EVENT, threshold: float = 0.90) -> tuple[set[str], int]:
    """CHMI stations with daily TMI on >= 90 % of the days 1 Apr-15 May of ``year``.

    Same rule as src/06_chmi_frost_dose.py:525-534 (re-implemented here as a
    descriptive count; the result is gated against interp_cv.csv).
    """
    daily = pd.read_parquet(P["chmi_daily"], columns=["WSI", "date", "element"])
    days = pd.date_range(pd.Timestamp(year, 4, 1), pd.Timestamp(year, 5, 15), freq="D")
    sub = daily[(daily["element"] == "TMI") & (daily["date"].isin(days))]
    counts = sub.groupby("WSI", observed=True)["date"].nunique()
    return set(counts[counts >= threshold * len(days)].index.astype(str)), len(days)


def station_positions(wsi: set[str], year_min: int = 2019, year_max: int = 2024) -> pd.DataFrame:
    """One position (lat, lon) per station from meta1.csv, as src/06_chmi_frost_dose.py:222-275.

    The meta1 period with the largest overlap with [year_min, year_max] is
    kept (ties: most recent BEGIN_DATE); stations without an overlapping
    period fall back to the period closest to the window.
    """
    meta1 = read_csv(P["chmi_meta1"], low_memory=False)
    df = meta1[meta1["WSI"].astype(str).isin(wsi)].copy()
    for c in ("BEGIN_DATE", "END_DATE"):
        df[c] = pd.to_datetime(df[c].astype(str).str.replace("Z", "", regex=False), errors="coerce")
    w0, w1 = pd.Timestamp(year_min, 1, 1), pd.Timestamp(year_max, 12, 31)
    ov = df[(df["BEGIN_DATE"] <= w1) & (df["END_DATE"] >= w0)].copy()
    ov["overlap_days"] = (ov["END_DATE"].clip(upper=w1) - ov["BEGIN_DATE"].clip(lower=w0)).dt.days
    ov = ov.sort_values(["WSI", "overlap_days", "BEGIN_DATE"], ascending=[True, False, False])
    res = ov.groupby("WSI", as_index=False).first()
    missing = set(df["WSI"].astype(str)) - set(res["WSI"].astype(str))
    if missing:
        fb = df[df["WSI"].astype(str).isin(missing)].copy()
        fb["dist"] = (fb["END_DATE"] - w0).abs().where(fb["END_DATE"] < w0, (fb["BEGIN_DATE"] - w1).abs())
        res = pd.concat([res, fb.sort_values(["WSI", "dist"]).groupby("WSI", as_index=False).first()])
    out = res[["WSI", "GEOGR2", "GEOGR1"]].rename(columns={"GEOGR2": "lat", "GEOGR1": "lon"})
    return out.drop_duplicates("WSI").reset_index(drop=True)
