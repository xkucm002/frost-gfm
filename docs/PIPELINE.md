# Pipeline map (Phase 1 static audit, 2026-10-23)

Derived from code read-only; evidence and caveats are in `docs/audit/01_inventory.md` and
`docs/audit/02_methods_facts.md`. Nothing here was executed. Paths are relative to the repo root.
Runtime class: **S** < 1 min, **M** 1-30 min, **H** > 30 min or waiting for EE tasks / network extraction,
**MAN** = manual Google Drive download into `data/raw/` (no script does it).

## Execution order (required dependencies; actual historical run times in brackets)

| # | Step | Script (CLI) | Reads | Writes | External services | Runtime |
|---|---|---|---|---|---|---|
| 0a | diag | `src/00_test_connection.py` | config.py | stdout | EE read (AEF 2024, 1 point) | S |
| 0b | diag | `src/00b_test_parcel_geometry.py` | `/mnt/c/.../DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` (hard-coded) | `outputs/geometry_*.csv` (cwd-relative) [09-18] | none | M |
| 1 | LPIS + AEF export | `src/01_lpis_national_to_ee.py --full-upload` | `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp`, config.py | `data/processed/lpis_filtered_national.gpkg` [09-30 09:46]; EE→Drive `frost_gfm_2026_exports/aef_national_{year}_chunk{01-10}.csv` | EE read AEF; 60 Drive export tasks; client-side literal FCs (no EE asset) | M + H |
| 1m | download | (manual) | Drive `frost_gfm_2026_exports` | `data/raw/gee_exports/aef_national_*_chunk*.csv` (60) [09-30 11:40] | Drive | MAN |
| 0c | diag | `src/00c_check_dataset_version.py` | — | stdout only (versions not saved) | EE read | S |
| 2a | diag | `src/02a_diagnose_szif_crosswalk.py` | `/mnt/c/.../DPB...shp` | stdout | none | M |
| 2 | SZIF labels | `src/02b_join_szif_ground_truth.py` (run from repo root) | `data/raw/szif_jarni_mrazy_2024.csv`, `/mnt/c/.../DPB...shp` (hard-coded), gpkg | `data/processed/szif_ground_truth_by_dpb.csv`, `data/processed/lpis_filtered_national_with_szif.gpkg` [09-30 11:21] | none | M |
| 4 | AEF parcel scores + pooled AUC | `src/04_validate_szif.py` | gee_exports CSVs, szif_ground_truth_by_dpb.csv | `results/04_validate_szif/*` incl. `parcel_scores.csv` [09-30 13:54] | none | S |
| 5 | robustness (B4, stratified AUC) | `src/05_robustness.py` | gee_exports CSVs, 04 `parcel_scores.csv`, `A_auc.csv`, `A_control_pseudo_years.csv` | `results/05_robustness/*` incl. `R2_stratified_auc.csv` [09-30 14:46] | none | S |
| 6d | CHMI download | `src/CHMU_export.py --preset frost` | opendata.chmi.cz | `data/raw/chmi/**` (1,962 files) [09-30 15:13-15:52] | HTTP download (~2.3 GB per docstring) | H |
| 6 | frost dose | `src/06_chmi_frost_dose.py --step4` | `data/raw/chmi/**`, gpkg | `data/processed/chmi_daily_2019_2024.parquet`, `data/processed/frost_dose_parcels.csv`, `results/06_chmi/*` [10-05 12:36] | none | M |
| 7 | dose-response | `src/07_dose_response.py` | 04 `parcel_scores.csv`, `frost_dose_parcels.csv` | `results/07_dose_response/*` [10-05 12:54] | none | M |
| 9 | S2 export | `src/09_s2_export.py --full-export` | gpkg, config.py | `results/09_s2/*`; EE→Drive `frost_gfm_2026_s2/s2_{year}_chunk*.csv` [10-05 14:14] | EE read S2_SR_HARMONIZED + Cloud Score+; 60 export tasks | M + H |
| 9m | download | (manual) | Drive `frost_gfm_2026_s2` | `data/raw/s2_exports/s2_*_chunk*.csv` (60) | Drive | MAN |
| 10 | S2 scores | `src/10_s2_validate.py` | s2_exports, szif csv, 04 `parcel_scores.csv`, `frost_dose_parcels.csv` | `results/10_s2/*` incl. `s2_parcel_scores.csv`, `S2_auc.csv` [10-05 14:48] | none | S |
| t0 | TESSERA pilot | `src/tessera/t00_pilot.py` | gpkg, szif csv | `results/tessera/t00_pilot/*`, `data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` [10-05 15:23] | geotessera zarr (network) | M |
| t1 | TESSERA extraction | `src/tessera/t01_extract.py [--years] [--max-tiles] [--merge-only]` | gpkg | `data/raw/tessera/v1.1_dclimate/parts/*`, `.../tessera_{2019..2024}.parquet`, `results/tessera/t01_extract/run_log.txt` [10-05 15:16-19:24] | geotessera zarr (network) | H |
| t2 | TESSERA scores | `src/tessera/t02_validate.py` | tessera_{year}.parquet, 04 `parcel_scores.csv`, `frost_dose_parcels.csv`, 10 `S2_auc.csv`, gpkg | `results/tessera/t02_validate/*` incl. `tessera_parcel_scores.csv`, `excluded_parcels.csv` [10-05 22:44] | geotessera (Step 0b re-read, in memory) | M |
| t3 | TESSERA pixel distances | `src/tessera/t03_pixel_distances.py [--max-tiles] [--pilot-largest] [--merge-only]` | gpkg, t02 `excluded_parcels.csv` | `data/raw/tessera/v1.1_dclimate/pixel_parts/*`, `data/processed/tessera/tessera_pixel_distances.parquet` [10-07 14:13-18:02] | geotessera zarr (network) | H |
| 11a | AEF pixel export | `src/11_aef_pixel_distances.py --smoke`, then `--export`, then `--retry-failed` | gpkg, 04 `parcel_scores.csv` (smoke only), config.py | `results/11_aef_pixel_distances/{run_log,task_ids}.txt`; EE→Drive `frost_gfm_2026_pixel_exports` [10-07 13:36, 15:26] | EE read AEF; 19 + 9 export tasks; getTaskStatus | H |
| 11m | download | (manual) | Drive `frost_gfm_2026_pixel_exports` | `data/raw/gee_exports_pixel/*.csv` (26) | Drive | MAN |
| 11b | AEF pixel parse | `src/11_aef_pixel_distances.py --parse` | gee_exports_pixel CSVs, gpkg, 04 `parcel_scores.csv` | `data/processed/agg/aef_pixel_distances.parquet`, `results/11_aef_pixel_distances/zero_pixel_parcels.csv` [10-09 13:54] | EE `getTaskStatus` (verify step) | M |
| t4 | TESSERA aggregation test | `src/tessera/t04_aggregation_test.py` | t03 parquet, gpkg, t02 `tessera_parcel_scores.csv`/`excluded_parcels.csv`/`COMPARE_models.csv`/`T_pseudo_years.csv`, 04 `parcel_scores.csv` | `results/tessera/t04_aggregation_test/*` [10-09 13:17] | none | S |
| 12 | AEF aggregation test | `src/12_aggregation_test.py` | `aef_pixel_distances.parquet`, 04 `parcel_scores.csv`, gpkg, 05 `R2_stratified_auc.csv` | `results/12_aggregation_test/*` [10-09 13:55] | none | S |
| t4c | compare | `src/tessera/t04_aggregation_test.py --compare-only` | 12 `AGG_verdict.csv`, t04 `AGG_verdict.csv` | `results/tessera/t04_aggregation_test/COMPARE_aggregation.csv` [10-09 13:55] | none | S |
| 13 | controls + two-stage CIs (AEF, S2) | `src/13_controls_ci.py` | gpkg, `data/raw/DPB...shp` (PLATNYOD/KULTURAOD), 04 `parcel_scores.csv`, 05 `R2_stratified_auc.csv`, 10 `s2_parcel_scores.csv`/`S2_auc.csv`/`S2_pseudo_years.csv`, `aef_pixel_distances.parquet`, source text of `src/01_*.py` and `src/10_*.py` | `data/processed/lpis_dates.csv`, `results/13_controls_ci/*` [10-12 11:51] | none | M |
| t5 | controls + two-stage CIs (TESSERA) | `src/tessera/t05_controls_ci.py` | `lpis_dates.csv`, gpkg, t02 outputs, t03 parquet, 13 `A1_event_time_profile.csv` | `results/tessera/t05_controls_ci/*` [10-12 11:53] | none | M |

Ordering ambiguities (no dependency between them; any order is valid): {4,5} vs {6d,6,7}; 9/10 vs
t0/t1; t3 vs 11a/11b; t4 vs 12 (only t4c needs 12). Hard constraints that are easy to miss:
10 must precede t2 (t2 reads `S2_auc.csv`); t2 must precede t3 (`excluded_parcels.csv`); 05 must
precede 12 and 13 (reproduction gates read `R2_stratified_auc.csv`); 13 must precede t5
(`lpis_dates.csv`, A1 profile). 0a/0b/0c/2a/t0 are diagnostics (t0 output consumed by nobody).
**v2 (2026-10-23, docs/audit/07_v2_changes.md):** 04 reads the merged TESSERA parquets
(`t01 --merge-only`) to build the common AEF/TESSERA population, so t1 (merge) must precede 4.
04 writes `data/processed/common_population.csv`, `common_eligible_districts.csv` and the
`in_common` column of `parcel_scores.csv`; 05, 07, 10, 12 (gate), 13, t02 and t05 read them.
New step 14 `src/14_descriptives.py` (reads 04 `parcel_scores.csv`, `frost_dose_parcels.csv`;
writes `results/14_descriptives/`). 00c writes `results/00c/aef_versions.csv`. 12 has
`--exclude-east-of-18` (sensitivity, `results/12_aggregation_test/sens_excl_east18/`).
13/t05 write `MAIN_decision_rule.csv` (was `MAIN_verdict.csv`), `MAIN_s2_paired.csv` and (v2-F10)
`MAIN_label_noise_bound.csv`; 04/t02 write the F10 score columns (`fd_*`, `plc_*`, `x21_*`); t05
reads `results/10_s2/s2_parcel_scores.csv` and `S2_auc.csv`.
**3c (2026-10-27):** 12 runs on the common orchards (D16). New **post-hoc** step 15
`src/15_district_influence.py` (D22; not in the analysis plan), after t05: reads 04 `parcel_scores.csv`,
t02 `tessera_parcel_scores.csv`, `common_population.csv`, `common_eligible_districts.csv`, `lpis_dates.csv`,
gpkg and the 13/t05 `MAIN_auc_two_stage.csv`, `MAIN_contrast.csv`, `A1_positive_control.csv`; writes
`results/15_district_influence/` (district weights, LODO, equal weights); runtime S.
**3c addendum (2026-10-27):** new **post-hoc** step 16 `src/16_posthoc_calibration.py` (not in the analysis plan), after t05 (independent of 15): reads 04 `parcel_scores.csv`, t02 `tessera_parcel_scores.csv`, `common_population.csv`, `common_eligible_districts.csv`, `lpis_dates.csv`, gpkg and the 13/t05 `MAIN_auc_two_stage.csv`, `A1_event_time_profile.csv`, `A1_positive_control.csv`; writes `results/16_posthoc_calibration/` (P1 event-time increment, P2 per-year trend); runtime S (~1 min).
**4a (2026-11-16):** new **descriptive** step 17 `src/17_methods_facts.py` (D23; not in the analysis plan), after t05 and 15 (no dependency on 16): reads `data/raw` LPIS shapefile, CHMI `meta1.csv` + daily file names, AEF CSVs, and under FROST_OUT `lpis_filtered_national.gpkg`, `common_population.csv`, `common_eligible_districts.csv`, `szif_ground_truth_by_dpb.csv`, `frost_dose_parcels.csv`, `chmi_daily_2019_2024.parquet`, `tessera_{year}.parquet`, 06 `interp_cv.csv`, 15 `district_weights.csv`, 04/t02 run logs (gates); writes `results/17_methods_facts/` (lpis_class_totals, district_table, station_network, event_by_class_claim, season_by_year_class, embedding_norms); runtime S (~10 s). Read-only EE probe `tools/verify/ee_17_probe.py` (verification only, D24).
**Release (2026-12-04):** not pipeline steps; all read the archived run `runs/R2b_20261027/` (not published).
`src/figures/make_all.py` writes `figures/` (78 checks; since 2026-12-07 Fig. 1b is a district map and the
Fig. 1 data are `fig01a_parcels_data.csv` and `fig01b_districts_data.csv`); the scripts in `tools/manuscript/` write
`tools/manuscript/out/` (not versioned); `tools/release/build_derived.py` then copies the aggregated R2b
results, those outputs and the two Fig. 1 data files to `data/derived/` with disclosure control (docs/DATA_DICTIONARY.md);
`tools/release/check_public.py` checks tracked files, paths or the history for disclosure.
Steps 03 and 08 do not exist; no trace of them was found anywhere (see 01_inventory.md, B.5).

## DAG

```mermaid
flowchart TD
  RAW_LPIS[(data/raw DPB shp 2024-12-31)] --> S01[01_lpis_national_to_ee]
  WIN_SHP[(/mnt/c DPB shp, same size+mtime)] --> S02b[02b_join_szif_ground_truth]
  RAW_SZIF[(data/raw/szif_jarni_mrazy_2024.csv)] --> S02b
  S01 --> GPKG[(lpis_filtered_national.gpkg)]
  S01 -. EE export + manual download .-> AEFCSV[(data/raw/gee_exports/aef_national_*)]
  GPKG --> S02b --> SZIF[(szif_ground_truth_by_dpb.csv)]
  S02b --> DEAD1[(lpis_filtered_national_with_szif.gpkg: unused)]
  AEFCSV --> S04[04_validate_szif]
  SZIF --> S04 --> PS[(04 parcel_scores.csv)]
  AEFCSV --> S05[05_robustness]
  PS --> S05 --> R2[(05 R2_stratified_auc.csv)]
  CHMIWEB[[opendata.chmi.cz]] --> SCH[CHMU_export] --> CHMI[(data/raw/chmi)]
  CHMI --> S06[06_chmi_frost_dose]
  GPKG --> S06 --> FD[(frost_dose_parcels.csv)]
  PS --> S07[07_dose_response]
  FD --> S07
  GPKG --> S09[09_s2_export]
  S09 -. EE export + manual download .-> S2CSV[(data/raw/s2_exports)]
  S2CSV --> S10[10_s2_validate]
  SZIF --> S10
  PS --> S10
  FD --> S10
  S10 --> S2OUT[(10 s2_parcel_scores, S2_auc, S2_pseudo_years)]
  TZARR[[TESSERA zarr v1.1-dclimate]] --> T00[t00_pilot]
  TZARR --> T01[t01_extract]
  GPKG --> T01 --> TPAR[(tessera_YEAR.parquet)]
  TPAR --> T02[t02_validate]
  PS --> T02
  FD --> T02
  S2OUT --> T02
  T02 --> TSC[(tessera_parcel_scores, excluded_parcels, COMPARE_models, T_pseudo_years)]
  TZARR --> T03[t03_pixel_distances]
  GPKG --> T03
  TSC --> T03 --> TPIX[(tessera_pixel_distances.parquet)]
  GPKG --> S11[11_aef_pixel_distances]
  S11 -. EE export + manual download .-> PXCSV[(data/raw/gee_exports_pixel)]
  PXCSV --> S11P[11 --parse] --> APIX[(aef_pixel_distances.parquet)]
  PS --> S11P
  TPIX --> T04[t04_aggregation_test]
  TSC --> T04
  PS --> T04
  APIX --> S12[12_aggregation_test]
  PS --> S12
  R2 --> S12
  S12 --> T04C[t04 --compare-only]
  T04 --> T04C
  RAW_LPIS --> S13[13_controls_ci]
  GPKG --> S13
  PS --> S13
  R2 --> S13
  S2OUT --> S13
  APIX --> S13
  S13 --> LD[(lpis_dates.csv, 13 A1 profile)]
  LD --> T05[t05_controls_ci]
  TSC --> T05
  TPIX --> T05
```

## External inputs (no producer in the repo)

- `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.*` (LPIS 2024-12-31; copied by `01` from `<windows-data>/...`; 02a/02b/00b read the `/mnt/c` copy directly).
- `data/raw/szif_jarni_mrazy_2024.csv` (SZIF claims; no script produces it).
- `data/raw/chmi/**` (produced by `src/CHMU_export.py` from opendata.chmi.cz; external service).
- Google Earth Engine: `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`, `COPERNICUS/S2_SR_HARMONIZED`,
  `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`; GEE project `[redacted: GEE project]` (config.py:1, 00c:3).
- Manual Drive downloads: `data/raw/gee_exports/aef_national_*`, `data/raw/s2_exports/s2_*`,
  `data/raw/gee_exports_pixel/*` (no script downloads them).
- TESSERA zarr store `https://data.source.coop/tessera/tessera/zarr/v1.1-dclimate` via geotessera 0.11.0.

## Rerun caveats (for docs/audit/run_plan.md)

- No script accepts an output directory; every output path is hard-coded relative to the repo
  root (or cwd for 00b/02b). 04, 05, 07, 10, t00, t02 open and truncate `results/*/run_log.txt`
  at import time. A rerun into `runs/<RUN_ID>/` needs an approved path override or a repo copy.
- 01, 09, 11 submit EE→Drive export tasks to fixed Drive folders (`frost_gfm_2026_exports`,
  `frost_gfm_2026_s2`, `frost_gfm_2026_pixel_exports`); `11 --parse` and `--retry-failed` call EE.
