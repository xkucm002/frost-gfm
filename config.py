import os

# Google Cloud project for ee.Initialize(): set the environment variable FROST_GEE_PROJECT.
# Unset -> None, i.e. the default project of the local Earth Engine credentials.
GEE_PROJECT = os.environ.get("FROST_GEE_PROJECT") or None

AEF_COLLECTION = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
EMB_BANDS = [f"A{i:02d}" for i in range(64)]   # A00, A01, ..., A63

BASELINE_YEARS = [2019, 2020, 2021, 2022, 2023]
EVENT_YEAR = 2024
ALL_YEARS = BASELINE_YEARS + [EVENT_YEAR]

# ---------------------------------------------------------------------------
# Paths. FROST_ROOT = repo root (code, external inputs in data/raw);
# FROST_OUT = base of all derived outputs (data/processed, results, outputs).
# Both can be set as environment variables; the defaults reproduce the
# original repo-root-relative paths. A relative FROST_OUT is taken relative
# to FROST_ROOT.
# ---------------------------------------------------------------------------
import os
from pathlib import Path

FROST_ROOT = Path(os.environ.get("FROST_ROOT", Path(__file__).resolve().parent)).resolve()
FROST_OUT = Path(os.environ.get("FROST_OUT", FROST_ROOT))
if not FROST_OUT.is_absolute():
    FROST_OUT = FROST_ROOT / FROST_OUT

RAW_DIR = FROST_ROOT / "data" / "raw"
PROCESSED_DIR = FROST_OUT / "data" / "processed"
RESULTS_DIR = FROST_OUT / "results"
OUTPUTS_DIR = FROST_OUT / "outputs"

LPIS_SHP = RAW_DIR / "DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"
# Optional source that 01 copies the shapefile from if LPIS_SHP is missing
# (formerly a hard-coded Windows-drive path; identical by sha256, docs/audit/06_refactor_note.md D).
LPIS_SHP_SOURCE = os.environ.get("FROST_LPIS_SOURCE_SHP", "")
