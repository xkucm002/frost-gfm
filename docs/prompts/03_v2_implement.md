<context>
Phases 0, 1, 2a and 3a are done (last commit 21d32d3). R1 reproduces every original data
output byte for byte; the claims ledger has 68 MATCH, 3 MISMATCH (draft wording),
4 AMBIGUOUS, 3 NOT_COMPUTED_BY_CODE, 1 NOT_FOUND. Read CLAUDE.md, STATUS.md,
01_inventory.md, 02_methods_facts.md, 03_comparison.md and 06_refactor_note.md first.
This session implements the v2 corrections (2b) and STOPS before the R2 run.
The manuscript numbers will come from R2. To keep the corrections independent of their
effect on the event-year result, the v2 analysis plan is committed BEFORE any 2024 AUC,
contrast or z-score is computed with the new code.
</context>

<decisions approved_by="user">
D6  Positive control: primary analysis uses change years 2020–2024; 2019–2024 is reported
    as a sensitivity analysis.
D7  Sentinel-2: each S2 score keeps its own NOBS-filtered population; for every S2 score,
    AEF and TESSERA are evaluated on exactly the same parcels and districts (paired).
D8  Decision rule: report conditions (i)–(iii) under both readings (point estimate and
    two-stage lower CI bound) as a secondary table; no binary verdict is a primary result.
D9  AEF re-export: decided by the read-only sensitivity check F5 (threshold below).
D10 Evidence: preserve the original .pyc files (from <windows-sync-copy>/),
    the 15 Cursor agent transcripts and the Cursor History entries for this project in
    _frozen/2026-10-23_evidence/ (read-only, sha256 manifest, not committed to git).
D11 Ledger: add status DRAFT (draft wording is wrong, code behaviour is intended) and a
    column `resolution` (FIX_DRAFT / FIX_CODE / PENDING). C21b, C21c → DRAFT/FIX_DRAFT;
    C25a → FIX_CODE (D6).
</decisions>

<new_hard_rules>
Add to CLAUDE.md under Hard rules, and set PYTHONPYCACHEPREFIX in .claude/settings.json "env":
- Never import pipeline scripts or modules to inspect them; several have import-time side
  effects. Inspect with `ast` or text search. Python caches go to PYTHONPYCACHEPREFIX
  (/tmp/frost-gfm-pycache), never into src/.
- Until docs/audit/v2_analysis_plan.md is committed, do not compute any 2024 AUC,
  contrast, z-score or verdict with v2 code on real data.
</new_hard_rules>

<fixes>
Each fix is its own commit "v2-F#: <title>", with a unit check in tools/verify/test_v2_F#.py
(synthetic data or invariance assertions only). Notation per parcel: baseline
B = {2019,…,2023}, event E = 2024, e_t = parcel embedding in year t,
c_{-Y} = mean_{b ∈ B\{Y}} e_b (not renormalised), cos_dist as now.

F0  Safety: move every run_log open/truncate from import time into main() in all scripts.
F6  SZIF key: compare ZKOD_DPB after rstrip("/") and lstrip("0") on both sides. Log
    matched / unmatched with reasons. Expected: 3,008 matched, 36 unmatched (absent from
    LPIS); ID_DPB [redacted: parcel ID] becomes claimed; claimed study orchards 2,222. Check: these counts.
F3  Common population: parcels passing the existing TESSERA validity filter AND with finite
    AEF in all six years. Used by every AEF and TESSERA parcel-level analysis and by the
    positive control. Eligible districts (≥ 20 claimed and ≥ 20 unclaimed orchards) are
    determined once on the common orchard set and reused for every AEF/TESSERA score.
    S2 per D7. Check: identical parcel-ID and district sets across AEF and TESSERA outputs.
F1  Matched references (parcel level: AEF in 04/13, TESSERA in t02/t05, S2 in 10/13; the
    pixel level 11/t03/12/t04 stays unchanged and is documented as a limitation):
      p_Y = cos_dist(e_Y, c_{-Y})            (pseudo score, = current loo_d_Y)
      m_Y = cos_dist(e_E, c_{-Y})            (matched event score)
      d_event_m = mean_Y m_Y ;  z_m = (d_event_m − mean_Y p_Y) / sd_Y(p_Y, ddof=1)
      d_excess_m = d_event_m − mean_Y p_Y ;  d_raw (5-year centroid) is kept as descriptive.
      Contrast_m = Σ_k w_k · mean_Y [AUC_k(m_Y) − AUC_k(p_Y)] / Σ_k w_k, w_k = n1·n0,
      CI from the same two-stage replicates for all terms (paired).
    S2: event version per Y uses the reference years B\{Y} (lvl and did), pseudo as now,
    ≥ 3 valid reference years for both.
    Check: 200 simulations of exchangeable data (no event effect): mean Contrast_m ≈ 0;
    report the old and the new contrast means side by side.
F2  Bootstrap: (a) two-stage: for replicate r and district k drawn n_{r,k} times, draw
    n_{r,k} independent stage-2 resamples (class sizes fixed), seed
    default_rng([42, r, k_code, j, class]); (b) positive control: two-stage cluster bootstrap
    (stage 1 districts, stage 2 parcels within district; each parcel keeps all its
    year-stratum rows). Check: CI coverage on synthetic data with known AUC
    (200 simulations, B = 200), old vs new.
F4  Decision rule: implement D8; replace every "PRE-DECLARED" string in code and new logs
    with "DECISION RULE (formulated 2026-10-07/12, after preliminary results)"; make the A1
    fallback level match the written rule ((Y, OKRES_KOD), then (Y)).
F7  Positive control years per D6; document (do not merge) the two stability definitions:
    stable_full (PLATNYOD and KULTURAOD ≤ 2019-01-01) for negatives, culture change
    (KULTURAOD > 2019-01-01) for the exclusion analysis of C33.
F8  L2-normalise parcel vectors (AEF and TESSERA) before d_mahal and the Euclidean variants.
    Check: every cosine score is identical before and after (invariance, max |Δ| < 1e-12).
F9  Hygiene: (a) strict leave-one-station-out CV in 06 (regression and residual IDW both
    without the left-out station); (b) GDD end date 16 Apr also in the diagnostic;
    (c) new script src/14_descriptives.py computing C05 (declared/parcel area ratio) and
    C14 (share of 2024 frost dose within 17–27 Apr), output results/14_descriptives/;
    (d) 00c writes the AEF dataset/model version per year to results/00c/aef_versions.csv;
    (e) GEE project read from config.py; (f) remove stale docstrings and README CI values.
F5  AEF grid sensitivity (read-only EE, getInfo only): 200 orchards (100 claimed,
    100 unclaimed, seed 42), years 2019–2024, parcel means (a) as in 01 (EPSG:4326, scale 10)
    and (b) in the parcel's native UTM zone (32633/32634, scale 10). Compute p_Y and m_Y for
    both. Report Spearman ρ of d_event_m and of p_Y between (a) and (b), and max |Δ|.
    Pass if ρ ≥ 0.99 for both: no re-export, documented as limitation. Otherwise stop and ask.
    Do not compute AUCs here. Also add to run_plan_R2 a sensitivity output of the AEF pixel
    analysis without the parcels whose centroid lies east of 18° E.
</fixes>

<task>
1. Housekeeping: D10, D11, new_hard_rules. Commit.
2. Implement F0, F6, F3, F1, F2, F4, F7, F8, F9 in this order, one commit each, unit check
   passing before the commit. Run F5.
3. Write docs/audit/07_v2_changes.md: per fix the files and lines changed, the unit-check
   result, and the expected direction of its effect (reasoned, not computed on 2024 data).
4. Write docs/audit/v2_analysis_plan.md and commit it ALONE ("v2 analysis plan, fixed before
   R2"): primary estimands per model (AEF, TESSERA; parcel level; cosine):
   E1 = within-district weighted AUC of d_event_m in 2024 with two-stage CI;
   E2 = Contrast_m with two-stage CI; its upper bound is reported as the largest
   event-specific effect compatible with the data. Secondary: z_m, d_excess_m, d_raw,
   S2 (paired per D7), pixel aggregation (unchanged, limitation), dose-response,
   positive control (D6), decision-rule table (D8). Record the commit hash in STATUS.md.
5. Write docs/audit/run_plan_R2.md (RUN_ID=R2_<date>, FROST_OUT=runs/<RUN_ID>; every step
   affected by a fix runs; unchanged upstream outputs are staged from R1). Do NOT run it.
</task>

<constraints>
- No changes beyond F0–F9. No parameter, threshold or score orientation changes other than
  those specified.
- No pipeline run on real data, no 2024 AUC/contrast/z with v2 code, before step 4 is
  committed. EE only for F5 (getInfo, read-only).
- Stop and ask if a fix cannot be implemented as specified or a unit check fails.
</constraints>

<done_when>
- Commits for housekeeping, each fix, and the analysis plan (separate commit) exist;
  07_v2_changes.md and run_plan_R2.md exist; STATUS.md updated.
- Final reply to me in Czech, at most 25 lines: commit hashes; each unit-check result
  (F1 old vs new contrast mean; F2 old vs new coverage); F5 ρ values and decision;
  F6 counts; open questions.
</done_when>
