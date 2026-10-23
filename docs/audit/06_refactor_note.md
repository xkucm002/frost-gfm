# 06 — Path refactor note (Phase 2a, decisions D1 and D2)

Date 2026-10-23. Two commits:
- **2a.2 "Route all paths through config (no logic change)"** (D1): every output path, and every
  input path except the LPIS shapefile copy on `/mnt/c`, is built from `config.py`.
- **2a.3 shapefile switch** (D2): the four `/mnt/c/...` shapefile references (00b, 02a, 02b, 01
  fallback source) are replaced by `config.LPIS_SHP` (`data/raw/...`). See section D.

Acceptance check (i) (`grep -rnE "/home/<user>|/mnt/c" src config.py` returns nothing) therefore holds
from the 2a.3 commit on. After 2a.2 alone the only hits are those four shapefile lines. They were
kept for 2a.3 because D2 requires the shapefile switch to be a separate commit.

## A. New configuration (config.py)

| Name | Definition | Default (env var unset) |
|---|---|---|
| `FROST_ROOT` | env `FROST_ROOT`, else the directory of config.py | `<repo>` |
| `FROST_OUT` | env `FROST_OUT`, else `FROST_ROOT`; a relative value is taken relative to `FROST_ROOT` | `<repo>` |
| `RAW_DIR` | `FROST_ROOT/data/raw` (external inputs) | `data/raw` |
| `PROCESSED_DIR` | `FROST_OUT/data/processed` | `data/processed` |
| `RESULTS_DIR` | `FROST_OUT/results` | `results` |
| `OUTPUTS_DIR` | `FROST_OUT/outputs` | `outputs` |
| `LPIS_SHP` | `RAW_DIR/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | as 01's former `SHP_PATH_LOCAL` |

Routing choices:
- `data/raw/tessera/v1.1_dclimate/**` is **written** by t00, t01 and t03 (extraction parts, merged
  yearly parquets, pixel parts). It is therefore derived output and follows `FROST_OUT`
  (`config_tessera.RAW_DIR = FROST_OUT/data/raw/tessera/v1.1_dclimate`).
- `data/raw/gee_exports*`, `data/raw/s2_exports`, `data/raw/chmi`, the SZIF CSV and the LPIS
  shapefile are external inputs (manual Drive downloads, HTTP download, external files). They follow
  `FROST_ROOT`.
- **Writers outside FROST_OUT by design**: `src/CHMU_export.py` (default `--out` = `RAW_DIR/chmi`,
  an HTTP download into the input store) and `src/01_lpis_national_to_ee.py` `ensure_shapefile_local`
  (copies the shapefile into `RAW_DIR` only if it is missing). Neither runs in R1.

## B. Files changed and why (all changes are path handling only)

| File | Change | Why |
|---|---|---|
| `config.py` | appended the path block (section A) | single source for FROST_ROOT / FROST_OUT |
| `src/00_test_connection.py` | `sys.path.insert(0, "..")` → `Path(__file__).resolve().parents[1]` (+ `pathlib` import) | `".."` only resolved config.py when run from inside `src/` (01_inventory.md A); now resolves from the script location |
| `src/00b_test_parcel_geometry.py` | `outputs/…` (cwd-relative) → `OUTPUTS_DIR / …`; imports `sys`, `Path`, config | outputs follow FROST_OUT. Equal to the original when run from the repo root, the documented usage (01_inventory.md A) |
| `src/01_lpis_national_to_ee.py` | `SHP_PATH_LOCAL = str(LPIS_SHP)`; `GPKG_PATH`, `GEE_EXPORT_DIR_HINT` built from `PROCESSED_DIR` / `RAW_DIR` (kept as `str`) | gpkg follows FROST_OUT |
| `src/02b_join_szif_ground_truth.py` | cwd-relative `data/raw/…`, `data/processed/…` → `str(RAW_DIR/…)`, `str(PROCESSED_DIR/…)`; `os.makedirs(PROCESSED_DIR)`; imports `sys`, `Path`, config | as for 00b; values equal the originals when run from the repo root (02b docstring requires it) |
| `src/04_validate_szif.py`, `05_robustness.py`, `07_dose_response.py`, `10_s2_validate.py` | `CONFIG` paths from `RAW_DIR` / `PROCESSED_DIR` / `RESULTS_DIR`; repo root on `sys.path` for config | outputs follow FROST_OUT |
| `src/06_chmi_frost_dose.py` | `RAW_META_DIR`, `RAW_DAILY_DIR` from `config.RAW_DIR`; `PROCESSED_DIR`, `RESULTS_DIR` from config | same |
| `src/09_s2_export.py`, `11_aef_pixel_distances.py`, `12_aggregation_test.py`, `13_controls_ci.py` | path constants from config (11 also the function-local `pm_dir`) | same. 13 keeps `ROOT/src/10_s2_validate.py` (code, FROST_ROOT) |
| `src/CHMU_export.py` | default `--out` `"data/raw/chmi"` (cwd-relative) → `RAW_DIR/"chmi"` | input store follows FROST_ROOT |
| `src/common/controls.py` | repo root on `sys.path`, `from config import LPIS_SHP`; `LPIS_SHP` added to the namespace in which `get_shp_path_local` evaluates 01's `SHP_PATH_LOCAL` expression; docstring updated | 01's expression is now `str(LPIS_SHP)`; without the name the evaluation would fail |
| `src/tessera/config_tessera.py` | `ROOT = FROST_ROOT`; `RAW_DIR`, `PROCESSED_DIR`, `RESULTS_DIR`, `LPIS_GPKG`, `SZIF_CSV` from config (`import config as frost_config`) | TESSERA paths follow FROST_OUT |
| `src/tessera/t02_validate.py`, `t04_aggregation_test.py`, `t05_controls_ci.py` | `ROOT/"results"/…`, `ROOT/"data"/"processed"/…` → `frost_config.RESULTS_DIR/…`, `frost_config.PROCESSED_DIR/…` | cross-pipeline inputs follow FROST_OUT |
| `tools/verify/path_table.py` (new) | static before/after evaluation of all module-level path constants | acceptance check (iv) |

Not changed: any computation, parameter, filter, seed, threshold, output file name, or log message
text. Messages that mention paths as plain strings (e.g. 05:286, t04:746) still name the default
locations.

## C. Acceptance checks

(ii) `git diff 8188673 -- src config.py` contains only the changes listed in B. Each changed line is
an import, a `sys.path` entry, a path expression or a path docstring line.

(iii) `python -m py_compile` on config.py and all 34 tracked `src/**/*.py` files: no failure
(command: `for f in config.py $(git ls-files 'src/*.py' 'src/**/*.py'); do .venv/bin/python -m py_compile "$f" || echo FAIL $f; done`,
output: nothing but the final echo).
**Side effect, reported:** py_compile rewrote `src/__pycache__/*.pyc`, `src/common/__pycache__/*.pyc`
and `src/tessera/__pycache__/*.pyc`. Phase 1 used the original pyc files as evidence (01_inventory.md C,
script 11). They are not in git, the manifest or `_frozen/`. The originals survive in the Windows
sync copy `<windows-sync-copy>/src/**/__pycache__/` (16 files; e.g.
`11_aef_pixel_distances.cpython-314.pyc` 77274 bytes, mtime 2026-10-07 15:25:52, as cited in
01_inventory.md C). All later commands use `PYTHONDONTWRITEBYTECODE=1` / `python -B`.

(iv) Before/after table, from
`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/path_table.py --base-rev 8188673 --frost-out runs/R1_20261023`.
`<ROOT>` = `<repo>`. "original" = code at 8188673, cwd-relative values resolved
against the repo root. The /mnt/c rows are the 2a.2 state; 2a.3 changes them (section D).
Result line: **Total constants: 147; equal: 147; different: 0.**

Inline paths not held in module constants (checked by hand, command in the commit session:
`python -B -c "...controls.get_shp_path_local()..."`):

| Script | Original | Refactored, FROST_OUT unset | Equal |
|---|---|---|---|
| 00b outputs | `outputs/geometry_test_threshold.csv`, `…_buffer.csv`, `…_diagnostic_full.csv` (cwd) | `<ROOT>/outputs/…` (same names) | yes (run from repo root) |
| CHMU_export default `--out` | `data/raw/chmi` (cwd) | `<ROOT>/data/raw/chmi` | yes (run from repo root) |
| 11 `pm_dir` (A.1 file count) | `<ROOT>/data/raw/gee_exports` | `<ROOT>/data/raw/gee_exports` | yes |
| controls `get_shp_path_local()` | `<ROOT>/data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | same | yes |
| 13 source read | `<ROOT>/src/10_s2_validate.py` | unchanged code | yes |

| script | constant | original | refactored, FROST_OUT unset | equal | with FROST_OUT=runs/R1_20261023 |
|---|---|---|---|---|---|
| src/00b_test_parcel_geometry.py | `SHP_PATH` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | yes | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` |
| src/01_lpis_national_to_ee.py | `GEE_EXPORT_DIR_HINT` | `<ROOT>/data/raw/gee_exports` | `<ROOT>/data/raw/gee_exports` | yes | `<ROOT>/data/raw/gee_exports` |
| src/01_lpis_national_to_ee.py | `GPKG_PATH` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/01_lpis_national_to_ee.py | `PROJECT_ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/01_lpis_national_to_ee.py | `SHP_PATH_LOCAL` | `<ROOT>/data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | `<ROOT>/data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | yes | `<ROOT>/data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` |
| src/01_lpis_national_to_ee.py | `SHP_PATH_SOURCE` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | yes | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` |
| src/02a_diagnose_szif_crosswalk.py | `SHP_PATH` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | yes | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` |
| src/02b_join_szif_ground_truth.py | `FILTERED_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/02b_join_szif_ground_truth.py | `OUT_JOINED_GPKG` | `<ROOT>/data/processed/lpis_filtered_national_with_szif.gpkg` | `<ROOT>/data/processed/lpis_filtered_national_with_szif.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national_with_szif.gpkg` |
| src/02b_join_szif_ground_truth.py | `OUT_SZIF_BY_DPB` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/02b_join_szif_ground_truth.py | `SHP_PATH` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` | yes | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` |
| src/02b_join_szif_ground_truth.py | `SZIF_CSV` | `<ROOT>/data/raw/szif_jarni_mrazy_2024.csv` | `<ROOT>/data/raw/szif_jarni_mrazy_2024.csv` | yes | `<ROOT>/data/raw/szif_jarni_mrazy_2024.csv` |
| src/04_validate_szif.py | `CONFIG[csv_dir]` | `<ROOT>/data/raw/gee_exports` | `<ROOT>/data/raw/gee_exports` | yes | `<ROOT>/data/raw/gee_exports` |
| src/04_validate_szif.py | `CONFIG[out_dir]` | `<ROOT>/results/04_validate_szif` | `<ROOT>/results/04_validate_szif` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif` |
| src/04_validate_szif.py | `CONFIG[szif_csv]` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/04_validate_szif.py | `FIG` | `<ROOT>/results/04_validate_szif/figures` | `<ROOT>/results/04_validate_szif/figures` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/figures` |
| src/04_validate_szif.py | `OUT` | `<ROOT>/results/04_validate_szif` | `<ROOT>/results/04_validate_szif` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif` |
| src/04_validate_szif.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/05_robustness.py | `CONFIG[a_auc_csv]` | `<ROOT>/results/04_validate_szif/A_auc.csv` | `<ROOT>/results/04_validate_szif/A_auc.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/A_auc.csv` |
| src/05_robustness.py | `CONFIG[a_pseudo_csv]` | `<ROOT>/results/04_validate_szif/A_control_pseudo_years.csv` | `<ROOT>/results/04_validate_szif/A_control_pseudo_years.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/A_control_pseudo_years.csv` |
| src/05_robustness.py | `CONFIG[csv_dir]` | `<ROOT>/data/raw/gee_exports` | `<ROOT>/data/raw/gee_exports` | yes | `<ROOT>/data/raw/gee_exports` |
| src/05_robustness.py | `CONFIG[out_dir]` | `<ROOT>/results/05_robustness` | `<ROOT>/results/05_robustness` | yes | `<ROOT>/runs/R1_20261023/results/05_robustness` |
| src/05_robustness.py | `CONFIG[parcel_scores_csv]` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/05_robustness.py | `CONFIG[szif_csv]` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/05_robustness.py | `FIG` | `<ROOT>/results/05_robustness/figures` | `<ROOT>/results/05_robustness/figures` | yes | `<ROOT>/runs/R1_20261023/results/05_robustness/figures` |
| src/05_robustness.py | `OUT` | `<ROOT>/results/05_robustness` | `<ROOT>/results/05_robustness` | yes | `<ROOT>/runs/R1_20261023/results/05_robustness` |
| src/05_robustness.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/06_chmi_frost_dose.py | `DAILY_PARQUET` | `<ROOT>/data/processed/chmi_daily_2019_2024.parquet` | `<ROOT>/data/processed/chmi_daily_2019_2024.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/chmi_daily_2019_2024.parquet` |
| src/06_chmi_frost_dose.py | `FROST_DIAG_CSV` | `<ROOT>/results/06_chmi/frost_window_diagnostics.csv` | `<ROOT>/results/06_chmi/frost_window_diagnostics.csv` | yes | `<ROOT>/runs/R1_20261023/results/06_chmi/frost_window_diagnostics.csv` |
| src/06_chmi_frost_dose.py | `FROST_DOSE_CSV` | `<ROOT>/data/processed/frost_dose_parcels.csv` | `<ROOT>/data/processed/frost_dose_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/frost_dose_parcels.csv` |
| src/06_chmi_frost_dose.py | `GDD_CSV` | `<ROOT>/results/06_chmi/gdd_by_year.csv` | `<ROOT>/results/06_chmi/gdd_by_year.csv` | yes | `<ROOT>/runs/R1_20261023/results/06_chmi/gdd_by_year.csv` |
| src/06_chmi_frost_dose.py | `INTERP_CV_CSV` | `<ROOT>/results/06_chmi/interp_cv.csv` | `<ROOT>/results/06_chmi/interp_cv.csv` | yes | `<ROOT>/runs/R1_20261023/results/06_chmi/interp_cv.csv` |
| src/06_chmi_frost_dose.py | `LPIS_PATH` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/06_chmi_frost_dose.py | `PROCESSED_DIR` | `<ROOT>/data/processed` | `<ROOT>/data/processed` | yes | `<ROOT>/runs/R1_20261023/data/processed` |
| src/06_chmi_frost_dose.py | `RAW_DAILY_DIR` | `<ROOT>/data/raw/chmi/data/daily/temperature` | `<ROOT>/data/raw/chmi/data/daily/temperature` | yes | `<ROOT>/data/raw/chmi/data/daily/temperature` |
| src/06_chmi_frost_dose.py | `RAW_META_DIR` | `<ROOT>/data/raw/chmi/metadata` | `<ROOT>/data/raw/chmi/metadata` | yes | `<ROOT>/data/raw/chmi/metadata` |
| src/06_chmi_frost_dose.py | `REPO_ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/06_chmi_frost_dose.py | `RESULTS_DIR` | `<ROOT>/results/06_chmi` | `<ROOT>/results/06_chmi` | yes | `<ROOT>/runs/R1_20261023/results/06_chmi` |
| src/06_chmi_frost_dose.py | `RUN_LOG` | `<ROOT>/results/06_chmi/run_log.txt` | `<ROOT>/results/06_chmi/run_log.txt` | yes | `<ROOT>/runs/R1_20261023/results/06_chmi/run_log.txt` |
| src/07_dose_response.py | `CONFIG[frost_dose_csv]` | `<ROOT>/data/processed/frost_dose_parcels.csv` | `<ROOT>/data/processed/frost_dose_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/frost_dose_parcels.csv` |
| src/07_dose_response.py | `CONFIG[out_dir]` | `<ROOT>/results/07_dose_response` | `<ROOT>/results/07_dose_response` | yes | `<ROOT>/runs/R1_20261023/results/07_dose_response` |
| src/07_dose_response.py | `CONFIG[parcel_scores_csv]` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/07_dose_response.py | `FIG` | `<ROOT>/results/07_dose_response/figures` | `<ROOT>/results/07_dose_response/figures` | yes | `<ROOT>/runs/R1_20261023/results/07_dose_response/figures` |
| src/07_dose_response.py | `OUT` | `<ROOT>/results/07_dose_response` | `<ROOT>/results/07_dose_response` | yes | `<ROOT>/runs/R1_20261023/results/07_dose_response` |
| src/07_dose_response.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/09_s2_export.py | `GPKG_PATH` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/09_s2_export.py | `OUT` | `<ROOT>/results/09_s2` | `<ROOT>/results/09_s2` | yes | `<ROOT>/runs/R1_20261023/results/09_s2` |
| src/09_s2_export.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/10_s2_validate.py | `CONFIG[frost_dose_csv]` | `<ROOT>/data/processed/frost_dose_parcels.csv` | `<ROOT>/data/processed/frost_dose_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/frost_dose_parcels.csv` |
| src/10_s2_validate.py | `CONFIG[out_dir]` | `<ROOT>/results/10_s2` | `<ROOT>/results/10_s2` | yes | `<ROOT>/runs/R1_20261023/results/10_s2` |
| src/10_s2_validate.py | `CONFIG[parcel_scores_csv]` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/10_s2_validate.py | `CONFIG[s2_dir]` | `<ROOT>/data/raw/s2_exports` | `<ROOT>/data/raw/s2_exports` | yes | `<ROOT>/data/raw/s2_exports` |
| src/10_s2_validate.py | `CONFIG[szif_csv]` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/10_s2_validate.py | `FIG` | `<ROOT>/results/10_s2/figures` | `<ROOT>/results/10_s2/figures` | yes | `<ROOT>/runs/R1_20261023/results/10_s2/figures` |
| src/10_s2_validate.py | `OUT` | `<ROOT>/results/10_s2` | `<ROOT>/results/10_s2` | yes | `<ROOT>/runs/R1_20261023/results/10_s2` |
| src/10_s2_validate.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/11_aef_pixel_distances.py | `CSV_DIR` | `<ROOT>/data/raw/gee_exports_pixel` | `<ROOT>/data/raw/gee_exports_pixel` | yes | `<ROOT>/data/raw/gee_exports_pixel` |
| src/11_aef_pixel_distances.py | `GPKG_PATH` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/11_aef_pixel_distances.py | `OUT` | `<ROOT>/results/11_aef_pixel_distances` | `<ROOT>/results/11_aef_pixel_distances` | yes | `<ROOT>/runs/R1_20261023/results/11_aef_pixel_distances` |
| src/11_aef_pixel_distances.py | `PARCEL_SCORES_CSV` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/11_aef_pixel_distances.py | `PARQUET_OUT` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/agg/aef_pixel_distances.parquet` |
| src/11_aef_pixel_distances.py | `PROJECT_ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/11_aef_pixel_distances.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/11_aef_pixel_distances.py | `TASK_IDS_PATH` | `<ROOT>/results/11_aef_pixel_distances/task_ids.txt` | `<ROOT>/results/11_aef_pixel_distances/task_ids.txt` | yes | `<ROOT>/runs/R1_20261023/results/11_aef_pixel_distances/task_ids.txt` |
| src/12_aggregation_test.py | `FIG` | `<ROOT>/results/12_aggregation_test/figures` | `<ROOT>/results/12_aggregation_test/figures` | yes | `<ROOT>/runs/R1_20261023/results/12_aggregation_test/figures` |
| src/12_aggregation_test.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/12_aggregation_test.py | `OUT` | `<ROOT>/results/12_aggregation_test` | `<ROOT>/results/12_aggregation_test` | yes | `<ROOT>/runs/R1_20261023/results/12_aggregation_test` |
| src/12_aggregation_test.py | `PARCEL_SCORES_CSV` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/12_aggregation_test.py | `PIXEL_PARQUET` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/agg/aef_pixel_distances.parquet` |
| src/12_aggregation_test.py | `PROJECT_ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/12_aggregation_test.py | `R2_STRATIFIED_AUC_CSV` | `<ROOT>/results/05_robustness/R2_stratified_auc.csv` | `<ROOT>/results/05_robustness/R2_stratified_auc.csv` | yes | `<ROOT>/runs/R1_20261023/results/05_robustness/R2_stratified_auc.csv` |
| src/12_aggregation_test.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/13_controls_ci.py | `AEF_PIXEL_PARQUET` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | `<ROOT>/data/processed/agg/aef_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/agg/aef_pixel_distances.parquet` |
| src/13_controls_ci.py | `FIG` | `<ROOT>/results/13_controls_ci/figures` | `<ROOT>/results/13_controls_ci/figures` | yes | `<ROOT>/runs/R1_20261023/results/13_controls_ci/figures` |
| src/13_controls_ci.py | `LPIS_DATES_CSV` | `<ROOT>/data/processed/lpis_dates.csv` | `<ROOT>/data/processed/lpis_dates.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_dates.csv` |
| src/13_controls_ci.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/13_controls_ci.py | `OUT` | `<ROOT>/results/13_controls_ci` | `<ROOT>/results/13_controls_ci` | yes | `<ROOT>/runs/R1_20261023/results/13_controls_ci` |
| src/13_controls_ci.py | `PARCEL_SCORES_CSV` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/13_controls_ci.py | `R2_STRATIFIED_AUC_CSV` | `<ROOT>/results/05_robustness/R2_stratified_auc.csv` | `<ROOT>/results/05_robustness/R2_stratified_auc.csv` | yes | `<ROOT>/runs/R1_20261023/results/05_robustness/R2_stratified_auc.csv` |
| src/13_controls_ci.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/13_controls_ci.py | `S2_AUC_CSV` | `<ROOT>/results/10_s2/S2_auc.csv` | `<ROOT>/results/10_s2/S2_auc.csv` | yes | `<ROOT>/runs/R1_20261023/results/10_s2/S2_auc.csv` |
| src/13_controls_ci.py | `S2_PARCEL_SCORES_CSV` | `<ROOT>/results/10_s2/s2_parcel_scores.csv` | `<ROOT>/results/10_s2/s2_parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/10_s2/s2_parcel_scores.csv` |
| src/13_controls_ci.py | `S2_PSEUDO_CSV` | `<ROOT>/results/10_s2/S2_pseudo_years.csv` | `<ROOT>/results/10_s2/S2_pseudo_years.csv` | yes | `<ROOT>/runs/R1_20261023/results/10_s2/S2_pseudo_years.csv` |
| src/tessera/config_tessera.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/config_tessera.py | `PROCESSED_DIR` | `<ROOT>/data/processed/tessera` | `<ROOT>/data/processed/tessera` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera` |
| src/tessera/config_tessera.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/config_tessera.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/config_tessera.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/tessera/config_tessera.py | `SZIF_CSV` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/tessera/t00_pilot.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t00_pilot.py | `OUT` | `<ROOT>/results/tessera/t00_pilot` | `<ROOT>/results/tessera/t00_pilot` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t00_pilot` |
| src/tessera/t00_pilot.py | `PILOT_PARQUET` | `<ROOT>/data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` | `<ROOT>/data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` |
| src/tessera/t00_pilot.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t00_pilot.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t00_pilot.py | `SZIF_CSV` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | `<ROOT>/data/processed/szif_ground_truth_by_dpb.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/szif_ground_truth_by_dpb.csv` |
| src/tessera/t01_extract.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t01_extract.py | `OUT` | `<ROOT>/results/tessera/t01_extract` | `<ROOT>/results/tessera/t01_extract` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t01_extract` |
| src/tessera/t01_extract.py | `PARTS_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate/parts` | `<ROOT>/data/raw/tessera/v1.1_dclimate/parts` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate/parts` |
| src/tessera/t01_extract.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t01_extract.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t02_validate.py | `CONFIG[frost_dose_csv]` | `<ROOT>/data/processed/frost_dose_parcels.csv` | `<ROOT>/data/processed/frost_dose_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/frost_dose_parcels.csv` |
| src/tessera/t02_validate.py | `CONFIG[out_dir]` | `<ROOT>/results/tessera/t02_validate` | `<ROOT>/results/tessera/t02_validate` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate` |
| src/tessera/t02_validate.py | `CONFIG[parcel_scores_csv]` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/tessera/t02_validate.py | `CONFIG[s2_auc_csv]` | `<ROOT>/results/10_s2/S2_auc.csv` | `<ROOT>/results/10_s2/S2_auc.csv` | yes | `<ROOT>/runs/R1_20261023/results/10_s2/S2_auc.csv` |
| src/tessera/t02_validate.py | `CONFIG[tessera_dir]` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t02_validate.py | `FIG` | `<ROOT>/results/tessera/t02_validate/figures` | `<ROOT>/results/tessera/t02_validate/figures` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/figures` |
| src/tessera/t02_validate.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t02_validate.py | `OUT` | `<ROOT>/results/tessera/t02_validate` | `<ROOT>/results/tessera/t02_validate` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate` |
| src/tessera/t02_validate.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t02_validate.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t02_validate.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/tessera/t03_pixel_distances.py | `EXCLUDED_CSV` | `<ROOT>/results/tessera/t02_validate/excluded_parcels.csv` | `<ROOT>/results/tessera/t02_validate/excluded_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/excluded_parcels.csv` |
| src/tessera/t03_pixel_distances.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t03_pixel_distances.py | `MERGED_PATH` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera/tessera_pixel_distances.parquet` |
| src/tessera/t03_pixel_distances.py | `OUT` | `<ROOT>/results/tessera/t03_pixel_distances` | `<ROOT>/results/tessera/t03_pixel_distances` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t03_pixel_distances` |
| src/tessera/t03_pixel_distances.py | `PARTS_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate/pixel_parts` | `<ROOT>/data/raw/tessera/v1.1_dclimate/pixel_parts` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate/pixel_parts` |
| src/tessera/t03_pixel_distances.py | `PROCESSED_DIR` | `<ROOT>/data/processed/tessera` | `<ROOT>/data/processed/tessera` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera` |
| src/tessera/t03_pixel_distances.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t03_pixel_distances.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t04_aggregation_test.py | `AEF_OUT_DIR` | `<ROOT>/results/12_aggregation_test` | `<ROOT>/results/12_aggregation_test` | yes | `<ROOT>/runs/R1_20261023/results/12_aggregation_test` |
| src/tessera/t04_aggregation_test.py | `AEF_PARCEL_SCORES_CSV` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | `<ROOT>/results/04_validate_szif/parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/04_validate_szif/parcel_scores.csv` |
| src/tessera/t04_aggregation_test.py | `COMPARE_MODELS_CSV` | `<ROOT>/results/tessera/t02_validate/COMPARE_models.csv` | `<ROOT>/results/tessera/t02_validate/COMPARE_models.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/COMPARE_models.csv` |
| src/tessera/t04_aggregation_test.py | `EXCLUDED_PARCELS_CSV` | `<ROOT>/results/tessera/t02_validate/excluded_parcels.csv` | `<ROOT>/results/tessera/t02_validate/excluded_parcels.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/excluded_parcels.csv` |
| src/tessera/t04_aggregation_test.py | `FIG` | `<ROOT>/results/tessera/t04_aggregation_test/figures` | `<ROOT>/results/tessera/t04_aggregation_test/figures` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t04_aggregation_test/figures` |
| src/tessera/t04_aggregation_test.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t04_aggregation_test.py | `OUT` | `<ROOT>/results/tessera/t04_aggregation_test` | `<ROOT>/results/tessera/t04_aggregation_test` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t04_aggregation_test` |
| src/tessera/t04_aggregation_test.py | `PIXEL_PARQUET` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera/tessera_pixel_distances.parquet` |
| src/tessera/t04_aggregation_test.py | `PROCESSED_DIR` | `<ROOT>/data/processed/tessera` | `<ROOT>/data/processed/tessera` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera` |
| src/tessera/t04_aggregation_test.py | `RAW_DIR` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | `<ROOT>/data/raw/tessera/v1.1_dclimate` | yes | `<ROOT>/runs/R1_20261023/data/raw/tessera/v1.1_dclimate` |
| src/tessera/t04_aggregation_test.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t04_aggregation_test.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/tessera/t04_aggregation_test.py | `T02_DIR` | `<ROOT>/results/tessera/t02_validate` | `<ROOT>/results/tessera/t02_validate` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate` |
| src/tessera/t04_aggregation_test.py | `TESSERA_PARCEL_SCORES_CSV` | `<ROOT>/results/tessera/t02_validate/tessera_parcel_scores.csv` | `<ROOT>/results/tessera/t02_validate/tessera_parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/tessera_parcel_scores.csv` |
| src/tessera/t04_aggregation_test.py | `T_PSEUDO_YEARS_CSV` | `<ROOT>/results/tessera/t02_validate/T_pseudo_years.csv` | `<ROOT>/results/tessera/t02_validate/T_pseudo_years.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/T_pseudo_years.csv` |
| src/tessera/t05_controls_ci.py | `AEF_13_DIR` | `<ROOT>/results/13_controls_ci` | `<ROOT>/results/13_controls_ci` | yes | `<ROOT>/runs/R1_20261023/results/13_controls_ci` |
| src/tessera/t05_controls_ci.py | `COMPARE_MODELS_CSV` | `<ROOT>/results/tessera/t02_validate/COMPARE_models.csv` | `<ROOT>/results/tessera/t02_validate/COMPARE_models.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/COMPARE_models.csv` |
| src/tessera/t05_controls_ci.py | `FIG` | `<ROOT>/results/tessera/t05_controls_ci/figures` | `<ROOT>/results/tessera/t05_controls_ci/figures` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t05_controls_ci/figures` |
| src/tessera/t05_controls_ci.py | `LPIS_DATES_CSV` | `<ROOT>/data/processed/lpis_dates.csv` | `<ROOT>/data/processed/lpis_dates.csv` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_dates.csv` |
| src/tessera/t05_controls_ci.py | `LPIS_GPKG` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | `<ROOT>/data/processed/lpis_filtered_national.gpkg` | yes | `<ROOT>/runs/R1_20261023/data/processed/lpis_filtered_national.gpkg` |
| src/tessera/t05_controls_ci.py | `OUT` | `<ROOT>/results/tessera/t05_controls_ci` | `<ROOT>/results/tessera/t05_controls_ci` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t05_controls_ci` |
| src/tessera/t05_controls_ci.py | `PROCESSED_DIR` | `<ROOT>/data/processed/tessera` | `<ROOT>/data/processed/tessera` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera` |
| src/tessera/t05_controls_ci.py | `RESULTS_DIR` | `<ROOT>/results/tessera` | `<ROOT>/results/tessera` | yes | `<ROOT>/runs/R1_20261023/results/tessera` |
| src/tessera/t05_controls_ci.py | `ROOT` | `<ROOT>` | `<ROOT>` | yes | `<ROOT>` |
| src/tessera/t05_controls_ci.py | `T02_DIR` | `<ROOT>/results/tessera/t02_validate` | `<ROOT>/results/tessera/t02_validate` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate` |
| src/tessera/t05_controls_ci.py | `TESSERA_PARCEL_SCORES_CSV` | `<ROOT>/results/tessera/t02_validate/tessera_parcel_scores.csv` | `<ROOT>/results/tessera/t02_validate/tessera_parcel_scores.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/tessera_parcel_scores.csv` |
| src/tessera/t05_controls_ci.py | `TESSERA_PIXEL_PARQUET` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | `<ROOT>/data/processed/tessera/tessera_pixel_distances.parquet` | yes | `<ROOT>/runs/R1_20261023/data/processed/tessera/tessera_pixel_distances.parquet` |
| src/tessera/t05_controls_ci.py | `T_PSEUDO_YEARS_CSV` | `<ROOT>/results/tessera/t02_validate/T_pseudo_years.csv` | `<ROOT>/results/tessera/t02_validate/T_pseudo_years.csv` | yes | `<ROOT>/runs/R1_20261023/results/tessera/t02_validate/T_pseudo_years.csv` |

Total constants: 147; equal: 147; different: 0

## D. Shapefile switch (D2, commit 2a.3)

sha256 of every component, `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/DPB_VEREJNY_GUI_2024-12-31_epsg5514/`
vs `data/raw/` (command: `sha256sum DPB_VEREJNY_GUI_2024-12-31_epsg5514.*` in each directory, then `diff`;
output `IDENTICAL`):

| Component | sha256 (both locations) |
|---|---|
| .cpg | 3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824 |
| .dbf | ca33319c0c50a86e5f6921cd830de695f5d3f9040eeb38a379728240e54bba41 |
| .prj | 57aed3fc2b90a6c64e2f3b095466f07eadd71f8c687ac1b33e023e57b45e69e1 |
| .shp | 1ea74e42958bbfa2fa95651ab1587116fb571c0ff35ec7cdd8f382908e31b246 |
| .shp.xml | 3170f26acc01bee23ee86dbe817db928a8f9bd84c837d95964caa17660401630 |
| .shx | f3f26ab0fb94cee29f92cad67a4507c4f6b32ae7c01f188782f8d8857ee6e591 |

Both directories hold exactly these six files. The data/raw values also equal
`docs/audit/00_manifest_original.csv`.

Changes in commit 2a.3:
- `src/00b_test_parcel_geometry.py`, `src/02a_diagnose_szif_crosswalk.py`, `src/02b_join_szif_ground_truth.py`:
  `SHP_PATH = str(LPIS_SHP)` (02a also gets the `sys.path` / config import).
- `src/01_lpis_national_to_ee.py`: `SHP_PATH_SOURCE = LPIS_SHP_SOURCE`, with
  `config.LPIS_SHP_SOURCE = os.environ.get("FROST_LPIS_SOURCE_SHP", "")`. The source is read only
  when `data/raw/...shp` is missing (01:115-123). The local file exists, so behaviour is unchanged.
  If both were missing, the existing `FileNotFoundError` branch would fire.

After 2a.3:
- (i) `grep -rnE "/home/<user>|/mnt/c" src config.py`: no output, exit code 1.
- (iii) py_compile: all files pass.
- (iv) `path_table.py --base-rev 8188673`: `Total constants: 147; equal: 143; different: 4`. The four
  differences are exactly the D2 rows: 00b/02a/02b `SHP_PATH` (/mnt/c → `<ROOT>/data/raw/...shp`,
  identical bytes) and 01 `SHP_PATH_SOURCE` (/mnt/c → env var, empty by default).

## E. Incident during the acceptance checks (reported, repaired)

The first version of `tools/verify/path_table.py` (commit 7b49735) executed module-level
assignments of the working-tree scripts in place. In six scripts one of those assignments is
`_LOG = open(OUT / "run_log.txt", "w")` (04:64, 05:101, 07:88, 10:120, t02:147; t00 likewise).
At 2026-10-23 14:50:57-14:50:58 CEST it therefore **truncated six original run logs** in `results/`:
`04_validate_szif`, `05_robustness`, `07_dose_response`, `10_s2`, `tessera/t00_pilot`,
`tessera/t02_validate` (`run_log.txt`, all 0 bytes afterwards; found with
`find results data/processed outputs -type f -newer docs/audit/02_methods_facts.md`, which listed
these six files and no others).

Repair: each file was copied back from `_frozen/2026-10-23/` with `cp --preserve=timestamps`. sha256
equals `docs/audit/00_manifest_original.csv` for all six. Sizes and mtimes are back to the
originals (e.g. 04 8660 bytes, 2026-09-30 13:54:30; t02 40656 bytes, 2026-10-05 22:44:24). A full
re-hash of all 6464 manifest entries afterwards gave `ok=6464 bad=0 missing=0`.

Fix: the tool now evaluates temporary copies of both trees and blocks `open()`. The rerun produced
the same table with no file in the repo newer than a marker created just before it (`find ... -newer`:
no output).
