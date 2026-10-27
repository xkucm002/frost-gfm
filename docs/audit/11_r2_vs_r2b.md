# 11 R2 vs R2b: file-by-file comparison (phase 3c, task 4a)

Runs: R2 `runs/R2_20261023/` (HEAD 0a97ec9) and R2b `runs/R2b_20261027/` (HEAD 65461fe). Code changes between
them: ad466d3 (D16, script 12 on the common orchards), 2f4fd8d (D18, A1 rule text in the 13/t05 logs and the A2
pseudo-row score label in `src/common/controls.py`), 744dc41 (post-hoc step 15, D22). Written by the
results-verifier on 2026-10-27. Both run directories were only read.

## 1. Method (own comparison, not the runner's)

- `tools/verify/compare_r2_r2b.py --a runs/R2_20261023 --b runs/R2b_20261027 --out docs/audit/11_evidence/r2_vs_r2b_files.csv`:
  every regular file under `data/processed`, `results`, `outputs` (and, as extra information, the staged files
  under `data/raw`) of either run; `filecmp.cmp(shallow=False)` byte comparison plus sha256 and size of both sides
  (the script asserts that byte equality and hash equality agree). One row per relative path.
- `tools/verify/r2_vs_r2b_details.py --a runs/R2_20261023 --b runs/R2b_20261027` (log
  `docs/audit/11_evidence/r2_vs_r2b_details.log`): content checks of every differing file (sections 1-6 of the log).
- `tools/verify/scatter_png_check.py` (log `docs/audit/11_evidence/scatter_png_check.log`): one file expected to
  change that did not (section 4).
- Commands were run from the repo root as `PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B ...`.

Result (`compare_r2_r2b.py` stdout):

```
output           different  32
output           identical  90
output           only_in_b  5
staged data/raw  identical  6
```

`outputs/` does not exist in either run (`ls runs/R2b_20261027/outputs runs/R2_20261023/outputs`: No such file or
directory). No file exists only in R2. The lists of differing and R2b-only files are identical to the runner's F.8 list in
`runs/R2b_20261027/RUN_REPORT.md` (`diff` of the two sorted lists: empty for both).

## 2. Every differing file and why

Allowed to differ (prompt 05_cleanup_R2b.md task 4a): `results/12_aggregation_test/**`, t04
`COMPARE_aggregation.csv`, the A2 label column, run logs, new `results/15_district_influence/*`. Every differing file
falls into one of these classes; one further file (the gpkg) differs in bytes only.

| # | File (relative to the run dir) | Size R2 / R2b | Class | Explanation | Evidence |
|---|---|---|---|---|---|
| 1 | `data/processed/lpis_filtered_national_with_szif.gpkg` | 11083776 / 11083776 | bytes only (not in the allowed list; content equal) | The only differing SQLite cell is `gpkg_contents.last_change` (write timestamp, '2026-10-23T18:52:49.858Z' vs '2026-10-27T12:02:53.048Z'); all 13 tables compared row by row, the 12 others (feature table 18,718 rows, R-tree tables, SRS, extensions) identical. geopandas: shape (18718, 17) both, same columns, CRS EPSG:5514 both, `GeoDataFrame.equals` True, WKB of every geometry equal. The file is written by 02b and read by no step (docs/PIPELINE.md: "unused"). | details.log section 2 |
| 2 | `results/04_validate_szif/run_log.txt` | 11459 / 11460 | run log | Line 41 only: run-directory name in a "Saved ..." path. Identical after replacing the run-dir name. | details.log section 1 (0 lines after normalisation); `diff`: hunk `41c41` |
| 3 | `results/05_robustness/run_log.txt` | 10165 / 10166 | run log | Line 12: run-dir name in a "Loaded ..." path. | same; hunk `12c12` |
| 4 | `results/06_chmi/run_log.txt` | 40273 / 40283 | run log | Lines 161, 166, 192, 385-388, 419, 449-450: run-dir name in output paths. | same; 0 lines after normalisation |
| 5 | `results/07_dose_response/run_log.txt` | 67059 / 67061 | run log | Lines 5-6: input paths. | same |
| 6 | `results/10_s2/run_log.txt` | 151144 / 151147 | run log | Lines 6-8: input paths. | same |
| 7 | `results/14_descriptives/run_log.txt` | 1430 / 1432 | run log | Lines 4, 21: output paths. | same |
| 8 | `results/tessera/t02_validate/run_log.txt` | 44568 / 44569 | run log | Line 24: gpkg path. | same |
| 9 | `results/13_controls_ci/run_log.txt` | 36439 / 36434 | run log (D18) | After normalisation 3 lines differ: line 3 start time (2026-10-23T21:01:05 -> 2026-10-27T13:10:38), line 20 A1 rule text (D18: "change_year in 2019–2024 ... considered sensitive ... if the stratified AUC two-stage CI lower bound is > 0.5" -> "change_year in 2020–2024 (primary, D6); 2019–2024 as sensitivity ... reported ...; no pass/fail verdict is drawn."), line 358 runtime (184.3 s -> 190.4 s). | details.log section 1 (6 diff lines printed) |
| 10 | `results/tessera/t05_controls_ci/run_log.txt` | 26993 / 26987 | run log (D18) | Same three kinds: line 3 start time, line 18 A1 rule text (same new text), line 314 runtime (115.1 s -> 120.0 s). | details.log section 1 |
| 11 | `results/tessera/t04_aggregation_test/run_log.txt` | 47166 / 47168 | run log (D16 via 12) | Start times (lines 3 and 394), runtime (line 391: 81.6 s -> 85.7 s), and lines 402-410: the 9 AEF rows of the compare-only table, read from 12's `AGG_verdict.csv` (changed by D16). The TESSERA rows of the log are unchanged. | details.log section 1 (28 diff lines printed) |
| 12 | `results/tessera/t04_aggregation_test/COMPARE_aggregation.csv` | 3912 / 3913 | D16 via 12 (allowed) | 18 rows both. The 9 TESSERA rows are identical (`DataFrame.equals` True). The 9 AEF rows equal the same run's `results/12_aggregation_test/AGG_verdict.csv` (score and boolean columns string-equal; numeric columns max \|diff\| 9.71445146547012e-17, COMPARE stores fewer digits) in both R2 and R2b. | details.log section 5 |
| 13 | `results/13_controls_ci/A2_stability.csv` | 5425 / 5440 | A2 label (D18, allowed) | Shape (24, 30) both. 15 differing cells, all in column `score`, all in the 15 `kind = pseudo` rows (parcel_set all, excl_culture_change, stable_full_only; 5 years each): `d_event_m` -> `loo_d_<year>` (checked for each row against its `year`). Every other cell, including every number, string-equal. | details.log section 3 |
| 14 | `results/tessera/t05_controls_ci/A2_stability.csv` | 5722 / 5737 | A2 label (D18, allowed) | Same: 15 cells of column `score` in the 15 pseudo rows, `d_event_m_cosine` -> `loo_d_<year>_cosine`; all numbers string-equal. | details.log section 3 |
| 15-23 | `results/12_aggregation_test/{AGG_auc, AGG_contrast, AGG_descriptive, AGG_diff_vs_parcel_mean, AGG_pseudo_years, AGG_verdict}.csv`, `tau.txt`, `run_log.txt`, `figures/auc_by_year.png` | e.g. AGG_auc 8022 / 8007 | D16 (allowed) | Same headers and row counts (AGG_auc 64 lines, AGG_contrast 10, AGG_descriptive 109, AGG_diff 17, AGG_pseudo 46, AGG_verdict 10 in both). Populations: V0 rows n/n_damaged 4800/2222 -> 4792/2219, V1 rows 3898/2070 -> 3891/2067; eligible districts 19 (V0) and 16 (V1) in both. AGG_descriptive: per-class n now the common population (e.g. V0 2019 pmean: chmelnice 2448 -> 2413, ovocný sad 4800 -> 4792, vinice 11469 -> 11427). tau 0.09812399744987488 -> 0.09826000034809113. Log: D16 lines (20, 35-37, 39-40), counts and the numeric tables; categorised with numbers masked, every differing line is a table row or count line of the same form. Independent check: the AGG parcel_mean rows (6 raw years + parcel_mean_z) and the parcel_mean contrast row are string-equal to 13 `MAIN_auc_two_stage.csv` (d_raw, loo_d_Y, z_parcel) and `MAIN_contrast.csv` (unmatched d_raw) in R2b (all False in R2). Recomputation from `aef_pixel_distances.parquet` (own code): tau and the pmean_V0 2024 within-district AUC reproduce R2b with the common orchards (0.5398629760692876, tau 0.09826000034809113) and R2 with all orchards (0.5403516391596693, tau 0.09812399744987488), \|diff\| 0.0 for each. | details.log sections 4 and 6 |
| 24-32 | `results/12_aggregation_test/sens_excl_east18/` (the same 9 files) | e.g. AGG_auc 8018 / 8031 | D16 (allowed) | Same structure. n 4528/2194 -> 4521/2191 (V0), 3737/2047 -> 3730/2044 (V1); log line "orchards 4792 -> 4521" (R2: 4800 -> 4528; one of the 8 removed orchards lies east of 18° E) and the new line "D16: eligible districts after the east filter: 19 (subset of common_eligible_districts.csv; dropped [])". tau 0.09826280176639537 -> 0.09839800000190735. Not recomputed independently. | details.log sections 1 and 4; `diff` of the normalised logs |
| 33-37 | `results/15_district_influence/{district_weights, equal_weights, lodo, lodo_summary}.csv`, `run_log.txt` | - / 11732, 775, 12552, 1518, 4288 | new (D22, allowed) | Post-hoc step 18. Rows 138 / 8 / 138 / 8 (runner F.9), `post_hoc` = "post hoc" in every row, every log line prefixed `[post hoc]`. Independent check of E1 LODO in section 5. | `runs/R2b_20261027/results/15_district_influence/run_log.txt` |

Decision-rule booleans that changed with D16 (`AGG_verdict.csv`, details.log section 5): 12 main `exc_V1`
`cond3_z_auc2024_point_gt_0p5` True -> False; 12 east-of-18 `pmean_V0` `cond1_auc2024_ci_low_gt_0p5` True -> False
(R2 lower bound 0.5001771228819193, R2b 0.4995722406251282). No other boolean changed.

**Unexplained differences: none.** Every differing byte is explained by D16, D18, the run-directory name, start
times / runtimes, or (gpkg) the GeoPackage write timestamp.

## 3. Identical files (90 outputs + 6 staged inputs)

Every other output is byte-identical, in particular: `data/processed/{common_population, common_eligible_districts,
szif_ground_truth_by_dpb, frost_dose_parcels, lpis_dates}.csv`, `chmi_daily_2019_2024.parquet`, the staged
`lpis_filtered_national.gpkg`, `agg/aef_pixel_distances.parquet`, `tessera/tessera_pixel_distances.parquet`; all
files of 04, 05, 06, 07, 10, 14, t02 except their logs; all t04 files except the log and `COMPARE_aggregation.csv`;
every 13 and t05 file except the log and `A2_stability.csv` (so E1, E2, F10 rows, label-noise bounds, decision
rule, A1, S2 paired tables are unchanged); `results/00c/aef_versions.csv`; staged
`data/raw/tessera/v1.1_dclimate/tessera_{2019..2024}.parquet`. Per-directory counts and hashes:
`docs/audit/11_evidence/r2_vs_r2b_files.csv`.

Primary estimands, strings from both runs (identical files): E1 AEF 0.5194952090099698 [0.4690549345136519,
0.5767030264283335]; E1 TESSERA 0.5813418003781085 [0.5250053420532047, 0.6251973697818519]; E2 AEF
0.01758204469436242 [-0.025539864439479466, 0.053099828647664646]; E2 TESSERA 0.021479470648116727
[-0.03721600508507253, 0.07626121384555472] (`results/13_controls_ci/MAIN_auc_two_stage.csv` / `MAIN_contrast.csv`,
`results/tessera/t05_controls_ci/...`; table in 09 diff note item 4).

## 4. Observation: a 12 file expected to change that did not

`results/12_aggregation_test/figures/parcel_mean_vs_pmean_V0_scatter.png` is byte-identical (sha256 e782050e38a5b8d3...,
`manifest.csv` line 84 in both runs) although R2b plots 4,792 instead of 4,800 orchards. The R2b file was rewritten in the run
(mtime 2026-10-27 13:09:05). `tools/verify/scatter_png_check.py` re-renders the plot from the data with the settings of
`src/12_aggregation_test.py:599-612` (figsize 6x6, alpha 0.5, s 12, DPI 300): the 4,800-point render and the 4,792-point
render both have exactly the pipeline sha256 (equal True for both runs) and differ in 0 pixels. The 8 non-common orchards
lie in the dense part of the cloud (7-48 other orchards within 0.0005 in both coordinates each); removing 8 random
interior orchards (seed 42, 5 draws) changes 10, 26, 246, 312 and 533 pixels, so the render is sensitive in general, and the
identity is a property of where these 8 points fall (overplotting), not a stale file. The
`sens_excl_east18/figures/parcel_mean_vs_pmean_V0_scatter.png` is also identical (`manifest.csv` line 94); it was not
re-rendered here. Code check (2026-10-27, no re-render): with `--exclude-east-of-18` the figure is drawn by the same
`step8_figures` (`src/12_aggregation_test.py:599-612`) from `label_s` = the orchards of `meta_orch` after the east filter
(`:647-649`, centroid lon > 18.0; `:671`): x = parcel_mean d_raw 2024 (`RAW["parcel_mean"]`, `:327-330`), y = pmean_V0 2024
(`PRIMARY_SCORE`, `:100`), points where both are finite, in `meta_orch` row order, coloured by label, DPI 300 (`:104`).
pmean is the plain mean of the V0 pixel distances with NaN below 5 pixels and does not depend on tau or on the population
(`src/common/agg_eval.py:157-162`; tau enters only `exc`, `:154`). So R2 (all orchards minus east) and R2b (common orchards
minus east, D16) differ in exactly the non-common orchards west of 18 deg E with finite x and y: 7 of the 8 non-common
orchards ([redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID]; centroid lon 13.92-14.24; [redacted: parcel ID] lies east of
18 deg E and is excluded in both runs), all with >= 14 finite 2024 pixel distances (read-only check of
`runs/R2b_20261027/data/processed/agg/aef_pixel_distances.parquet` and `results/04_validate_szif/parcel_scores.csv`). Byte identity
is therefore NOT implied by the code; it is expected only through the same overplotting as the main figure (the 7 points have
7-47 east-filtered common orchards within 0.0005 in both coordinates, approximate pmean from mean d2024 with >= 5 pixels).
Observed: sha256 7bdbfa10b295b111... in both runs (`runs/R2_20261023/.../sens_excl_east18/figures/parcel_mean_vs_pmean_V0_scatter.png`
and the R2b copy), consistent with that mechanism.

## 5. Independent check of one post-hoc number (E1 LODO, AEF)

`tools/verify/lodo_check.py --run runs/R2b_20261027` (log `docs/audit/11_evidence/lodo_check.log`, per-district table
`docs/audit/11_evidence/lodo_check_E1.csv`), written from the definition (per-district Mann-Whitney AUC of `d_event_m`
on the common orchards, ties 0.5, weights n1*n0, the 19 districts of `common_eligible_districts.csv`, LODO = the weighted
mean without one district, equal weights = plain mean), without reading `src/15_district_influence.py` or
`src/common/district_influence.py` (the 15 output files had been read first):

```
AEF E1 full 0.5194952090099698; largest share 3705 0.24573012102703315; equal weights 0.5449957356871042
AEF LODO min 0.5079861219641797 (3704), max 0.5413618397797748 (3705); most influential 3705 estimate_without 0.5413618397797748 delta 0.021866630769804996
TESSERA E1 full 0.5813418003781085; largest share 3705 0.24573012102703315; equal weights 0.551879912726672
TESSERA LODO min 0.5655373343759038 (3705), max 0.5907161619148678 (3306); most influential 3705 estimate_without 0.5655373343759038 delta -0.015804466002204642
AEF: 19 LODO rows vs pipeline lodo.csv, max |diff| 0.0; full vs pipeline |diff| 0.0
TESSERA: 19 LODO rows vs pipeline lodo.csv, max |diff| 0.0; full vs pipeline |diff| 0.0
```

All values equal `results/15_district_influence/lodo_summary.csv` / `lodo.csv` / `equal_weights.csv` exactly.

Presentation note (not a result difference): `lodo_summary.csv` col `pipeline_value` for E2 and Contrast_fd ends one
digit early (AEF E2 0.0175820446943624 vs `MAIN_contrast.csv` 0.01758204469436242). `src/15_district_influence.py:144`
reads `MAIN_contrast.csv` with pandas' default float parser, which is not round-trip exact: parsing the same file with
`float_precision='round_trip'` gives 0.01758204469436242, the default parser 0.0175820446943624 (difference
-2.0816681711721685e-17; command in this session). The gate tolerance (1e-12) is unaffected; the planned number is the MAIN string.

## 6. Downstream documents regenerated

- `docs/audit/09_primary_results.md`: `tools/verify/build_09.py` (now `--run`, `--prev`) regenerated from R2b; compared with
  the committed R2 version after replacing the run-dir names, the generated body differs only in section 5 (the three
  `AGG_verdict.csv` tables of 12) and section 8 (12 tables), plus the new caption note in 1.3.
- `docs/audit/08_r1_vs_r2.csv`: `tools/verify/r1_vs_r2.py` (now `--run`, `--label`, `--compare-to`) rebuilt with R2b values
  (columns `r2b_value`, `r2b_quantity`, `source_r2b`, `changed_vs_r2`). Changed vs R2: 4 of 79 rows, C24b (AEF tau), C34d
  (AEF pixel pseudo-years), C36a (AEF pmean_V0 minus parcel_mean), C37a (AEF pixel contrast); each note carries the R2 value
  (log `docs/audit/11_evidence/r1_vs_r2b_build.log`). Regression check: the parametrised script run on R2 reproduces the
  committed R2 file except the reworded notes of C34d and C37a.
