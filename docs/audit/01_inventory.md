# 01 — Inventory, lineage, staleness, red flags, pre-declaration (Phase 1)

Static audit by the pipeline-auditor, 2026-10-23. Nothing was executed or sent to Earth Engine or
the network. mtimes come from `docs/audit/00_file_timestamps_original.tsv` (abbreviated as TSV),
local time CEST. Evidence is cited as `path:line`, as `path` plus row/column, or as a quoted
read-only command. Anything without evidence is marked UNVERIFIED. Abbreviations: gpkg =
`data/processed/lpis_filtered_national.gpkg`; PS = `results/04_validate_szif/parcel_scores.csv`;
FD = `data/processed/frost_dose_parcels.csv`; SZ = `data/processed/szif_ground_truth_by_dpb.csv`.

Read-only sources used besides the repo:
- `~/.cursor-server/data/User/History/` (12 entries).
- Cursor agent transcripts in `~/.cursor/projects/home-<user>-frost-gfm/agent-transcripts/` (15 JSONL files, 2026-09-18 to 2026-10-12).
- The Cursor retrieval index (`~/.cursor-server/data/User/workspaceStorage/*/anysphere.cursor-retrieval/embeddable_files.txt`).
- The Windows sync copy `<windows-sync-copy>/`: `diff -rq` against `src/` and `results/` gives no differences, so it is identical as of its last sync (2026-10-12).
- `~/.bash_history` (NUL-stripped, grepped for `python|src/|frost`).
- `src/**/__pycache__/*.pyc` (marshal-loaded and compared with `compile()` of the current source; nothing imported or executed).

---------------------------------------------------------------------------------------------------
## A. Inventory

Common to all scripts: no random seed is used other than those listed. Paths are rooted at
`ROOT = Path(__file__).parents[1]` unless stated otherwise.

| File (mtime) | Purpose | Entry / CLI | Reads | Writes | External services | Hard-coded parameters | Seeds |
|---|---|---|---|---|---|---|---|
| `config.py` (09-16 14:53:45) | Shared constants | import only | — | — | — | `GEE_PROJECT="[redacted: GEE project]"`, `AEF_COLLECTION="GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"`, `EMB_BANDS=A00..A63`, `BASELINE_YEARS=2019-2023`, `EVENT_YEAR=2024` (config.py:1-9) | — |
| `.cursorrules` (10-05 13:24:46) | Coding-style instructions for the Cursor agent (seeds, NaN handling, type hints) | — | — | — | — | none; no paths | — |
| `src/00_test_connection.py` (09-16 14:53:52) | EE connectivity test; prints band names, versions, pixel norm | `python` (sys.path `".."`, 00:2: config resolves only if run from a dir whose parent holds config.py; bash history shows it was run as `<repo>/00_test_connection.py` before it was moved to src/) | config.py | stdout | EE read AEF 2024 at 16.8175E 48.9061N | point, scale 10 | — |
| `src/00b_test_parcel_geometry.py` (09-18 15:03:11) | Diagnostic: area-threshold vs inner-buffer retention for 4 land-use classes | `python src/00b...` from repo root (writes cwd-relative `outputs/`) | `<windows-data>/DPB_VEREJNY_GUI_2024-12-31_epsg5514/.../DPB...shp` (00b:18) | `outputs/geometry_test_threshold.csv`, `outputs/geometry_test_buffer.csv`, `outputs/geometry_diagnostic_full.csv` (00b:148-152) | none | thresholds 100-10000 m², buffers −5/−10/−15 m (00b:80, 107) | — |
| `src/00c_check_dataset_version.py` (09-30 11:35:56) | Prints AEF DATASET_VERSION/MODEL_VERSION per year | `python` | — | stdout only | EE read; project hard-coded `"[redacted: GEE project]"` (00c:3) | years 2019-2024 | — |
| `src/01_lpis_national_to_ee.py` (09-30 09:45:50) | Filter LPIS to 3 classes and ≥ 1000 m²; save gpkg; EE smoke test; chunked upload; AEF parcel-mean export | `--full-upload` (01:553-561); without it the script stops after the smoke test | `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp`, copied from `/mnt/c/...` if missing (01:65-72, 110-143); config.py | gpkg in EPSG:5514 (01:74, 298-308); Drive `frost_gfm_2026_exports/aef_national_{year}_chunk{NN}.csv` (01:495-503) | EE read AEF; literal FCs via geemap (no asset); 60 `Export.table.toDrive` tasks | `KULTURY` (01:77), `MIN_AREA_M2=1000` (79), `STABLE_CUTOFF=2019-01-01` (81), `CHUNK_SIZE=2000` (100), `DRIVE_EXPORT_FOLDER` (102), scale 10 (493) | `RANDOM_SEED=42`, smoke sample only (104, 341) |
| `src/02a_diagnose_szif_crosswalk.py` (09-30 10:13:13) | Gate: test that the SZIF (čtverec, DPB kód) pair matches LPIS CTVEREC + NKOD/ZKOD | `python` | `/mnt/c/.../DPB...shp` (02a:10) | stdout | none | two known čtverec examples (02a:13-18) | — |
| `src/02b_join_szif_ground_truth.py` (09-30 11:21:00) | Link SZIF claims to ID_DPB via `CTVEREC|ZKOD_DPB.rstrip("/")`; aggregate per ID_DPB; join to the study set | `python src/02b...` **from repo root** (cwd-relative paths, 02b:27-33) | `data/raw/szif_jarni_mrazy_2024.csv` (str dtype for keys, 02b:42); `/mnt/c/.../DPB...shp` (02b:26); gpkg | SZ (02b:30, 98); `data/processed/lpis_filtered_national_with_szif.gpkg` (02b:31, 116) | none | — | — |
| `src/04_validate_szif.py` (**10-23 13:29:45**; content unchanged since at least 10-05, see C) | AEF parcel scores (loo_d, d_raw, z_parcel, d_excess, d_mahal); pooled AUC with district block bootstrap; pseudo-years; paired differences; mixed model; descriptives | `python` (no CLI); opens and truncates `run_log.txt` at import (04:62) | `data/raw/gee_exports/aef_national_{year}_chunk*.csv` (04:32, 40), SZ (04:33) | `results/04_validate_szif/{run_log.txt, parcel_scores.csv, A_auc.csv, A_control_pseudo_years.csv, C_auc_differences.csv, B_mixed_model.txt, B_coefficients.csv, descriptive_by_class.csv, figures/*.png}` | none | `expected_rows=18718`, class counts, `expected_labelled=2221` (04:47-49), `attr_year=2019` (38), `n_boot=2000`, `seed=42`, `n_chunks=10` | `default_rng(42)` (04:193) |
| `src/05_robustness.py` (09-30 14:46:29) | R1: 4-year baseline without 2021; R2: district-stratified vs pooled AUC | `python`; truncates `run_log.txt` at import (05:99) | gee_exports CSVs; PS; `A_auc.csv`; `A_control_pseudo_years.csv` (05:65-69). `szif_csv` is configured but never read (05:66) | `results/05_robustness/{R1_auc, R1_pseudo_years, R1_descriptive, R1_vs_04, R2_stratified_auc, R2_district_table}.csv`, figures, run_log | none | `B4=[2019,2020,2022,2023]`, `min_class_n_eligible=20`, n_boot, seed (05:72, 85-88) | `default_rng(42)` (05:227) |
| `src/06_chmi_frost_dose.py` (10-05 12:34:19) | Parse CHMI station data; frost-window and GDD diagnostics; with `--step4`, elevation regression + IDW to parcel centroids, LOSO CV | `--step4`, `--window-start MM-DD`, `--window-end MM-DD` (06:1000-1008) | `data/raw/chmi/metadata/meta1-4.csv`, `data/raw/chmi/data/daily/temperature/dly-*-{TMI,TMInoc,TPM,T}.csv`, gpkg (06:46-50) | `data/processed/chmi_daily_2019_2024.parquet`, FD, `results/06_chmi/{frost_window_diagnostics, gdd_by_year, interp_cv}.csv`, run_log (06:52-57) | none | `QUALITY_EXCLUDE={2,4}` (71), windows 04-01..05-15 (73-74), event 04-17..04-27 (101-102), GDD base 5 °C, end 04-15 (Step 3) / 04-16 (Step 4) (79-80, 104), completeness 0.90 (82), IDW k=8, p=2 (84-85), min 5 stations/day (744) | — |
| `src/07_dose_response.py` (10-05 12:53:40) | D1 mixed models per class × year; D2 year-level descriptives; D3 label vs dose AUCs | `python`; truncates run_log at import (07:86) | PS, FD (07:62-63) | `results/07_dose_response/{D0_collinearity_spearman, D1_coefficients, D1_model_comparison, D2_year_level, D3_label_vs_dose}.csv`, figures, run_log | none | n_boot 2000, seed 42, min 20 (07:73-75) | `default_rng(42)` (07:128) |
| `src/09_s2_export.py` (10-05 13:58:14) | S2 NDVI/CIre median composites and NOBS per window × year; EE export | `--full-export` (09:457-466) | gpkg; config.py | `results/09_s2/{run_log.txt, smoke_test_2024.csv, task_ids.txt}`; Drive `frost_gfm_2026_s2/s2_{year}_chunk{NN}.csv` | EE read `COPERNICUS/S2_SR_HARMONIZED`, `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`; 60 export tasks | `CLEAR_THRESHOLD=0.60` (74), windows (84-89), bbox (81), chunk 2000, scale 10, tileScale 4 | smoke sample seed 42 (65, 300) |
| `src/10_s2_validate.py` (10-05 14:47:55) | S2 lvl/did scores, pseudo-years, stratified + pooled AUC vs AEF on the same population, dose-response | `python`; truncates run_log at import (10:118) | `data/raw/s2_exports/s2_{year}_chunk*.csv`, SZ, PS, FD (10:76-79) | `results/10_s2/{S2_nobs_exclusion, S2_score_coverage, s2_parcel_scores, S2_auc, S2_pseudo_years, S2_dose_response, S2_ndvi_timecourse}.csv`, figures, run_log | none | `min_nobs=2`, `min_valid_baseline=3`, min 20, n_boot 2000, seed 42 (10:95-102) | `default_rng(42)` (10:160) |
| `src/11_aef_pixel_distances.py` (10-09 13:54:08) | Per-pixel AEF cosine distances in EE; export of pixel lists; parse to long parquet with `edge_dist_m` | exactly one of `--smoke` / `--export` / `--retry-failed` / `--parse`; `--chunk-size`, `--sub-chunk-size`, `--min-sub-chunk-size`, `--retry-tilescale` (11:1353-1379); run_log in append mode | gpkg; PS (smoke step (d) and parse A.3); `data/raw/gee_exports_pixel/aef_pixel_national_chunk*.csv`; `data/raw/gee_exports/aef_national_*` (file count check only, 11:1006-1022); `task_ids.txt` | Drive `frost_gfm_2026_pixel_exports`; `results/11_aef_pixel_distances/{run_log.txt, task_ids.txt, zero_pixel_parcels.csv}`; `data/processed/agg/aef_pixel_distances.parquet` (11:112-116) | EE read AEF; 19 export tasks plus 9 retry tasks; `ee.data.getTaskStatus` in `--retry-failed` **and `--parse`** (11:1029-1035) | `CZECHIA_BBOX` (120), `CHUNK_SIZE=1000` (122), `REDUCE_CRS="EPSG:32633"`, scale 10, tileScale 4 (166-168), retry 250/25/8 (135-137), micro-units 1e6 (335) | smoke sample and EE `.sample` seed 42 (157, 348, 377) |
| `src/12_aggregation_test.py` (10-09 13:20:44) | AEF "aggregation test": pixel aggregates (pmean/pmed/p90/exc × V0/V1), z, two-stage stratified AUC, contrast, verdict under the decision rule | `python`; run_log append | `aef_pixel_distances.parquet`, PS, gpkg, `results/05_robustness/R2_stratified_auc.csv` (12:116-119) | `results/12_aggregation_test/{AGG_auc, AGG_pseudo_years, AGG_diff_vs_parcel_mean, AGG_contrast, AGG_verdict, AGG_descriptive}.csv`, `tau.txt`, figures, run_log | none | `DECISION_RULE` (12:126-136), min 20, n_boot 2000, seed 42 (106-108) | via agg_eval |
| `src/13_controls_ci.py` (10-12 11:49:43) | Main two-stage CIs and verdict (AEF + S2), A2 stability split, A1 positive control | `python`; run_log opened "w" inside main (13:649) | gpkg; raw shapefile `data/raw/DPB...shp` (via `controls.get_shp_path_local`, which parses the source text of 01); PS; R2; `results/10_s2/{s2_parcel_scores, S2_auc, S2_pseudo_years}.csv`; `aef_pixel_distances.parquet`; source text of `src/10_s2_validate.py` (13:390) | `data/processed/lpis_dates.csv` (13:106); `results/13_controls_ci/{MAIN_auc_two_stage, MAIN_contrast, MAIN_verdict, A2_stability, A1_positive_control, A1_event_time_profile}.csv`, `figures/A1_profile.png`, run_log | none | rule strings (13:131-155), A1 min 10 per stratum, 5 strata, levels, k −2..2 (99-103) | via agg_eval |
| `src/CHMU_export.py` (09-30 15:12:31) | Mirrors CHMI open-data directory listings (docstring calls it `stahni_chmi.py`) | `--preset frost`, `--with-monthly`, `--tenmin-month`, `--out`, `--include`, `--exclude`, `--workers`, `--dry-run`, `--tree`, `--depth`, or a positional `url` | https://opendata.chmi.cz/meteorology/climate/historical_csv/ | `data/raw/chmi/**` (cwd-relative default) | **HTTP download** (requests, 4 retries) | regexes for meta and daily TMI/TMInoc/TPM/T | — |
| `src/common/__init__.py` (10-05 14:27:29) | package docstring | — | — | — | — | — | — |
| `src/common/embed_eval.py` (10-05 22:36:21) | cosine_distance, make_weights, weighted_auc, auc_point, ci95 (verbatim copies from 04), stratified_auc | import | — | — | — | min 20, n_boot 2000, seed 42 defaults | `default_rng(seed)` (32) |
| `src/common/agg_eval.py` (10-09 13:04:52) | aggregate, tau, z_score, two-stage bootstrap, stratified_diff, contrast_vs_pseudo, unit checks | import | — | — | — | `MIN_PX_PER_PARCEL_VARIANT=5`, `EDGE_DIST_MIN_M=10.0` (77-78) | stage-2 `default_rng([seed, code, 0/1])` (330-331); synthetic `default_rng(seed)` (605) |
| `src/common/controls.py` (10-12 11:49:50) | LPIS dates and stability groups, A1 pool and stratification, S2 constructed z, A2 helper | import | raw shapefile (ID_DPB, PLATNYOD, KULTURAOD), gpkg, `lpis_dates.csv` (t05 path) | `lpis_dates.csv` (when called by 13) | — | `STABLE_CUTOFF=2019-01-01` (51) | via agg_eval |
| `src/tessera/__init__.py` (10-05 14:27:53) | package docstring | — | — | — | — | — | — |
| `src/tessera/config_tessera.py` (10-05 14:37:58) | TESSERA identity and paths | import | — | — | — | `v1.1`/`dclimate`, 128 dims, years 2019-2024, `NATIONAL_PARCEL_COUNT=18718` (16-58) | — |
| `src/tessera/extract_lib.py` (10-05 15:13:58) | Tile grouping; read_region + exactextract coverage-weighted means | import | — | — | (via caller) zarr store | `PARCEL_BUFFER_M=20` (43) | — |
| `src/tessera/t00_pilot.py` (10-05 15:14:58) | Pilot: variant probes; district 3704 extraction for 2023-2024; sanity checks | `python`; truncates run_log at import (t00:91) | gpkg, SZ | `results/tessera/t00_pilot/{run_log.txt, coverage_probe.csv, tile_year_timing.csv}`, `data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` (t00:83-86) | geotessera zarr (v1.1 cambridge/dclimate, v2.0) | district 3704 | — |
| `src/tessera/t01_extract.py` (10-05 15:15:53) | National resumable TESSERA extraction; merge and validation | `--years`, `--max-tiles`, `--merge-only`; run_log append at import (t01:103) | gpkg | `data/raw/tessera/v1.1_dclimate/parts/{year}_{tile}.parquet`, `.../tessera_{year}.parquet`, run_log | geotessera zarr | 4 retries, 2 s backoff | — |
| `src/tessera/t02_validate.py` (10-05 22:43:30) | TESSERA validity filter; cosine and Euclidean scores; d_mahal; AUCs; dose-response; 3-way comparison | `python`; truncates run_log at import (t02:146) | `tessera_{year}.parquet`, PS, FD, `results/10_s2/S2_auc.csv`, gpkg (t02:115-120, 300) | `results/tessera/t02_validate/{step0_flagged_raw, step0_transient_recheck, excluded_parcels, tessera_parcel_scores, T_auc, T_pseudo_years, T_year_level, T_dose_response, COMPARE_models}.csv`, figures, run_log | geotessera (Step 0b in-memory re-read) | validity 0.5 × median (463), min 20, n_boot 2000, seed 42 | via embed_eval |
| `src/tessera/t03_pixel_distances.py` (10-07 14:13:08) | Per-pixel TESSERA cosine distances on the native UTM grid; exactextract pixel lists | `--max-tiles`, `--pilot-largest`, `--merge-only` | gpkg; `results/tessera/t02_validate/excluded_parcels.csv` (t03:102) | `data/raw/tessera/v1.1_dclimate/pixel_parts/{tile}.parquet`, `data/processed/tessera/tessera_pixel_distances.parquet`, run_log (t03:99-101) | geotessera zarr | `COVERAGE_MIN=0.5` (113), `MAX_PIXELS_PER_WINDOW=1e6` (108), `MAX_SPLIT_DEPTH=10`, `EXPECTED_N_EXCLUDED=85` (103) | — |
| `src/tessera/t04_aggregation_test.py` (10-09 13:17:16) | TESSERA counterpart of 12, plus Part C and COMPARE | `--compare-only`; run_log append (t04:748) | t03 parquet; t02 `tessera_parcel_scores.csv`, `excluded_parcels.csv`, `COMPARE_models.csv`, `T_pseudo_years.csv`; PS; gpkg; `results/12_aggregation_test/AGG_verdict.csv` (if present) | `results/tessera/t04_aggregation_test/*` incl. `part_c_missing_pixel_parcels_years.csv`, `COMPARE_aggregation.csv` | none | `DECISION_RULE` (t04:117) | via agg_eval |
| `src/tessera/t05_controls_ci.py` (10-12 11:51:07) | TESSERA counterpart of 13 | `python`; run_log "w" inside main (t05:532) | `lpis_dates.csv`, gpkg, t02 outputs, t03 parquet, `results/13_controls_ci/A1_event_time_profile.csv` (t05:77-83, 520) | `results/tessera/t05_controls_ci/*` | none | as 13 | via agg_eval |

Role of `config.py`: it is imported only by 00_test_connection, 01, 09, 11 and 12 (12 uses only
`ALL_YEARS`). Scripts 04, 05, 06, 07, 10 and 13 hard-code their own year lists, paths and
parameters in local `CONFIG` dicts or constants, and the TESSERA scripts use `config_tessera.py`.
`config.py` is therefore **not** a single source of truth. The previous version of config.py
(Cursor History `-41472905/6zkT.py`, 09-16 14:44:57) had `AEF_COLLECTION =
"GOOGLE/SATELLITE_EMBEDDING_V1_ANNUAL"` and `embedding_{i}` band names; the current version
replaced both on 09-16 14:53:45.

---------------------------------------------------------------------------------------------------
## B. Lineage and order

### B.1 Producer → file → consumers

| File | Producer | Consumers |
|---|---|---|
| `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.*` | external (copied by 01 from /mnt/c) | 01; 13/controls (dates). 00b, 02a and 02b read the **/mnt/c copy**, which has the same size and mtime (`ls -la --time-style=full-iso` on both: 965491436 / 832713888 bytes, 2026-09-18 14:18:48) |
| `data/raw/szif_jarni_mrazy_2024.csv` | external | 02b |
| gpkg | 01 | 02b, 06, 09, 11, 12, 13, t00, t01, t02, t03, t04, t05, controls |
| `data/raw/gee_exports/aef_national_*` (60) | 01 (EE) + manual download | 04, 05 (11 counts the files only) |
| SZ | 02b | 04, 10, t00 |
| `lpis_filtered_national_with_szif.gpkg` | 02b | **none** |
| PS | 04 | 05, 07, 10, 11 (smoke, parse), 12, 13, t02, t04 |
| `results/04_validate_szif/A_auc.csv`, `A_control_pseudo_years.csv` | 04 | 05 |
| `results/05_robustness/R2_stratified_auc.csv` | 05 | 12, 13 (reproduction gates) |
| `data/raw/chmi/**` | CHMU_export (HTTP) | 06 |
| FD | 06 | 07, 10, t02 |
| `chmi_daily_2019_2024.parquet` | 06 | **none** (06 keeps the table in memory) |
| `data/raw/s2_exports/s2_*` (60) | 09 (EE) + manual download | 10 |
| `results/10_s2/s2_parcel_scores.csv`, `S2_pseudo_years.csv` | 10 | 13 |
| `results/10_s2/S2_auc.csv` | 10 | t02, 13 |
| `data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet` | t01 | t02 |
| `pilot_okres3704.parquet` | t00 | **none** |
| `results/tessera/t02_validate/excluded_parcels.csv` | t02 | t03, t04 |
| `tessera_parcel_scores.csv`, `COMPARE_models.csv`, `T_pseudo_years.csv` | t02 | t04, t05 |
| `data/raw/gee_exports_pixel/*` (26) | 11 (EE) + manual download | 11 --parse |
| `aef_pixel_distances.parquet` | 11 --parse | 12, 13 |
| `tessera_pixel_distances.parquet` | t03 | t04, t05 |
| `results/12_aggregation_test/AGG_verdict.csv` | 12 | t04 (`--compare-only`) |
| `data/processed/lpis_dates.csv` | 13 | t05 |
| `results/13_controls_ci/A1_event_time_profile.csv` | 13 | t05 (figure) |

### B.2 Execution order

Required order: 01 → (manual) → 02b → 04 → 05 → [CHMU_export → 06 → 07] → 09 → (manual) → 10 →
t01 → t02 → t03 → 11 smoke/export/retry → (manual) → 11 parse → t04 → 12 → t04 --compare-only → 13
→ t05. Diagnostics (00, 00b, 00c, 02a, t00) can run at any point after their inputs exist. The
graph is acyclic. Ambiguous pairs with no data dependency: {04, 05} vs {CHMU_export, 06, 07};
{09, 10} vs {t00, t01} (but 10 must precede t02); t03 vs 11; t04 vs 12.

Historical order from the TSV mtimes: 00b (09-18) → 01 (09-30 09:46) → 02b (11:21) → 00c (11:35)
→ AEF CSV download (11:40) → 04 (13:54) → 05 (14:46) → CHMU download (15:13-15:52) → 06 (10-05
12:36) → 07 (12:54) → 09 (13:59 smoke, 14:14 export) → 10 (14:48) → t01 (15:16-19:24, alongside
t00 15:18-15:23) → t02 (22:44) → 11 smoke (10-07 13:21, results/11_aef_pixel_distances/run_log.txt:3)
→ 11 export (13:36) → t03 (14:13-18:02) → 11 retry (15:26) → 11 parse attempt (10-09 13:05) → t04
(13:17) → 11 parse (13:54) → 12 (13:55) → t04 compare (13:55:39) → 13 (10-12 11:51) → t05 (11:53).

### B.3 External inputs
LPIS shapefile; SZIF CSV; CHMI open data (via CHMU_export); EE collections (AEF, S2 SR Harmonized,
Cloud Score+); three manual Drive downloads; TESSERA zarr `v1.1-dclimate`. See docs/PIPELINE.md.

### B.4 Orphans, dead ends, diagnostics
- **No producing script in the repo**, for each entry with evidence:
  - `results/tessera/t01_extract/nohup.log`: redirect target in `~/.bash_history` (NUL-stripped) lines 32 and 80: `nohup python src/tessera/t01_extract.py > results/tessera/t01_extract/nohup.log 2>&1 &`.
  - `results/tessera/t03_pixel_distances/nohup_full_run.out`, `results/11_aef_pixel_distances/nohup_retry_failed.out`, `results/13_controls_ci/nohup.stdout`, `results/tessera/t05_controls_ci/nohup.stdout`: presumably also shell redirects; their commands are not in bash history (UNVERIFIED). 13/t05 nohup.stdout have the same size as their run_log.txt (24140 and 18480 bytes, TSV).
  - `data/raw/gee_exports/frost_gfm_2026_pixel_exports/*.csv` (26): a second copy of `data/raw/gee_exports_pixel/*`, identical by sha256 for all 26 files (manifest `docs/audit/00_manifest_original.csv`). No script reads it.
  - `*:Zone.Identifier` files: Windows download markers (17+1+8 in the pixel copy, 60 S2, 1 S2 zip); no script reads them.
- **Written but never read by any script**: `lpis_filtered_national_with_szif.gpkg` (02b), `chmi_daily_2019_2024.parquet` (06), `pilot_okres3704.parquet` (t00), `results/09_s2/smoke_test_2024.csv`, `zero_pixel_parcels.csv`, `part_c_missing_pixel_parcels_years.csv`.
- **Outputs used only as article tables/figures (no downstream script)**: all of 07; 05 R1_*; 04 B_*, C_*, descriptive; 10 S2_dose_response and S2_ndvi_timecourse; t02 T_dose_response and T_year_level; 12 everything except AGG_verdict; 13 everything except A1_event_time_profile and lpis_dates; all of t05; 06 interp_cv, frost_window_diagnostics, gdd_by_year.
- **Diagnostics**: 00_test_connection, 00b, 00c, 02a, t00, `11 --smoke`, `t03 --max-tiles/--pilot-largest`.

### B.5 Steps 03 and 08
**No trace found; what they were cannot be determined.** Searched:
- (a) `grep -rnE "\b0?3_|\b08_|step ?0?[38]\b" src config.py .cursorrules`: the only hits are unrelated ("step 3", window "03-15", "08-15", the t03 filename).
- (b) `src/**/__pycache__/*.pyc` names and `strings`: only 06, 07, 11, 13 and the common/tessera modules.
- (c) Directory and file names in `results/`, `data/processed/`, `outputs/` (TSV): none contains 03 or 08.
- (d) Cursor History: entries only for config.py, .cursorrules, 00, 00b, 00c, 02a, 02b, 04, CHMU_export and two SENTINEL notes.
- (e) All 15 agent transcripts: no `03_`/`08_` script name. The scripts they mention are 00, 00b, 01, 02a, 04-07, 09-13, CHMU_export, common/*, tessera/*.
- (f) Cursor retrieval index of 2026-09-30T14:47:17 (`workspaceStorage/e5cfb12316ba02fcb796b659b4ecb117-1/anysphere.cursor-retrieval/embeddable_files.txt`): it lists 00, 00b, 00c, 01, 02a, 02b, 04 and 05, and **no 03**.
- (g) Windows sync copy `src/`: identical to the repo.
- (h) `~/.bash_history`: no 03/08 invocation.

The only numbering remark in the repo is src/tessera/README.md:3 ("`01_*` .. `09_*`"). A plausible
but UNVERIFIED reading: 03 is the unscripted manual AEF Drive download / merge that 01's final
message describes (01:533-543) and 08 is the gap before the S2 block. There is no evidence for
either.

---------------------------------------------------------------------------------------------------
## C. Staleness (make-style, TSV mtimes)

Computed with a read-only script (`<claude-session-tmp>/scratchpad/stale.py`).
It compares, for each step, the oldest output with the newest code dependency (script plus imported
modules) and with the newest input.

| Step | Oldest output | Newest code dep | Newest input | Verdict |
|---|---|---|---|---|
| 00b | 09-18 15:05:55 | 09-18 15:03:11 | — | OK |
| 01 | gpkg 09-30 09:46:15 | 09-30 09:45:50 | shp 09-18 14:18:48 | OK |
| 02b | 09-30 11:21:29 | 09-30 11:21:00 | szif raw 10:35:46 | OK |
| **04** | **09-30 13:54:26** | **src/04_validate_szif.py 10-23 13:29:45** | 09-30 11:40:00 | **Output older than its script (mtime).** Content is unchanged: (i) all 10 Cursor History snapshots of 04 (10-05 11:53 to 10-23 13:29, source "Undo Create Diff") have the same sha256 as the current file, `9b456e43…266f1`. (ii) The 09-30 13:51 transcript `be8e7263` contains the Write of 04 plus a one-line `LOADER_INFO` patch (message 5); `difflib` of the written version against the current file shows only that patch, applied in message 5 before the re-run in message 6. The complete 151-line run_log, through DONE, implies the patched version ran: the unpatched one fails at the `meta.attrs[...]` lookup after the merge at 04:299, which the transcript reports as a bug (message 5). (iii) The 10-12 sync copy has the same content. The 10-23 13:29:45 mtime coincides with the Cursor session opened today (`~/.cursor/projects/.../terminals`, mcps 13:29). Content-identical, mtime-stale. |
| 05 | 09-30 14:46:38 | 14:46:29 | 04 outputs 13:54:28 | OK |
| 06 | 10-05 12:36:04 | 12:34:19 | chmi 09-30 15:52 | OK |
| 07 | 12:54:39 | 12:53:40 | FD 12:36:15 | OK |
| **09** | `s2_2019_chunk01.csv` 10-05 05:02:36 | 13:58:14 | gpkg | Apparent only. The downloaded Drive files carry **US-Pacific timestamps (−9 h)**: the zip is named `...-20261005T122712Z-...` (12:27 UTC = 14:27 CEST) and the files span 05:02-05:22, i.e. 14:02-14:22 CEST, after the 13:58 code. The same −9 h offset applies to `data/raw/gee_exports_pixel/*`: 04:37-06:27 vs export tasks logged 13:36:53 and 15:26:19 CEST (task_ids.txt:2, 23). Not stale. |
| 10 | 14:48:00 | 14:47:55 | FD | OK |
| t00, t01, t02 | after code | | | OK (t01 parts 15:16:39 to 19:24:23 > code 15:15:53) |
| t03 | 10-07 14:13:28 | 14:13:08 | t02 excl 10-05 | OK. pyc of 13:41:55 differs from current source in `process_tile_group` and others, but every `pixel_parts/*` mtime is ≥ 14:13:28, i.e. after the last edit. |
| **11** | `task_ids.txt`, `nohup_retry_failed.out` 10-07 15:27:56; pixel CSVs (exported 10-07) | 10-09 13:54:08 | | **Export-side artefacts come from an earlier version.** The cached bytecode `src/__pycache__/11_aef_pixel_distances.cpython-314.pyc` (10-07 15:25:52, just before the 15:26 retry) was marshal-loaded and compared function by function with `compile()` of the current source. All export-side functions (`build_year_image`, `cosine_distance_image`, `build_distance_stack`, `run_export`, `run_retry_failed`, …) are **bytecode-identical**; only `run_parse` changed, and `verify_pixel_csv_inputs` and `_parse_task_ids_file` were added. The parquet (13:54:46) is newer than the code. The version that ran the first export at 13:36 is UNVERIFIED. |
| 12, t04, t04c, 13, t05 | after code and inputs | | | OK |

Other pyc checks (same method): 13, t02, t01, t05, extract_lib, agg_eval, controls and embed_eval
are bytecode-identical to their current sources. 07's pyc (12:51:36) predates edits at 12:53:40,
but the outputs (12:54) come after them.

---------------------------------------------------------------------------------------------------
## E. Red flags

Severity is the impact on the article's conclusions: H = high, M = medium, L = low.

1. **H — Decision rule not pre-declared for the main test**, and the draft misstates its conditions. See F and M04/M19 in 02_methods_facts.md. Code: conditions (ii) and (iii) use two-stage CI lower bounds (src/13_controls_ci.py:311-313). Draft C21 states them without "lower bound".
2. **M/H — Asymmetric centroids between event and pseudo-years.** `loo_d_Y` uses 4-year centroids; `d_raw` and pixel `d2024` use 5-year centroids (04:330-349; 11:305-319; t03:434-441). S2 pseudo-years use 4-year baselines and the event uses 5 (10_s2_validate.py:412-418). This biases z_parcel and d_excess, which the code calls "conservative" (04:330-332). It also enters condition (ii), because the contrast compares AUCs of scores with different noise levels; the direction and size of that effect are UNVERIFIED.
3. **M — Positive-control definition.**
   - change_year 2019 is included (714 of 4,435 positives; results/13_controls_ci/run_log.txt:206-212). The draft says 2020-2024.
   - The coded fallback level `(Y, KULTURANAZ)` (13:101) differs from the verbatim rule's `(Y, OKRES_KOD)` (13:150-151). Not triggered.
   - Each negative appears in six year-strata (n_neg 37,200 = 6 × 6,200, run_log.txt:227), but the bootstrap resamples strata as independent units (controls.py:369-413; agg_eval.py:301-341). The CI is probably too narrow; size UNVERIFIED.
4. **M — Different spatial sampling between models and levels.**
   - AEF parcel mean: `reduceRegions(mean, scale=10)` without crs (01:493). EE default projection and weighting apply; **UNVERIFIED** which.
   - AEF pixels: a single EPSG:32633 grid for the whole country (11:167). 273 of 18,718 parcels, **272 of them orchards**, have centroids east of 18°E (UTM zone 34N). Command: `geopandas` centroid lon > 18 on the gpkg; output `273 of 18718; {'ovocný sad': 272, 'vinice': 1}`.
   - TESSERA: native UTM, coverage-weighted means (extract_lib.py:187-201) and a coverage ≥ 0.5 pixel set (t03:492).
   - Pixel membership: AEF uses pixel centres (11:20-21); TESSERA uses coverage ≥ 0.5.
   - AEF and TESSERA comparisons (C31, C34, C36) are therefore not like-for-like.
5. **M — Different analysis populations.**
   - AEF parcel level: 4,800 orchards. TESSERA: 4,792 (validity filter that uses 2024 data, t02_validate.py:451-465). V1 interior: 3,898 / 3,892 orchards and 16 eligible districts (AGG_contrast.csv rows 6-9).
   - Each S2 score has its own NOBS-filtered population and its own eligible-district set (10_s2_validate.py:458-507).
   - A2 `stable_full_only` has 3 eligible districts (A2_stability.csv summary row), so its CI is not interpretable.
6. **M — "Unit-length" AEF.** Parcel means have L2 0.898-0.999 (04 run_log.txt:17-22). Cosine is unaffected, but d_mahal (04:357-358) and the TESSERA Euclidean scores use the raw vectors. TESSERA norms are 4.45-28.61.
7. **L/M — Two-stage bootstrap implementation.**
   - Stage-2 replicates are drawn once per district and reused when stage 1 draws that district more than once (agg_eval.py:371-398, `WW * per_district_boot.T`). The copies are not independent.
   - Within-district resampling keeps n1 and n0 fixed (agg_eval.py:330-333).
   - Effect on CI width UNVERIFIED.
8. **L — SZIF crosswalk: leading zeros.** LPIS stores `ZKOD_DPB` with leading zeros (67,879 values start with "0") and SZIF mostly without. Two SZIF rows fail to match because their block number lacks the leading zero that LPIS stores (keys redacted in the release audit, docs/audit/REDACTIONS.md). The parcels concerned, **ID_DPB [redacted: parcel ID] and [redacted: parcel ID], are study orchards now labelled unclaimed** (02b:36-38, 49-64; read-only re-join of raw files: 3,044 SZIF rows, 3,006 matched, 38 unmatched, 2 recovered by `lstrip("0")`). The national join key is unique (0 duplicates), so the join cannot duplicate rows. ID_DPB is int64 everywhere and the keys are read as str.
9. **M (reproducibility) — Hard-coded paths and no output redirection.**
   - Absolute `/mnt/c/...`: 00b:18, 02a:10, **02b:26** (02b links labels against the /mnt/c shapefile, not `data/raw`). 01:68-72 uses it as a fallback only.
   - cwd-relative paths: 02b:27-33, 00b:148-152, CHMU_export default `--out`.
   - Project `[redacted: GEE project]` hard-coded in 00c:3.
   - No script has an output-directory option. 04, 05, 07, 10, t00, t01 and t02 open run logs at import.
   - EE exports use fixed Drive folders; `11 --parse` calls EE (11:1029-1035).
10. **L — CHMI interpolation.**
    - The "LOSO" residual step uses full-fit residuals (06:769-778).
    - `fdd` uses `nansum`, so a missing day counts as 0 instead of NaN (06:880). Not triggered: 45/45 days were used every year (interp_cv.csv).
    - GDD window: Step 3 diagnostic Apr 15 vs parcel field Apr 16 (06:79, 104).
    - Stations are not clipped to Czechia (06:1035-1037); all 710 are inside the bbox anyway.
11. **L — Two "stable" definitions.** 04's `stable` = `stability_flag` (PLATNYOD and KULTURAOD ≤ 2019-01-01, 01:222-244). 13's `culture_change` uses KULTURAOD only (controls.py:121-123).
12. **L — Stale docstrings.** 12:13-27 says the parquet "does not exist yet" and the script "has NOT been run"; outputs exist from 10-09 13:55. README.md:175-176 quotes TESSERA CI_fixed values, which differ from the two-stage values in MAIN_verdict.
13. **L — AEF mosaic over UTM-zone tiles.** `mosaic()` without filterBounds (01:485-489) or with a bbox (11:258-267) takes the last image where tiles overlap. Whether AEF tiles overlap at 18°E, and whether collection order is stable across years, is UNVERIFIED.

Checked and **not** found:
- Leakage of 2024 into the baseline centroid (04:333-335), the Ledoit-Wolf covariance (04:352-355, baseline deltas only), τ (agg_eval.py:149-171, baseline years only), z reference distributions, or standardisation. Two filters do use 2024 data, but they are label-free: the pixel validity mask requires validity in 2024 (11:302-303; t03:420-422), and the TESSERA validity filter likewise.
- An AUC orientation flipped after looking at the data. All scores use "higher = damaged"; S2 signs were fixed in advance (10:30-38). Pooled AUCs below 0.5 are reported as they are (A_auc.csv d_mahal 0.342030).
- Duplicating joins: 07:281 checks row count; controls.py:189-193 asserts.

---------------------------------------------------------------------------------------------------
## F. Pre-declaration evidence (decision rule of Section 3.2)

Evidence only.

| Time (CEST) | Event | Evidence |
|---|---|---|
| 2026-09-30 13:54:27 | First AEF 2024 AUC (pooled, all 75 districts): d_raw 0.476250 | `results/04_validate_szif/A_auc.csv` (TSV mtime) |
| **2026-09-30 14:46:39** | **First file with a 2024 within-district (stratified) AUC**: AEF d_raw 0.519745775649421 [0.47762182850377316, 0.5666128001476337], 19 districts | `results/05_robustness/R2_stratified_auc.csv` row 2024 |
| 2026-10-05 12:54:43 | Dose-score stratified AUCs | `results/07_dose_response/D3_label_vs_dose.csv` |
| 2026-10-05 14:48:22 | S2 and AEF stratified 2024 AUCs | `results/10_s2/S2_auc.csv` |
| 2026-10-05 22:44:21 | TESSERA stratified 2024 AUC (d_raw cosine 0.580) | `results/tessera/t02_validate/T_auc.csv`; README.md:175-176 |
| **2026-10-07 13:12:22** | **Earliest text of the rule**: the user prompt section "PRE-DECLARED DECISION RULE (copy verbatim to the log)", written for the **pixel-aggregation test** ("Primary score per model: pmean, V0 …"). The transcript has no per-message timestamps; the time is the creation mtime of the transcript directory | `~/.cursor/projects/home-<user>-frost-gfm/agent-transcripts/b4ba70af-…/`, message 0 |
| 2026-10-09 13:04:52 | Two-stage bootstrap code (`agg_eval.py`, required to evaluate the rule) | TSV |
| 2026-10-09 13:17:16 / 13:17:40 | Rule in code (t04:117) and first logged (TESSERA pixel test) | TSV; `results/tessera/t04_aggregation_test/run_log.txt:3,7` |
| 2026-10-09 13:20:44 / 13:54:54 | Rule in `src/12_aggregation_test.py:126-136`; first AEF run | TSV; `results/12_aggregation_test/run_log.txt:3,7` |
| **2026-10-12 11:33:04** | Prompt: "Apply the existing PRE-DECLARED DECISION RULE (copy it verbatim from the 12/t04 logs) to every score that has pseudo-years". This is the first application to the **parcel-level main analysis** (AEF d_raw/z_parcel, S2, TESSERA) | transcript `2f7ac540-…` message 0 (dir mtime) |
| 2026-10-12 11:49:43 / 11:51:38 | `src/13_controls_ci.py:125-141` (rule copied, with the "adapted application" logged separately, 13:191-204); run | TSV; `results/13_controls_ci/run_log.txt:3,7` |
| 2026-10-12 11:51:07 / 11:53:46 | `src/tessera/t05_controls_ci.py:93`; run | TSV; `results/tessera/t05_controls_ci/run_log.txt:3,7` |

Also checked:
- Cursor `History/` holds **no** versions of 12, 13, t04, t05, agg_eval or controls, so the earliest code version of the rule cannot be dated from edit history.
- No user prompt before 2026-10-07 contains "decision rule", "pre-declared" or a lower-bound criterion. Earlier prompts fix only the score direction: the 2026-09-30 13:51 prompt (04) and the 2026-10-05 14:38 prompt (S2) contain "Direction fixed in advance … Never flip the sign".
- The only other file containing "decision rule" is `~/.cursor/projects/home-<user>-frost-gfm/terminals/1.txt` (2026-10-23, today's session).
