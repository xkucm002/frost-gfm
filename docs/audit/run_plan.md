# Run plan — R1_20261023 (reproduction of the CURRENT code)

Purpose: rerun the pipeline as it is at the D1/D2 refactor commits (no logic change) into
`runs/R1_20261023/` and compare with `_frozen/2026-10-23/` in Phase 3a. The known Phase 1 issues
are **not** fixed in R1.
Decisions D1–D5 are in `docs/prompts/02_phase2a_3a.md`. User decisions on 2026-10-23 in this
session: (1) a second read-only EE call for M16 (done, 02_methods_facts.md M16 addendum);
(2) **t02 Step 0b may re-read 6 TESSERA tile-years over HTTP** (read-only, in memory, t02:357-445).

## 0. Environment

| Variable | Value | Note |
|---|---|---|
| `RUN_ID` | `R1_20261023` | |
| `FROST_OUT` | `runs/R1_20261023` | relative to FROST_ROOT → `<repo>/runs/R1_20261023` (config.py) |
| `FROST_ROOT` | unset | defaults to the repo root (code + `data/raw`) |
| `PYTHONDONTWRITEBYTECODE` | `1` | do not rewrite `src/**/__pycache__` (see 06_refactor_note.md C) |
| `MPLBACKEND` | `Agg` | scripts already call `matplotlib.use("Agg")` |
| `PYTHONHASHSEED` | unset (record it as unset) | same as the original runs; any set-order dependence would show up as class C |

Every command runs from the repo root as `.venv/bin/python -B ...` with `set -o pipefail` and
`| tee runs/R1_20261023/logs/<step>.log`. Code: git HEAD at run start, which must contain commit
e092ce9 or later and have a clean `src/` and `config.py` (`git status --short src config.py` empty).

## 1. Pre-flight (P0) — no writes outside the run directory

| ID | Action | Pass condition |
|---|---|---|
| P0.1 | `git rev-parse HEAD`; `git status --short` → RUN_MANIFEST.md | `src/`, `config.py` unchanged vs HEAD |
| P0.2 | versions → RUN_MANIFEST.md: python, earthengine-api, geotessera, numpy, pandas, geopandas, scikit-learn, statsmodels, exactextract (`.venv/bin/python -B -c "import importlib.metadata as m; ..."`) | recorded |
| P0.3 | AEF dataset version: **do not run 00c** (EE read outside D3). Record "not checked in R1 (D3); M16 probe reproduced 2024 CSV values to 1e-16, 02_methods_facts.md M16 addendum" | recorded |
| P0.4 | Path resolution with FROST_OUT set: `FROST_OUT=runs/R1_20261023 .venv/bin/python -B -c "import config; print(config.FROST_ROOT, config.FROST_OUT, config.RAW_DIR, config.PROCESSED_DIR, config.RESULTS_DIR)"` | FROST_OUT, PROCESSED_DIR, RESULTS_DIR under `runs/R1_20261023`; RAW_DIR = `<repo>/data/raw` |
| P0.5 | sha256 of every **input read in place** from `data/raw/` against `docs/audit/00_manifest_original.csv`: `DPB_VEREJNY_GUI_2024-12-31_epsg5514.*` (6), `szif_jarni_mrazy_2024.csv`, `gee_exports/aef_national_*_chunk*.csv` (60), `s2_exports/s2_*_chunk*.csv` (60), `gee_exports_pixel/*.csv` (26), `chmi/**` (all files under it) | all equal; any mismatch → stop |
| P0.6 | `touch runs/R1_20261023/.run_start_marker` | for the final isolation check F.1 |

## 2. Staged inputs (copied into the run directory before the run)

Copy with `cp --preserve=timestamps`, then check every copy's sha256 against
`docs/audit/00_manifest_original.csv` (the manifest path is the source path without the `_frozen/2026-10-23/`
prefix). Record each file with size and sha256 in `runs/R1_20261023/staged_inputs.csv`.

| ID | Source | Destination (under runs/R1_20261023/) | Files | Why staged (producer not rerun) |
|---|---|---|---|---|
| S1 | `_frozen/2026-10-23/data/processed/lpis_filtered_national.gpkg` | `data/processed/lpis_filtered_national.gpkg` | 1 | producer 01 writes the gpkg (01:566) but then always runs the EE smoke test (01:570; `ee.Initialize` 01:353). It cannot skip the EE part → REUSE |
| S2 | `_frozen/2026-10-23/results/11_aef_pixel_distances/task_ids.txt` | `results/11_aef_pixel_distances/task_ids.txt` | 1 | written by `11 --export/--retry-failed` (EE writes); read by `11 --parse` (11:1028) |
| S3 | `data/raw/tessera/v1.1_dclimate/parts/*.parquet` | `data/raw/tessera/v1.1_dclimate/parts/` | 3522 (587 tiles × 6 years) | t01 extraction = network download (D4); `t01 --merge-only` merges them locally |
| S4 | `data/raw/tessera/v1.1_dclimate/pixel_parts/*.parquet` | `data/raw/tessera/v1.1_dclimate/pixel_parts/` | 587 | t03 extraction = network download (D4); `t03 --merge-only` merges them locally. Note: `run_merge` may backfill a `tile_split` column into parts lacking it (t03:747); that rewrites only the **staged copies**. Re-hash S4 after step 9 and report any changed file |

D4 hash check: S3 and S4 are checked against the Phase 0 manifest (above). There are no local
geotessera tiles to hash. `GeoTesseraZarr` reads the zarr store over HTTP without a tile cache
(t00 log message, t00_pilot.py:339; `data/raw/tessera/` holds only this pipeline's own parquet products).
A geotessera hash check therefore does not apply.

## 3. Steps

Mode: RUN = execute; REUSE = output staged (§2), producer not run; SKIP = diagnostic, not run.
Runtime = expected wall time on this machine (historical times from `_frozen` run_log mtimes where
available). Max wait = stop the step and report if exceeded.

| # | Step | Mode | Exact command | Inputs (R = data/raw in place, O = run dir) | Expected outputs (under runs/R1_20261023/) | Expected runtime | Max wait |
|---|---|---|---|---|---|---|---|
| 1 | 02b SZIF labels | RUN | `.venv/bin/python -B src/02b_join_szif_ground_truth.py` | R shapefile (attributes), R SZIF csv, O gpkg (S1) | `data/processed/szif_ground_truth_by_dpb.csv`, `data/processed/lpis_filtered_national_with_szif.gpkg` | 3-10 min | 30 min |
| 2 | 04 AEF scores + pooled AUC | RUN | `.venv/bin/python -B src/04_validate_szif.py` | R gee_exports (60), O SZ | `results/04_validate_szif/*` incl. `parcel_scores.csv`, `A_auc.csv`, `A_control_pseudo_years.csv`, `C_auc_differences.csv`, `B_*`, `descriptive_by_class.csv`, `figures/*`, `run_log.txt` | 2-5 min | 20 min |
| 3 | 05 robustness | RUN | `.venv/bin/python -B src/05_robustness.py` | R gee_exports, O 04 outputs | `results/05_robustness/{R1_auc,R1_pseudo_years,R1_descriptive,R1_vs_04,R2_stratified_auc,R2_district_table}.csv`, figures, run_log | 1-5 min | 20 min |
| 4 | 06 CHMI frost dose | RUN | `.venv/bin/python -B src/06_chmi_frost_dose.py --step4` | R chmi/** (1,962 files), O gpkg | `data/processed/chmi_daily_2019_2024.parquet`, `data/processed/frost_dose_parcels.csv`, `results/06_chmi/{frost_window_diagnostics,gdd_by_year,interp_cv}.csv`, run_log | 10-30 min | 60 min |
| 5 | 07 dose-response | RUN | `.venv/bin/python -B src/07_dose_response.py` | O PS, O FD | `results/07_dose_response/{D0_collinearity_spearman,D1_coefficients,D1_model_comparison,D2_year_level,D3_label_vs_dose}.csv`, figures, run_log | 2-10 min | 30 min |
| 6 | 10 S2 scores | RUN | `.venv/bin/python -B src/10_s2_validate.py` | R s2_exports (60), O SZ, O PS, O FD | `results/10_s2/{S2_nobs_exclusion,S2_score_coverage,s2_parcel_scores,S2_auc,S2_pseudo_years,S2_dose_response,S2_ndvi_timecourse}.csv`, figures, run_log | 2-10 min | 30 min |
| 7 | t01 TESSERA merge | RUN (merge only) | `.venv/bin/python -B src/tessera/t01_extract.py --merge-only` | O parts (S3), O gpkg | `data/raw/tessera/v1.1_dclimate/tessera_{2019..2024}.parquet`, `results/tessera/t01_extract/run_log.txt` | 1-5 min | 20 min |
| 8 | t02 TESSERA scores | RUN (with network read, user-approved) | `.venv/bin/python -B src/tessera/t02_validate.py` | O tessera_{year}.parquet, O PS, O FD, O `results/10_s2/S2_auc.csv`, O gpkg; **HTTP read** of 6 tile-years from `https://data.source.coop/tessera/tessera/zarr/v1.1-dclimate` (Step 0b) | `results/tessera/t02_validate/{step0_flagged_raw,step0_transient_recheck,excluded_parcels,tessera_parcel_scores,T_auc,T_pseudo_years,T_year_level,T_dose_response,COMPARE_models}.csv`, figures, run_log | 5-20 min | 45 min |
| 9 | t03 TESSERA pixel merge | RUN (merge only) | `.venv/bin/python -B src/tessera/t03_pixel_distances.py --merge-only` | O pixel_parts (S4), O gpkg, O `excluded_parcels.csv` | `data/processed/tessera/tessera_pixel_distances.parquet`, `results/tessera/t03_pixel_distances/run_log.txt` | 3-15 min | 45 min |
| 10 | 11 AEF pixel parse | RUN (`--parse` only; EE read-only) | `.venv/bin/python -B src/11_aef_pixel_distances.py --parse` | R gee_exports_pixel (26), R gee_exports (file count only), O gpkg, O PS, O task_ids.txt (S2); **EE**: `ee.Initialize` + `ee.data.getTaskStatus` on the logged task IDs (11:1031-1035), read-only, confirmed in code: `run_parse` (11:1101 ff.) makes no other EE call | `data/processed/agg/aef_pixel_distances.parquet`, `results/11_aef_pixel_distances/zero_pixel_parcels.csv`, run_log | 3-15 min | 45 min |
| 11 | t04 TESSERA aggregation test | RUN | `.venv/bin/python -B src/tessera/t04_aggregation_test.py` | O t03 parquet, O t02 outputs, O PS, O gpkg | `results/tessera/t04_aggregation_test/*` incl. `AGG_verdict.csv`, `part_c_missing_pixel_parcels_years.csv` | 1-10 min | 30 min |
| 12 | 12 AEF aggregation test | RUN | `.venv/bin/python -B src/12_aggregation_test.py` | O aef_pixel_distances.parquet, O PS, O gpkg, O `R2_stratified_auc.csv` | `results/12_aggregation_test/{AGG_auc,AGG_pseudo_years,AGG_diff_vs_parcel_mean,AGG_contrast,AGG_verdict,AGG_descriptive}.csv`, `tau.txt`, figures, run_log | 1-5 min (orig. 35 s) | 20 min |
| 13 | t04 compare | RUN | `.venv/bin/python -B src/tessera/t04_aggregation_test.py --compare-only` | O 12 `AGG_verdict.csv`, O t04 `AGG_verdict.csv` | `results/tessera/t04_aggregation_test/COMPARE_aggregation.csv` | < 1 min | 10 min |
| 14 | 13 controls + two-stage CIs | RUN | `.venv/bin/python -B src/13_controls_ci.py` | R shapefile (PLATNYOD/KULTURAOD), O gpkg, O PS, O R2, O 10 outputs, O aef_pixel_distances.parquet | `data/processed/lpis_dates.csv`, `results/13_controls_ci/{MAIN_auc_two_stage,MAIN_contrast,MAIN_verdict,A2_stability,A1_positive_control,A1_event_time_profile}.csv`, `figures/A1_profile.png`, run_log | 2-10 min (orig. 72 s) | 30 min |
| 15 | t05 TESSERA controls + CIs | RUN | `.venv/bin/python -B src/tessera/t05_controls_ci.py` | O lpis_dates.csv, O gpkg, O t02 outputs, O t03 parquet, O 13 `A1_event_time_profile.csv` | `results/tessera/t05_controls_ci/*` | 1-5 min (orig. 46 s) | 20 min |

Total expected: about 45-150 min, with no step above 1 h. Steps longer than 10 min run in the background.

Logging of external calls:
- **EE** (step 10): append to `runs/R1_20261023/ee_calls.log` one line per call (UTC time, call,
  number of task IDs), i.e. `ee.Initialize(project=[redacted: GEE project])` and each `ee.data.getTaskStatus` batch.
  The number of batches is ceil(n_task_ids / 500) (11:1034). Copy the lines that 11 itself logs
  (A.2 block of its run_log). No other EE call is allowed. Any other EE call or an EE write → stop.
- **Network** (step 8): append to `runs/R1_20261023/network_calls.log` the store URL and the tile-years
  that t02 logs as "Affected tile-years to re-read" (t02:368-369).

## 4. Final checks (F)

| ID | Check | Pass condition |
|---|---|---|
| F.1 | `find results data/processed outputs data/raw _frozen -newer runs/R1_20261023/.run_start_marker -print` (from the repo root) | **no output**. Anything listed → report it as a write outside FROST_OUT |
| F.2 | Re-hash the inputs of P0.5 | unchanged |
| F.3 | Re-hash S1-S4 in the run dir | unchanged, except the S4 `tile_split` backfill (list files) |
| F.4 | `manifest.csv` of all outputs (path, size, sha256), `RUN_REPORT.md` | written |

## 5. Not reproduced in R1

| Step | Reason | What R1 uses instead |
|---|---|---|
| 01 LPIS filter + AEF export | always calls EE after writing the gpkg (smoke test 01:570, exports 01:583-584); the EE part cannot be skipped. EE writes are not allowed (D3) | gpkg staged (S1); AEF CSVs in `data/raw/gee_exports` (D3). The M16 probe reproduced 01's 2024 means for 3 parcels to 1e-16 |
| 1m / 9m / 11m manual Drive downloads | manual, external | files in `data/raw/` read in place (P0.5) |
| 09 S2 export | EE reads and 60 export tasks (D3) | `data/raw/s2_exports` read in place |
| 11 `--smoke`, `--export`, `--retry-failed` | EE compute and export tasks (D3) | `data/raw/gee_exports_pixel` + staged `task_ids.txt` (S2) |
| CHMU_export | HTTP download from opendata.chmi.cz (no downloads) | `data/raw/chmi/**` read in place |
| t01 extraction loop | network download of TESSERA zarr (D4) | staged parts (S3); merge is RUN |
| t03 extraction loop | network download (D4) | staged pixel parts (S4); merge is RUN |
| 00_test_connection, 00c | diagnostics with EE reads (D3) | SKIP |
| 00b, 02a | local diagnostics (no consumer) | SKIP |
| t00 pilot | diagnostic, network (D4), output consumed by nobody | SKIP |

Steps whose upstream is not reproduced (all AEF/S2/TESSERA embedding values): differences between
R1 and the original in these steps can come only from local computation, because the embedding
inputs are byte-identical. The exception is t02's Step 0b network read, which only decides the
validity filter.
