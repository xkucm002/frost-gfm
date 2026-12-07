# Manuscript figures 1–7 and Supplementary Fig. S8

Built by `python src/figures/make_all.py` from the archived final run `runs/R2b_20261027` (docs/audit/STATUS.md: "Manuscript numbers come from R2b"). The figures only plot existing results: no AUC, bootstrap interval, score, mixed model or Earth Engine / TESSERA / CHMI extraction is recomputed. The only computations are descriptive medians / IQRs of archived parcel tables (Fig. 6; Fig. 3 as a gate), parcel centroids and station positions for the map (Fig. 1a) and counts of common orchards per district (Fig. 1b). This README is regenerated on every build.

Rebuild from a fresh shell:

```bash
cd frost-gfm                        # repository root
source .venv/bin/activate
python src/figures/make_all.py      # Phase 0 checks first; any FAIL stops the build
```

Code: `src/figures/` (`inputs.py` paths, `data.py` assembly of plotted values, `style.py` shared style, `phase0_check.py`, `figNN_*.py`, `readme.py`, `make_all.py`). Style: Elsevier widths (90 / 140 / 190 mm), Arial 7 pt (panel labels 8 pt bold), Okabe–Ito colours (AEF #0072B2, TESSERA #D55E00, Sentinel-2 #4D4D4D; vineyards #CC79A7, orchards #009E73, hop gardens #E69F00), PDF with embedded TrueType fonts (`pdf.fonttype = 42`) and PNG at 600 dpi; only the dense point layers of Fig. 1a are rasterized.

## Output files

| Figure | Content | Files | Plotted values | Size (mm) | Points plotted |
|---|---|---|---|---|---|
| Fig. 1 | Study area: (a) parcels by class, CHMI stations; (b) share of claimed orchards by district, eligible districts | `figures/fig01_study_area.pdf`, `figures/fig01_study_area.png` | `figures/fig01a_parcels_data.csv`, `figures/fig01b_districts_data.csv` | 190 × 185 | 18,633 centroids and 255 stations in (a); 77 districts in (b) |
| Fig. 2 | Workflow and matched design (schematic) | `figures/fig03_workflow.pdf`, `figures/fig03_workflow.png`, `figures/fig03_workflow.svg` | `figures/fig03_workflow_data.csv` | 190 × 136 | schematic (12 boxes, 30 grid cells) |
| Fig. 3 | GDD vs spring frost dose per year, orchards | `figures/fig02_gdd_frost_dose.pdf`, `figures/fig02_gdd_frost_dose.png` | `figures/fig02_gdd_frost_dose_data.csv` | 90 × 104 | 12 |
| Fig. 4 | Within-district AUC by year, AEF and TESSERA | `figures/fig04_auc_by_year.pdf`, `figures/fig04_auc_by_year.png` | `figures/fig04_auc_by_year_data.csv` | 190 × 66 | 24 |
| Fig. 5 | Within-district AUC 2024: 12 Sentinel-2 scores and AEF / TESSERA m̄ (single panel) | `figures/fig5_s2_auc_2024.pdf`, `figures/fig5_s2_auc_2024.png` | `figures/fig5_s2_auc_2024_data.csv` | 140 × 88 | 36 (12 rows × 3 AUCs) |
| Fig. 6 | Median cosine distance by class and year | `figures/fig06_change_by_class.pdf`, `figures/fig06_change_by_class.png` | `figures/fig06_change_by_class_data.csv` | 190 × 66 | 36 |
| Fig. 7 | Positive control: event-time profile | `figures/fig07_positive_control.pdf`, `figures/fig07_positive_control.png` | `figures/fig07_positive_control_data.csv` | 90 × 62 | 10 |
| Fig. S8 | Supplementary: paired differences Sentinel-2 − AEF and Sentinel-2 − TESSERA, 2024 | `figures/figS8_s2_paired_differences.pdf`, `figures/figS8_s2_paired_differences.png` | `figures/figS8_s2_paired_differences_data.csv` | 140 × 88 | 24 (12 rows × 2 differences) |

Phase 0 tables: `figures/phase0_inputs.csv`, `figures/phase0_checks.csv`; district-code check: `figures/fig01_district_codes.csv`.

## Input → figure mapping

| Figure | Quantity | File | Column(s) | n rows | sha256 vs archive |
|---|---|---|---|---|---|
| Fig1,all | common population: class, district, claim label | runs/R2b_20261027/data/processed/common_population.csv | ID_DPB, KULTURANAZ, OKRES_KOD, label, in_common | 18633 | OK (runs/R2b_20261027/manifest.csv) |
| Fig1,all | eligible districts | runs/R2b_20261027/data/processed/common_eligible_districts.csv | OKRES_KOD | 19 | OK (runs/R2b_20261027/manifest.csv) |
| Fig1 | parcel polygons (centroids) | runs/R2b_20261027/data/processed/lpis_filtered_national.gpkg | ID_DPB, geometry (EPSG:5514) | 18633 | OK (runs/R2b_20261027/staged_inputs.csv) |
| Fig1 | qualifying TMI stations 2024 (45 days, >= 90 %) | runs/R2b_20261027/data/processed/chmi_daily_2019_2024.parquet | WSI, date, element == TMI | 255 | OK (runs/R2b_20261027/manifest.csv) |
| Fig1 | station positions | data/raw/chmi/metadata/meta1.csv | WSI, GEOGR1 (lon), GEOGR2 (lat), BEGIN/END_DATE | 255 | OK (docs/audit/00_manifest_original.csv) |
| Fig1 | n qualifying stations (gate) | runs/R2b_20261027/results/06_chmi/interp_cv.csv | n_qualifying_stations (tmi, primary, 2024) | 1 | OK (runs/R2b_20261027/manifest.csv) |
| Fig1 | okres boundaries (OKRESY_P) | data/external/ruian/1/OKRESY_P.shp | KOD, NAZEV, geometry (EPSG:5514, cp1250) | 77 | OK (data/external/ruian/PROVENANCE.md) |
| Fig1 | okres boundaries (OKRESY_P): attribute table | data/external/ruian/1/OKRESY_P.dbf | KOD, NAZEV | 77 | OK (data/external/ruian/PROVENANCE.md) |
| Fig1 | kraj boundaries (VUSC_P) | data/external/ruian/1/VUSC_P.shp | KOD, NAZEV, geometry (EPSG:5514, cp1250) | 14 | OK (data/external/ruian/PROVENANCE.md) |
| Fig1 | kraj boundaries (VUSC_P): attribute table | data/external/ruian/1/VUSC_P.dbf | KOD, NAZEV | 14 | OK (data/external/ruian/PROVENANCE.md) |
| Fig1 | Czechia outline (STATY_P) | data/external/ruian/1/STATY_P.shp | KOD, NAZEV, geometry (EPSG:5514, cp1250) | 1 | OK (data/external/ruian/PROVENANCE.md) |
| Fig1 | Czechia outline (STATY_P): attribute table | data/external/ruian/1/STATY_P.dbf | KOD, NAZEV | 1 | OK (data/external/ruian/PROVENANCE.md) |
| Fig3 | median and IQR of GDD, TMI and TPM dose per year (common orchards) | runs/R2b_20261027/data/processed/frost_dose_parcels.csv | ID_DPB, year, gdd, tmi_fdd, tpm_fdd (rows of the 4,792 common orchards) | 86256 | OK (runs/R2b_20261027/manifest.csv) |
| Fig3 | gate: same medians written by step 17 | runs/R2b_20261027/results/17_methods_facts/season_by_year_class.csv | median, p25, p75 (population=common, KULTURANAZ=ovocný sad, variable=gdd\|tmi_fdd\|tpm_fdd) | 18 | no archived checksum |
| Fig4 | AEF parcel mean AUC by year | runs/R2b_20261027/results/13_controls_ci/MAIN_auc_two_stage.csv | score, year, auc, ci_low_two_stage, ci_high_two_stage, n, n_damaged, n_eligible (metric=cosine) | 6 | OK (runs/R2b_20261027/manifest.csv) |
| Fig4 | TESSERA parcel mean AUC by year | runs/R2b_20261027/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv | score, year, auc, ci_low_two_stage, ci_high_two_stage, n, n_damaged, n_eligible (metric=cosine) | 6 | OK (runs/R2b_20261027/manifest.csv) |
| Fig4 | AEF V0 pixel mean AUC by year | runs/R2b_20261027/results/12_aggregation_test/AGG_auc.csv | score, year, auc, ci_low_two_stage, ci_high_two_stage, n, n_damaged, n_eligible_districts (score=pmean_V0, kind=raw) | 6 | OK (runs/R2b_20261027/manifest.csv) |
| Fig4 | TESSERA V0 pixel mean AUC by year | runs/R2b_20261027/results/tessera/t04_aggregation_test/AGG_auc.csv | score, year, auc, ci_low_two_stage, ci_high_two_stage, n, n_damaged, n_eligible_districts (score=pmean_V0, kind=raw) | 6 | OK (runs/R2b_20261027/manifest.csv) |
| Fig5 | S2 vs AEF m̄ on S2 parcels (AUCs, paired difference) | runs/R2b_20261027/results/13_controls_ci/MAIN_s2_paired.csv | s2_score, n, n_eligible, s2_auc, s2_ci_*, aef_auc, aef_ci_*, diff_s2_minus_aef, diff_ci_* | 12 | OK (runs/R2b_20261027/manifest.csv) |
| Fig5 | S2 vs TESSERA m̄ on S2 parcels (AUCs, paired difference) | runs/R2b_20261027/results/tessera/t05_controls_ci/MAIN_s2_paired.csv | s2_score, n, n_eligible, s2_auc, s2_ci_*, tessera_auc, tessera_ci_*, diff_s2_minus_tessera, diff_ci_* | 12 | OK (runs/R2b_20261027/manifest.csv) |
| Fig6 | AEF parcel cosine scores (common population) | runs/R2b_20261027/results/04_validate_szif/parcel_scores.csv | ID_DPB, loo_d_2019..2023, d_event_m | 18633 | OK (runs/R2b_20261027/manifest.csv) |
| Fig6 | TESSERA parcel cosine scores (common population) | runs/R2b_20261027/results/tessera/t02_validate/tessera_parcel_scores.csv | ID_DPB, loo_d_2019..2023_cosine, d_event_m_cosine | 18633 | OK (runs/R2b_20261027/manifest.csv) |
| Fig6 | gate: p_Y medians written by 04 | runs/R2b_20261027/results/04_validate_szif/descriptive_by_class.csv | KULTURANAZ, variable=loo_d_Y, median, q25, q75 | 15 | OK (runs/R2b_20261027/manifest.csv) |
| Fig6 | gate: p_Y medians written by t02 | runs/R2b_20261027/results/tessera/t02_validate/T_year_level.csv | KULTURANAZ, year, variable=loo_d, median, q25, q75 | 15 | OK (runs/R2b_20261027/manifest.csv) |
| Fig7 | AEF positive-control event-time profile | runs/R2b_20261027/results/13_controls_ci/A1_event_time_profile.csv | k, n_eligible_strata, n_pos, n_neg, auc, ci_low_two_stage, ci_high_two_stage | 5 | OK (runs/R2b_20261027/manifest.csv) |
| Fig7 | TESSERA positive-control event-time profile | runs/R2b_20261027/results/tessera/t05_controls_ci/A1_event_time_profile.csv | k, n_eligible_strata, n_pos, n_neg, auc, ci_low_two_stage, ci_high_two_stage | 5 | OK (runs/R2b_20261027/manifest.csv) |
| Fig7 | districts carrying eligible A1 strata (post hoc file, count only) | runs/R2b_20261027/results/15_district_influence/district_weights.csv | model, estimand == A1, OKRES_KOD | 24 | OK (runs/R2b_20261027/manifest.csv) |
| Fig2 | schematic (no data) | - | - | 0 | - |

`no archived checksum`: `season_by_year_class.csv` was added to the run directory in phase 4a (step 17), after `manifest.csv` was written. It is not a figure source: Fig. 3 is computed from `frost_dose_parcels.csv` (checksum OK), and the step-17 table is only compared with it (gate below).

## Phase 0 checks (79/79 PASS)

Found values at full precision; for range checks the found column is the actual min to max. Tolerances: ±0.0005 (AUCs, contrasts, cosine medians), ±0.5 °C·d (GDD, doses), exact (counts). `gate` = internal consistency between archived files.

| Figure | Quantity | Expected | Found | Tolerance | Result |
|---|---|---|---|---|---|
| counts | common population (parcels) | 18633 | 18633 | exact | PASS |
| counts | vineyards (parcels) | 11428 | 11428 | exact | PASS |
| counts | orchards (parcels) | 4792 | 4792 | exact | PASS |
| counts | hop gardens (parcels) | 2413 | 2413 | exact | PASS |
| counts | claimed orchards | 2219 | 2219 | exact | PASS |
| counts | eligible districts | 19 | 19 | exact | PASS |
| counts | orchards in eligible districts | 3040 | 3040 | exact | PASS |
| Fig1 | claimed orchards summed over districts (published + suppressed) | 2219 | 2219 | exact | PASS |
| Fig1 | orchards summed over districts (published + suppressed) | 4792 | 4792 | exact | PASS |
| Fig1 | eligible districts in the district table | 19 | 19 | exact | PASS |
| Fig1 | orchards in eligible districts (district table) | 3040 | 3040 | exact | PASS |
| Fig1 | eligible districts all published (>= 5 claimed and >= 5 unclaimed orchards) | consistent | 19 of 19 published | gate | PASS |
| Fig1 | common-population ID_DPB found in LPIS gpkg; CRS EPSG:5514 | consistent | 18633 of 18633; EPSG:5514; 18718 features | gate | PASS |
| Fig1 | qualifying TMI stations 2024 = interp_cv.csv; all with position | consistent | 255 recomputed, 255 in interp_cv.csv, 255 with position | gate | PASS |
| Fig1 | input file: okres boundaries (OKRESY_P) | file in repository, EPSG:5514 | data/external/ruian/1/OKRESY_P.shp; EPSG:5514 | exists | PASS |
| Fig1 | input file: kraj boundaries (VUSC_P) | file in repository, EPSG:5514 | data/external/ruian/1/VUSC_P.shp; EPSG:5514 | exists | PASS |
| Fig1 | input file: Czechia outline (STATY_P) | file in repository, EPSG:5514 | data/external/ruian/1/STATY_P.shp; EPSG:5514 | exists | PASS |
| Fig1 | state layer has 1 feature; kraj layer has Prague (KOD 19) | consistent | 1 state feature (Česká republika); VUSC KOD 19 = ['Hlavní město Praha'] | gate | PASS |
| Fig1 | distinct OKRES_KOD in common population | 75 | 75 | exact | PASS |
| Fig1 | OKRES_KOD matched to RÚIAN OKRESY_P.KOD (all districts) | 75 of 75 | 75 of 75; unmatched: none | exact | PASS |
| Fig1 | eligible districts matched to RÚIAN KOD | 19 | 19 | exact | PASS |
| Fig1 | districts with orchards matched to RÚIAN KOD | 75 | 75 | exact | PASS |
| Fig1 | districts with orchards (common population) | 75 | 75 | exact | PASS |
| Fig3 | medians/quartiles from frost_dose_parcels.csv = step 17 season_by_year_class.csv | consistent | 18 rows, max \|diff\| 0 | gate | PASS |
| Fig3 | every common orchard has a value in every year (n = 4,792, 0 NaN) | consistent | n per (year, variable) 4792-4792; NaN 0 | gate | PASS |
| Fig3 | GDD 2024 (median) | 300 | 300.16029748285985 | ±0.5 | PASS |
| Fig3 | GDD 2019-2023 (medians) | 67 to 135 | 67.12340084370005 to 135.22547170969227 | ±0.5 | PASS |
| Fig3 | air-frost dose 2024 | 6.7 | 6.680305180230381 | ±0.5 | PASS |
| Fig3 | air-frost dose 2019 | 4 | 4.002810140678495 | ±0.5 | PASS |
| Fig3 | air-frost dose 2020-2023 | 15 to 23 | 14.913997272485194 to 22.74724838375704 | ±0.5 | PASS |
| Fig3 | ground-level dose 2024 | 25 | 25.075218496542654 | ±0.5 | PASS |
| Fig3 | ground-level dose 2019-2023 | 35 to 97 | 35.47551623759948 to 96.72027792660954 | ±0.5 | PASS |
| Fig4 | AEF m̄ 2024 | 0.519 [0.469, 0.577] | 0.5194952090099698 [0.4690549345136519, 0.5767030264283335] | ±0.0005 | PASS |
| Fig4 | TESSERA m̄ 2024 | 0.581 [0.525, 0.625] | 0.5813418003781085 [0.5250053420532047, 0.6251973697818519] | ±0.0005 | PASS |
| Fig4 | TESSERA p_2019 | 0.577 [0.526, 0.616] | 0.5770194063373568 [0.5257842873554719, 0.6162381876936979] | ±0.0005 | PASS |
| Fig4 | TESSERA p_2023 | 0.527 [0.486, 0.575] | 0.5274128653836831 [0.48614541423661584, 0.5750078061686876] | ±0.0005 | PASS |
| Fig4 | AEF p_Y 2019-2023 (range) | 0.488 to 0.506 | 0.4876387609675699 to 0.5061886987574127 | ±0.0005 | PASS |
| Fig4 | AEF V0 pixel mean 2024 | 0.54 [0.491, 0.595] | 0.5398629760692876 [0.4908677904135832, 0.5947135880365529] | ±0.0005 | PASS |
| Fig4 | TESSERA V0 pixel mean 2024 | 0.595 [0.539, 0.637] | 0.5951411443437232 [0.5391167543739768, 0.6369953044277182] | ±0.0005 | PASS |
| Fig4 | V0 pixel-mean AUC and two-stage CI present for every year 2019-2024, both products | consistent | 12 rows, 12 complete | gate | PASS |
| Fig5 | S2 side (AUC, CI, n, districts) identical in the AEF and TESSERA paired files | consistent | 12 rows | gate | PASS |
| Fig5 | S2 AUC (12 scores) | 0.459 to 0.478 | 0.45890207035544156 to 0.47835436591024844 | ±0.0005 | PASS |
| Fig5 | S2 CI lower bounds | 0.407 to 0.437 | 0.40668764517071027 to 0.4370092587982471 | ±0.0005 | PASS |
| Fig5 | S2 CI upper bounds | 0.51 to 0.551 | 0.5096274142275905 to 0.5509318901702737 | ±0.0005 | PASS |
| Fig5 | paired AEF m̄ AUC | 0.52 to 0.528 | 0.5196003136696928 to 0.5282925529890787 | ±0.0005 | PASS |
| Fig5 | paired TESSERA m̄ AUC | 0.548 to 0.582 | 0.5484838768779773 to 0.5823820284682671 | ±0.0005 | PASS |
| FigS8 | S2 − AEF | -0.069 to -0.041 | -0.06856235016553142 to -0.0412459477594444 | ±0.0005 | PASS |
| FigS8 | S2 − TESSERA | -0.112 to -0.074 | -0.11187821855016694 to -0.07403123854891902 | ±0.0005 | PASS |
| FigS8 | S2 − TESSERA intervals excluding 0 (of 12) | 9 | 9 | exact | PASS |
| Fig5 | districts per score | 17 to 19 | 17 to 19 | exact | PASS |
| Fig6 | p_Y medians/quartiles = 04 descriptive_by_class.csv and t02 T_year_level.csv | consistent | 30 rows, max \|diff\| 0 | gate | PASS |
| Fig6 | NaN scores in the common population (dropped and counted) | consistent | 0 NaN | gate | PASS |
| Fig6 | AEF vineyards m̄ 2024 | 0.035 | 0.03523234405815702 | ±0.0005 | PASS |
| Fig6 | AEF vineyards p_2021 | 0.037 | 0.037344018609658025 | ±0.0005 | PASS |
| Fig6 | AEF vineyards other baseline years | 0.023 to 0.031 | 0.022593475224445714 to 0.030906748612374413 | ±0.0005 | PASS |
| Fig6 | AEF hop gardens p_2021 | 0.067 | 0.06689196989922985 | ±0.0005 | PASS |
| Fig6 | AEF hop gardens other baseline years | 0.021 to 0.026 | 0.02092260772287624 to 0.02575485087609286 | ±0.0005 | PASS |
| Fig6 | AEF hop gardens m̄ 2024 | 0.023 | 0.022776693339460797 | ±0.0005 | PASS |
| Fig6 | TESSERA hop gardens p_2021 | 0.145 | 0.14471582042531428 | ±0.0005 | PASS |
| Fig6 | TESSERA hop gardens other baseline years | 0.07 to 0.093 | 0.07028158708756305 to 0.09272704785539809 | ±0.0005 | PASS |
| Fig6 | TESSERA hop gardens m̄ 2024 | 0.079 | 0.07893728051730428 | ±0.0005 | PASS |
| Fig6 | TESSERA vineyards p_2022 | 0.114 | 0.11440068290623179 | ±0.0005 | PASS |
| Fig6 | TESSERA orchards p_2022 | 0.077 | 0.07677308412396044 | ±0.0005 | PASS |
| Fig6 | AEF orchards m̄ 2024 | 0.025 | 0.025239526115425924 | ±0.0005 | PASS |
| Fig6 | AEF orchards baseline years | 0.02 to 0.04 | 0.02026834983165332 to 0.03955643398710218 | ±0.0005 | PASS |
| Fig6 | TESSERA orchards m̄ 2024 | 0.066 | 0.06613907262135149 | ±0.0005 | PASS |
| Fig6 | TESSERA orchards baseline years | 0.057 to 0.077 | 0.05667560338907396 to 0.07677308412396044 | ±0.0005 | PASS |
| Fig7 | profile k = 0 = A1_positive_control.csv primary overall AUC | consistent | AEF \|diff\| 0; TESSERA \|diff\| 0 | gate | PASS |
| counts | AEF positive control k = 0: strata | 52 | 52 | exact | PASS |
| counts | AEF positive control k = 0: districts | 12 | 12 | exact | PASS |
| counts | TESSERA positive control k = 0: strata | 52 | 52 | exact | PASS |
| counts | TESSERA positive control k = 0: districts | 12 | 12 | exact | PASS |
| Fig7 | AEF k = 0 | 0.691 [0.655, 0.833] | 0.6906797098462075 [0.654545036966226, 0.8332075931720487] | ±0.0005 | PASS |
| Fig7 | TESSERA k = 0 | 0.666 [0.633, 0.844] | 0.6661851752549068 [0.6327726733670103, 0.8441714518535601] | ±0.0005 | PASS |
| Fig7 | AEF k = −1 | 0.654 [0.634, 0.768] | 0.6540110309177594 [0.6341849788052003, 0.7675018740361693] | ±0.0005 | PASS |
| Fig7 | TESSERA k = −1 | 0.65 [0.61, 0.781] | 0.6497500212387881 [0.6100167277259572, 0.7812370226514029] | ±0.0005 | PASS |
| Fig7 | AEF k = +1 | 0.633 [0.601, 0.71] | 0.6326349111545737 [0.6012060664396492, 0.7095449650759232] | ±0.0005 | PASS |
| Fig7 | TESSERA k = +1 | 0.594 [0.557, 0.744] | 0.5939382280831872 [0.5567480846815172, 0.7441767400979215] | ±0.0005 | PASS |
| Fig7 | k = ±2 points (both products) | 0.58 to 0.649 | 0.5795075200249319 to 0.6486979034316993 | ±0.0005 | PASS |

## District-code check (LPIS `OKRES_KOD` ↔ RÚIAN `OKRESY_P.KOD`)

- Distinct `OKRES_KOD` in the common population: 75; matched: 75; unmatched: none.
- Eligible districts matched: 19 of 19; districts with orchards matched: 75 of 75. Join by attribute only; no code was remapped.
- LPIS and RÚIAN both use `9999` for Prague (24 common parcels: 22 vineyards, 2 orchards). The Prague unit is drawn from the kraj layer (`VUSC_P`, KOD 19); the state outline from `STATY_P` (not a dissolve of districts).
- Provenance (URL, date, size, SHA-256, licence, layers): `data/external/ruian/PROVENANCE.md` (not version-controlled: `.gitignore` ignores `data/*` except `data/derived/`).

Eligible districts (names from RÚIAN):

| OKRES_KOD | District | Orchards | Claimed | Unclaimed |
|---|---|---|---|---|
| 3205 | Kutná Hora | 75 | 46 | 29 |
| 3306 | Prachatice | 226 | 176 | 50 |
| 3505 | Liberec | 105 | 74 | 31 |
| 3506 | Litoměřice | 183 | 117 | 66 |
| 3604 | Jičín | 174 | 151 | 23 |
| 3605 | Náchod | 56 | 29 | 27 |
| 3606 | Pardubice | 71 | 50 | 21 |
| 3608 | Semily | 70 | 46 | 24 |
| 3703 | Brno-venkov | 129 | 50 | 79 |
| 3704 | Břeclav | 364 | 109 | 255 |
| 3705 | Zlín | 472 | 77 | 395 |
| 3706 | Hodonín | 288 | 54 | 234 |
| 3708 | Kroměříž | 105 | 25 | 80 |
| 3711 | Uherské Hradiště | 172 | 31 | 141 |
| 3713 | Znojmo | 159 | 50 | 109 |
| 3801 | Bruntál | 82 | 33 | 49 |
| 3805 | Olomouc | 160 | 102 | 58 |
| 3808 | Přerov | 100 | 44 | 56 |
| 3809 | Šumperk | 49 | 25 | 24 |

## Numbers the captions need

**Fig. 1** (EPSG:5514).
- (a) common-population parcel centroids: vineyards n = 11,428, orchards n = 4,792, hop gardens n = 2,413 (total 18,633).
- (a) CHMI stations qualifying for daily TMI in 2024: **n = 255** (valid TMI on ≥ 90 % of the 45 days 1 Apr–15 May 2024, rule of src/06_chmi_frost_dose.py:525-534; equal to `results/06_chmi/interp_cv.csv`; positions from `data/raw/chmi/metadata/meta1.csv`, rule of 06:222-275).
- (b) share of claimed common orchards per district (n_claimed / n_orchards; 77 units: 76 okresy and Prague) in five classes of 20 % (lower bound included, 100 % in 80–100 %), shown only for districts with ≥ 5 claimed and ≥ 5 unclaimed common orchards: 0–20 % 4, 20–40 % 12, 40–60 % 11, 60–80 % 15, 80–100 % 6 districts; 27 districts with fewer than 5 claimed or fewer than 5 unclaimed orchards (including 0) shown grey and hatched without a share (339 orchards; `n_claimed`, `n_unclaimed` and `share` empty in the data file); 2 districts without common orchards (white). Eligible districts n = 19 (≥ 20 claimed and ≥ 20 unclaimed common orchards) with 3,040 orchards (1,289 claimed, 1,751 unclaimed). No parcel or orchard points in (b).
- Boundaries: "District and state boundaries: RÚIAN, © ČÚZK, CC BY 4.0, simplified for display." (tolerance 50 m, `preserve_topology=True`). Note: the ČÚZK terms (https://www.cuzk.gov.cz/Predpisy/Podminky-poskytovani-prostor-dat-a-sitovych-sluzeb/Podminky-poskytovani-prostorovych-dat-CUZK.aspx) ask printed outputs to cite the source as "ČÚZK, [rok]" (year of the data set; this file: 2026) and to describe modifications; the caption text above names ČÚZK and the modification but no year (details: `data/external/ruian/PROVENANCE.md`). Scale bar 50 km; the north arrow points to true north at the map centre (+6.99° from grid north in EPSG:5514).

**Fig. 2** — schematic; section numbers as in the task (2.2–2.6, 3.2–3.7).

**Fig. 3** — common-population orchards, n = 4,792 per year; GDD base 5 °C 1 Jan–16 Apr; frost doses 1 Apr–15 May (air: TMI; ground level: TPM); points = medians, bars = P25–P75 over parcels, computed directly from `runs/R2b_20261027/data/processed/frost_dose_parcels.csv` (descriptive; 0 NaN; equal to step 17 `season_by_year_class.csv`, max |diff| in the Phase 0 gate).

**Fig. 4** — claimed vs unclaimed common orchards, n = 4,792 (2,219 claimed); within-district AUC over 19 eligible districts (3,040 orchards); TESSERA V0 pixel mean n = 4,791 (one orchard has n_px < 5 and is set to NaN; `runs/R2b_20261027/results/tessera/t04_aggregation_test/run_log.txt:222`); 95 % two-stage bootstrap intervals, B = 2,000, seed 42. Parcel mean = p_Y (2019–2023) and m̄ (2024, matched); V0 pixel mean 2024 = five-year centroid (unmatched).

**Fig. 5** — single panel: within-district AUC in 2024 of the 12 Sentinel-2 damage scores (level and DiD anomalies of NDVI and CIre in POST1, POST2, SUMMER) and, on the same orchards, districts and bootstrap replicates, of AEF and TESSERA m̄; dashed line at 0.5. Per row: 17–19 districts, 3,827–4,758 orchards (printed in the figure); 95 % two-stage bootstrap intervals, B = 2,000, seed 42.

**Fig. S8** (Supplementary; former Fig. 5b) — paired differences Sentinel-2 − AEF m̄ and Sentinel-2 − TESSERA m̄ for the same rows, orchards and districts as Fig. 5 (17–19 districts, 3,827–4,758 orchards, printed in the figure); dashed line at 0. Intervals excluding 0: S2 − TESSERA 9 of 12, S2 − AEF 0 of 12. `lvl_NDVI_POST1` S2 − TESSERA = -0.081 [-0.168, +0.00043]: the upper bound is just above 0 and prints as 0.000 at 3 decimals.

**Fig. 6** — common population, n = vineyards 11,428, orchards 4,792, hop gardens 2,413 (both products; NaN dropped: 0); points = medians, bars = P25–P75.

**Fig. 7** — change years 2020–2024 (primary); strata (Y, OKRES_KOD, KULTURANAZ) with ≥ 10 changed and ≥ 10 stable parcels: k = −2: 43 (2,973 / 24,760), k = −1: 52 (3,709 / 30,950), k = 0: 52 (3,709 / 30,950), k = +1: 42 (3,093 / 24,760), k = +2: 31 (2,232 / 18,570) (changed / stable parcel-years; same for TESSERA); k = 0 strata lie in 12 districts (`results/15_district_influence/district_weights.csv`, post hoc file, count only); 95 % two-stage cluster-bootstrap intervals, B = 2,000, seed 42.

## Not built, deviations and notes

- All seven figures and Supplementary Fig. S8 were built; nothing was left out.
- File names keep the build numbering: `fig03_workflow.*` is Fig. 2 and `fig02_gdd_frost_dose.*` is Fig. 3 of the manuscript. Labels in this README and in `phase0_inputs.csv` / `phase0_checks.csv` follow the manuscript.
- Fig. 5 and Fig. S8 are the two panels of the former two-panel Fig. 5, split without recomputation (plotted from the same `MAIN_s2_paired.csv` rows). Both are 140 mm wide and share the frame (axes 64 × 66 mm, row order and height, row labels, district / orchard columns). The former files `figures/fig05_sentinel2_vs_embeddings*` are no longer built and are not published.
- Fig. 2: text is set in runs on a shared baseline. Mathtext runs are 9.5 pt, so their subscripts (matplotlib: 70 %) are 6.65 pt; plain text is 7 pt, panel labels 8 pt. Single italic letters (Y) are plain italic 7 pt text, not mathtext; in "Contrast_fd" only the subscript is mathtext. Font sizes read back from the PDF: 6.65, 7, 8, 9.5 pt. The build checks every text run for overlap, containment in its box and the figure bounds (0 problems).
- Fig. 6 carries the same light-grey 2024 band as Fig. 4 (not in the task text; added for consistency).
- Figs. 4 and 6 print the product name (AEF / TESSERA) inside each panel next to the panel label.
- Figs. 5 and S8: secondary marker shapes (Sentinel-2 square, embeddings circle; differences diamond in Fig. S8).
- Fig. 1: the legends sit to the right of the maps (map width 140 mm, figure 190 mm).
- Fig. 1b (2026-12-07): the former panel drew claimed orchards as black points; at the resolution of the PNG they could be matched to LPIS parcels, the link for which the SZIF claims are not shared. It is now a district map. Share and counts are shown only for districts with ≥ 5 claimed and ≥ 5 unclaimed common orchards (symmetric rule of 2026-12-07; it replaced suppression of 1–4 claimed orchards, which still showed districts with 0 claimed or 1–4 unclaimed orchards). Colours: one-hue blue ramp (steps 100, 250, 400, 550, 700 of the dataviz reference palette, OKLab L 0.907 to 0.370 in even steps); eligible districts: 1.2 pt black outline on a 2.4 pt white casing. The former per-parcel data file `fig01_study_area_data.csv` is no longer written and is not published (`.gitignore`).
- Fonts: Arial is not installed in WSL; `style.py` registers `arial*.ttf` from `FROST_FONT_DIR` (default `/mnt/c/Windows/Fonts`, the Windows font folder seen from WSL) for the process only (no installation). Fallback: Helvetica, then DejaVu Sans. PDFs embed ArialMT subsets. The SVG keeps text as text (`svg.fonttype = none`), so it needs Arial where it is opened.
- CSV inputs are read with `float_precision='round_trip'`, so the `figNN_data.csv` values equal the archived digits.
- The colour validator of the dataviz skill could not run (`node` not installed); the colours are the Okabe–Ito values given in the task.
