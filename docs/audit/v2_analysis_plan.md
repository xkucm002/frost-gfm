# v2 analysis plan (fixed before R2)

Written 2026-10-23, after the v2 fixes (code at commit 29c16fa; changes in
`docs/audit/07_v2_changes.md`) and **before any 2024 AUC, contrast, z-score or decision-rule value
has been computed with v2 code**. The v1 results (R1 = original outputs) are known; this plan does
not claim to be blind to them. The manuscript numbers come from run R2 (`docs/audit/run_plan_R2.md`).
Any deviation from this plan is reported in Phase 3b with its reason.

## 1. Data, labels, population

- Parcels: LPIS DPB 2024-12-31, classes vinice / ovocný sad / chmelnice, geometric area ≥ 1,000 m²
  (18,718 parcels; 01). One geometry for all years.
- Label: claimed = ID_DPB in the SZIF "Jarní mrazy 2024" claims after the v2-F6 key
  (`CTVEREC|ZKOD_DPB`, `rstrip("/")`, `lstrip("0")`): 2,222 claimed orchards before the population
  filter.
- **Common population (v2-F3):** parcels that pass the TESSERA validity rule (no NaN embedding and
  n_pixels_weighted ≥ 0.5 × own six-year median, in all six years) AND have finite AEF embeddings in
  all six years. Expected size from the label-free check: 18,633 parcels, 4,792 orchards.
- Frost-damage analyses: orchards of the common population. Districts = `OKRES_KOD`. **Eligible
  districts** = ≥ 20 claimed AND ≥ 20 unclaimed common orchards, determined once
  (`data/processed/common_eligible_districts.csv`) and reused for every AEF and TESSERA score.
- Years: baseline B = 2019–2023, event E = 2024.

## 2. Scores (parcel level, cosine; v2-F1)

e_t = parcel-mean embedding in year t (AEF: EE parcel mean as exported by 01; TESSERA: exactextract
coverage-weighted mean), c_−Y = mean of e_b over B∖{Y} (not renormalised).
- p_Y = cos_dist(e_Y, c_−Y) (pseudo-event score of year Y);
- m_Y = cos_dist(e_E, c_−Y) (matched event score);
- **d_event_m** = mean_Y m_Y; z_m = (d_event_m − mean_Y p_Y) / sd_Y(p_Y, ddof = 1); d_excess_m =
  d_event_m − mean_Y p_Y; d_raw = cos_dist(e_E, c_B) (descriptive).
Orientation fixed: higher score = more change = more damage-like. No sign is changed after the fact.

## 3. Primary estimands (per model: AEF, TESSERA)

| ID | Estimand | Definition | Uncertainty | Output (R2) |
|---|---|---|---|---|
| **E1** | 2024 within-district AUC of d_event_m | Σ_k w_k AUC_k(d_event_m) / Σ_k w_k over eligible districts, w_k = n1_k·n0_k; AUC_k = Mann–Whitney with ties 0.5 | two-stage bootstrap (stage 1 districts, stage 2 claimed and unclaimed parcels within each drawn district copy, independent per copy; v2-F2a), B = 2,000, seed 42, 95 % percentile interval | 13 / t05 `MAIN_auc_two_stage.csv`, score `d_event_m`, metric cosine, kind event |
| **E2** | matched contrast Contrast_m | Σ_k w_k mean_Y [AUC_k(m_Y) − AUC_k(p_Y)] / Σ_k w_k | same two-stage replicates for all 10 terms (paired), B = 2,000, seed 42, 95 % percentile interval | 13 / t05 `MAIN_contrast.csv`, `contrast_type = matched (v2-F1, E2)`, cosine |

Reporting: point estimate and 95 % two-stage CI for E1 and E2 of each model (four primary numbers).
**The upper bound of the E2 CI is reported as the largest event-specific effect (in AUC units)
compatible with the data.** E1 is read against 0.5 and against the pseudo-year AUCs; E2 is the
event-specific part. No binary verdict, no p-value threshold and no multiplicity correction are
applied to the primary estimands. AEF and TESSERA are compared descriptively on the same parcels and
districts; the paired AEF − TESSERA difference is not a primary estimand.

## 4. Secondary analyses

1. **z_m and d_excess_m** (cosine): 2024 within-district AUC with two-stage CI (13/t05 MAIN tables).
2. **d_raw** (unmatched, 5-year reference): 2024 AUC and the unmatched contrast, descriptive only, for
   continuity with v1 (`contrast_type = unmatched d_raw (v1, descriptive)`).
3. **Per-year AUCs** of p_Y and m_Y (`kind = pseudo / matched_event`), two-stage CI.
4. **Other metrics:** Euclidean variants (TESSERA, on L2-normalised vectors, v2-F8) and d_mahal (AEF and
   TESSERA, L2-normalised change vectors); 04 pooled AUCs with district block bootstrap; 05 R1
   (baseline without 2021) and R2 (stratified vs pooled), all on the common population.
5. **Sentinel-2 (D7):** 12 scores {lvl, did} × {NDVI, CIre} × {POST1, POST2, SUMMER}; damage = −score.
   Matched event version `{score}_eventm` (mean over Y of the 2024 score with reference years B∖{Y},
   ≥ 3 valid reference years). Each S2 score keeps its own population = common orchards with a finite
   `{score}_eventm`; on exactly that population and its eligible districts AEF d_event_m (13) and
   TESSERA d_event_m_cosine (t05) are evaluated with the same draws, plus the paired difference
   (`MAIN_s2_paired.csv`). S2 E1/E2 analogues, constructed z_m, per-year pseudo AUCs (13 MAIN tables).
   The original 2024 S2 score (5-year reference) is descriptive (`kind = event_unmatched`).
6. **Pixel aggregation (12, t04):** unchanged v1 method (pmean/pmed/p90/exc × V0/V1, 5-year centroid
   for 2024, unmatched contrast); reported as secondary with this limitation. Sensitivity: AEF pixel
   analysis without parcels whose centroid lies east of 18° E (`12 --exclude-east-of-18`).
7. **Dose-response (07, t02 Analysis D, 10 Step 4):** mixed models M0 / M1 per class × year as in v1
   (07 and t02 on the common population; 10 Step 4 on the S2 NOBS population); 2024 response = d_raw /
   2024 S2 score (within-year comparisons only).
8. **Positive control A1 (D6, v2-F2b/F4/F7):** positives = culture_change (KULTURAOD > 2019-01-01) with
   change year **2020–2024 (primary)**; 2019–2024 as sensitivity; negatives = stable_full (PLATNYOD and
   KULTURAOD ≤ 2019-01-01); all classes of the common population; score p_Y for Y ≤ 2023 and d_raw for
   2024 (within-year strata). Strata (Y, OKRES_KOD, KULTURANAZ), ≥ 10 positives and ≥ 10 negatives;
   fewer than 5 eligible strata → (Y, OKRES_KOD), then (Y). Stratified AUC with the two-stage cluster
   bootstrap (stage 1 districts, stage 2 parcels; a parcel keeps all year-stratum rows), B = 2,000,
   seed 42. Also by class, event-time profile k = −2…2 and pixel pmean_V0 (primary years).
9. **A2 stability split:** all / excl_culture_change / stable_full_only common orchards; E1, z_m AUC and
   Contrast_m per subset (eligible districts per subset; stable_full_only is expected to have too few).
10. **Decision-rule table (D8):** the rule labelled "DECISION RULE (formulated 2026-10-07/12, after
    preliminary results)": (i) 2024 AUC of the score > 0.5, (ii) contrast > 0, (iii) z-version AUC > 0.5,
    reported under both readings — point estimate and two-stage CI lower bound — for AEF d_event_m,
    TESSERA d_event_m (cosine, Euclidean), every S2 `{score}_eventm`, the pixel scores and the A2 subsets
    (`MAIN_decision_rule.csv`, `AGG_verdict.csv`, `A2_stability.csv`). Secondary; no binary verdict.
11. **Descriptives:** C05 declared/parcel area ratio and C14 share of the 2024 frost dose within
    17–27 April (14_descriptives); AEF dataset/model version per year (00c, EE read).

## 5. Fixed parameters

Seed 42 for every stochastic step; B = 2,000; district eligibility 20/20; A1 stratum minimum 10/10 and
5 strata; S2 NOBS ≥ 2 and ≥ 3 valid reference years; TESSERA validity 0.5 × median; pixel n_px ≥ 5 and
V1 edge distance ≥ 10 m; CHMI completeness 0.90, IDW k = 8, power 2, strict LOSO CV (v2-F9a), GDD base
5 °C, 1 Jan–16 Apr; frost window 1 Apr–15 May, event window 17–27 Apr 2024.

## 6. Limitations stated with the results

- AEF parcel means were reduced on the EE default EPSG:4326 grid (≈ 10 × 6.5 m), TESSERA on native UTM;
  F5: Spearman ρ between grids 0.99900 (d_event_m) and ≥ 0.99745 (p_Y), no re-export.
- AEF pixel distances use one EPSG:32633 grid for Czechia; 273 parcels lie east of 18° E (sensitivity 6).
- Pixel-level scores keep the unmatched 5-year centroid.
- The decision rule was formulated after preliminary 2024 results (2026-10-07/12).
- Positive-control positives are a noisy proxy (administrative recoding of KULTURAOD).
- Labels are claims, not field-verified damage.

## 7. Amendment A (dated 2026-10-23, before R2)

Written after the v2-F10 code (commit 9b5a2bf, `docs/audit/07_v2_changes.md` section F10) and **before
any v2 2024 AUC, contrast, z-score or decision-rule value was computed on real data**. Sections 1–6 are
unchanged; this section adds to them.

### 7.1 New secondary analyses (parcel level, cosine, AEF and TESSERA, common orchards, eligible districts
of `common_eligible_districts.csv`, the same two-stage draws as E1/E2, B = 2,000, seed 42)

| No. | Analysis (F10) | Definition | Output (R2) |
|---|---|---|---|
| 12 | a) first differences | fd_Y = cos_dist(e_Y, e_{Y−1}), Y = 2020…2024; 2024 within-district AUC of fd_2024; Contrast_fd = Σ_k w_k [AUC_k(fd_2024) − mean_{Y∈2020..2023} AUC_k(fd_Y)] / Σ_k w_k | 13 / t05 `MAIN_auc_two_stage.csv` (`kind = fd_event (F10a)`, `fd_pseudo (F10a)`); `MAIN_contrast.csv` `contrast_type = fd (F10a)` |
| 13 | b) placebo end year 2023 | event 2023, B_p = {2019,…,2022}, c_−Y = mean over B_p∖{Y}; p_Y, m_Y (with e_2023) as in §2; E1_placebo = AUC of mean_Y m_Y; Contrast_m_placebo; D_placebo = E2 − Contrast_m_placebo with the CI from the paired replicates | `MAIN_auc_two_stage.csv` (`kind = placebo_* (F10b)`); `MAIN_contrast.csv` `placebo_2023 (F10b)`, `D_placebo (F10b)` |
| 14 | c) baseline without 2021 | B' = {2019, 2020, 2022, 2023}, c_−Y = mean over B'∖{Y}; matched scores as in §2 with e_2024; pseudo years Y ∈ B'; E1_excl2021, Contrast_m_excl2021 | `MAIN_auc_two_stage.csv` (`kind = excl_2021_* (F10c)`); `MAIN_contrast.csv` `excl_2021 (F10c)` |
| 15 | d) label-noise translation | for the upper two-stage CI bound U of E2 and of Contrast_fd: U / (1 − a − b), a, b ∈ {0, 0.1, 0.2, 0.3}; assumes non-differential label misclassification | 13 / t05 `MAIN_label_noise_bound.csv` |

AEF in `results/13_controls_ci/`, TESSERA (cosine only) in `results/tessera/t05_controls_ci/`.

**Correction note to item 15 (dated 2026-10-27; definitions only, formula and numbers unchanged).** In item 15,
a = P(undamaged | claimed), the share of claimed orchards that were undamaged, and b = P(damaged | unclaimed),
the share of unclaimed orchards that were damaged. With these mixing shares the observed claimed and unclaimed
groups are mixtures of damaged and undamaged orchards, and AUC_obs − 0.5 = (1 − a − b)(AUC_true − 0.5), which
gives U / (1 − a − b). The earlier wording in `src/common/controls.py` (`F10_NOISE_NOTE`, a = P(claimed | undamaged),
b = P(unclaimed | damaged)) used the reversed conditionals. Only the `assumption` text column of
`MAIN_label_noise_bound.csv` changes.

### 7.2 Interpretation rule (fixed now)

- E2 is read as evidence of an event-specific signal **only if E2, Contrast_fd and D_placebo all point in
  the same positive direction**; their CIs are reported side by side.
- If E2 > 0 while D_placebo or Contrast_fd is near 0, the 2024 contrast is attributed to label-linked
  temporal change, not to the frost.
- E1 and E2 stay the primary estimands (§3). The AUCs of z_m and d_excess_m are descriptive and are not
  compared with 0.5 (F1 Part C: not centred at 0.5 when the label is linked to parcel variability).

### 7.3 Reason for the amendment

1. Temporal gap: the matched design equalises reference-set size but not the time gap between the scored
   year and its reference centroid (mean 3.0 years for m_Y, 1.5 years for p_Y). If claimed orchards drift
   more over time in embedding space (e.g. younger, growing orchards), Contrast_m > 0 without any frost
   effect. Contrast_fd (gap 1 for every term) and D_placebo address this.
2. The April 2021 frost (Lamichhane, 2021) may raise the 2021 pseudo-year AUC and so lower the contrast;
   analysis 14 removes 2021 from the baseline.
3. F1 Part C showed that the AUCs of d_excess_m and z_m are not centred at 0.5 when the label is linked to
   parcel variability; they are descriptive only.

Known property of the placebo design (test_v2_F10.py S2, 200 simulations): under a label-linked linear trend
D_placebo removes most but not all of the trend bias (D_placebo +0.00573, SE 0.00198; Contrast_m
+0.01717, SE 0.00129), because the placebo gaps (2.5 / 1.33 years) differ from the main
gaps (3.0 / 1.5 years). Contrast_fd was unbiased there (−0.00216, SE 0.00137).
