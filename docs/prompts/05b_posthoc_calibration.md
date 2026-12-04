<context>
Run this after docs/prompts/05_cleanup_R2b.md is complete. Read CLAUDE.md, STATUS.md,
v2_analysis_plan.md and 09_primary_results.md (R2b version) first.
The user's review of the per-year tables found two patterns that the Results and
Discussion must quantify. Both analyses are POST HOC: they are not in the analysis plan,
they do not replace any planned number, and every output and log line carries "post hoc".
</context>

<analyses>
P1 Positive-control event-time increment (A1, primary change years 2020–2024, parcel-mean
   cosine, AEF and TESSERA; overall and by class):
   Inc = AUC(k = 0) − mean_{k ∈ {−2, −1, +1, +2}} AUC(k),
   with all five AUCs computed on ONE shared set of two-stage cluster-bootstrap draws
   (same districts and parcels in every replicate; B = 2,000, seed 42). Report Inc with a 95 %
   percentile CI, and the five AUCs recomputed on these draws (the point estimates must equal
   A1_event_time_profile.csv).
P2 Temporal trend of the label–change association (parcel level, cosine, AEF and TESSERA,
   common orchards, common eligible districts, E1's two-stage draws):
   a) first differences: within every bootstrap replicate fit an OLS line to AUC(fd_Y),
      Y = 2020…2023, and compute Dev_fd = AUC(fd_2024) − (a + b·2024);
   b) the same for the pseudo scores: OLS line over AUC(p_Y), Y = 2019…2023, and
      Dev_p = AUC(d_event_m) − (a + b·2024).
   Report the point estimates (fit on the point AUCs), the slope b, and 95 % percentile CIs
   from the replicates. The per-year point AUCs must equal MAIN_auc_two_stage.csv.
</analyses>

<task>
1. Implement P1 and P2 in src/16_posthoc_calibration.py, reading only R2b outputs and score
   tables. Unit check tools/verify/test_16.py on synthetic data (hand-computed Inc and Dev;
   reproducibility of the draws). Commit.
2. Run it with FROST_OUT=runs/R2b_<date>; outputs in results/16_posthoc_calibration/. Append
   the step, its sha256 outputs and runtime to runs/R2b_<date>/RUN_REPORT.md under
   "Addendum (post hoc)".
3. Add a "Post hoc" subsection with P1 and P2 to 09_primary_results.md (exact values, source
   paths). Update STATUS.md. Commit.
</task>

<constraints>
No change to 04, 13, t02, t05 or any planned output. No EE or network calls.
Stop and ask if a check fails.
</constraints>

<done_when>
Final reply to me in Czech, at most 12 lines, numbers only: commit hashes; P1 Inc with CI
per model, overall and by class; P2 slope b, Dev_fd and Dev_p with CI per model.
</done_when>
