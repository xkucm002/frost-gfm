# 03 — Run comparison R1_20261023 vs original outputs (Phase 3a)

Verifier: results-verifier, 2026-10-23. Rerun = `runs/R1_20261023/` (commit 7aba836, current code,
path handling only changed in 7b49735 / f7a8aa1). Original = `_frozen/2026-10-23/` (same relative layout);
for the six merged TESSERA parquets, which live in `data/raw/` and are not frozen, the original is the
in-place file `data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet` (sha256 equal to
`docs/audit/00_manifest_original.csv`, checked with `sha256sum` against the manifest: all 6 equal).
Nothing in `src/` was imported or executed; all verification code is in `tools/verify/`.

Commands (repo root, `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B`):
- `tools/verify/compare_runs.py --run runs/R1_20261023 --frozen _frozen/2026-10-23 --csv <scratch>/compare.csv`
  (sha256, schema, rows, key join, numeric Δ, normalised log diff; floats parsed with `float_precision="round_trip"`).
- `tools/verify/decision_rule.py` (section 5), `tools/verify/blind_recompute.py`, `tools/verify/sanity_checks.py`,
  `tools/verify/szif_join_check.py`, `tools/verify/claims_adhoc.py` (see 05_sanity_checks.md).

Tolerances applied: IDs, counts, integers exact; floats rtol 1e-9 (atol 1e-15); AUC / CI bounds flagged if
abs Δ > 0.002; EE/TESSERA-derived values: median / p99 / max abs Δ reported; figures listed only.

## 1. Summary

| Item | Result | Evidence |
|---|---|---|
| Output files of R1 (distinct paths in `runs/R1_20261023/manifest.csv`) | 110 (the manifest has 111 rows; `results/tessera/t04_aggregation_test/run_log.txt` is listed twice, steps 11 and 13) | `manifest.csv` |
| Present in both runs | 110 / 110 | compare.csv `present_orig`, `present_rerun` |
| sha256 identical | **97** (79 tables/text files + 18 figures) | compare.csv `sha_equal` |
| sha256 different | **13**: 12 run logs + `data/processed/lpis_filtered_national_with_szif.gpkg` | section 3 |
| Tables with any value difference | **0** (incl. the differing gpkg: 18,718 rows, 17 columns, join on ID_DPB × KULTURANAZ, 0 / 0 unmatched keys, max abs Δ 0, geometry WKB identical) | compare.csv |
| AUC / CI bounds with abs Δ > 0.002 | **0** (every AUC table is byte-identical) | compare.csv |
| EE- or TESSERA-derived values | inputs byte-identical (P0.5, S1-S4); t02 Step 0b network re-read of 6 tile-years: `step0_transient_recheck.csv` byte-identical to the original; inside that file new vs stored `n_pixels_weighted`: median abs Δ 0.0, p99 1.4661345630884152e-08, max 1.6938429325819016e-08 (25 rows, all `persists=True`, NaN pattern equal) | `runs/R1_20261023/results/tessera/t02_validate/step0_transient_recheck.csv` |
| Staged inputs | gpkg (S1) and `task_ids.txt` (S2) sha256 equal to `_frozen` (4fcb15eb…a934, 20e2f8a3…b772); all 4,111 rows of `staged_inputs.csv` (S1-S4) have `manifest_sha256_match=True` | `sha256sum`; `staged_inputs.csv` |
| Discrepancies of class A-E in data outputs | **none** | sections 2-4 |

Conclusion: with byte-identical inputs, the current code reproduces every original data output
bit for bit. Differences are confined to run-specific log text and one GeoPackage metadata timestamp.

## 2. File-by-file comparison

`rows`, `cols`, keys: from the original table; keys = ID_DPB × year × KULTURANAZ where present,
otherwise all non-float columns (if unique), otherwise row order. "max abs Δ" and "n beyond tol" are over all
numeric cells of the joined table; non-numeric cell differences and NaN-pattern differences were also counted
and are 0 for every table (compare.csv `n_nonnumeric_diff`, `n_nan_pattern_diff`). Parquets that are
byte-identical were not re-read cell by cell (row counts from parquet metadata).

| # | path | step | sha256 equal | rows (orig / rerun) | cols | join keys | only orig / only rerun | max abs Δ | n beyond tol | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `data/processed/lpis_filtered_national_with_szif.gpkg` | 01_02b | no | 18718 / 18718 | 17 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | metadata-only diff (see 3) |
| 2 | `data/processed/szif_ground_truth_by_dpb.csv` | 01_02b | yes | 2359 / 2359 | 5 | ID_DPB | 0 / 0 | 0 | 0 | identical |
| 3 | `results/04_validate_szif/B_coefficients.csv` | 02_04 | yes | 12 / 12 | 6 | model×term | 0 / 0 | 0 | 0 | identical |
| 4 | `results/04_validate_szif/A_control_pseudo_years.csv` | 02_04 | yes | 6 / 6 | 5 | year×score_used | 0 / 0 | 0 | 0 | identical |
| 5 | `results/04_validate_szif/B_mixed_model.txt` | 02_04 | yes |  |  |  |  |  |  | identical |
| 6 | `results/04_validate_szif/run_log.txt` | 02_04 | yes |  |  |  |  |  |  | identical |
| 7 | `results/04_validate_szif/C_auc_differences.csv` | 02_04 | yes | 6 / 6 | 5 | score_a×score_b | 0 / 0 | 0 | 0 | identical |
| 8 | `results/04_validate_szif/descriptive_by_class.csv` | 02_04 | yes | 18 / 18 | 7 | KULTURANAZ×n×variable | 0 / 0 | 0 | 0 | identical |
| 9 | `results/04_validate_szif/parcel_scores.csv` | 02_04 | yes | 18718 / 18718 | 20 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 10 | `results/04_validate_szif/A_auc.csv` | 02_04 | yes | 8 / 8 | 9 | subset×score×n_damaged×n_undamaged | 0 / 0 | 0 | 0 | identical |
| 11 | `results/04_validate_szif/figures/pseudo_year_auc.png` | 02_04 | yes |  |  |  |  |  |  | figure (listed only) |
| 12 | `results/04_validate_szif/figures/d_raw_by_label.png` | 02_04 | yes |  |  |  |  |  |  | figure (listed only) |
| 13 | `results/04_validate_szif/figures/roc_candidates.png` | 02_04 | yes |  |  |  |  |  |  | figure (listed only) |
| 14 | `results/05_robustness/R1_vs_04.csv` | 03_05 | yes | 4 / 4 | 8 | score | 0 / 0 | 0 | 0 | identical |
| 15 | `results/05_robustness/run_log.txt` | 03_05 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 16 | `results/05_robustness/R2_district_table.csv` | 03_05 | yes | 15 / 15 | 6 | OKRES_KOD×n_orchards×n_damaged | 0 / 0 | 0 | 0 | identical |
| 17 | `results/05_robustness/R1_descriptive.csv` | 03_05 | yes | 15 / 15 | 7 | KULTURANAZ×n×variable | 0 / 0 | 0 | 0 | identical |
| 18 | `results/05_robustness/R1_auc.csv` | 03_05 | yes | 8 / 8 | 9 | subset×score×n_damaged×n_undamaged | 0 / 0 | 0 | 0 | identical |
| 19 | `results/05_robustness/R2_stratified_auc.csv` | 03_05 | yes | 6 / 6 | 8 | year×score_used×n_eligible_districts | 0 / 0 | 0 | 0 | identical |
| 20 | `results/05_robustness/R1_pseudo_years.csv` | 03_05 | yes | 5 / 5 | 5 | year×score_used | 0 / 0 | 0 | 0 | identical |
| 21 | `results/05_robustness/figures/R2_stratified_vs_pooled.png` | 03_05 | yes |  |  |  |  |  |  | figure (listed only) |
| 22 | `results/05_robustness/figures/R1_pseudo_years.png` | 03_05 | yes |  |  |  |  |  |  | figure (listed only) |
| 23 | `data/processed/chmi_daily_2019_2024.parquet` | 04_06 | yes | 2178625 / 2178625 | 6 |  |  |  |  | identical |
| 24 | `data/processed/frost_dose_parcels.csv` | 04_06 | yes | 112308 / 112308 | 16 | ID_DPB×year | 0 / 0 | 0 | 0 | identical |
| 25 | `results/06_chmi/gdd_by_year.csv` | 04_06 | yes | 6 / 6 | 7 | year×n_days_in_gdd_window×n_stations_90pct… | 0 / 0 | 0 | 0 | identical |
| 26 | `results/06_chmi/run_log.txt` | 04_06 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 27 | `results/06_chmi/frost_window_diagnostics.csv` | 04_06 | yes | 810 / 810 | 8 | date×year×element×n_stations | 0 / 0 | 0 | 0 | identical |
| 28 | `results/06_chmi/interp_cv.csv` | 04_06 | yes | 20 / 20 | 10 | field×element×window×year×n_qualifying_sta… | 0 / 0 | 0 | 0 | identical |
| 29 | `results/07_dose_response/D3_label_vs_dose.csv` | 05_07 | yes | 6 / 6 | 14 | score×note×n_damaged×n_undamaged×n_distric… | 0 / 0 | 0 | 0 | identical |
| 30 | `results/07_dose_response/run_log.txt` | 05_07 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 31 | `results/07_dose_response/D0_collinearity_spearman.csv` | 05_07 | yes | 288 / 288 | 5 | year×KULTURANAZ×var1×var2 | 0 / 0 | 0 | 0 | identical |
| 32 | `results/07_dose_response/D1_model_comparison.csv` | 05_07 | yes | 42 / 42 | 18 | KULTURANAZ×year×dose_var×n_obs×n_districts… | 0 / 0 | 0 | 0 | identical |
| 33 | `results/07_dose_response/D1_coefficients.csv` | 05_07 | yes | 264 / 264 | 15 | KULTURANAZ×year×model×dose_var×term×n_obs×… | 0 / 0 | 0 | 0 | identical |
| 34 | `results/07_dose_response/D2_year_level.csv` | 05_07 | yes | 18 / 18 | 7 | KULTURANAZ×year×n | 0 / 0 | 0 | 0 | identical |
| 35 | `results/07_dose_response/figures/D2_dist_vs_gdd.png` | 05_07 | yes |  |  |  |  |  |  | figure (listed only) |
| 36 | `results/07_dose_response/figures/D1_fdd_coef_by_year.png` | 05_07 | yes |  |  |  |  |  |  | figure (listed only) |
| 37 | `results/10_s2/S2_auc.csv` | 06_10 | yes | 12 / 12 | 22 | score×score_type×index_name×window×n×n_dam… | 0 / 0 | 0 | 0 | identical |
| 38 | `results/10_s2/s2_parcel_scores.csv` | 06_10 | yes | 18718 / 18718 | 80 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 39 | `results/10_s2/run_log.txt` | 06_10 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 40 | `results/10_s2/S2_score_coverage.csv` | 06_10 | yes | 12 / 12 | 7 | score×n_orchard_valid×n_orchard_total×n_vi… | 0 / 0 | 0 | 0 | identical |
| 41 | `results/10_s2/S2_pseudo_years.csv` | 06_10 | yes | 60 / 60 | 14 | score×score_type×index_name×window×year×n×… | 0 / 0 | 0 | 0 | identical |
| 42 | `results/10_s2/S2_dose_response.csv` | 06_10 | yes | 384 / 384 | 20 | score×KULTURANAZ×year×model×term×n_obs×n_d… | 0 / 0 | 0 | 0 | identical |
| 43 | `results/10_s2/S2_ndvi_timecourse.csv` | 06_10 | yes | 16 / 16 | 4 | window×label×period | 0 / 0 | 0 | 0 | identical |
| 44 | `results/10_s2/S2_nobs_exclusion.csv` | 06_10 | yes | 72 / 72 | 6 | year×window×KULTURANAZ×n×n_excluded | 0 / 0 | 0 | 0 | identical |
| 45 | `results/10_s2/figures/S2_ndvi_timecourse.png` | 06_10 | yes |  |  |  |  |  |  | figure (listed only) |
| 46 | `results/10_s2/figures/S2_pseudo_years.png` | 06_10 | yes |  |  |  |  |  |  | figure (listed only) |
| 47 | `results/10_s2/figures/S2_vs_AEF_stratified_auc.png` | 06_10 | yes |  |  |  |  |  |  | figure (listed only) |
| 48 | `data/raw/tessera/v1.1_dclimate/tessera_2022.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 49 | `data/raw/tessera/v1.1_dclimate/tessera_2021.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 50 | `data/raw/tessera/v1.1_dclimate/tessera_2019.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 51 | `data/raw/tessera/v1.1_dclimate/tessera_2023.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 52 | `data/raw/tessera/v1.1_dclimate/tessera_2020.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 53 | `data/raw/tessera/v1.1_dclimate/tessera_2024.parquet` | 07_t01 | yes | 18718 / 18718 | 130 |  |  |  |  | identical |
| 54 | `results/tessera/t01_extract/run_log.txt` | 07_t01 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 55 | `results/tessera/t02_validate/T_auc.csv` | 08_t02 | yes | 7 / 7 | 13 | score×metric×n_damaged×n_undamaged×n_distr… | 0 / 0 | 0 | 0 | identical |
| 56 | `results/tessera/t02_validate/excluded_parcels.csv` | 08_t02 | yes | 85 / 85 | 6 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 57 | `results/tessera/t02_validate/COMPARE_models.csv` | 08_t02 | yes | 23 / 23 | 8 | model×score×metric×n_eligible_districts×pa… | 0 / 0 | 0 | 0 | identical |
| 58 | `results/tessera/t02_validate/run_log.txt` | 08_t02 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 59 | `results/tessera/t02_validate/tessera_parcel_scores.csv` | 08_t02 | yes | 18633 / 18633 | 24 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 60 | `results/tessera/t02_validate/T_dose_response.csv` | 08_t02 | yes | 144 / 144 | 18 | KULTURANAZ×year×model×term×n_obs×n_distric… | 0 / 0 | 0 | 0 | identical |
| 61 | `results/tessera/t02_validate/T_year_level.csv` | 08_t02 | yes | 18 / 18 | 8 | KULTURANAZ×year×variable×n | 0 / 0 | 0 | 0 | identical |
| 62 | `results/tessera/t02_validate/step0_flagged_raw.csv` | 08_t02 | yes | 25 / 25 | 8 | ID_DPB×year×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 63 | `results/tessera/t02_validate/T_pseudo_years.csv` | 08_t02 | yes | 6 / 6 | 7 | year×score_used×n_eligible_districts | 0 / 0 | 0 | 0 | identical |
| 64 | `results/tessera/t02_validate/step0_transient_recheck.csv` | 08_t02 | yes | 25 / 25 | 8 | ID_DPB×year | 0 / 0 | 0 | 0 | identical |
| 65 | `results/tessera/t02_validate/figures/year_level_aef_vs_tessera.png` | 08_t02 | yes |  |  |  |  |  |  | figure (listed only) |
| 66 | `results/tessera/t02_validate/figures/compare_stratified_auc.png` | 08_t02 | yes |  |  |  |  |  |  | figure (listed only) |
| 67 | `data/processed/tessera/tessera_pixel_distances.parquet` | 09_t03 | yes | 3215843 / 3215843 | 16 |  |  |  |  | identical |
| 68 | `results/tessera/t03_pixel_distances/run_log.txt` | 09_t03 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 69 | `data/processed/agg/aef_pixel_distances.parquet` | 10_11parse | yes | 3244838 / 3244838 | 12 |  |  |  |  | identical |
| 70 | `results/11_aef_pixel_distances/run_log.txt` | 10_11parse | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 71 | `results/11_aef_pixel_distances/zero_pixel_parcels.csv` | 10_11parse | yes | 1 / 1 | 4 | ID_DPB×KULTURANAZ | 0 / 0 | 0 | 0 | identical |
| 72 | `results/tessera/t04_aggregation_test/AGG_pseudo_years.csv` | 11_t04 | yes | 45 / 45 | 11 | score×kind×year×n×n_damaged×n_eligible_dis… | 0 / 0 | 0 | 0 | identical |
| 73 | `results/tessera/t04_aggregation_test/AGG_verdict.csv` | 11_t04 | yes | 9 / 9 | 13 | score×is_primary×cond1_auc2024_ci_low_gt_0… | 0 / 0 | 0 | 0 | identical |
| 74 | `results/tessera/t04_aggregation_test/part_c_missing_pixel_parcels_years.csv` | 11_t04 | yes | 112 / 112 | 4 | ID_DPB | 0 / 0 | 0 | 0 | identical |
| 75 | `results/tessera/t04_aggregation_test/AGG_descriptive.csv` | 11_t04 | yes | 108 / 108 | 6 | variant×KULTURANAZ×year×stat×n | 0 / 0 | 0 | 0 | identical |
| 76 | `results/tessera/t04_aggregation_test/run_log.txt` | 11_t04;13_t04c | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 77 | `results/tessera/t04_aggregation_test/AGG_auc.csv` | 11_t04 | yes | 63 / 63 | 11 | score×kind×year×n×n_damaged×n_eligible_dis… | 0 / 0 | 0 | 0 | identical |
| 78 | `results/tessera/t04_aggregation_test/AGG_diff_vs_parcel_mean.csv` | 11_t04 | yes | 16 / 16 | 14 | score×kind×compared_to×n×n_dropped_nan×n_d… | 0 / 0 | 0 | 0 | identical |
| 79 | `results/tessera/t04_aggregation_test/tau.txt` | 11_t04 | yes |  |  |  |  |  |  | identical |
| 80 | `results/tessera/t04_aggregation_test/AGG_contrast.csv` | 11_t04 | yes | 9 / 9 | 11 | score×n×n_damaged×n_eligible_districts | 0 / 0 | 0 | 0 | identical |
| 81 | `results/tessera/t04_aggregation_test/figures/auc_by_year.png` | 11_t04 | yes |  |  |  |  |  |  | figure (listed only) |
| 82 | `results/tessera/t04_aggregation_test/figures/parcel_mean_vs_pmean_V0_scatter.png` | 11_t04 | yes |  |  |  |  |  |  | figure (listed only) |
| 83 | `results/12_aggregation_test/AGG_pseudo_years.csv` | 12_12 | yes | 45 / 45 | 11 | score×kind×year×n×n_damaged×n_eligible_dis… | 0 / 0 | 0 | 0 | identical |
| 84 | `results/12_aggregation_test/AGG_verdict.csv` | 12_12 | yes | 9 / 9 | 13 | score×is_primary×cond1_auc2024_ci_low_gt_0… | 0 / 0 | 0 | 0 | identical |
| 85 | `results/12_aggregation_test/AGG_descriptive.csv` | 12_12 | yes | 108 / 108 | 6 | variant×KULTURANAZ×year×stat×n | 0 / 0 | 0 | 0 | identical |
| 86 | `results/12_aggregation_test/run_log.txt` | 12_12 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 87 | `results/12_aggregation_test/AGG_auc.csv` | 12_12 | yes | 63 / 63 | 11 | score×kind×year×n×n_damaged×n_eligible_dis… | 0 / 0 | 0 | 0 | identical |
| 88 | `results/12_aggregation_test/AGG_diff_vs_parcel_mean.csv` | 12_12 | yes | 16 / 16 | 14 | score×kind×compared_to×n×n_dropped_nan×n_d… | 0 / 0 | 0 | 0 | identical |
| 89 | `results/12_aggregation_test/tau.txt` | 12_12 | yes |  |  |  |  |  |  | identical |
| 90 | `results/12_aggregation_test/AGG_contrast.csv` | 12_12 | yes | 9 / 9 | 11 | score×n×n_damaged×n_eligible_districts | 0 / 0 | 0 | 0 | identical |
| 91 | `results/12_aggregation_test/figures/auc_by_year.png` | 12_12 | yes |  |  |  |  |  |  | figure (listed only) |
| 92 | `results/12_aggregation_test/figures/parcel_mean_vs_pmean_V0_scatter.png` | 12_12 | yes |  |  |  |  |  |  | figure (listed only) |
| 93 | `results/tessera/t04_aggregation_test/COMPARE_aggregation.csv` | 13_t04c | yes | 18 / 18 | 14 | model×score×is_primary×cond1_auc2024_ci_lo… | 0 / 0 | 0 | 0 | identical |
| 94 | `data/processed/lpis_dates.csv` | 14_13 | yes | 18718 / 18718 | 3 | ID_DPB | 0 / 0 | 0 | 0 | identical |
| 95 | `results/13_controls_ci/A1_positive_control.csv` | 14_13 | yes | 8 / 8 | 13 | model×score_source×split_type×split_value×… | 0 / 0 | 0 | 0 | identical |
| 96 | `results/13_controls_ci/MAIN_auc_two_stage.csv` | 14_13 | yes | 93 / 93 | 14 | model×score×metric×year×kind×n×n_damaged×n… | 0 / 0 | 0 | 0 | identical |
| 97 | `results/13_controls_ci/A2_stability.csv` | 14_13 | yes | 24 / 24 | 26 | (row order) |  | 0 | 0 | identical |
| 98 | `results/13_controls_ci/MAIN_contrast.csv` | 14_13 | yes | 13 / 13 | 13 | model×score×metric×n×n_damaged×n_eligible_… | 0 / 0 | 0 | 0 | identical |
| 99 | `results/13_controls_ci/run_log.txt` | 14_13 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 100 | `results/13_controls_ci/A1_event_time_profile.csv` | 14_13 | yes | 5 / 5 | 11 | model×k×level_used×n_eligible_strata×n_pos… | 0 / 0 | 0 | 0 | identical |
| 101 | `results/13_controls_ci/MAIN_verdict.csv` | 14_13 | yes | 13 / 13 | 16 | model×score×metric×z_score×z_source×cond1_… | 0 / 0 | 0 | 0 | identical |
| 102 | `results/13_controls_ci/figures/A1_profile.png` | 14_13 | yes |  |  |  |  |  |  | figure (listed only) |
| 103 | `results/tessera/t05_controls_ci/A1_positive_control.csv` | 15_t05 | yes | 8 / 8 | 13 | model×score_source×split_type×split_value×… | 0 / 0 | 0 | 0 | identical |
| 104 | `results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv` | 15_t05 | yes | 17 / 17 | 14 | model×score×metric×year×kind×n×n_damaged×n… | 0 / 0 | 0 | 0 | identical |
| 105 | `results/tessera/t05_controls_ci/A2_stability.csv` | 15_t05 | yes | 24 / 24 | 26 | (row order) |  | 0 | 0 | identical |
| 106 | `results/tessera/t05_controls_ci/MAIN_contrast.csv` | 15_t05 | yes | 2 / 2 | 13 | model×score×metric×n×n_damaged×n_eligible_… | 0 / 0 | 0 | 0 | identical |
| 107 | `results/tessera/t05_controls_ci/run_log.txt` | 15_t05 | no |  |  |  |  |  |  | log: text-only diff (see 3) |
| 108 | `results/tessera/t05_controls_ci/A1_event_time_profile.csv` | 15_t05 | yes | 5 / 5 | 11 | model×k×level_used×n_eligible_strata×n_pos… | 0 / 0 | 0 | 0 | identical |
| 109 | `results/tessera/t05_controls_ci/MAIN_verdict.csv` | 15_t05 | yes | 2 / 2 | 16 | model×score×metric×z_score×z_source×cond1_… | 0 / 0 | 0 | 0 | identical |
| 110 | `results/tessera/t05_controls_ci/figures/A1_profile.png` | 15_t05 | yes |  |  |  |  |  |  | figure (listed only) |

## 3. The 13 files that differ

### 3.1 Run logs (12 files)

Normalisation in `compare_runs.py` (`normalise`, `_MASKS`): run-directory prefix `runs/R1_20261023/`
removed; ISO timestamps → `<TS>`; `script.py:<line>` → `.py:<L>`; durations and sizes masked. Then a multiset
comparison of lines. "rerun-only" = normalised rerun lines without a counterpart in the original.

| Log | lines orig | lines rerun | rerun-only | orig-only | Explanation | Class |
|---|---|---|---|---|---|---|
| `results/05_robustness/run_log.txt` | 161 | 161 | 0 | 0 | path only (`diff` line 12) | expected |
| `results/06_chmi/run_log.txt` | 538 | 538 | 0 | 0 | paths only | expected |
| `results/07_dose_response/run_log.txt` | 547 | 547 | 0 | 0 | paths; warning locations `07_dose_response.py:367` → `:369` (2 lines added by the path refactor 7b49735) | expected |
| `results/10_s2/run_log.txt` | 967 | 967 | 0 | 0 | paths; warning location `:218` → `:220` | expected |
| `results/tessera/t01_extract/run_log.txt` | 4990 | 50 | 1 | 4941 | append-mode log; the original holds the whole 10-05 extraction history. The single rerun-only line is the `--merge-only` args line for all six years (`args: years=[2019, …, 2024]  max_tiles=None  merge_only=True`); the merge/validation/norm blocks equal the original's final block | expected |
| `results/tessera/t02_validate/run_log.txt` | 420 | 420 | 0 | 0 | paths; warning location `t02_validate.py:733` → `:734` | expected |
| `results/tessera/t03_pixel_distances/run_log.txt` | 3051 | 54 | 0 | 2997 | append-mode; original holds the 10-07 extraction history | expected |
| `results/11_aef_pixel_distances/run_log.txt` | 573 | 171 | 28 | 430 | append-mode (smoke/export/retry/parse history in the original). The 28 rerun-only lines are all in block A.2: `0 / 28 logged task(s) have state=COMPLETED.`, `File(s) on disk WITHOUT a matching COMPLETED task: 26` and 26 `UNEXPECTED FILE` lines (original 10-09 parse: `26 / 28 … COMPLETED`, `OK: 26 COMPLETED task(s) <-> 26 file(s)`, frozen run_log.txt:458-463). From A.3 on, the rerun log equals the original's last parse block except the path prefix (`diff` of the A.3-to-end sections: one path line) | B (external EE task-registry state; see 4.2) |
| `results/tessera/t04_aggregation_test/run_log.txt` | 423 | 423 | 0 | 0 | paths; t04 and t04 `--compare-only` both append; after step 13 the file has the same line count as the original | expected |
| `results/12_aggregation_test/run_log.txt` | 230 | 230 | 0 | 0 | start timestamp, path, `Runtime: 35.7 s` → `27.7 s` | expected |
| `results/13_controls_ci/run_log.txt` | 282 | 282 | 0 | 0 | start timestamp, paths, runtime 71.7 → 65.0 s | expected |
| `results/tessera/t05_controls_ci/run_log.txt` | 236 | 236 | 0 | 0 | start timestamp, paths, runtime 46.2 → 41.4 s | expected |

`results/04_validate_szif/run_log.txt` is byte-identical (it prints no paths or times).

### 3.2 `data/processed/lpis_filtered_national_with_szif.gpkg`

Same size (11,083,776 bytes). Attribute table and geometry identical (18,718 rows, 17 columns, all cells and
WKB equal). The only difference found is the GeoPackage metadata `gpkg_contents.last_change`:
original `2026-09-30T09:21:29.686Z`, rerun `2026-10-23T13:02:00.007Z` (read with sqlite3 in read-only mode,
`compare_runs.py: gpkg_metadata`). Expected (write timestamp). This file has no consumer (01_inventory.md B.4).

### 3.3 Original files not produced by R1 (by design, run_plan.md §5)

| File(s) in `_frozen/2026-10-23/` | Reason |
|---|---|
| `outputs/geometry_*.csv` (3) | 00b SKIP |
| `results/09_s2/{run_log.txt, smoke_test_2024.csv, task_ids.txt}` | 09 not reproduced (EE) |
| `results/tessera/t00_pilot/*` (3) | t00 SKIP |
| `results/11_aef_pixel_distances/task_ids.txt` | staged (S2), sha256 equal |
| `data/processed/lpis_filtered_national.gpkg` | staged (S1), sha256 equal |
| `results/11_aef_pixel_distances/nohup_retry_failed.out`, `results/13_controls_ci/nohup.stdout`, `results/tessera/t01_extract/nohup.log`, `results/tessera/t03_pixel_distances/nohup_full_run.out`, `results/tessera/t05_controls_ci/nohup.stdout` | shell redirects, no producing script (01_inventory.md B.4) |

## 4. Classification of discrepancies, step-specific confirmations, staleness

### 4.1 Discrepancy classes

| Discrepancy | Class | Evidence |
|---|---|---|
| Path prefixes, timestamps, runtimes, warning line numbers in 10 logs | expected (not a discrepancy) | section 3.1; line shifts = lines added by commit 7b49735 (`git diff 8188673 7aba836 -- src/07_dose_response.py`: +2 lines (sys.path insert and config import) at 07:61-62; 10 and t02 likewise) |
| Append-mode history in t01, t03, 11 logs | expected | section 3.1 |
| gpkg `last_change` timestamp | expected | section 3.2 |
| 11 A.2 block: 0/28 vs 26/28 tasks COMPLETED | **B** (external state of the EE task registry, not data). Cause (task history expiry) UNVERIFIED; no extra EE call was made | rerun log lines 32-61; frozen log 458-463; `runs/R1_20261023/ee_calls.log` |
| Any data value | none found | sections 1-2 |

No class C, D or E discrepancy exists between R1 and the original outputs. PYTHONHASHSEED was unset in R1
(RUN_MANIFEST.md) and every bootstrap output is byte-identical, so no set-order or thread-order
nondeterminism is visible at the precision of the CSV files.

### 4.2 Step 10 (`11 --parse`): EE task status does not affect the parquet

- `getTaskStatus` results are used only in `verify_pixel_csv_inputs` (src/11_aef_pixel_distances.py:1025-1058):
  they build `completed_descs` (11:1037-1040), which is compared with the disk glob for logging
  (11:1042-1058). Nothing is returned or stored.
- The parse itself reads `sorted(glob.glob(CSV_DIR / "aef_pixel_national_chunk*.csv"))` (11:1124), i.e. all 26
  files on disk, independent of task states. The rerun log reports `Found 26 chunk file(s)` (rerun run_log.txt:86).
- Outputs: `data/processed/agg/aef_pixel_distances.parquet` (3,244,838 rows, 12 columns) and
  `zero_pixel_parcels.csv` (1 row, ID [redacted: parcel ID]) are sha256-identical to the originals (file table rows 69, 71).
- Confirmed: the 0/28 status changes only the A.2 cross-check text.

### 4.3 Step 14 (`13_controls_ci`) run twice

- Attempt 1 (started 13:09:02Z, `logs/14_13_interrupted_attempt1.log`, 2 lines) was killed by the runner's
  wrapper. Attempt 2 started 13:11:49Z (`logs/14_13.log`) and finished with exit 0 (steps.csv row `14_13`).
- All 9 step-14 outputs have mtimes between 15:11:52 and 15:12:55 CEST (13:11:52-13:12:55Z), i.e. they were
  written by attempt 2 (`ls --time-style=full-iso`). The output set is complete: `lpis_dates.csv`, the 6 CSVs,
  `figures/A1_profile.png`, `run_log.txt`.
- The run_log ends with `DONE` / `Runtime: 65.0 s`; `logs/14_13.log` equals the run_log plus the CMD line.
- All 9 outputs are sha256-identical to the originals.
- t05 (step 15) started at 13:12:55Z, after attempt 2 had finished, so it read attempt-2 `lpis_dates.csv` and
  `A1_event_time_profile.csv`. Its outputs are also identical to the originals.
- Attempt 1 left no output behind that differs: every file it could have written was overwritten by attempt 2
  and is identical to the original.

### 4.4 Staleness flags of 01_inventory.md section C, resolved by R1

| Step flagged in C | Flag | R1 result |
|---|---|---|
| 04 | outputs older than script mtime; content judged identical | **Resolved.** The current 04 reproduces all 11 original 04 outputs byte for byte (file table rows 3-13). The original outputs therefore correspond to the current code |
| 09 | apparent only (Drive timestamps −9 h) | not rerun (EE); not testable in R1 |
| 11 | export-side artefacts (pixel CSVs, task_ids) from an earlier code version; the first export's version UNVERIFIED | **Partly resolved.** `--parse` reproduces the parquet and `zero_pixel_parcels.csv` byte for byte. The export side was not rerun (D3), so the flag on the pixel CSVs remains open |
| t03 | pyc of 13:41 differs; parts written after the last edit | merge reproduced the pixel parquet byte for byte; extraction loop not rerun (D4) |

## 5. Section 3.2 decision rule under two readings (additional task a)

Rule as coded: (i) `auc_2024 ci_low_two_stage > 0.5`; (ii) `contrast ci_low_two_stage > 0`; (iii) z-version
`ci_low_two_stage > 0.5` (src/13_controls_ci.py:311-313 AEF, 463-465 S2; t05 and 12/t04 equivalents; rule text
13:131-141, which states lower bounds for all three conditions). The earliest written rule (user prompt of
Cursor transcript `b4ba70af`, 2026-10-07) already says "two-stage CI lower bound" for all three conditions
(`grep -o "PRE-DECLARED DECISION RULE.\{0,900\}"` on that transcript).

- **Reading L** = (ii) and (iii) on the two-stage lower bounds (as coded).
- **Reading P** = (ii) contrast point estimate > 0 and (iii) z-version point AUC > 0.5 (draft C21 wording).
- Condition (i) is as coded in both readings.

Source: `tools/verify/decision_rule.py` on the R1 verdict tables `results/13_controls_ci/MAIN_verdict.csv`,
`results/tessera/t05_controls_ci/MAIN_verdict.csv`, the `summary` rows of both `A2_stability.csv`, and
`results/12_aggregation_test/AGG_verdict.csv` / `results/tessera/t04_aggregation_test/AGG_verdict.csv`.
39 verdict rows. Some rows repeat others: the A2 `all` rows and the AGG `parcel_mean` rows repeat the MAIN rows.
- The stored `cond*` booleans reproduce reading L in **all 39 rows**.
- The **original** verdict tables are byte-identical and give the same result in both readings
  (`original identical in all readings and values: True`).

### 5.1 Summary per table and model (number of rows passing)

| Table | Model | rows | (i) | (ii) L | (iii) L | **all L** | (ii) P | (iii) P | **all P** |
|---|---|---|---|---|---|---|---|---|---|
| MAIN_verdict (13) | AEF d_raw / z_parcel | 1 | 0 | 0 | 0 | **0** | 1 | 1 | **0** |
| MAIN_verdict (13) | Sentinel-2, 12 scores / constructed z | 12 | 0 | 0 | 0 | **0** | 0 | 0 | **0** |
| MAIN_verdict (t05) | TESSERA d_raw cosine, euclidean | 2 | 1 | 0 | 0 | **0** | 2 | 2 | **1** (cosine) |
| A2_stability summary (13) | AEF, 3 parcel sets | 3 | 0 | 0 | 0 | **0** | 3 | 2 | **0** |
| A2_stability summary (t05) | TESSERA, 3 parcel sets | 3 | 2 | 0 | 0 | **0** | 2 | 2 | **2** (all, excl_culture_change) |
| AGG_verdict (12) | AEF pixel aggregates (9) | 9 | 2 | 0 | 0 | **0** | 7 | 8 | **2** (p90_V0, p90_V1; secondary) |
| AGG_verdict (t04) | TESSERA pixel aggregates (9) | 9 | 7 | 0 | 0 | **0** | 7 | 7 | **7** (parcel_mean, primary pmean_V0, pmed_V0, p90_V0, pmean_V1, pmed_V1, p90_V1) |

Results:
- **Reading L (as coded):** no model and no score passes. Every row fails (ii) and (iii). The largest contrast
  lower bound is −0.019459855092662567 and the largest z lower bound is 0.46804417392417363 (both AEF A2
  `excl_culture_change`).
- **Reading P (draft wording):** these pass:
  - TESSERA parcel-level d_raw (cosine), in MAIN, in A2 `all` and in A2 `excl_culture_change`;
  - the TESSERA pixel-aggregation primary score pmean_V0 and 5 TESSERA secondary aggregates;
  - two AEF secondary pixel aggregates (p90_V0, p90_V1).
- **Fail under both readings:** AEF parcel d_raw (fails (i): lower bound 0.46128915248331076) and the AEF
  pixel primary pmean_V0 (fails (i): 0.484423710756056). All 12 Sentinel-2 scores fail: every contrast < 0
  and every z AUC < 0.5.
- **The reading therefore changes the TESSERA verdict** from "no signal" (L) to "signal" (P), for the
  parcel-level main score and for the pixel-aggregation primary score.

### 5.2 Full table (R1; values copied with round-trip precision)

| source | model | score | parcel set | z-version | AUC 2024 [two-stage lo] | (i) | contrast [lo] | (ii) L | (ii) P | z AUC [lo] | (iii) L | (iii) P | all L | all P |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 13_controls_ci/MAIN_verdict.csv | AEF | d_raw (cosine) | all | z_parcel | 0.519745775649421 [0.46128915248331076] | fail | 0.018599194902657157 [-0.028652142478479622] | fail | PASS | 0.5249925677141503 [0.46309188241578786] | fail | PASS | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_NDVI_POST1 (NDVI) | all | lvl_NDVI_POST1_z | 0.4712010762444076 [0.40843568469748753] | fail | -0.04694547671012006 [-0.11465544995830791] | fail | fail | 0.4940477514964064 [0.4118735646693346] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_NDVI_POST2 (NDVI) | all | lvl_NDVI_POST2_z | 0.47513537317327764 [0.40688905166592076] | fail | -0.02198678350811667 [-0.11525489576470228] | fail | fail | 0.4831727180746073 [0.41404526377480066] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_NDVI_SUMMER (NDVI) | all | lvl_NDVI_SUMMER_z | 0.4780285560474702 [0.4233929029830438] | fail | -0.014664704070105838 [-0.06847366788078901] | fail | fail | 0.4908565541443312 [0.44415992133827525] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_CIre_POST1 (CIre) | all | lvl_CIre_POST1_z | 0.471451365641523 [0.4122244781706497] | fail | -0.04386637566605711 [-0.1033813872392549] | fail | fail | 0.4914443381322178 [0.42194155336490735] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_CIre_POST2 (CIre) | all | lvl_CIre_POST2_z | 0.473267875782881 [0.40703084649640947] | fail | -0.011449504381554343 [-0.09657128053314591] | fail | fail | 0.48160526795932923 [0.41036355066658114] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | lvl_CIre_SUMMER (CIre) | all | lvl_CIre_SUMMER_z | 0.469286580907462 [0.41254116464534246] | fail | -0.027809536850032568 [-0.08478971768377769] | fail | fail | 0.4811899357705124 [0.4321069681116667] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_NDVI_POST1 (NDVI) | all | did_NDVI_POST1_z | 0.46101948225246864 [0.4197796638237606] | fail | -0.06328877060939347 [-0.11852452900830156] | fail | fail | 0.4562638568261297 [0.40928262759982525] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_NDVI_POST2 (NDVI) | all | did_NDVI_POST2_z | 0.46220906547893864 [0.41169286286340345] | fail | -0.03192813735323613 [-0.10090974992866855] | fail | fail | 0.45085555113410264 [0.39825811841597714] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_NDVI_SUMMER (NDVI) | all | did_NDVI_SUMMER_z | 0.47074070115433947 [0.41968802491019075] | fail | -0.0259229064760233 [-0.08685356184130118] | fail | fail | 0.4653341604481016 [0.41659694490892885] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_CIre_POST1 (CIre) | all | did_CIre_POST1_z | 0.4737656792100347 [0.4294959558716738] | fail | -0.04590722914111056 [-0.09990101898287773] | fail | fail | 0.4820804095906379 [0.43505077276737664] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_CIre_POST2 (CIre) | all | did_CIre_POST2_z | 0.47810579107936596 [0.41659380985432787] | fail | -0.004826243436190869 [-0.08489337348107447] | fail | fail | 0.48247209747408715 [0.42256785754775156] | fail | fail | **fail** | **fail** |
| 13_controls_ci/MAIN_verdict.csv | Sentinel-2 | did_CIre_SUMMER (CIre) | all | did_CIre_SUMMER_z | 0.4767350719680775 [0.4197496136012556] | fail | -0.02246122329528827 [-0.08579558625269457] | fail | fail | 0.4679523435932055 [0.4136711109256277] | fail | fail | **fail** | **fail** |
| t05_controls_ci/MAIN_verdict.csv | TESSERA | d_raw (cosine) | all | z_parcel_cosine | 0.5801499608552128 [0.5189035244765486] | PASS | 0.02268137757366906 [-0.04019433121599123] | fail | PASS | 0.5104318840345765 [0.4302138134365153] | fail | PASS | **fail** | **PASS** |
| t05_controls_ci/MAIN_verdict.csv | TESSERA | d_raw (euclidean) | all | z_parcel_euclidean | 0.5328533725050243 [0.46898983516348547] | fail | 0.017871007837028552 [-0.06091891641830753] | fail | PASS | 0.5001896706188105 [0.4107011179177899] | fail | PASS | **fail** | **fail** |
| 13_controls_ci/A2_stability.csv | AEF | d_raw (cosine) | all | z_parcel | 0.519745775649421 [0.46128915248331076] | fail | 0.018599194902657157 [-0.028652142478479622] | fail | PASS | 0.5249925677141503 [0.46309188241578786] | fail | PASS | **fail** | **fail** |
| 13_controls_ci/A2_stability.csv | AEF | d_raw (cosine) | excl_culture_change | z_parcel | 0.5523720287996844 [0.48395375656655976] | fail | 0.03763027254495843 [-0.019459855092662567] | fail | PASS | 0.5313640398461387 [0.46804417392417363] | fail | PASS | **fail** | **fail** |
| 13_controls_ci/A2_stability.csv | AEF | d_raw (cosine) | stable_full_only | z_parcel | 0.5730175816289917 [0.4577903091060986] | fail | 0.014603516325798482 [-0.15731890091590342] | fail | PASS | 0.4944384642985289 [0.2944244379683597] | fail | fail | **fail** | **fail** |
| t05_controls_ci/A2_stability.csv | TESSERA | d_raw_cosine (cosine) | all | z_parcel_cosine | 0.5801499608552128 [0.5189035244765486] | PASS | 0.02268137757366906 [-0.04019433121599123] | fail | PASS | 0.5104318840345765 [0.4302138134365153] | fail | PASS | **fail** | **PASS** |
| t05_controls_ci/A2_stability.csv | TESSERA | d_raw_cosine (cosine) | excl_culture_change | z_parcel_cosine | 0.5990424597849676 [0.5277931191575507] | PASS | 0.025349966038798577 [-0.040421740335341516] | fail | PASS | 0.5073637824495137 [0.4192524301381495] | fail | PASS | **fail** | **PASS** |
| t05_controls_ci/A2_stability.csv | TESSERA | d_raw_cosine (cosine) | stable_full_only | z_parcel_cosine | 0.5554359526372443 [0.4360816696195109] | fail | -0.07947613921779684 [-0.18091312794893147] | fail | fail | 0.34391819160387516 [0.22675128772309405] | fail | fail | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | parcel_mean | all | z of parcel_mean | 0.519745775649421 [0.46128915248331076] | fail | 0.018599194902657157 [-0.028652142478479622] | fail | PASS | 0.5249925677141503 [0.46309188241578786] | fail | PASS | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | pmean_V0 [primary] | all | z of pmean_V0 | 0.5403874430526205 [0.484423710756056] | fail | 0.016564757305736033 [-0.03199093468815218] | fail | PASS | 0.5229436672907108 [0.45767130042544446] | fail | PASS | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | pmed_V0 | all | z of pmed_V0 | 0.5372176735740055 [0.47773577929777444] | fail | 0.018552592461653528 [-0.029601781450052107] | fail | PASS | 0.5249041837743156 [0.4602539612299852] | fail | PASS | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | p90_V0 | all | z of p90_V0 | 0.5535325453771182 [0.5030531008680994] | PASS | 0.0134889961994904 [-0.035605753751369325] | fail | PASS | 0.5146837863679825 [0.4515296416038134] | fail | PASS | **fail** | **PASS** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | exc_V0 | all | z of exc_V0 | 0.503230031255775 [0.4815346830471772] | fail | -0.024989353752701837 [-0.04828600291752467] | fail | fail | 0.4761546723952739 [0.3654217993503708] | fail | fail | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | pmean_V1 | all | z of pmean_V1 | 0.5515873594563457 [0.48967416054727214] | fail | 0.027506452977119178 [-0.021846161864397865] | fail | PASS | 0.5231942601315387 [0.4622911165518209] | fail | PASS | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | pmed_V1 | all | z of pmed_V1 | 0.5504207195251776 [0.48707274907111786] | fail | 0.029107666282647715 [-0.02039140179386605] | fail | PASS | 0.5279920668484681 [0.46601568157130757] | fail | PASS | **fail** | **fail** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | p90_V1 | all | z of p90_V1 | 0.5654995406355271 [0.5081092821463177] | PASS | 0.024289443366922847 [-0.024234653169281736] | fail | PASS | 0.5188776923862162 [0.4548151373981178] | fail | PASS | **fail** | **PASS** |
| 12_aggregation_test/AGG_verdict.csv | AEF pixel-agg | exc_V1 | all | z of exc_V1 | 0.5022968223644875 [0.4757938385192047] | fail | -0.015554226882300681 [-0.03736289874217959] | fail | fail | 0.5077380952380952 [0.3547619047619048] | fail | PASS | **fail** | **fail** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | parcel_mean | all | z of parcel_mean | 0.5801499608552128 [0.5189035244765486] | PASS | 0.02268137757366906 [-0.04019433121599123] | fail | PASS | 0.5104318840345765 [0.4302138134365153] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | pmean_V0 [primary] | all | z of pmean_V0 | 0.59546888998297 [0.535690985317909] | PASS | 0.012960556582377603 [-0.047494862132417805] | fail | PASS | 0.5046206991178298 [0.41916754766137904] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | pmed_V0 | all | z of pmed_V0 | 0.5923453780902187 [0.5300260377604404] | PASS | 0.012456920556259465 [-0.047764091417535584] | fail | PASS | 0.5045884147571813 [0.4223304221087355] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | p90_V0 | all | z of p90_V0 | 0.5982937715397219 [0.5374374572112883] | PASS | 0.007438316693435643 [-0.049340702961316964] | fail | PASS | 0.5001654573483241 [0.417421441288371] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | exc_V0 | all | z of exc_V0 | 0.5296087942598406 [0.49334594316262065] | fail | -0.00469011049322432 [-0.04785689953361308] | fail | fail | 0.41347626339969373 [0.32291614299051996] | fail | fail | **fail** | **fail** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | pmean_V1 | all | z of pmean_V1 | 0.5983712588933968 [0.5324505127482572] | PASS | 0.023093432116187418 [-0.04117720965579116] | fail | PASS | 0.5164638090198154 [0.4278664948784308] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | pmed_V1 | all | z of pmed_V1 | 0.5928588228376551 [0.5267029003881162] | PASS | 0.021964485211971585 [-0.041754886222588855] | fail | PASS | 0.5144352325513024 [0.4264863428881891] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | p90_V1 | all | z of p90_V1 | 0.6099400246957135 [0.5450802052838924] | PASS | 0.020988416534368226 [-0.04222888890736511] | fail | PASS | 0.5203004645146116 [0.43174565004790494] | fail | PASS | **fail** | **PASS** |
| t04_aggregation_test/AGG_verdict.csv | TESSERA pixel-agg | exc_V1 | all | z of exc_V1 | 0.5109660727935555 [0.47615599474442477] | fail | -0.017126771329452617 [-0.04946452308636162] | fail | fail | 0.48302954116907604 [0.3459930861093652] | fail | fail | **fail** | **fail** |

## 6. MISMATCHes: staleness and class (additional task c)

**Run comparison (R1 vs original):** no MISMATCH. The only non-expected difference is the 11 A.2 log text
(class B, section 4.1). 01_inventory.md C flagged 11's export-side artefacts as possibly produced by an
earlier code version. The parse outputs that R1 regenerated are identical, so that flag does not apply to them.

**Claims ledger (docs/audit/04_claims_ledger.csv):** 79 rows. MATCH 68, MISMATCH 3, AMBIGUOUS 4,
NOT_COMPUTED_BY_CODE 3, NOT_FOUND 1. In all three MISMATCHes the draft text differs from the code. The
original and rerun outputs agree with each other and with the code.

| claim | draft | code / output (original = rerun) | stale per 01_inventory C? | class | evidence |
|---|---|---|---|---|---|
| C21b | (ii) "contrast against pseudo-years > 0" | contrast two-stage CI **lower bound** > 0 | no (13 and t05: "after code and inputs", C row "12, t04, t04c, 13, t05 OK"; pyc bytecode-identical) | E, draft-side: no code version, rule text or output with a point-estimate condition was found. The first rule text (transcript b4ba70af, 2026-10-07) already uses lower bounds | src/13_controls_ci.py:131-141, 312, 464; MAIN_verdict.csv `cond2_contrast_ci_low_gt_0` |
| C21c | (iii) "z-version > 0.5" | z-version two-stage CI **lower bound** > 0.5 | no | E, draft-side (as C21b) | 13:313, 465; `cond3_z_auc2024_ci_low_gt_0p5` |
| C25a | positive control: change took effect "2020-2024" | change_year 2019-2024 (714 of 4,435 positives in 2019) | no | E, draft-side: the A1 rule text (13:143-155) and the 2026-10-12 prompt (transcript 2f7ac540: "change_year = year(KULTURAOD), in 2019–2024") both say 2019-2024 | controls.py:121-129; 13:570-574; results/13_controls_ci/run_log.txt:206-212 |

Class D or E items in the pipeline itself: none from the comparison. One finding from task b corrects
01_inventory.md E.8 (05_sanity_checks.md B):
- of the two parcels affected by the leading-zero miss, **[redacted: parcel ID]** is a claimed orchard and stays label 0;
- **[redacted: parcel ID]** is labelled 1 through two other SZIF records. It loses only the declared area of the unmatched record [key and area redacted in the release audit].

This is a known issue (E.8), not a new class.

## 7. Blind recomputation (task 4): see 05_sanity_checks.md section C

Agreement in brief:
- 16 within-district stratified AUCs (AEF d_raw, loo_d_2019..2023, z_parcel, d_excess, d_mahal; TESSERA d_raw,
  loo_d_2019..2023, z_parcel) were recomputed from the definitions. Every one equals the pipeline value
  exactly (bitwise equality of the float64 repr).
- d_raw for 5 random orchards from the raw embeddings agrees to ≤ 2.220446049250313e-16 (AEF and TESSERA).
- Renormalising the centroid changes d_raw by ≤ 2.220446049250313e-16 (cosine is scale invariant).
- The verifier's own district-bootstrap CI differs from the pipeline's CI_fixed by ≤ 0.0016288587012978084 (below the 0.002 flag). Cause: a
  different RNG draw scheme (integer index resampling vs `rng.multinomial` counts, embed_eval.py:26-34). It is
  not a discrepancy.
