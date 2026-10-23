"""
tessera/config_tessera.py

Single source of truth for TESSERA dataset identity and filesystem paths.
Every script under src/tessera/ must import paths and dataset constants from
here; no path should be hard-coded elsewhere in the TESSERA pipeline.

This mirrors (but is independent of) the AlphaEarth pipeline's conventions in
src/04_validate_szif.py (CONFIG dict, ROOT = parents[1] of the script file).
"""
from pathlib import Path

# =============================================================================
# Dataset identity
# =============================================================================
DATASET_VERSION = "v1.1"          # geotessera dataset_version, e.g. "v1.1", "v2.0"
# DATASET_VARIANT: originally "cambridge" per the initial spec, but the t00
# pilot's Step 3 coverage gate found that variant has ZERO coverage anywhere
# in Czechia (it is a small regional test run around Cambridge, UK -- see
# README.md "Known issue"). Changed to "dclimate" (the complete global v1.1
# run) on 2026-10-05 after confirming it covers all 4 pilot probe points for
# all of 2019-2024.
DATASET_VARIANT = "dclimate"
DATASET_NAME = f"{DATASET_VERSION}_{DATASET_VARIANT}"   # "v1.1_dclimate"

YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
EMB_DIM = 128

# Embedding column naming: T000 ... T127 (vs. AlphaEarth's A00 ... A63).
COLUMN_PREFIX = "T"
EMB_COLS = [f"{COLUMN_PREFIX}{i:03d}" for i in range(EMB_DIM)]

# =============================================================================
# Paths
# =============================================================================
ROOT = Path(__file__).resolve().parents[2]

# --- TESSERA-specific data ---------------------------------------------------
RAW_DIR = ROOT / "data" / "raw" / "tessera" / DATASET_NAME
PROCESSED_DIR = ROOT / "data" / "processed" / "tessera"
RESULTS_DIR = ROOT / "results" / "tessera"

# --- Shared inputs, produced by the AlphaEarth/LPIS pipeline (src/01-02*.py);
#     read-only from TESSERA scripts, never written to. ----------------------
LPIS_GPKG = ROOT / "data" / "processed" / "lpis_filtered_national.gpkg"   # EPSG:5514
SZIF_CSV = ROOT / "data" / "processed" / "szif_ground_truth_by_dpb.csv"

# =============================================================================
# Shared LPIS/SZIF column names (must match the AlphaEarth pipeline's schema)
# =============================================================================
ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
DISTRICT_COL = "OKRES_KOD"
ORCHARD_LABEL = "ovocný sad"

# Reference count for the full national parcel set (src/04_validate_szif.py
# CONFIG['expected_rows']); used only for pilot -> national extrapolation.
NATIONAL_PARCEL_COUNT = 18718
