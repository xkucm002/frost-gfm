# Data dictionary: `data/derived/`

`data/derived/` holds the published, anonymised derived tables of the study: the aggregated outputs of
the final run R2b (`runs/R2b_20261027/`, not published) and the outputs of the scripts in
`tools/manuscript/`. They were copied by `tools/release/build_derived.py`, which needs the private run
and is a maintainer tool. No script of the repository reads `data/derived/`; the tables are for
inspection and re-use. Licence: CC BY 4.0 ([LICENSE-DATA](../LICENSE-DATA)).

This document lists every published file (Section 4) and column (Section 5), the shared definitions
(Section 3) and the LPIS attributes used by the pipeline (Section 6). Statements cite their evidence as
`file:line` of the code (shorthand below); value domains were read from the published CSVs. Items
without evidence are marked UNVERIFIED (Section 7).

Integrity: `cd data/derived && sha256sum -c SHA256SUMS`.

## Evidence shorthand and code version

**Code version.** Run R2b (`runs/R2b_20261027`) used code at commit e6bbd40. The src changes after
that commit do not move the cited write lines:
- comment redactions (04:63, 12:13);
- 15:143-145 `float_precision="round_trip"`;
- the `F10_NOISE_NOTE` wording (`ct`:758);
- config.py reads the GEE project from an environment variable;
- steps 16 and 17 were added and then run into R2b.

Evidence: `docs/audit/STATUS.md:14`; `runs/R2b_20261027/RUN_REPORT.md:133-137` (archived run folder, not published).

**Evidence shorthand** (`file:line`). Pipeline scripts:

| Prefix | File | Prefix | File |
|---|---|---|---|
| `00c` | `src/00c_check_dataset_version.py` | `01` | `src/01_lpis_national_to_ee.py` |
| `02b` | `src/02b_join_szif_ground_truth.py` | `04` | `src/04_validate_szif.py` |
| `05` | `src/05_robustness.py` | `06` | `src/06_chmi_frost_dose.py` |
| `07` | `src/07_dose_response.py` | `09` | `src/09_s2_export.py` |
| `10` | `src/10_s2_validate.py` | `12` | `src/12_aggregation_test.py` |
| `13` | `src/13_controls_ci.py` | `14` | `src/14_descriptives.py` |
| `15` | `src/15_district_influence.py` | `16` | `src/16_posthoc_calibration.py` |
| `17` | `src/17_methods_facts.py` | `t02` | `src/tessera/t02_validate.py` |
| `t04` | `src/tessera/t04_aggregation_test.py` | `t05` | `src/tessera/t05_controls_ci.py` |

Shared helpers under `src/common/`: `ee` = `embed_eval.py`, `ag` = `agg_eval.py`, `ct` = `controls.py`,
`pop` = `population.py`, `di` = `district_influence.py`.

Tools: `cd` = `tools/manuscript/compute_descriptives.py`, `cr` = `tools/manuscript/check_results.py`,
`aA` = `tools/manuscript/appA_check.py`, `aB` = `tools/manuscript/appB_rerun.py`,
`aD` = `tools/manuscript/appD_tables.py`, `c1a` = `tools/manuscript/calc_1a_a1_class_weights.py`,
`bd` = `tools/release/build_derived.py`.

Figure code: `f01` = `src/figures/fig01_study_area.py`, `fd` = `src/figures/data.py`.

Docs: `FIG` = `figures/README_figures.md`, `MSR` = `tools/manuscript/README.md`.

## 1. Contents and provenance

| Folder (relative to `data/derived/`) | Source | Files |
|---|---|---|
| `R2b_20261027/results/<step>/` | `runs/R2b_20261027/results/<step>/`: every CSV and the three `tau.txt` files, except the parcel-level tables and parcel-ID lists (`bd` `EXCLUDE`) | 87 |
| `R2b_20261027/data/processed/common_eligible_districts.csv` | the fixed set of eligible districts of the common orchards | 1 |
| `R2b_20261027/manifest.csv` | path, size and sha256 of every output of R2b, as written at the end of the run | 1 |
| `R2_20261023/steps.csv` | step, exit code, start / end time, duration, number of outputs and command of the first run with the final code (R2) | 1 |
| `manuscript/` | outputs of `tools/manuscript/` ([tools/manuscript/README.md](../tools/manuscript/README.md)) | 17 |
| `figures/` | plotted values of Fig. 1, byte copies of `figures/fig01a_parcels_data.csv` and `figures/fig01b_districts_data.csv` (written by `src/figures/make_all.py` from R2b) | 2 |
| `CHANGES.csv` | every cell changed by the disclosure control (Section 2): file, column, number of cells changed, empty cells left, rule | 1 |
| `SHA256SUMS` | sha256 of every file above (`sha256sum` format) | 1 |

Not published (`bd` `EXCLUDE`): `04_validate_szif/parcel_scores.csv`, `tessera/t02_validate/tessera_parcel_scores.csv`,
`10_s2/s2_parcel_scores.csv` (parcel tables with the claim label), `tessera/t02_validate/excluded_parcels.csv`,
`step0_flagged_raw.csv`, `step0_transient_recheck.csv`, `tessera/t04_aggregation_test/part_c_missing_pixel_parcels_years.csv`
and `11_aef_pixel_distances/zero_pixel_parcels.csv` (lists of parcel IDs), all run logs (some name parcel IDs) and every
file under `runs/R2b_20261027/data/processed/` except the list of eligible districts.

Every published file is a byte copy of its source except the 8 files changed by the disclosure control
(Section 2).

**Hashes against the R2b manifest** (sha256 of each published file against `runs/R2b_20261027/manifest.csv`):

| Status | Files | Reason (evidence) |
|---|---|---|
| Equal | all other files | byte copy |
| Differ | `S2_ndvi_timecourse.csv`, `C05_declared_area_ratio.csv` | ROUND |
| Differ | both `MAIN_label_noise_bound.csv` | `assumption` column rewritten from the new `F10_NOISE_NOTE`; numbers unchanged (`RUN_REPORT.md`:133-137; old and new sha256, commit: [MANIFEST_ADDENDUM.md](../data/derived/MANIFEST_ADDENDUM.md)) |
| Differ | `lodo_summary.csv` | step 15 rerun after the round_trip fix; 4 `pipeline_value` cells changed (`docs/audit/09_primary_results.md:962`; [MANIFEST_ADDENDUM.md](../data/derived/MANIFEST_ADDENDUM.md)) |
| No manifest row | the 6 step-16 and 6 step-17 files | they were added after the manifest was written (`FIG`:63) |
| No manifest row | the 2 `figures/` files | written by the figure build, not by a pipeline step |

## 2. Disclosure control

The parcel-level SZIF claim records cannot be shared, because together with the public LPIS they allow the
claims to be linked to individual land users. Anyone can compute the satellite and station variables of
every LPIS parcel from public data, so a published statistic must not let a reader pick out the parcels of
a claim group. `build_derived.py` applies three rules; `CHANGES.csv` lists the result per file and column.

1. **Rounding of order statistics of claim-status groups** (`bd` `ROUND`). An order statistic (median,
   quantile) of an odd-sized group equals the value of one parcel. In rows defined by claim status
   (claimed / unclaimed, damaged / undamaged), these cells and the IQR (at the precision of the quantiles of
   its table) are rounded half-up (on the stored decimal digits) to the precision printed in the manuscript:

   | File | Columns | Decimals |
   |---|---|---|
   | `R2b_20261027/results/17_methods_facts/event_by_class_claim.csv` | `tmi_min_ev_*`, `tpm_min_ev_*` (median, p10, p90), `tmi_fdd_ev_median`, `tpm_fdd_ev_median` | 1 (°C, °C·d; Table 2) |
   | `manuscript/descriptives/b_event_window_exposure.csv` | median, q25, q75, p10, p90, iqr | 1 (Table 2) |
   | `R2b_20261027/results/10_s2/S2_ndvi_timecourse.csv` | `median_ndvi` | 3 (NDVI) |
   | `manuscript/descriptives/c_orchard_score_distributions.csv` | median, q25, q75, p10, p90, iqr | 3 (distances) |
   | `manuscript/descriptives/e_s2_anomalies_2024.csv`, `m_s2_pre_anomaly_2024.csv` | median, q25, q75, p10, p90, iqr | NDVI 3, CIre 2 |
   | `R2b_20261027/results/14_descriptives/C05_declared_area_ratio.csv` (claimed orchards) | median, q25, q75 | 4 (Table S5.1) |

   Means, shares, AUCs, contrasts and model coefficients are not rounded: they are not the value of a
   single parcel.
2. **Coarsening** (`bd` `coarsen()`). For each rounded cell, the release check
   `tools/release/check_public.py` counts the parcels of the class whose private value lies inside the
   rounding interval of the published digits. If it holds 1–4 parcels, the cell is rounded again from the
   stored value with one decimal fewer, until it holds none or at least five. This applied to 6 cells: p90 of
   the TESSERA distances `d_event_m_cosine` and `d_raw_cosine` in 2024 for both claim groups in
   `c_orchard_score_distributions.csv` (1–2 parcels in the interval at 3 decimals) and p10 of
   `did_NDVI_POST1` and `did_NDVI_POST2` of unclaimed orchards in `e_s2_anomalies_2024.csv` (4 parcels each).
   None of them is printed in manuscript v8 or its Supplementary (text search, 2026-12-04); a printed value
   would be published at the manuscript precision. IQR cells are not coarsened (decision of 2026-12-04): an IQR
   is the difference of two order statistics, not the value of one parcel, and the release check does not
   test IQR columns. (A first build on 2026-12-04 had also coarsened 7 IQR cells.)
3. **Suppression of small districts** (`bd` `SUPPRESS`, `DISTRICT_MIN`). Claim counts and the claimed share
   of a district are published only if it has at least 5 claimed AND at least 5 unclaimed common orchards
   (symmetric rule of 2026-12-07; 0 claimed or 0 unclaimed orchards count as fewer than 5). It replaced the
   rule "1–4 claimed orchards", which still showed districts with 0 claimed or 1–4 unclaimed orchards. In
   `17_methods_facts/district_table.csv`, `n_claimed_orchards` and `n_unclaimed_orchards` are empty for the
   27 districts that fail the rule; `n_common_orchards` stays (the orchards are public LPIS). The figure
   build applies the same rule to `figures/fig01b_districts_data.csv` (`fd`:22-54, `f01`:102-134):
   `n_claimed`, `n_unclaimed` and `share` are empty for the same 27 districts and for the 2 units without
   common orchards; `bd` stops if a district there breaks the rule. All 19 eligible districts pass it
   (≥ 20 claimed and ≥ 20 unclaimed orchards by definition, §3). Its counts equal those of
   `district_table.csv`, so it publishes nothing new about the claims. `tools/release/check_public.py`
   tests the rule on every district table it scans (CSV and markdown; rule `district-cell`).
   Fig. 1b is a district map for the same reason: the former panel drew claimed orchards as points, which
   at the resolution of the PNG could be matched to LPIS parcels. `figures/fig01a_parcels_data.csv` (parcel
   centroids by class, panel a) has no claim column and no parcel identifier; its rows are sorted by class,
   district and coordinates, not by parcel ID (`f01`:253-254).

The whole folder passes `tools/release/check_public.py --paths data/derived` without findings (parcel
identifiers and LPIS codes, claim columns, claimed counts of 1–4, district rows with fewer than 5 claimed or
unclaimed orchards, values inside a rounding interval of 1–4 parcels, personal paths, secrets). The same check covers the tracked files of the repository; what was
removed from the audit reports and logs is listed in [docs/audit/REDACTIONS.md](audit/REDACTIONS.md).

## 3. Shared definitions

- **AUC orientation.** AUC = P(score of a claimed orchard > score of an unclaimed orchard), with ties counted as 0.5 (`ee`:45-70). Higher score = more change, read as damage-like; AUC > 0.5 means claimed orchards changed more. Sentinel-2 scores enter the AUC with the sign flipped (damage = −score), because a vegetation loss is a negative anomaly (10:566, 13:502). The `*_auc` columns of S2 rows are therefore "loss-oriented"; the raw anomalies in `e_`/`m_` are not flipped (`cd`:246).
- **Label.** `label` = 1 for an orchard (`ovocný sad`) parcel linked to a SZIF "Spring frosts 2024" claim, 0 otherwise. Columns call these "claimed"/"damaged" and "unclaimed"/"undamaged". The link is ČTVEREC + normalised ZKOD_DPB (02b:45-73).
- **Common population** (04:321-350, `pop`:30-98). The parcels must be TESSERA-valid in all 6 years: no NaN, and `n_pixels_weighted` ≥ 0.5 × the parcel's own median. They must also have finite AEF vectors. 04 writes it to `common_population.csv`, which is not published (it is parcel-level).
- **Eligible district.** An `OKRES_KOD` with ≥ 20 claimed AND ≥ 20 unclaimed orchards (`ee`:140, `ag`:263, 13:105). The fixed set for the common orchards is published in `common_eligible_districts.csv` (04:346-349).
- **Stratified (within-district) AUC.** Σ_k w_k·AUC_k / Σ_k w_k over eligible districts k, with w_k = n1_k·n0_k (`ee`:81-162, `ag`:242). **Pooled AUC** = one AUC over all parcels, ignoring districts (04:216-248). `share_covered*` = the share of the row's orchards that lie in eligible districts (`ee`:145).
- **Bootstrap.** B = 2000, seed 42, percentile 2.5/97.5, NaN replicates dropped (`ee`:76-79). Three schemes:
  - **Pooled CI:** district block bootstrap; districts are drawn multinomially with `default_rng(42)` (`ee`:34-42).
  - **`*_fixed` CI:** resamples districts only; the per-district AUCs stay fixed (`ee`:81-162, `ag`:441-499).
  - **`*_two_stage` CI:** stage 1 draws districts as above. Stage 2 draws a class-stratified resample of parcels within each drawn district copy, `default_rng([seed, r, district, copy, class])` (`ag`:325-375, 441-499).
  - The same draws are reused for every score on one population, which makes differences paired (`ag`:325-331, 505, 561).
  - **A1:** cluster two-stage; a parcel keeps all its pool rows, and strata are nested in districts (`ag`:703-826).
- **Change scores, AEF and TESSERA** (04:384-444, `ee`:21-24, 166-208, t02:530-614). e_Y is the parcel-mean embedding of year Y. Cosine distance cos(a,b) = 1 − a·b/(|a||b|), on the raw (non-normalised) mean vectors. The baseline B = 2019-2023.
  - `loo_d_Y` = p_Y = cos(e_Y, c_−Y), where c_−Y is the mean of the other four baseline years. This is the pseudo-event score of year Y.
  - `m_d_Y` = m_Y = cos(e_2024, c_−Y), the matched event score.
  - `d_event_m` = mean_Y m_Y.
  - `d_raw` = cos(e_2024, c_B), where c_B is the 5-year mean.
  - `z_parcel` = (d_raw − mean p) / sd(p, ddof=1); `d_excess` = d_raw − mean p.
  - `z_m`, `d_excess_m` = the same, with d_event_m in place of d_raw.
  - `d_mahal` = Mahalanobis distance with Ledoit–Wolf covariance, computed on L2-normalised change vectors of the common orchards.
  - TESSERA columns carry `_cosine` or `_euclidean`. The Euclidean distance is computed on L2-normalised vectors (t02:530-614).
  - In t05 MAIN tables the 2024 TESSERA scores are named without a suffix, and the `metric` column holds the suffix (t05:140-151).
  - **F10 scores** (`ee`:166-208):
    - `fd_Y` = cos(e_Y, e_{Y−1}), Y = 2020-2024 (first difference).
    - `plc_*` = placebo: event 2023, baseline B_p = 2019-2022.
    - `x21_*` = baseline B' = {2019, 2020, 2022, 2023} (2021 left out).
  - **05 `*_B4`:** a 4-year baseline that drops 2021 (05:361-399).
- **Sentinel-2 scores** (10:376-473).
  - The windows are PRE 15 Mar–16 Apr, POST1 May, POST2 June, SUMMER 1 Jul–15 Aug (09:86-89). Each window is a median composite with cloud-score masking. NDVI = (B8 − B4)/(B8 + B4); CIre = B8A/B5 − 1 (09:258-264).
  - `lvl_<I>_<W>` = X_2024 − mean of the valid baseline years.
  - `did_<I>_<W>` = (X_W − X_PRE)_2024 − the baseline mean of the same difference.
  - A score needs ≥ 3 valid baseline years. A window value is set to NaN when NOBS < 2 (10:106, 342-366).
  - `_eventm` = the mean of the five matched versions. `_pseudoYYYY` = the pseudo-event version. `_z_m` = the z-score built in 13 from the pseudo versions; min_valid = 3, damage = −z (`ct`:437-470).
- **Estimands** (`di`:8-21, 15:8-18):
  - **E1** = stratified AUC of `d_event_m` (2024).
  - **E2** = matched contrast `Contrast_m` = Σ_k w_k·mean_Y[AUC_k(m_Y) − AUC_k(p_Y)] / Σ_k w_k (`ag`:631-697).
  - **Contrast_fd** = Σ_k w_k·[AUC_k(fd_2024) − mean_{Y<2024} AUC_k(fd_Y)] / Σ_k w_k (`ct`:805-809).
  - **A1** = positive-control AUC (below).
  - Unmatched contrast (`contrast_vs_pseudo`) = AUC(2024 score) − mean AUC(pseudo years). It is paired, on the parcels that are finite in every year (`ag`:561-618).
  - `D_placebo` = E2 − Contrast_m_placebo, on paired replicates (`ct`:815-825).
- **Decision rule** (`ag`:832-849). Three conditions, each read two ways: on the point estimate, and on the two-stage CI lower bound.
  - cond1: 2024 AUC > 0.5.
  - cond2: contrast > 0.
  - cond3: 2024 AUC of the z-version > 0.5.
  - NaN counts as False. `all_point` / `all_ci_low` = all three under one reading.
  - The label in the code reads "DECISION RULE (formulated 2026-10-07/12, after preliminary results)" (`ag`:95). 13/t05 call it a secondary table (13:579).
- **Positive control A1** (`ct`:103-150, 386-430, 602-748; 13:105-119, 695-710).
  - Positives: `culture_change` parcels (KULTURAOD > 2019-01-01), scored in their change year Y. The primary set is Y in 2020-2024 (D6); 2019-2024 is the sensitivity set.
  - Negatives: `stable_full` parcels (KULTURAOD and PLATNYOD ≤ 2019-01-01), repeated for each Y.
  - Score: `loo_d_Y` for Y ≤ 2023 and `d_raw` for 2024.
  - Strata: (Y, OKRES_KOD, KULTURANAZ) with ≥ 10 positives and ≥ 10 negatives. If fewer than 5 strata qualify, the level falls back to (Y, OKRES_KOD), then to (Y).
  - **`n_pos`/`n_neg` are pool row counts (parcel-years), not distinct parcels.**
  - Event-time profile: positives scored at Y + k, k = −2..2 (`ct`:723-748).
- **CHMI exposure** (06:72-107, 586-615, 859-972).
  - Elements from `data/raw/chmi/metadata/meta2.csv` (EG_EL_ABBREVIATION, NAME, UN_DESCRIPTION, HEIGHT, SCHEDULE):
    - TMI = "Teplota min", °C, mostly 2 m, read at 20:00 (meta2.csv:3); read at 20:00 UTC and covering the
      preceding 24 h (manuscript v8, Section 2.6, citing CHMI, 2025).
    - TPM = "Teplota příz", °C, 0.05 m, read at 06:00 (meta2.csv:31; manuscript v8, Section 2.6).
    - TMInoc = "Teplota min", 2 m, read at 06:00 (meta2.csv:57).
    - T = "Teplota" AVG.
    - Quality codes 2 and 4 are excluded (06:75).
  - **fdd** = Σ_days max(0, −T_min), in °C·d (06:907).
  - **Windows:** primary 1 Apr–15 May of every year. The **event window** is 17–27 Apr 2024 only; its columns carry `_ev` (06:77-107).
  - **GDD** = Σ max(0, T_mean − 5 °C) over 1 Jan–16 Apr (06:83, 597, 926).
  - Station completeness ≥ 0.90. Interpolation to the parcel centroid: an elevation (VYSKA) regression plus IDW of the residuals (k = 8, power 2). LOSO CV is strict (06:745-805, 886-892).
- **Pixel aggregation** (`ag`:97-236; 12, t04). Per-pixel cosine distances are summarised per parcel-year as:
  - `pmean` = mean; `pmed` = median; `p90` = 90th percentile;
  - `exc` = share of pixels with distance > τ.
  - Variants: V0 = all pixels; V1 = pixels with edge distance ≥ 10 m. A parcel-year with n_px < 5 is NaN.
  - τ = 95th percentile of the V0 orchard pixel distances pooled over 2019-2023; no labels and no 2024 data are used (`ag`:169-191).
  - `_z` = the parcel z-score; it is NaN if any year is NaN (`ag`:197-236).
  - `parcel_mean` = the parcel-mean scores (loo_d_Y, d_raw) as the reference (12:323-332, t04:418-425). The primary score is `pmean_V0`.
- **post_hoc.** The constant "post hoc" marks outputs of steps 15/16, which are not in the analysis plan (`di`:31, 16:9). The step-17 `note` reads "descriptive (Methods), not part of the analysis plan".

## 4. Files

Row counts come from the published headers. "Ms item" is filled only where `FIG`, `MSR` or a `bd` rule text names the item; "—" = no evidence.
Population is the common population unless stated otherwise.

### 4.1 Run metadata and populations

| Path (rel. to `data/derived/`) | Producer : write line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `R2_20261023/steps.csv` | written by the step wrapper of the `pipeline-runner` agent in the run session (`.claude/agents/pipeline-runner.md:17-23`); no repository script writes it | pipeline step of run R2 (15) | exit code, UTC start/end, seconds, n outputs, command | — |
| `R2b_20261027/manifest.csv` | pipeline-runner procedure (same lines) | output file (123 + header) | step, path, size, sha256 of each R2b output | — |
| `R2b_20261027/data/processed/common_eligible_districts.csv` | 04:348 | eligible district (19) | `OKRES_KOD` | Fig. 1 (`FIG`:35) |
| `R2b_20261027/results/00c/aef_versions.csv` | 00c:34 | year (6) | AEF collection, first image id, dataset/model version | — |

### 4.2 AEF parcel level (04, 05)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `…/04_validate_szif/A_auc.csv` | 04:490 | subset × score (14) | pooled AUC of 7 AEF 2024 scores, with block CI, rank-biserial and MWU p | — |
| `…/04_validate_szif/A_control_pseudo_years.csv` | 04:507 | year (6) | pooled AUC of p_Y (2019-23) and d_raw (2024) | — |
| `…/04_validate_szif/B_coefficients.csv` | 04:592 | model × term (12) | mixed model log(d_raw) ~ label + covariates, groups = district | — |
| `…/04_validate_szif/C_auc_differences.csv` | 04:521 | score pair (21) | paired pooled AUC differences | — |
| `…/04_validate_szif/descriptive_by_class.csv` | 04:605 | class × variable (18) | median/IQR of d_raw and loo_d_Y | Fig. 6 gate (`FIG`:56) |
| `…/05_robustness/R1_auc.csv` | 05:439 | subset × score (8) | pooled AUC of the B4 scores (no 2021) | — |
| `…/05_robustness/R1_pseudo_years.csv` | 05:455 | year (5) | pooled AUC, B4 pseudo years | — |
| `…/05_robustness/R1_descriptive.csv` | 05:466 | class × variable (15) | medians of the B4 scores; **all 18,718 parcels, no common filter** (05:398) | — |
| `…/05_robustness/R1_vs_04.csv` | 05:488 | score (4) | 5-year vs B4 AUC | — |
| `…/05_robustness/R2_stratified_auc.csv` | 05:545 | year (6) | stratified AUC (fixed CI) of p_Y / d_raw, plus pooled AUC on eligible districts | — |
| `…/05_robustness/R2_district_table.csv` | 05:557 | district (15 largest by n orchards) | orchard counts, share claimed, medians | — |

`…` = `R2b_20261027/results`.

### 4.3 CHMI, dose-response, S2 (06, 07, 10)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `…/06_chmi/frost_window_diagnostics.csv` | 06:564 | date × element (810) | station daily distribution, 1 Apr–15 May 2019-24 | — |
| `…/06_chmi/gdd_by_year.csv` | 06:615 | year (6) | station GDD quartiles, 1 Jan–16 Apr | — |
| `…/06_chmi/interp_cv.csv` | 06:972 | field × window × year (20) | strict-LOSO RMSE / bias of the interpolation | Fig. 1 gate (`FIG`:39) |
| `…/07_dose_response/D0_collinearity_spearman.csv` | 07:358 | year × class × var pair (288) | Spearman ρ among tmi_fdd, tpm_fdd, gdd, VYSKA | — |
| `…/07_dose_response/D1_coefficients.csv` | 07:517 | class × year × model × dose_var × term (264) | MixedLM M0/M1 coefficients | via `appD_long` |
| `…/07_dose_response/D1_model_comparison.csv` | 07:518 | class × year × dose_var (42) | AIC, llf, LRT M1 vs M0 | via `appD_long` |
| `…/07_dose_response/D2_year_level.csv` | 07:554 | class × year (18) | medians of distance, GDD, dose | — |
| `…/07_dose_response/D3_label_vs_dose.csv` | 07:644 | exposure score (6) | AUC of claim vs exposure (orchards 2024), pooled and stratified | — |
| `…/10_s2/S2_nobs_exclusion.csv` | 10:366 | year × window × class (72) | NOBS<2 exclusions; **all 18,718 parcels** | — |
| `…/10_s2/S2_score_coverage.csv` | 10:454 | S2 score (12) | parcels with a finite 2024 score; **all parcels** (orchard total 4,800) | — |
| `…/10_s2/S2_auc.csv` | 10:610 | S2 score (12) | stratified and pooled AUC of the unmatched 2024 S2 scores; `aef_*` = AEF **d_raw** on the same orchards | — |
| `…/10_s2/S2_pseudo_years.csv` | 10:616 | score × year (60) | stratified AUC of the S2 pseudo years | — |
| `…/10_s2/S2_dose_response.csv` | 10:736 | score × class × year × model × term (384) | MixedLM of −score on the TMI dose; vinice and ovocný sad; **not restricted to the common population** | via `appD_long` |
| `…/10_s2/S2_ndvi_timecourse.csv` | 10:823 | window × label × period (16) | median NDVI, 2024 vs baseline mean; **all 4,800 orchards**; rounded to 3 dp at release | S8 (`bd` `ROUND`) |

### 4.4 Pixel aggregation (12, 12 east-of-18 sensitivity, t04)

Each file type exists in three directories with identical columns:
- `…/12_aggregation_test/` (AEF, written by 12);
- `…/12_aggregation_test/sens_excl_east18/` (AEF, 12 `--exclude-east-of-18`; parcels with centroid lon > 18.0 dropped, 12:122-126, 647);
- `…/tessera/t04_aggregation_test/` (TESSERA, written by t04).

| File | Write lines 12 / t04 | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `tau.txt` (3 files) | 12:316 / t04:410 | text, 2 lines | τ value and its definition | — |
| `AGG_auc.csv` (3) | 12:418 / t04:512 | score × kind × year (63) | stratified AUC, fixed and two-stage CI | Fig. 4 (12, t04: `FIG`:50-51) |
| `AGG_pseudo_years.csv` (3) | 12:423 / t04:517 | score × year (45) | the `kind=raw`, year ≠ 2024 rows of AGG_auc | — |
| `AGG_diff_vs_parcel_mean.csv` (3) | 12:454 / t04:548 | score × kind (16) | paired AUC difference, pixel score − parcel mean | — |
| `AGG_contrast.csv` (3) | 12:486 / t04:580 | score (9) | unmatched contrast AUC(2024) − mean pseudo | — |
| `AGG_verdict.csv` (3) | 12:526 / t04:620 | score (9) | decision-rule conditions | — |
| `AGG_descriptive.csv` (3) | 12:559 / t04:653 | variant × class × year × stat (108) | median of pmean / p90 / exc; all classes | — |
| `tessera/t04_aggregation_test/COMPARE_aggregation.csv` | t04:726 | model × score (18) | AEF and TESSERA AGG_verdict rows stacked | — |

### 4.5 Controls and two-stage CIs (13 = AEF + Sentinel-2; t05 = TESSERA)

Each file exists as `…/13_controls_ci/<f>` and `…/tessera/t05_controls_ci/<f>`.

| File | Write lines 13 / t05 | Row unit (n 13 / t05) | Content | Ms item |
|---|---|---|---|---|
| `MAIN_auc_two_stage.csv` | 13:570 / t05:448 | model × score × year × kind (136 / 56) | stratified AUC, fixed and two-stage CI, incl. F10 and S2 rows | Fig. 4 (`FIG`:48-49) |
| `MAIN_contrast.csv` | 13:574 / t05:452 | score × contrast_type (18 / 8) | E2, unmatched, fd, placebo, D_placebo, excl_2021 contrasts | — |
| `MAIN_decision_rule.csv` | 13:579 / t05:457 | score (13 / 2) | decision-rule conditions (secondary) | — |
| `MAIN_label_noise_bound.csv` | 13:774 / t05:669 | quantity × a × b (32 / 32) | U/(1 − a − b) bound; `assumption` rewritten after the run (§1) | — |
| `MAIN_s2_paired.csv` | 13:562 / t05:441 | S2 score (12 / 12) | S2 `_eventm` vs AEF / TESSERA `d_event_m` on the same orchards; paired difference | Fig. 5 and Fig. S8 (`FIG`:52-53, 203) |
| `A2_stability.csv` | 13:643 / t05:524 | parcel_set × score × kind (24 / 24) | E1 / p_Y AUCs on the stability subsets, plus a decision-rule summary row | — |
| `A1_positive_control.csv` | 13:717 / t05:604 | score_source × split × change_years (12 / 12) | positive-control AUC | — |
| `A1_event_time_profile.csv` | 13:724 / t05:611 | k (5 / 5) | A1 AUC at event time k | Fig. 7 (`FIG`:58-59) |

### 4.6 Descriptives, post-hoc and Methods facts (14, 15, 16, 17)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `…/14_descriptives/C05_declared_area_ratio.csv` | 14:78 | population (2) | ratio of SZIF declared area to geometry area, claimed orchards; rounded to 4 dp | Table S5.1 (`bd` `ROUND`) |
| `…/14_descriptives/C14_event_window_share.csv` | 14:103 | element × population × class (16) | share of parcels whose whole 2024 dose falls in the event window | — |
| `…/15_district_influence/district_weights.csv` | 15:281 | model × estimand × district (138) | weights w_k and the district terms (post hoc) | Fig. 7 caption, count only (`FIG`:60) |
| `…/15_district_influence/lodo.csv` | 15:282 | model × estimand × dropped district (138) | leave-one-district-out estimates | — |
| `…/15_district_influence/lodo_summary.csv` | 15:283 | model × estimand (8) | LODO min/max, most influential district | — |
| `…/15_district_influence/equal_weights.csv` | 15:284 | model × estimand (8) | planned-weight vs equal-weight estimate | — |
| `…/16_posthoc_calibration/P1_event_time_aucs.csv` | 16:379 | model × split × k (40) | A1 profile AUCs with shared cluster draws | — |
| `…/16_posthoc_calibration/P1_increment.csv` | 16:380 | model × split (8) | Inc = AUC(k=0) − mean AUC(k≠0) | — |
| `…/16_posthoc_calibration/P1_replicates.csv` | 16:381 | model × split × k × rep (96,000) | bootstrap replicates | — |
| `…/16_posthoc_calibration/P2_year_aucs.csv` | 16:382 | model × score × year (22) | yearly AUCs of fd_Y and p_Y | — |
| `…/16_posthoc_calibration/P2_trend.csv` | 16:383 | model × series (4) | OLS trend of AUC on year, 2024 prediction and deviation | — |
| `…/16_posthoc_calibration/P2_replicates.csv` | 16:384 | model × series × rep (8,000) | bootstrap replicates of b, pred_2024, auc_event, dev | — |
| `…/17_methods_facts/lpis_class_totals.csv` | 17:221 | class × subset (8) | LPIS 2024-12-31 counts and areas, all vs ≥ 1000 m² (raw shapefile, not common) | — |
| `…/17_methods_facts/district_table.csv` | 17:266 | district (75) | common-parcel counts by class, eligibility, E1 weight share; suppressed cells (§1) | — |
| `…/17_methods_facts/station_network.csv` | 17:359 | kind × field × window × year (× class) (104) | station counts and distances in km | — |
| `…/17_methods_facts/event_by_class_claim.csv` | 17:396 | class × claim status (6) | event-window TMI/TPM minima and doses; rounded to 0.1 at release | Table 2 (`bd` `ROUND`) |
| `…/17_methods_facts/season_by_year_class.csv` | 17:422 | year × class × variable (72) | GDD and dose median / P25 / P75 | Fig. 3 gate (`FIG`:47) |
| `…/17_methods_facts/embedding_norms.csv` | 17:489 | model × year (12) | L2 norms of the raw parcel-mean embeddings | — |

### 4.7 TESSERA parcel level (t02)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `…/tessera/t02_validate/T_auc.csv` | t02:694 | score × metric (13) | stratified (fixed CI) and pooled AUC of the TESSERA 2024 scores | — |
| `…/tessera/t02_validate/T_pseudo_years.csv` | t02:728 | year (6) | stratified AUC of p_Y / d_raw (cosine) | — |
| `…/tessera/t02_validate/T_year_level.csv` | t02:756 | class × year × variable (18) | median / IQR of the TESSERA cosine distances | Fig. 6 gate (`FIG`:57) |
| `…/tessera/t02_validate/T_dose_response.csv` | t02:924 | class × year × model × term (144) | MixedLM of log cosine distance on the TMI dose | via `appD_long` |
| `…/tessera/t02_validate/COMPARE_models.csv` | t02:999 | model × score × metric (32) | AEF / TESSERA / S2 stratified AUCs side by side | — |

### 4.8 Manuscript tools (`manuscript/`)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `manuscript/descriptives/a_positive_control_counts.csv` | `cd`:116 | change year (9) | A1 positive counts by class; stable_full negatives | — |
| `manuscript/descriptives/b_event_window_exposure.csv` | `cd`:157 | class × claim × variable (24) | event-window minima and doses; rounded to 0.1 | Table 2 (`MSR`:20) |
| `manuscript/descriptives/c_orchard_score_distributions.csv` | `cd`:209 | product × score × claim (48) | p_Y, m_Y, d_event_m, d_raw distributions; rounded to 3 dp | S7 (`MSR`:20) |
| `manuscript/descriptives/e_s2_anomalies_2024.csv` | `cd`:267 | score × group (48) | raw 2024 S2 anomalies (not sign-flipped) | S8 (`MSR`:20) |
| `manuscript/descriptives/f_dose_coef_2024_vs_baseline.csv` | `cd`:442 | response × class × dose × term (46) | 2024 dose coefficient vs the 2019-23 range | — |
| `manuscript/descriptives/g_pixel_parcel_years_missing.csv` | `cd`:485 | product × variant × year (24) | orchard parcel-years without pixels or with n_px < 5 | — |
| `manuscript/descriptives/i_class_score_distributions.csv` | `cd`:227 | product × class × score (42) | score distributions by class | — |
| `manuscript/descriptives/m_s2_pre_anomaly_2024.csv` | `cd`:384 | score × group (8) | 2024 PRE-window lvl anomaly | S8 (`MSR`:20) |
| `manuscript/table2_exposure.csv` | `cr`:237 | group (5) | Table 2 values as printed, rounded half-up | Table 2 (`MSR`:21) |
| `manuscript/appA_check.txt` | `aA`:106 | text | numerical check of AUC_obs − 0.5 = (1 − a − b)(AUC_true − 0.5) | S1, Table S1.1 (`MSR`:22) |
| `manuscript/appB_per_sim.csv` | `aB`:158 | test × scenario × sim (800) | synthetic-test estimates per simulation | S2, Table S2.1 (`MSR`:23) |
| `manuscript/appB_summary.csv` | `aB`:173 | test × scenario × quantity (18) | mean, SE, 2.5/97.5 % over 200 simulations | S2 (`MSR`:23) |
| `manuscript/appD_long.csv` | `aD`:67 | product × response × class × dose × year (102) | LRT and M1 dose / interaction coefficients | S4, Tables S4.1-S4.3 (`MSR`:24) |
| `manuscript/appD_checks.txt` | `aD`:95 | text | convergence flags; 2024 vs baseline range | S4 (`MSR`:24) |
| `manuscript/1a_strata_AEF.csv`, `1a_strata_TESSERA.csv` | `c1a`:141 | A1 stratum (52 each) | A1 primary strata with n1, n0, w, AUC | S10 (`MSR`:25) |
| `manuscript/1a_weight_by_class.csv` | `c1a`:154 | model × class (6) | A1 weight share by class; district 3704 share | S10 (`MSR`:25) |

### 4.9 Figure data (`figures/`)

| Path | Producer : line | Row unit (n) | Content | Ms item |
|---|---|---|---|---|
| `figures/fig01a_parcels_data.csv` | `f01`:260 | parcel centroid (18,633) + CHMI station (255) | panel (a): common-population parcels by class and district, centroid in EPSG:5514; stations with daily TMI in 2024 (position as in 06:222-275); no claim information | Fig. 1a (`FIG`) |
| `figures/fig01b_districts_data.csv` | `f01`:260; counts `fd`:29-49 | district (77: 76 okresy and Prague) | panel (b): common orchards, claimed and unclaimed orchards and the claimed share per district, eligibility; suppressed cells (§2) | Fig. 1b (`FIG`) |

Total: 109 documented files: 104 CSV, 3 `tau.txt`, `appA_check.txt` and `appD_checks.txt`. `CHANGES.csv` and `SHA256SUMS` are excluded.

## 5. Columns (alphabetical; one row per meaning)

**Notation.**
- `bool` = the strings True / False.
- "E*n*" = *n* empty cells in that file.
- Units: AUC, shares and z-values have no unit. Cosine distance on raw vectors lies in [0, 2]. Temperatures are °C; doses and GDD are °C·d.
- Where a column means the same thing in several files, the evidence names the writer of the main file.

| Column | Meaning | Unit | Domain / codes (from published CSVs) | Evidence |
|---|---|---|---|---|
| `a` (MAIN_label_noise_bound) | assumed P(undamaged \| claimed) | share | 0, 0.1, 0.2, 0.3 | `ct`:757-761, 840-850 |
| `a` (P2_trend) | OLS intercept of AUC on calendar year | AUC | float | 16:333-337 |
| `aef_auc` | AEF `d_event_m` stratified AUC on the S2 pair's orchards | – | [0,1] | 13:507-520 |
| `aef_auc_pooled`, `aef_auc_stratified` | AEF **d_raw** pooled / stratified AUC on the S2 row's orchards | – | [0,1] | 10:543-608 |
| `aef_ci_high_pooled`, `aef_ci_low_pooled` | block-bootstrap CI of `aef_auc_pooled` | – | [0,1] | 10:543-608 |
| `aef_ci_high_stratified`, `aef_ci_low_stratified` | fixed CI of `aef_auc_stratified` | – | [0,1] | 10:543-608 |
| `aef_ci_high_two_stage`, `aef_ci_low_two_stage` | two-stage CI of `aef_auc` | – | [0,1] | 13:507-520 |
| `aef_score` | AEF score paired with S2 | – | `d_event_m` | 13:507-520 |
| `aic` | Akaike IC of the row's model (M0 or M1) | – | float | 10:648-734; t02:905-922 |
| `aic_m0`, `aic_m1` | AIC of M0 / M1; fallback −2llf + 2k | – | float | 07:411-416, 498-512 |
| `all classes`, `chmelnice`, `ovocný sad`, `vinice` (a_positive_control_counts) | A1 parcel counts by class (`all classes` = sum) | parcels | int ≥ 0 | `cd`:95-116 |
| `all_ci_low` | cond1-3 all True under the CI-lower-bound reading | – | bool; E21 in A2 (non-summary rows) | `ag`:845-849 |
| `all_point` | cond1-3 all True under the point reading | – | bool; E21 in A2 | `ag`:845-849 |
| `area_geom_ha` | Σ geometry area | ha | float | 17:205-208 |
| `area_vymera_sum` | Σ LPIS `VYMERA` | ha (inferred) | float | 17:209 |
| `assumption` | text of the label-noise bound (a, b definitions) | – | 1 string | `ct`:758, 850 |
| `auc` (04/05 A_, R1_) | pooled AUC | – | [0,1] | 04:216-248, 479-507 |
| `auc` (AGG_*, MAIN_auc_two_stage, A2, A1_*, P1_event_time_aucs, P2_year_aucs) | stratified AUC (A1: stratum-weighted) | – | [0,1] | `ag`:441-499, 703-826; `ct`:478-489 |
| `auc` (P1_replicates) | replicate AUC; on `k = Inc` rows the replicate **increment** | – | float; E450 (NaN replicates) | 16:276-279 |
| `auc` (1a_strata_*) | AUC within one A1 stratum | – | [0,1] | `c1a`:116-124 |
| `auc_2024` | 2024 AUC used for cond1 | – | [0,1] | 12:502-523; 13:370-394 |
| `auc_2024_ci_high_two_stage`, `auc_2024_ci_low_two_stage` | two-stage CI of `auc_2024` | – | [0,1] | same |
| `auc_5yr` | 04 `A_auc` AUC (5-year baseline) | – | [0,1] | 05:469-487 |
| `auc_a`, `auc_b` | AUC of the pixel score / of the parcel-mean reference | – | [0,1] | 12:432-451 |
| `auc_B4` | AUC with the B4 baseline | – | [0,1] | 05:469-487 |
| `auc_dexcess_bias`, `auc_dexcess_old_bias`, `auc_zm_bias`, `auc_zparcel_bias` | simulated AUC − 0.5 of d_excess_m (v2) / d_excess (v1) / z_m / z_parcel | – | float; E600 (F10 rows) | `aB`:76-95 |
| `auc_diff` | AUC(score_a) − AUC(score_b), pooled paired | – | [−1,1] | 04:510-521 |
| `auc_diff_B4_minus_5yr` | `auc_B4` − `auc_5yr` | – | float | 05:469-487 |
| `auc_event` (AGG_contrast, MAIN_contrast) | 2024 AUC in an unmatched or fd contrast | – | [0,1]; empty on matched rows | `ag`:561-618 |
| `auc_event` (P2_*) | AUC of the P2 event score (`event_score`) | – | [0,1] | 16:333-340 |
| `auc_event_mean` | mean_Y AUC(m_Y), matched rows | – | [0,1]; empty otherwise | `ag`:631-697 |
| `auc_k0` | A1 AUC at k = 0 | – | [0,1] | 16:270-275 |
| `auc_pooled` | pooled AUC | – | [0,1] | 07:563-643; 10:543-608; t02:667-693 |
| `auc_pooled_eligible_only` | pooled AUC over orchards of eligible districts | – | [0,1] | 07:563-643 |
| `auc_pseudo_mean` | mean AUC over pseudo years | – | [0,1] | `ag`:561-697 |
| `auc_stratified` | stratified AUC, fixed CI in the sibling columns | – | [0,1] | 10:543-616; t02:667-728, 932-998 |
| `b` (MAIN_label_noise_bound) | assumed P(damaged \| unclaimed) | share | 0, 0.1, 0.2, 0.3 | `ct`:757-761 |
| `b` (P2_trend, P2_replicates) | OLS slope of AUC per year | AUC·yr⁻¹ | float | 16:333-340 |
| `b` (appD_long) | M1 coefficient of the z-scored dose | log-distance or S2 units per SD | float | `aD`:37-39, 57-58 |
| `b_ci_high`, `b_ci_low` | bootstrap CI of the slope `b` | AUC·yr⁻¹ | float | 16:333-337 |
| `b_se` | SE of `b` (appD) | as `b` | float | `aD`:37-39 |
| `baseline_max`, `baseline_min` | max / min of the 2019-23 coefficients | coef | float; E12 (`_ev` doses: no baseline) | `cd`:391-441 |
| `baseline_max_year`, `baseline_min_year` | year of that max / min | year | 2019-2023; E12 | same |
| `change_year` | A1 change-year row label | – | 2019…2024, `2019-2024`, `2020-2024 (primary)`, `negatives (stable_full)` | `cd`:95-116 |
| `change_years` | A1 change-year set | – | `2020-2024 (primary, D6)`, `2019-2024 (sensitivity)` | 13:695-710 |
| `ci_high`, `ci_low` (04 A_, C_, 05 R1_) | pooled district-block-bootstrap 95 % CI | – | [0,1] | 04:204-248 |
| `ci_high`, `ci_low` (R2_stratified_auc, T_pseudo_years, COMPARE_models) | fixed CI of the stratified AUC | – | [0,1] | `ee`:81-162 |
| `ci_high`, `ci_low` (B_coefficients, D1_coefficients, S2_dose_response, T_dose_response) | 95 % CI of the model coefficient (statsmodels) | coef | float | 04:529-592; 07:424-436 |
| `ci_high`, `ci_low` (P1_increment) | two-stage cluster CI of `inc` | – | float | 16:270-275 |
| `ci_high_5yr`, `ci_low_5yr` / `ci_high_B4`, `ci_low_B4` | pooled CI of `auc_5yr` / `auc_B4` | – | [0,1] | 05:469-487 |
| `ci_high_fixed`, `ci_low_fixed` | fixed (district-only) CI | – | [0,1] or contrast scale | `ag`:441-499 |
| `ci_high_pooled`, `ci_low_pooled` | block-bootstrap CI of `auc_pooled` | – | [0,1] | `ee`:34-42 |
| `ci_high_shared`, `ci_low_shared` | CI from cluster draws shared across k | – | [0,1] | 16:263-266 |
| `ci_high_stratified`, `ci_low_stratified` | fixed CI of `auc_stratified` | – | [0,1] | `ee`:81-162 |
| `ci_high_two_stage`, `ci_low_two_stage` | two-stage CI | – | [0,1] or contrast scale | `ag`:441-499 |
| `claim`, `claim_status` | claim group | – | `all`, `claimed`, `unclaimed` | `cr`:230-231; 17:374-395; `cd`:132-209 |
| `class_en` | English class name | – | `Orchards`, `Vineyards`, `Hop gardens`; E255 in fig01a (station rows) | `aD`:23, 66; `f01`:250 |
| `crs` (fig01a) | coordinate reference system of `x`, `y` | – | `EPSG:5514` | `f01`:258 |
| `cls`, `klass` | LPIS class (KULTURANAZ) | – | `vinice`, `ovocný sad`, `chmelnice` | `aD`:23; `c1a`:146-153 |
| `coef` | model coefficient of `term` | log-distance or score units per SD | float | 04:529-592; 07:424-436; 10:648-734; t02:905-922 |
| `coef_2024`, `se_2024` | 2024 M1 coefficient and SE | as coef | float | `cd`:391-441 |
| `collection` | GEE collection id | – | `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` | 00c:24-33 |
| `command` | command run for the step | – | string | steps.csv (pipeline-runner wrapper) |
| `compared_to` | reference score of the difference | – | `parcel_mean`, `parcel_mean_z` | 12:432-451 |
| `cond1_auc2024_ci_low_gt_0p5`, `cond1_auc2024_point_gt_0p5` | cond1 (2024 AUC > 0.5), CI-low / point reading | – | bool; E21 in A2 | `ag`:832-844 |
| `cond2_contrast_ci_low_gt_0`, `cond2_contrast_point_gt_0` | cond2 (contrast > 0) | – | bool; E21 in A2 | same |
| `cond3_z_auc2024_ci_low_gt_0p5`, `cond3_z_auc2024_point_gt_0p5` | cond3 (z-version AUC > 0.5) | – | bool; E21 in A2 | same |
| `contrast` | contrast estimate: matched (E2), unmatched, fd, placebo, D_placebo or excl_2021, per `contrast_type`; AGG/verdict rows = unmatched | AUC difference | float; E21 in A2 | `ag`:561-697; `ct`:805-835 |
| `contrast_ci_high_two_stage`, `contrast_ci_low_two_stage` | two-stage CI of `contrast` | – | float | 13:370-394 |
| `contrast_e2`, `contrast_placebo` | components of D_placebo (E2, Contrast_m_placebo) | – | float; set only on the `D_placebo (F10b)` row | `ct`:815-825 |
| `Contrast_fd`, `Contrast_placebo`, `D_placebo`, `E2` (appB_per_sim) | simulated estimand values | – | float; E200 for the F10-only columns | `aB`:124-155 |
| `contrast_type` | contrast definition | – | `matched (v2-F1, E2)`, `unmatched d_raw (v1, descriptive)`, `fd (F10a)`, `placebo_2023 (F10b)`, `D_placebo (F10b)`, `excl_2021 (F10c)` | 13:530-541; `ct`:805-835 |
| `conv_m0`, `conv_m1`, `converged`, `converged_2024`, `converged_m0`, `converged_m1` | statsmodels convergence flag | – | bool | 07:438-503; `aD`:36, 56-57 |
| `D_placebo` | see `Contrast_fd` row | | | |
| `DATASET_VERSION`, `MODEL_VERSION` | AEF image properties | – | 1 (1.0); 2.1 | 00c:24-33 |
| `date` | calendar day | date | 1 Apr–15 May 2019-24 | 06:519-563 |
| `definition` | text definition of `variable` | – | 3 strings (GDD, TMI dose, TPM dose) | 17:402-422 |
| `degenerate_retry_rejected` (and `_m0`, `_m1`) | an L-BFGS retry fit was rejected as degenerate | – | bool | 07:366-373 |
| `delta` | `estimate_without` − `full_estimate` | estimand units | float | `di`:111-119 |
| `dev` | `auc_event` − `pred_2024` | AUC | float | 16:333-340 |
| `dev_ci_high`, `dev_ci_low` | bootstrap CI of `dev` | AUC | float | 16:333-337 |
| `diff` | AUC(pixel score) − AUC(parcel mean), paired | – | float | `ag`:505-543 |
| `diff_ci_high_two_stage`, `diff_ci_low_two_stage` | two-stage CI of the S2 − embedding difference | – | float | 13:507-520 |
| `diff_s2_minus_aef`, `diff_s2_minus_tessera` | `s2_auc` − AEF / TESSERA AUC, same draws | – | float | 13:507-520; t05:424-439 |
| `difference` | `equal_weight_estimate` − `planned_weighted_estimate` | estimand units | float | 15:247-279 |
| `district_dropped` | OKRES_KOD left out | code | int | `di`:111-119 |
| `district_name` | district name | – | always empty: no name attribute in the data (15:31-33) | 15:31-33; `docs/audit/11_methods_facts_addendum.md:27` |
| `district_name` (fig01a) | district name from RÚIAN (`NAZEV`; Prague from the kraj layer) | – | 77 names; E255 (station rows) | `f01`:249-251 |
| `district_term` | per-district term of the estimand (see §3) | AUC or AUC difference | float | `di`:8-21 |
| `dose` | dose variable | – | `tmi_fdd`, `tpm_fdd` | `aD`:30-31, 54 |
| `dose_var` | dose in the model | – | `none` (M0), `tmi_fdd`, `tpm_fdd`, `tmi_fdd_ev`, `tpm_fdd_ev` (`_ev` 2024 only) | 07:438-503 |
| `E1_weight_share_post_hoc` | E1 district weight share (post hoc, from 15) | share | (0,1]; E56 (non-eligible districts) | 17:228-266 |
| `E2` | see `Contrast_fd` row | | | |
| `element` (06) | CHMI element | – | `TMI`, `TMInoc`, `TPM` (diagnostics); `TMI`, `TPM`, `T` (interp_cv, station_network; E4) | 06:519-563, 931-936 |
| `element` (C14) | dose field | – | `tmi_fdd`, `tpm_fdd` | 14:91-99 |
| `eligible` | district is eligible (§3) | – | bool | 17:228-266; fig01b `fd`:48 |
| `eligible_districts` | `;`-joined OKRES_KOD of the eligible districts of the S2 pair | – | string | 13:507-520 |
| `end_utc`, `start_utc`, `seconds`, `exit`, `n_outputs` | step end / start time (UTC), duration, exit code, output count | ISO time; s | exit 0 | steps.csv (pipeline-runner wrapper) |
| `equal_weight_estimate` | mean of district terms | estimand units | float | `di`:106-108 |
| `estimand` (15) | estimand | – | `E1`, `E2`, `Contrast_fd`, `A1` | 15:153 |
| `estimand` (c_, i_) | score family | – | `p_Y`, `m_Y`, `d_event_m`, `d_raw` | `cd`:189-209 |
| `estimate` | point value of the bounded quantity | AUC difference | float | `ct`:840-850 |
| `estimate_without` | LODO estimate | estimand units | float | `di`:111-119 |
| `event_score` | P2 event score | – | `fd_2024`, `d_event_m` (+`_cosine` for TESSERA) | 16:333-337 |
| `field` | interpolated field | – | `tmi`, `tpm`, `tmi_ev`, `tpm_ev`, `gdd`; E4 in station_network | 06:891-896, 931-936 |
| `first_image` | `system:index` of the first AEF image in the year | – | string | 00c:24-33 |
| `fit_years` | years of the P2 trend fit | – | `2020-2023` (fd), `2019-2023` (pseudo) | 16:333-337 |
| `full_estimate` | estimand with all districts | estimand units | float | `di`:100-104 |
| `gdd_iqr`, `gdd_median`, `gdd_q25`, `gdd_q75` | station GDD distribution | °C·d | float | 06:591-614 |
| `group` | parcel group | – | `claimed orchards`, `unclaimed orchards`, `vineyards`, `hop gardens` (+ `orchards` in table2) | `cr`:124-130; `cd`:245-266 |
| `i`, `i_se` | M1 gdd_z × dose_z coefficient and SE | as `b` | float | `aD`:39, 59 |
| `inc` | AUC(k=0) − mean AUC(k ≠ 0) | AUC | float | 16:270-275 |
| `index`, `index_name` | S2 index | – | `NDVI`, `CIre` | 10:119-123 |
| `iqr` | q75 − q25 | as variable | float | 04:597-604; `cd`:72-79 |
| `is_primary` | score is `pmean_V0` | – | bool | 12:502-523 |
| `k` | event-time offset (positives scored at Y + k) | years | −2…2; `Inc` in P1_replicates | `ct`:723-748; 16:276-279 |
| `kind` (AGG_*) | `raw` score or its `z` version (2024) | – | `raw`, `z` | 12:365-414 |
| `kind` (MAIN_auc_two_stage, P2_year_aucs) | role of the row | – | `event`, `pseudo`, `matched_event`, `fd_pseudo (F10a)`, `fd_event (F10a)`, `placebo_event (F10b)`, `placebo_pseudo (F10b)`, `placebo_matched_event (F10b)`, `excl_2021_event (F10c)`, `excl_2021_pseudo (F10c)`, `excl_2021_matched_event (F10c)`, `event_unmatched` (S2, 13 only) | `ct`:788-804; 13:483-552 |
| `kind` (A2_stability) | row type | – | `event`, `pseudo`, `summary` | `ct`:498-597 |
| `kind` (station_network) | distance type | – | `parcel_to_nearest_station`, `inter_station_nn`, `parcel_to_nearest_qualifying_station` | 17:286-359 |
| `kind` (e_s2_anomalies) | S2 score type | – | `lvl`, `did` | `cd`:245-266 |
| `KULTURANAZ` | LPIS class (§6) | – | `vinice`, `ovocný sad`, `chmelnice`; plus `all classes` (C14, 17, b_) or `all three classes` (lpis_class_totals); E in station_network; E255 in fig01a (station rows) | 01:72 |
| `lat`, `lon` (fig01a) | station position (WGS 84) from CHMI `meta1.csv` | degrees | E18,633 (parcel rows) | `f01`:255-256; 06:222-275 |
| `layer` (fig01a) | row type | – | `parcel_centroid`, `chmi_station_tmi_2024` | `f01`:250, 255 |
| `label` | claim label | – | `damaged`, `undamaged` | 10:806-822 |
| `largest_share`, `largest_share_district` | largest district weight share and its OKRES_KOD | share; code | float; int | 15:247-279 |
| `lbfgs_retry` (and `_m0`, `_m1`) | the fit was retried with L-BFGS | – | bool | 07:377-405 |
| `level_used` | A1 stratification level | – | `(Y, OKRES_KOD, KULTURANAZ)`, `(Y, OKRES_KOD)` | `ct`:333-384 |
| `llf`, `llf_m0`, `llf_m1` | ML log-likelihood | – | float | 07:498-512; 10:648-734 |
| `lodo_max`, `lodo_max_district`, `lodo_min`, `lodo_min_district` | max / min LODO estimate and the dropped district | estimand; code | float; int | `di`:122-133 |
| `lr`, `lr_df` | LRT statistic M1 vs M0, df | – | float; 2 | `aD`:34, 54-55 |
| `lrt_df`, `lrt_p`, `lrt_stat` | LRT 2(llf1 − llf0), df 2, chi² p (NaN if stat < 0) | – | float; df 2; filled on M1 rows only in S2_dose_response (E144), on both rows in T_dose_response | 07:498-512; 10:648-734; t02:905-922 |
| `max`, `median`, `min`, `p1`, `p99` (embedding_norms) | L2-norm quantiles | embedding units | float | 17:464-489 |
| `max_km`, `median_km`, `min_km`, `p10_km`, `p90_km` | distance quantiles (linear interpolation) | km | float | 17:286-359 |
| `mean`, `se`, `p2_5`, `p97_5`, `n_nan` (appB_summary) | mean, SE, 2.5/97.5 % over the simulations; NaN count | – | float; n_nan 0 | `aB`:160-173 |
| `mean_auc_k_other` | mean AUC over k ≠ 0 | – | [0,1] | 16:270-275 |
| `mean_bias`, `rmse` | strict-LOSO mean error and RMSE | °C (gdd: °C·d) | float | 06:745-805, 886-892 |
| `median`, `q25`, `q75` | quantiles of the row's variable | as variable | float; rounded at release in C05 and b_/c_/e_/m_ (§1) | 04:597-604; `cd`:72-79; 14:62-77 |
| `median` (frost_window_diagnostics) | median station daily value | °C | float | 06:519-563 |
| `median` (AGG_descriptive) | median of `stat` over parcels | distance or share | float | 12:541-558 |
| `median_abs_gdd_anom` | median \|gdd − parcel's 6-year mean gdd\| | °C·d | float | 07:539-553 |
| `median_d_raw`, `median_loo_d_2021` | median d_raw / loo_d_2021 in the district | cosine | float | 05:548-556 |
| `median_dist`, `median_gdd`, `median_tmi_fdd` | medians of the response distance, GDD, TMI dose | cosine; °C·d | float | 07:539-553 |
| `median_n_px_all_rows` | median pixel count per parcel-year | pixels | int | `cd`:449-484 |
| `median_n_stations_per_day` | median stations per day used (gdd: CV stations) | stations | int | 06:891-896 |
| `median_ndvi` | median NDVI (2024) or median of the parcel baseline means | NDVI | float, 3 dp | 10:806-822 |
| `median_vymera_x1e4_over_geom_area` | median VYMERA·1e4 / geometry area (m²) | ratio | float | 17:196-220 |
| `metric` | distance or index | – | `cosine`, `euclidean`, `mahalanobis`, `NDVI`, `CIre` | 13:311-338; t05:140-151 |
| `model` (B_coefficients) | covariate set | – | `B1`, `B2` | 04:542-543 |
| `model` (D1, S2_dose_response, T_dose_response) | M0 (gdd + SVAZITOST) / M1 (+ dose + gdd × dose) | – | `M0`, `M1` | 07:459-479 |
| `model` (other files) | product | – | `AEF`, `TESSERA`, `Sentinel-2` | 13; t05; 15; 16; 17 |
| `most_influential_delta`, `most_influential_district` | largest \|delta\| and its district | estimand; code | float; int | `di`:122-133 |
| `mwu_p` | one-sided ("greater") Mann–Whitney p; assumes independent parcels | – | [0,1] | 04:479-488 |
| `n` (most AUC / AGG / MAIN tables) | parcels (orchards) in the row's population | parcels | int | 12:365-414; `ct`:478-489 |
| `n` (AGG_descriptive, descriptive_by_class, T_year_level, D2, S2_nobs_exclusion, b_/c_/e_/i_/m_, 17) | non-NaN parcels summarised | parcels | int | 12:541-558; `cd`:72-79 |
| `n` (appB_summary) | simulations | sims | int | `aB`:160-173 |
| `n0`, `n1` (district_weights, 1a_strata) | unclaimed / claimed (A1: stable / changed **rows**) | parcels or rows | int | `di`:35-46, 90-98; `c1a`:111-113 |
| `n_baseline_not_converged`, `n_baseline_years` | baseline fits not converged; baseline years available | count | 0-5; E12 | `cd`:391-441 |
| `n_boot`, `seed` | bootstrap size, RNG seed | – | 2000; 42 | 16:270-275, 333-337 |
| `n_claimed` (fig01b) | claimed common orchards in the district | parcels | int; E29 (27 suppressed: fewer than 5 claimed or unclaimed, §2; 2 without orchards) | `fd`:29-49; `f01`:102-134 |
| `n_claimed_orchards`, `n_unclaimed_orchards` | common orchards by claim | parcels | int; E27 (suppressed: fewer than 5 claimed or unclaimed, `bd` `SUPPRESS`) | 17:228-266 |
| `n_common_all_classes`, `n_common_chmelnice`, `n_common_orchards`, `n_common_vinice` | common parcels in the district | parcels | int | 17:228-266 |
| `n_damaged`, `n_undamaged` | claimed / unclaimed orchards in the row | parcels | int | 04:479-488 |
| `n_days_in_gdd_window`, `n_days_total`, `n_days_used` | days in window / days interpolated | days | int | 06:591-614, 891-896 |
| `n_districts` (models, D3, appD) | districts in the fit / with orchards | districts | int | 07:424-436 |
| `n_districts` (15, 1a_weight_by_class) | districts with a weight | districts | int | 15:247-279; `c1a`:146-153 |
| `n_districts_total` | districts with ≥ 1 orchard in the row | districts | int | 10:543-608 |
| `n_districts_union` | districts in any k's strata | districts | int | 16:270-275 |
| `n_dropped_nan` | parcels dropped because a score is NaN | parcels | int | 12:432-451 |
| `n_eligible`, `n_eligible_districts` | eligible districts | districts | int | `ag`:441-499 |
| `n_eligible_strata` | A1 strata meeting the 10/10 rule | strata | int | `ct`:341-384 |
| `n_excluded`, `share_excluded` | parcel-windows excluded by NOBS < 2; share | parcels; share | int; [0,1] | 10:354-365 |
| `n_group` | parcels in the group | parcels | int | `cd`:245-266 |
| `n_nan_dropped` (and `tmi_min_ev_n_nan_dropped`, `tpm_min_ev_n_nan_dropped`, `tmi_fdd_ev_n_nan_dropped`, `tpm_fdd_ev_n_nan_dropped`) | NaN values dropped before summarising | parcels | int | `cd`:63-79; 17:374-395 |
| `n_nan_reps`, `n_valid_reps` | NaN / valid bootstrap replicates | reps | int | 16:263-275 |
| `n_neg`, `n_pos` | A1 negative / positive **pool rows** | parcel-years | int | `ct`:386-430 |
| `n_obs` | observations in the fit | parcels | int | 07:424-436 |
| `n_orchard_total`, `n_orchard_valid`, `share_orchard_valid` | orchards; with a finite 2024 score; share (all parcels) | parcels; share | int; [0,1] | 10:446-453 |
| `n_orchards` | common orchards in the district | parcels | int; 0 in fig01b for the 2 districts without common orchards | 05:548-556; fig01b `fd`:29-49 |
| `n_orchards_population`, `n_orchards_with_pixel_rows`, `n_orchards_without_pixel_rows`, `n_parcel_years_set_missing_npx_lt5`, `n_parcel_years_valid` | pixel coverage counts | parcels | int | `cd`:449-484 |
| `n_parcels` | LPIS parcels | parcels | int | 17:196-220 |
| `n_qualifying_stations` | stations ≥ 90 % complete in the window | stations | int | 06:891-896 |
| `n_stations` | stations with a value (06) / in the station set (17) | stations | int | 06:519-563; 17:286-359 |
| `n_stations_90pct_complete` | stations ≥ 90 % complete, GDD window | stations | int | 06:591-614 |
| `n_stations_with_position` | stations with coordinates | stations | int; E4 | 17:286-359 |
| `n_strata` | A1 strata in the district / class | strata | int; E114 in district_weights (non-A1) | 15:247-279; `c1a`:146-153 |
| `n_strata_3704`, `share_3704_class_of_total`, `share_3704_within_class` | strata in OKRES_KOD 3704 and its weight shares | count; share | int; [0,1] | `c1a`:146-153 |
| `n_unclaimed` (fig01b) | unclaimed common orchards in the district (`n_orchards` − `n_claimed`) | parcels | int; E29 (27 suppressed: fewer than 5 claimed or unclaimed, §2; 2 without orchards) | `fd`:29-49; `f01`:102-134 |
| `n_vinice_total`, `n_vinice_valid`, `share_vinice_valid` | as the orchard columns, for vineyards | parcels; share | int; [0,1] | 10:446-453 |
| `n_vymera_nan` | NaN VYMERA | parcels | 0 | 17:209 |
| `n_zero_nn` | zero nearest-neighbour distances | count | 0; E84 | 17:286-359 |
| `n_zero_window_dose` | parcels with a primary-window dose of 0 | parcels | 0 | 14:97-99 |
| `note` (D3) | `sign reversed: colder = higher` on `tmi_min_rev`; else empty | – | string; E5 | 07:563-643 |
| `note` (17) | `descriptive (Methods), not part of the analysis plan` | – | 1 string | 17:76 |
| `OKRES_KOD` | LPIS district code (§6) | code | 4-digit int; E255 in fig01a (station rows) | 04:52, 178-179 |
| `panel` (fig01a) | figure panel | – | `(a)` | `f01`:250, 255 |
| `old_contrast` | v1 unmatched contrast in the simulation | – | float; E600 | `aB`:76-95 |
| `p` | p-value of the coefficient | – | [0,1] | 04:529-592; 07:424-436 |
| `p10`, `p90` | 10th / 90th percentiles | as variable | float | 06:519-563; `cd`:72-79 |
| `p25`, `p75` | 25th / 75th percentiles | °C·d | float | 17:402-422 |
| `parcel_set` | A2 subset | – | `all`, `excl_culture_change`, `stable_full_only` | `ct`:498-597 |
| `parcel_set_note` | population note for the COMPARE row | – | string | t02:932-998 |
| `path`, `size`, `sha256`, `step` (manifest) | output path, bytes, hash, step id | – | string; int | `pipeline-runner.md:24-25` |
| `step` (steps.csv) | step id `NN_<script>` | – | 15 ids | steps.csv (pipeline-runner wrapper) |
| `period` | NDVI period | – | `2024`, `baseline mean (2019-2023)` | 10:806-822 |
| `pipeline_auc`, `pipeline_source` | AUC from 13/t05 used as a gate, and its file | – | float (E24); `A1_event_time_profile.csv`, `A1_positive_control.csv`, `none (not computed by the pipeline)` | 16:263-266 |
| `pipeline_value` | 13/t05 value of the estimand (gate) | estimand units | float | 15:143-145, 247-279 |
| `planned_weighted_estimate` | n1·n0-weighted estimate | estimand units | float | `di`:100-104 |
| `pooled_auc` | pooled AUC over eligible-district orchards | – | [0,1] | 05:520-544 |
| `population` | `all` = every parcel in 04 parcel_scores (18,718); `common` = common population | – | `all`, `common`; E20 in station_network | 14:65, 95; 17 |
| `position_2024` | 2024 coefficient relative to the 2019-23 range | – | `within baseline range`, `below baseline min`, `above baseline max`, `no baseline years (dose defined for 2024 only)` | `cd`:391-441 |
| `post_hoc` | post-hoc marker | – | `post hoc` | `di`:31; 16:92 |
| `pred_2024` | trend-predicted 2024 AUC | AUC | float | 16:333-340 |
| `product` | embedding / sensor | – | `AEF`, `TESSERA`, `Sentinel-2` | `cd`:179-209; `aD`:33 |
| `quantity` (MAIN_label_noise_bound) | bounded estimand | – | `E2 Contrast_m`, `Contrast_fd` | `ct`:840-850 |
| `quantity` (appB_summary) | summarised per-sim column | – | the 9 appB_per_sim value columns | `aB`:160-173 |
| `rank_biserial` | 2·auc − 1 | – | [−1,1] | 04:479-488 |
| `rep` | bootstrap replicate index | – | 0-1999 | 16:276-279, 339-340 |
| `response` (appD) | dependent variable | – | `AEF change score`, `TESSERA change score`, `lvl/did_NDVI/CIre_POST1` | `aD`:33, 51, 66 |
| `response` (f_) | model source | – | 6 strings (07, t02 Analysis D, 10 Step 4 scores) | `cd`:391-441 |
| `role` | P2 year role | – | `fit`, `event` | 16:322-327 |
| `s2_auc`, `s2_ci_high_two_stage`, `s2_ci_low_two_stage` | S2 `_eventm` stratified AUC (loss-oriented) and two-stage CI | – | [0,1] | 13:507-520 |
| `s2_score` | S2 matched score | – | 12 `{lvl,did}_{NDVI,CIre}_{POST1,POST2,SUMMER}_eventm` | 13:507-520 |
| `scenario` | appB scenario: N = label linked to noise / tails (F1); S1 claimed noisier; S2 label-linked trend; S3 2024 event for claimed | – | `N`, `S1`, `S2`, `S3` | `aB`:39, 96-117 |
| `score` | score name (§3) | – | 04: 7 AEF scores; 05: `*_B4`; D3: `tmi_fdd`, `tpm_fdd`, `tmi_fdd_ev`, `tpm_fdd_ev`, `tmi_min_rev` (= −TMI min), `gdd`; S2: 12 lvl/did names (+`_eventm`, `_pseudoYYYY`, `_z_m`); AGG: `parcel_mean`, `{pmean,pmed,p90,exc}_{V0,V1}` (+`_z`); MAIN_*: AEF/F10/S2 names; MAIN_contrast D_placebo row: `d_event_m - plc_d_event_m`; m_: `lvl_NDVI_PRE`, `lvl_CIre_PRE` | 04:384-444; 07:563-643; 10:119-123; 12:323-332 |
| `score_a`, `score_b` | AEF scores compared | – | 04 score names | 04:510-521 |
| `score_source` | A1 score | – | `parcel_mean_cosine`, `pmean_V0` (pixel, primary change years only) | 13:700-707 |
| `score_type` | S2 score type | – | `lvl`, `did` | 10:119-123 |
| `score_used` | score per year | – | `loo_d_2019`…`loo_d_2023`, `d_raw` (`d_raw_B4` in R1) | 04:497-506 |
| `se` (models) | SE of `coef` | as coef | float | 07:424-436 |
| `series` | P2 series | – | `fd (a)`, `pseudo (b)` | 16:322-327 |
| `share` (fig01b) | `n_claimed` / `n_orchards`; the map class is floor(5 × share), 100 % in the top class | share | [0,1]; E29 (27 suppressed, 2 without orchards) | `f01`:121-125 |
| `share_covered`, `share_covered_eligible`, `share_orchards_covered` | share of the row's orchards in eligible districts | share | [0,1] | `ee`:145; `ag`:499 |
| `share_damaged` | `n_damaged` / `n_orchards` | share | [0,1] | 05:548-556 |
| `share_gt_threshold`, `threshold` | share of ratio > threshold; threshold | share; ratio | [0,1]; 1.05 | 14:39, 73-74 |
| `share_lt0`, `share_lt_m2` (06) | share of stations with a daily value < 0 / < −2 °C | share | [0,1] | 06:519-563 |
| `share_lt_m2`, `share_lt_m3` (b_) | share of parcels with an event-window minimum < −2 / < −3 °C (`_min_ev` rows only) | share | [0,1]; E12 | `cd`:132-157 |
| `share_of_total_weight` | class share of the A1 weight | share | [0,1] | `c1a`:146-153 |
| `share_retained_area_geom`, `share_retained_area_vymera`, `share_retained_count` | ≥ 1000 m² subset / all | share | [0,1]; E4 (unfiltered rows) | 17:211-214 |
| `share_tmi_min_ev_lt_m2`, `share_tmi_min_ev_lt_m3` | share of parcels with TMI event minimum < −2 / < −3 °C | share | [0,1] | 17:386-387 |
| `share_whole_dose_in_event_window` | share with primary dose ≈ event dose (atol 1e-9) | share | [0,1] | 14:38, 94-99 |
| `sim` | simulation index | – | int | `aB`:137-158 |
| `spearman_rho` | Spearman correlation of var1, var2 | – | [−1,1] | 07:344-357 |
| `split_type`, `split_value` | A1 split | – | `overall`/`by_class`; `all`, `vinice`, `ovocný sad`, `chmelnice` | `ct`:670-718 |
| `stat` | pixel statistic | – | `pmean`, `p90`, `exc` | 12:541-558 |
| `station_id` (fig01a) | CHMI station identifier (WSI) | – | E18,633 (parcel rows) | `f01`:255 |
| `station_set` | station selection text | – | 5 strings | 17:286-359 |
| `stratified_auc` | stratified AUC (fixed CI in ci_*) | – | [0,1] | 05:520-544 |
| `subset` (04/05) | `all` orchards or `stable` = stability_flag ≠ `changed_after_2019` (**includes `unknown`**) | – | `all`, `stable` | 04:360; 01:219-243 |
| `subset` (17) | `all parcels` / `geom_area_m2 >= 1000` | – | 2 strings | 17:203 |
| `term` | model term | – | B: `Intercept`, `C(stable)[T.True]`, `label`, `VYSKA_z`, `SVAZITOST_z`, `log_area_z`, `width_z`; D1: `Intercept`, `gdd_z`, `SVAZITOST_z`, `dose_z`, `gdd_z:dose_z`; S2/T: `tmi_fdd_z` variants; f_: `dose`, `dose x GDD` | 04:542-543; 07:459-479 |
| `tessera_auc`, `tessera_ci_high_two_stage`, `tessera_ci_low_two_stage`, `tessera_score` | TESSERA `d_event_m_cosine` AUC and CI on the S2 pair's orchards | – | [0,1]; `d_event_m_cosine` | t05:424-439 |
| `test` | appB test | – | `F1`, `F10` | `aB`:137-158 |
| `tmi_fdd_ev_median_degCd`, `tmi_min_ev_below_minus2_pct`, `tmi_min_ev_below_minus3_pct`, `tmi_min_ev_median_degC`, `tmi_min_ev_p10_degC`, `tmi_min_ev_p90_degC`, `tpm_fdd_ev_median_degCd`, `tpm_min_ev_median_degC` | Table 2 values (rounded half-up, 1 dp; n and pct 0 dp) | °C, °C·d, % | strings of numbers | `cr`:82-86, 135-147, 223-237 |
| `tmi_fdd_ev_median`, `tpm_fdd_ev_median` | median event-window dose | °C·d | 0.1 rounded | 17:388-390 |
| `tmi_min_ev_median`, `tmi_min_ev_p10`, `tmi_min_ev_p90`, `tpm_min_ev_median`, `tpm_min_ev_p10`, `tpm_min_ev_p90` | event-window minimum quantiles | °C | 0.1 rounded | 17:382-385 |
| `U_adjusted` | U / (1 − a − b) | AUC difference | float | `ct`:850 |
| `U_ci_high_two_stage` | upper two-stage CI bound U of the quantity | AUC difference | float | `ct`:840-850 |
| `unit` | unit of `variable` | – | `degC*d` | 17:402-422 |
| `var1`, `var2` | variables correlated | – | `tmi_fdd`, `tpm_fdd`, `gdd`, `VYSKA` | 07:344-357 |
| `variable` | summarised variable | – | 04: `d_raw`, `loo_d_YYYY`; 05: `*_B4`; t02: `loo_d`, `d_raw`; 17: `gdd`, `tmi_fdd`, `tpm_fdd`; b_: `tmi_min_ev`, `tpm_min_ev`, `tmi_fdd_ev`, `tpm_fdd_ev` | 04:597-604; 17:402-422; `cd`:132-157 |
| `variant` | pixel set | – | `V0` (all), `V1` (edge ≥ 10 m) | `ag`:97-98 |
| `vector` | vector summarised | – | `parcel mean (raw, before any L2 normalisation)` | 17:464-489 |
| `vymera_unit` | unit of VYMERA | – | `ha (inferred from data; …)` | 17:209, 216-220 |
| `w`, `weight` | n1·n0 (A1: Σ over strata) | count² | int | `c1a`:114; `di`:8-21 |
| `weight_share` | w_k / Σ w | share | [0,1] | 15:247-279 |
| `window` (06, station_network) | `primary` (1 Apr–15 May), `event` (17-27 Apr 2024), `gdd` (1 Jan–16 Apr) | – | 3 codes; E4 | 06:77-107 |
| `window` (10, e_) | S2 window | – | `PRE`, `POST1`, `POST2`, `SUMMER` | 09:86-89 |
| `window` (event_by_class_claim) | text | – | `event 2024-04-17..2024-04-27` | 17:379 |
| `window_end`, `window_start` | window dates | date | E4 | 17:286-359 |
| `Y` | A1 change year | year | 2020-2024 | `c1a`:111 |
| `x`, `y` (fig01a) | parcel centroid (LPIS polygon) or station position in EPSG:5514 | m | float | `f01`:86-99, 255 |
| `year` | year of the score, model or row (2024 = event) | year | 2019-2024 | many |
| `z_auc`, `z_ci_high_two_stage`, `z_ci_low_two_stage` | z-version AUC and two-stage CI (A2 summary rows) | – | [0,1]; E21 | `ct`:498-597 |
| `z_auc_2024`, `z_auc_2024_ci_low_two_stage` | 2024 AUC of the z-version (cond3) | – | [0,1] | 13:370-394 |
| `z_score` | z-version score used for cond3 | – | `z_m`, `z_m_cosine`, `z_m_euclidean`, S2 `*_z_m`; E21 in A2 | 13:370-394 |
| `z_source` | origin of the z-score | – | `existing`, `constructed_in_13` | 13:370-394 |

Distinct column names: 386 (excluding CHANGES.csv). Every one is listed above, alone or within a grouped row.

## 6. LPIS attributes

Source: LPIS public export of land parcels (DPB) as of 31 December 2024,
`data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp` (not published; EPSG:5514, polygons, UTF-8). Field types
from the DBF header; no record values were read. Official descriptions: Ministry of Agriculture (MZe),
"popis atributů" (attribute description, section "DPB – SHP, Veřejný export DPB"), linked from
<https://mze.gov.cz/public/portal/mze/farmar/LPIS/uzivatelske-prirucky/prirucky-pro-verejny-lpis/export-dat-lpis>,
read 2026-12-04. The description gives no units for the SHP fields.

| Field | DBF type (width.dec) | Official description (MZe, verbatim; English) | Use in the pipeline (evidence) |
|---|---|---|---|
| `KULTURANAZ` | C 254 | "Kultura název" (land-use name) | class filter `vinice` (vineyard), `ovocný sad` (orchard), `chmelnice` (hop garden) (01:72, 157); class column of every table |
| `CTVEREC` (ČTVEREC) | C 8 | "Čtverec DPB" (square of the DPB) | first part of the SZIF join key `CTVEREC.strip() + "\|" + normalised ZKOD_DPB` (02b:4, 63-73); kept as string (02b:52) |
| `ZKOD_DPB` | C 8 | "Zkrácený kód DPB" (shortened code of the DPB) | second part of the join key, normalised on both sides with `strip().rstrip("/").lstrip("0")` (02b:11-12, 45-48, 65) |
| `NKOD_DPB` | C 13 | "Národní kód DPB" (national code of the DPB) | not used by the pipeline; checked by `tools/release/check_public.py` |
| `OKRES_KOD` | N 12.0 | "Kód okresu" (district code) | district of eligibility, strata and bootstrap clusters (04:52, 178-179); RÚIAN `KOD` in Fig. 1 |
| `KULTURAOD` | D 8 | "Datum odkdy má DPB stávající kulturu" (date since which the DPB has its current land use) | `stability_flag` (01:225-243); positive control: `culture_change` = KULTURAOD > 2019-01-01, change year = year of KULTURAOD (`ct`:103-150) |
| `PLATNYOD` | D 8 | "Účinnost DPB od" (DPB effective from) | `stability_flag` (01:225-243); positive control `stable_full` / `edit_only` (`ct`:109-111) |
| `SVAZITOST` | N 5.2 | "Střední svažitost" (mean slope) | z-scored covariate in the 04 B models (04:532, 542-543) and the M0 / M1 dose models (07:321, 459-479); unit UNVERIFIED |
| `VYSKA` | N 7.2 | "Nadmořská výška" (altitude) | parcel elevation in the CHMI interpolation (06:688, 837); covariate; unit UNVERIFIED (m assumed) |
| `VYMERA` | N 7.2 | "Výměra DPB" (area of the DPB) | declared-area checks (17:209, 216-220); unit ha (the MZe description of the XML export: "Výměra DPB v [ha] - na 2 desetinná čísla"; median VYMERA × 10⁴ / geometric area = 1.0000576032532138, [docs/audit/11_methods_facts_addendum.md](audit/11_methods_facts_addendum.md) line 39) |

`KULTURANAZ` values in English: vineyards (`vinice`), orchards (`ovocný sad`), hop gardens (`chmelnice`)
(`aD`:23).

## 7. Open items (UNVERIFIED)

1. Units of `SVAZITOST` (degrees or percent) and `VYSKA` (metres assumed): not stated in the MZe description.
2. Resolved 2026-12-04: `R2_20261023/steps.csv` is not written by any script of the repository, now or in its
   history (`git grep` and `git log --all -S'steps.csv'`: only readers and documentation). It was written by the
   step wrapper of the `pipeline-runner` agent in the run session, which logs start time and command and, after
   the step, exit code, duration and outputs (`.claude/agents/pipeline-runner.md:17-23`; columns `step`, `exit`,
   `start_utc`, `end_utc`, `seconds`, `n_outputs`, `command`); the wrapper itself was not saved.
3. Resolved 2026-12-04: TMI is read at 20:00 UTC and covers the preceding 24 h; TPM is read at 06:00
   (manuscript v8, Section 2.6, citing CHMI, 2025).
4. The manuscript item of every file marked "—" in Section 4: no mapping in the code or the documentation.
