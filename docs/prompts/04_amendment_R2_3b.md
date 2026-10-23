<context>
Phase 2b is done (run plan a3e2e64; analysis plan 4ddfbe1). Read CLAUDE.md, STATUS.md,
v2_analysis_plan.md, 07_v2_changes.md and run_plan_R2.md first.
The user's review of the plan found one uncontrolled confound and one missing sensitivity
analysis. No 2024 AUC, contrast, z-score or decision-rule value has been computed with v2
code yet, so the plan is amended now, before R2.
This session: 2c (fix F10 + plan amendment A) → R2 run → 3b verification. Then stop.
</context>

<decisions approved_by="user">
D12 Open items 2–3 of 07_v2_changes.md are approved as implemented: dose-response and the
    A1 2024 stratum use d_raw; S2 dose-response uses the NOBS population.
D13 External calls in R2 are approved: t02 Step 0b network read (step 8) and the 00c EE read
    (step 17). Log both as specified in run_plan_R2.md §4.
D14 D10: the user copies the evidence outside Claude Code. Pre-flight only reports whether
    _frozen/2026-10-23_evidence/MANIFEST.sha256 exists. Never write into that folder.
D15 Fix F10 and plan amendment A as specified below.
</decisions>

<rationale>
1. Temporal gap. The matched design equalises reference-set size but not the time gap
   between the scored year and its reference centroid: the mean gap is 3.0 years for m_Y
   (2024 vs centroid of B∖{Y}) and 1.5 years for p_Y. If claimed orchards drift more over
   time in embedding space (e.g. younger, growing orchards), Contrast_m > 0 without any
   frost effect.
2. The April 2021 frost (Lamichhane, 2021) may raise the 2021 pseudo-year AUC and so
   lower the contrast.
3. F1 Part C showed that the AUCs of d_excess_m and z_m are not centred at 0.5 when the
   label is linked to parcel variability. They are descriptive only.
</rationale>

<fix id="F10" commit="v2-F10: gap-matched, placebo and baseline-sensitivity contrasts">
Parcel level, cosine, AEF and TESSERA, common population, the common eligible-district
file, the same two-stage draws as E1/E2 (paired). Compute the new score columns in 04 (AEF)
and t02 (TESSERA) next to the F1 columns; evaluate them in 13 and t05.
a) First differences (gap 1 for every term):
   fd_Y = cos_dist(e_Y, e_{Y−1}) for Y = 2020…2024;
   AUC of fd_2024; Contrast_fd = Σ_k w_k [AUC_k(fd_2024) − mean_{Y∈2020..2023} AUC_k(fd_Y)] / Σ_k w_k.
b) Placebo end year: 2023 as event, B_p = {2019,…,2022}; c_{−Y} = mean over B_p∖{Y};
   p_Y and m_Y (with e_2023) as in F1; E1_placebo (AUC of mean_Y m_Y) and Contrast_m_placebo.
   D_placebo = E2 − Contrast_m_placebo, CI from the paired replicates.
c) Baseline without 2021: B' = {2019, 2020, 2022, 2023}; c_{−Y} = mean over B'∖{Y};
   matched scores as in F1, pseudo years Y ∈ B'; E1_excl2021 and Contrast_m_excl2021.
d) Label-noise translation: for the upper CI bound U of E2 and of Contrast_fd, report
   U / (1 − a − b) for a, b ∈ {0, 0.1, 0.2, 0.3}; note that it assumes non-differential
   label misclassification. Output MAIN_label_noise_bound.csv (13 and t05).
Output rows go into MAIN_auc_two_stage.csv and MAIN_contrast.csv with contrast_type values
`fd (F10a)`, `placebo_2023 (F10b)`, `D_placebo (F10b)`, `excl_2021 (F10c)`.
Unit check tools/verify/test_v2_F10.py, synthetic data only, 200 simulations per scenario,
report the mean (SE) of Contrast_m, Contrast_fd, Contrast_m_placebo and D_placebo:
  S1 label-linked variance, no trend, no event → all four |mean| < 3 SE.
  S2 label-linked linear trend (claimed drift faster), no event → expected Contrast_m > 0,
     Contrast_m_placebo > 0, D_placebo ≈ 0, Contrast_fd ≈ 0. Pass: |mean Contrast_fd| < 3 SE
     and |mean D_placebo| < 3 SE; report the Contrast_m bias.
  S3 event effect in 2024 for claimed only, no trend → Contrast_m, Contrast_fd and D_placebo
     > 0 (mean > 3 SE), Contrast_m_placebo |mean| < 3 SE.
If any pass criterion fails, stop and report.
</fix>

<amendment id="A">
Append to docs/audit/v2_analysis_plan.md a section "7. Amendment A (dated, before R2)":
- New secondary analyses 12–15 = F10 a–d, with output locations.
- Interpretation rule, fixed now: E2 is read as evidence of an event-specific signal only
  if E2, Contrast_fd and D_placebo all point in the same positive direction; their CIs are
  reported side by side. If E2 > 0 while D_placebo or Contrast_fd is near 0, the 2024
  contrast is attributed to label-linked temporal change, not to the frost.
- E1 and E2 stay primary. AUCs of z_m and d_excess_m are descriptive and are not compared
  with 0.5 (F1 Part C).
- Reason for the amendment: rationale 1–3 above.
Commit this file ALONE: "v2 analysis plan amendment A, fixed before R2". Record the hash in
STATUS.md.
</amendment>

<task>
2c.1 Implement F10, unit check passing, commit.
2c.2 Amendment A, separate commit.
2c.3 Update run_plan_R2.md: F10 in P0.5; D13; D14 check in P0; new output rows of 13/t05.
     Commit.
R2.1 Delegate the execution of run_plan_R2.md to the pipeline-runner subagent. Steps longer
     than 10 min run in the background.
R2.2 Check that the final checks F.1–F.6 passed. On any failure, stop and report.
3b.1 Delegate to the results-verifier subagent, with these tasks:
  a) BEFORE reading 13, t05, agg_eval or the F10 code, implement from v2_analysis_plan.md
     (including amendment A) in tools/verify/blind_v2.py: point estimates of E1, E2,
     Contrast_fd, Contrast_m_placebo, E1/Contrast_m excl_2021, for AEF and TESSERA, computed
     from the embedding tables and the common population and district files. They must equal
     the pipeline to |Δ| < 1e-9. Also compute its own two-stage bootstrap (independent code,
     B = 2,000) for E1 and E2; the CI bounds must agree within 0.01.
  b) docs/audit/08_r1_vs_r2.csv, one row per claim ID in claims_from_draft.md:
     claim_id, quantity, R1 value, R2 value (or the v2 counterpart, e.g. d_event_m for d_raw,
     named in a column), Δ, fix responsible, and whether the "expected effect" in
     07_v2_changes.md held (yes / no / n.a.).
  c) docs/audit/09_primary_results.md: the four primary numbers (E1, E2 × AEF, TESSERA) with
     95 % CI; the F10 table (fd, placebo, D_placebo, excl_2021) for both models; the
     label-noise table; the decision-rule table under both readings; positive control
     (primary 2020–2024 and sensitivity 2019–2024, by class); the S2 paired-table summary;
     the pixel-level summary including the east-of-18° E sensitivity; dose-response summary.
     Every number exactly as in the output file, with its source path. No interpretation.
  d) Every deviation from the analysis plan, with its reason.
3b.2 Read the reports yourself, check that every number in 09 traces to a file, update
     STATUS.md, commit docs/ and tools/verify/.
</task>

<constraints>
- Code changes only for F10 and the run-plan update. The pixel level stays unchanged.
- No v2 2024 AUC, contrast, z-score or decision-rule value on real data before the
  amendment-A commit.
- R2 writes only under runs/R2_<date>/. No EE or network calls other than D13.
- Stop and ask before any deviation from run_plan_R2.md or the analysis plan.
</constraints>

<done_when>
- Commits exist for F10, amendment A (separate), the run plan, and 3b.2;
  runs/R2_<date>/RUN_REPORT.md, docs/audit/08_r1_vs_r2.csv and 09_primary_results.md exist.
- Final reply to me in Czech, at most 30 lines, numbers only, no interpretation:
  (1) commit hashes; (2) F10 unit check, mean (SE) per scenario; (3) R2 runtime and F.1–F.6;
  (4) E1 and E2 for AEF and TESSERA with 95 % CI; (5) Contrast_fd, Contrast_m_placebo,
  D_placebo and excl_2021 with CI for both models; (6) decision rule under both readings;
  (7) positive control, primary and sensitivity; (8) blind recomputation agreement;
  (9) deviations; (10) open questions.
</done_when>
