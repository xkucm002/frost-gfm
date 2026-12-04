# Prompt: full-precision checks for the Results draft (read-only)

## Objective
Recompute, from the full-precision outputs of the final run, every value in the manuscript's Results draft that was rounded by hand or derived by arithmetic, and write the comparison to reports/results_digest/results_checks.md. Why: these values come from 3–4-significant-digit digest numbers, so rounding or arithmetic errors are possible; everything else in the draft already matches the digest.

## Context
- Final run: runs/R2b_20261027 (commit 65461fe). Map to the source files: reports/results_digest/results_digest_final.md (sections A–M; source paths are given under each table).
- Rounding rule for every recomputed value: round half away from zero (Python `decimal.ROUND_HALF_UP`) from the full-precision value.
- No new AUC, bootstrap, contrast or model fit is needed for any item below.

## Target State
One new file reports/results_digest/results_checks.md with sections 1–6. For every item: source path, full-precision value(s), rounded value, the draft value given below, and MATCH or MISMATCH.

1. **Table 2** (event window 17–27 April 2024, common population). Groups: vineyards, orchards, claimed orchards, unclaimed orchards, hop gardens. Per group: n; median, P10 and P90 of `tmi_min_ev` (1 decimal); share of `tmi_min_ev` < −2 °C and < −3 °C (integer %); median of `tpm_min_ev`, `tmi_fdd_ev` and `tpm_fdd_ev` (1 decimal). Source: `runs/R2b_20261027/data/processed/frost_dose_parcels.csv` (2024 rows, common population). Also write the finished table to reports/results_digest/table2_exposure.csv.
   Draft values (n | TMI median (P10, P90) | < −2 °C % | < −3 °C % | TPM median | air dose | ground dose):
   - vineyards: 11,428 | −1.8 (−2.1, −1.5) | 17 | 3 | −5.4 | 5.0 | 24.0
   - orchards: 4,792 | −2.8 (−4.5, −1.6) | 69 | 43 | −5.8 | 6.7 | 24.4
   - claimed: 2,219 | −3.2 (−4.6, −1.6) | 78 | 57 | −6.3 | 7.4 | 27.1
   - unclaimed: 2,573 | −2.4 (−4.3, −1.5) | 62 | 31 | −5.5 | 5.7 | 20.5
   - hop gardens: 2,413 | −5.3 (−5.9, −2.0) | 91 | 89 | −8.5 | 9.4 | 24.6
2. **Per-pixel uplift.** For AEF (`results/12_aggregation_test/AGG_auc.csv`) and TESSERA (`results/tessera/t04_aggregation_test/AGG_auc.csv`): the difference of within-district point estimates AUC(`pmean_V0`) − AUC(`parcel_mean`) for each year 2019–2024 (3 decimals; point differences only). Draft: AEF 0.017–0.025, TESSERA 0.015–0.034 over the six years.
3. **Arithmetic in the text.**
   (a) TESSERA, from `results/tessera/t05_controls_ci/MAIN_contrast.csv`: −Contrast_placebo / D_placebo and E2 / D_placebo. Draft: "about two thirds" and "one third".
   (b) The largest absolute difference between pooled and within-district AUC over all score–year pairs that have both values (AEF and TESSERA, sections C of the digest), with the two largest pairs named. Draft: 0.17 for AEF `d_mahal` (2024); second-largest AEF p_2021.
4. **Dose–response counts** from `results/07_dose_response/D1_coefficients.csv` + `D1_model_comparison.csv`, `results/tessera/t02_validate/T_dose_response.csv` and `results/10_s2/S2_dose_response.csv`, over all response × class × dose combinations that were also fitted in 2019–2023 (exclude the `*_ev` doses):
   (a) number of 2024 dose coefficients inside the 2019–2023 min–max, with the ones outside named. Draft: 15 of 17; outside: AEF hop gardens `tpm_fdd` (above), S2 `did_NDVI_POST1` orchards (below).
   (b) the same for the dose × GDD interaction. Draft: 6 of 17 outside.
   (c) for every combination, whether the 2024 LRT χ² is smaller than the largest 2019–2023 LRT χ². Draft: yes for all.
5. **East-of-18 bootstrap bounds** (digest L.3 item 6). Only if per-replicate bootstrap values of step 12 (main) and step 12 `--exclude-east-of-18` are stored on disk: for the `pmean_V0` contrast, report the replicate at the 2.5 % quantile in each run, whether the two values are identical, and whether that replicate drew any district containing a parcel east of 18° E. If replicates are not stored, write NOT AVAILABLE and rerun nothing.
6. **Summary:** list of all MISMATCH items.

## Scope
- Write only: reports/results_digest/results_checks.md, reports/results_digest/table2_exposure.csv and one script reports/results_digest/check_results.py.
- Do NOT modify any other file (pipeline code, run outputs, digest, analysis plan, audit reports). No git commits, branch changes or stashes.

## Constraints
- Read final-run outputs only (runs/R2b_20261027). No Earth Engine, network or pipeline re-runs.
- Report numbers only; no interpretation sentences.

## Acceptance Criteria
- [ ] Every value lists its source path and full-precision value.
- [ ] Every draft value is marked MATCH or MISMATCH.
- [ ] `git status` shows only the three new files.

## Action Boundaries
Stop and ask before any action outside Scope or any computation not listed above.

## Progress Evidence
After each section, output one line: ✅ [section number] – [n checked, n MISMATCH]. Final message: file path and the MISMATCH list.

## Session Strategy
New session.
