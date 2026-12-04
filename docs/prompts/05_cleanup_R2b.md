<context>
R2 and Phase 3b are done (last commit 2a65ab0). Read CLAUDE.md, STATUS.md,
v2_analysis_plan.md (with amendment A), 07_v2_changes.md, 09_primary_results.md and
08_r1_vs_r2.csv first.
This session: (1) align the code with the plan for the deviations found in 3b, (2) add
post-hoc district-influence diagnostics, (3) run R2b, which becomes the source of the
manuscript numbers, (4) write the v2 method facts that the Methods section will be written
from. Then stop.
</context>

<decisions approved_by="user">
D16 V1: section 1 of the plan governs the population, section 4.6 the method. Script 12 runs
    on the common population (4,792 orchards). Record the 4,800-orchard R2 result in the
    deviation log.
D17 Predictions in 07_v2_changes.md are not edited. Add an "Observed in R2" line under each
    affected fix (F9a: RMSE decreased; F2b: A1 lower bounds increased), with numbers.
D18 V2 (A1 rule text in the 13 log) and V3 (A2 pseudo-row label): fix the text only.
D19 V4: A2 stable_full_only (3 districts) stays as is and is reported as not interpretable,
    as the plan anticipated.
D20 08_r1_vs_r2.csv without M01–M20 is fine; the method facts go into 10_methods_facts_v2.md (task 5).
D21 Delete src/**/__pycache__/ directories only (recompiled after 2a; the originals are in
    _frozen/2026-10-23_evidence/). Nothing else.
D22 Post-hoc diagnostics (task 2) are not part of the analysis plan and must be labelled
    "post hoc" in every output and log line.
</decisions>

<task>
1. Code alignment, one commit per item: D16 (12 uses common_population.csv and the common
   eligible-district file; the east-of-18° E sensitivity also uses it), D18. D21: delete,
   no commit needed. Update CLAUDE.md "Current mission": add "3c cleanup + post-hoc
   diagnostics + R2b → manuscript numbers come from R2b".
2. Post-hoc district-influence diagnostics in a new script src/15_district_influence.py
   (reads only R2b outputs and score tables; no change to 13/t05). For AEF and TESSERA:
   a) district weight shares w_k / Σw for E1 (and therefore E2, Contrast_fd) and for the A1
      primary analysis (weights aggregated per OKRES_KOD over strata); district name if an
      attribute exists in the data, otherwise the code;
   b) leave-one-district-out point estimates of E1, E2, Contrast_fd and the A1 primary AUC;
      report min, max, and the district whose removal moves each estimate most;
   c) E1, E2, Contrast_fd and A1 with equal district weights (point estimates only).
   Output results/15_district_influence/*.csv with a "post hoc" column. Unit check on
   synthetic data: LODO and equal weights reproduce hand-computed values. Commit.
3. 07_v2_changes.md: D17. Commit.
4. R2b: copy run_plan_R2.md to run_plan_R2b.md with RUN_ID R2b_<date>, adding step 15
   (after t05). Delegate it to the pipeline-runner. After the run, results-verifier:
   a) every output that should not change (everything except results/12_aggregation_test/**,
      t04 COMPARE_aggregation.csv, the A2 label column, run logs and the new 15 outputs) is
      byte-identical to R2; list every file that differs and explain each;
   b) update 09_primary_results.md to R2b (with a diff note vs R2) and add a post-hoc section
      with the task-2 results; update 08_r1_vs_r2.csv to use R2b values;
   c) deviation log: add D16 and the D22 diagnostics.
5. pipeline-auditor (read-only): write docs/audit/10_methods_facts_v2.md, structured by
   the manuscript sections 2.2–2.7 and 3.1–3.8 (headings as in claims_from_draft.md and the
   draft outline). For each section, list every method step and parameter as implemented
   in the code at HEAD, with path:line, and the realised value from R2b where one exists
   (n, counts, RMSE, districts, weights). Include, per section:
   - what changed relative to v1 (fix ID);
   - every statement in the draft outline that is now wrong or obsolete;
   - for draft 3.8, the status of each proposed diagnostic: done (where), partly, not done.
   Also list the external-data facts needed for Methods: dataset versions (00c output),
   TESSERA registry strings, SZIF join counts, CHMI station counts, LOSO RMSE (v2),
   eligible districts and their coverage of orchards.
6. Read 09 and 10 yourself, check that every number traces to a file, update STATUS.md,
   commit docs/ and tools/verify/.
</task>

<constraints>
- No change to any primary or secondary estimand of the plan. The post-hoc diagnostics
  are reported separately and never replace a planned number.
- R2b writes only under runs/R2b_<date>/. EE and network only as in D13 (t02 Step 0b, 00c).
- Stop and ask before any other deletion or deviation.
</constraints>

<done_when>
- Commits for tasks 1, 2, 3 and 6 exist; runs/R2b_<date>/RUN_REPORT.md,
  results/15_district_influence/ (in the run directory) and docs/audit/10_methods_facts_v2.md exist.
- Final reply to me in Czech, at most 25 lines, numbers only:
  (1) commit hashes; (2) files differing between R2 and R2b, with reasons;
  (3) E1/E2 AEF and TESSERA from R2b (must equal R2); (4) pixel results on the common
  population vs R2; (5) largest district weight share for E1 and for A1 (code and share);
  (6) LODO ranges for E1, E2, Contrast_fd and A1, per model; (7) equal-weight estimates;
  (8) open questions.
</done_when>
