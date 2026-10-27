# 07 — v2 changes (Phase 2b, before R2)

Date 2026-10-23. Prompt: `docs/prompts/03_v2_implement.md`; decisions D6–D11 there. One commit per
fix; every unit check is in `tools/verify/test_v2_F#.py`, uses synthetic data, invariance
assertions or label-free counts only, and was run with
`PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/test_v2_F#.py`
from the repo root before the commit (and again on the final code, all PASS).
**No pipeline script was run on real data, and no 2024 AUC, contrast, z-score or decision-rule
value was computed with v2 code.** The only EE use was F5 (getInfo, read-only).
Line numbers refer to the code at commit ab5f02c. "Expected effect" is reasoned from the code
and the synthetic checks, not computed on 2024 data; it is a prediction to test in Phase 3b.

| Fix | Commit | Unit check | Result |
|---|---|---|---|
| Housekeeping (D11, new hard rules, pycache) | 6445b18 | — | done; D10 **not done** (see "Open items") |
| F0 run logs opened in main() | 27c03e1 | test_v2_F0.py | PASS: 30 src files, 0 import-time `open()` |
| F6 SZIF key `lstrip("0")` | 7d24797 | test_v2_F6.py | PASS: 3,008 matched / 36 unmatched (all `zkod_dpb_absent_in_ctverec`), [redacted: parcel ID] claimed, 2,222 claimed study orchards, 0 non-orchards |
| F3 common population | 445924d | test_v2_F3.py | PASS: shared rule = old rule (200 synthetic matrices, 0 mismatches); 85 invalid = original `excluded_parcels.csv`; common 18,633 parcels / 4,792 orchards |
| F1 matched references | 298da49 | test_v2_F1.py | PASS: see F1 |
| F2 two-stage bootstrap | 62be6c9 | test_v2_F2.py | PASS: see F2 |
| F4 decision rule | 44e20f3 | test_v2_F4.py | PASS |
| F7 positive-control years | be9bdbe | test_v2_F7.py | PASS |
| F8 L2 normalisation | d96e6ff | test_v2_F8.py | PASS: cosine max \|Δ\| = 0.000e+00 |
| F9 hygiene | 4cf973a | test_v2_F9.py | PASS |
| F5 AEF grid sensitivity | ab5f02c | ee_f5_grid_sensitivity.py, test_v2_F5.py | PASS: ρ ≥ 0.99, no re-export |
| F10 gap-matched, placebo, excl-2021, label noise (D15) | see STATUS.md | test_v2_F10.py | PASS: see F10 |

## Housekeeping (6445b18)

- D11: `docs/audit/04_claims_ledger.csv` gets status `DRAFT` and column `resolution`; C21b, C21c →
  DRAFT / FIX_DRAFT; C25a → FIX_CODE (note extended with D6); other non-MATCH rows → PENDING; MATCH
  rows empty. Only these cells changed (checked by re-reading both versions with `csv`; output:
  `C21b [(7, 'MISMATCH', 'DRAFT')]`, `C21c [(7, 'MISMATCH', 'DRAFT')]`, `C25a [(8, …)]`).
  Legend in `docs/audit/claims_from_draft.md:7-9`.
- New hard rules in `CLAUDE.md` (Hard rules, last two bullets); `.claude/settings.json` `env.PYTHONPYCACHEPREFIX`.
- D10 (evidence copy into `_frozen/2026-10-23_evidence/`): **not done.** The copy command was refused
  by the Claude Code permission classifier ("Modify Shared Resources"). The three empty sub-folders
  `pyc_sync/`, `cursor_agent_transcripts/`, `cursor_history/` were created by the first attempt; no
  file was copied; no sha256 manifest exists. Sources (unchanged, verified present): 16 pyc in
  `<windows-sync-copy>/src/**/__pycache__/`, 15 transcripts in
  `~/.cursor/projects/home-<user>-frost-gfm/agent-transcripts/`, 9 History entries whose
  `entries.json` resource is under `<repo>/`.

## F0 — run logs opened inside main() (27c03e1)

Files: 04:76, 05:106, 07:88, 10:126, t00:91, t01:103, t02:153 (`_LOG = None`), each `main()` opens the
log with the original mode ("w"; t01 "a"); `log()`/`fail()` accept `_LOG is None`. 09, 11, 12, 13,
t03, t04, t05 already did this. Not in scope: 00b and 02b still run at top level (no `main()`), they
write their CSVs, not a run log.
Check: AST walk of every `src/**/*.py` module body (outside functions and `__main__` guards) finds no
`open()` call; for the 7 files `_LOG = None` at module level and `global _LOG` + `open(... run_log.txt
...)` in `main()`. Output: `files scanned: 30; failures: 0`.
Expected effect: none on any number. Importing a pipeline module no longer truncates a run log
(incident 06_refactor_note.md E).

## F6 — SZIF key (7d24797)

Files: `src/02b_join_szif_ground_truth.py:45-48` (`norm_zkod`: `strip().rstrip("/").lstrip("0")` on both
sides), :70-73 (abort if the national key is not unique), :96-104 (unmatched records with reason);
`src/04_validate_szif.py:62` `expected_labelled` 2221 → 2222.
Check: Part A 8/8 synthetic keys (`"0706"`→`"706"`, `"706/"`→`"706"`, `"0706/1"`→`"706/1"`, …);
Part B replays the join on `data/raw` + the frozen gpkg: national key unique (0 duplicates), SZIF
3,044 records, matched 3,008, unmatched 36 (`zkod_dpb_absent_in_ctverec`: 36), [redacted: parcel ID] claimed,
claimed study orchards 2,222, claimed non-orchards 0.
Expected effect: one orchard (ID_DPB [redacted: parcel ID]) moves from unclaimed to claimed. [redacted: parcel ID] was already
claimed through another SZIF row (05_sanity_checks.md B). Effect on any AUC ≤ 1/2,222 of the claimed
set; direction not predictable.

## F3 — common AEF/TESSERA population (445924d)

New `src/common/population.py`: `tessera_validity` (:37, the t02 step0c rule moved unchanged),
`load_tessera_validity` (:57), `eligible_districts` (:84), `assert_same_districts` (:92).
- 04:321-349 STEP 1b builds `tessera_valid`, `aef_finite`, `in_common`; writes
  `data/processed/common_population.csv` and `common_eligible_districts.csv`; `in_common` and
  `tessera_valid` go into `parcel_scores.csv`. All orchard analyses (A, 3b, C, mixed model, figures)
  use common orchards (04:442); the Ledoit-Wolf fit uses common orchards; descriptives use the common
  population. **New dependency: `t01 --merge-only` must run before 04.**
- 05:384-398 (R1), :495 (R2) common orchards; R2's eligible districts must equal the common file.
- 07:298-303 parcel-year table restricted to the common population.
- 10:544 S2 AUC populations = common orchards with a finite S2 score (D7); `in_common` copied into
  `s2_parcel_scores.csv`. S2 dose-response (Step 4) unchanged (S2-only, NOBS population).
- 12:213 only the reproduction gate uses common orchards (05's R2 is on the common set); the pixel
  analysis itself is unchanged.
- t02:474 uses the shared rule and asserts it equals `tessera_valid` from 04; :1081 analyses use
  `valid & in_common`; :656 eligible districts must equal the common file.
- 13 (`load_aef`) and t05 (`load_tessera`): common population, eligible districts asserted against
  the common file for every primary score and contrast; A1 pool restricted to the common population.
Check: Part A shared vs original rule on 200 synthetic matrices: 0 mismatches. Part B on the original
merged TESSERA parquets: 85 invalid parcels, identical to `_frozen/…/t02_validate/excluded_parcels.csv`;
common 18,633 parcels, 4,792 orchards. Part C: every analysis script refers to the common population.
Expected effect: AEF parcel-level analyses lose 8 orchards (4,800 → 4,792; 01_inventory.md E.5) and all
85 TESSERA-invalid parcels; AEF and TESSERA rows become like-for-like. AEF AUC changes are expected
to be small (8 of 4,800 orchards); direction not predictable. The eligible-district set may stay at
19 (UNVERIFIED until R2).

## F1 — matched references (298da49)

Notation as in the prompt: p_Y = cos(e_Y, c_-Y) (= loo_d_Y), m_Y = cos(e_2024, c_-Y).
- 04:384-413 adds `m_d_{Y}`, `d_event_m`, `z_m`, `d_excess_m` (saved in `parcel_scores.csv`); A_auc and C
  include them; d_raw/z_parcel/d_excess kept as descriptive scores.
- t02:552 `metric_scores` returns the same four matched scores for cosine and Euclidean;
  `tessera_parcel_scores.csv` gets `m_d_{Y}_{metric}`, `d_event_m_{metric}`, `z_m_{metric}`,
  `d_excess_m_{metric}`; T_auc / COMPARE include them.
- 10:432-475 S2 matched event versions `{score}_event{Y}` (2024 vs reference years B∖{Y}, ≥ 3 valid
  reference years, lvl and did) and `{score}_eventm` (mean of the five, NaN unless all five finite).
- `agg_eval.contrast_matched` (agg_eval.py:631): Contrast_m = Σ_k w_k mean_Y [AUC_k(m_Y) − AUC_k(p_Y)] / Σ_k w_k
  with one set of two-stage draws for all 10 arrays (paired).
- 13 `part1_aef` (:314): E1 = d_event_m, E2 = Contrast_m, z_m for condition (iii); per-year rows for
  p_Y (`kind=pseudo`) and m_Y (`kind=matched_event`); the unmatched d_raw contrast is kept as a
  descriptive row (`contrast_type`). `part1_s2` (:467): S2 uses `{score}_eventm`, matched contrast of
  `{score}_event{Y}` vs `{score}_pseudo{Y}`, constructed z_m from `{score}_eventm`; D7 pairing table
  `MAIN_s2_paired.csv` (AEF d_event_m on each S2 population, same draws, plus the paired difference).
  t05 `part1_tessera` (:324) mirrors this for cosine and Euclidean; `part1_s2_paired` (:401) writes
  TESSERA d_event_m_cosine on each S2 population. A2 (`controls.stability_split_one_set`,
  controls.py:501-570) uses the matched contrast via `matched_col_fmt`.
- Not changed (scope): pixel level (11, t03, 12, t04 keep the 5-year-centroid d2024 and the unmatched
  contrast; limitation); dose-response 07, t02 Analysis D and 10 Step 4 keep d_raw for 2024 (they
  compare within a year only, 07:267-284); A1 scores the 2024 change year with d_raw (rule text;
  within-year strata).
Check (test_v2_F1.py): Part A t02 `metric_scores` vs a reference implementation, max |Δ| = 0.000e+00.
Part B `contrast_matched` with m_Y = p_Y gives contrast 0.0 and CI [0.0, 0.0]; on random data it equals
a hand-computed weighted contrast (0.011733 vs 0.011733). Part C, 200 exchangeable simulations
(no event effect; label linked to parcel noise level and tails), mean (SE):

| Quantity | old | new |
|---|---|---|
| contrast | −0.00213 (0.00125) | **+0.00156 (0.00118)** |
| AUC(z) − 0.5 | +0.00090 (0.00157) | −0.00480 (0.00157) |
| AUC(d_excess) − 0.5 | −0.06685 (0.00163) | −0.05957 (0.00164) |

Pass criterion |mean Contrast_m| < 3 SE: 0.00156 < 0.00355. In this design the old contrast is also
close to 0 (1.7 SE); the simulation does not demonstrate a bias of the old contrast. Neither z version
nor d_excess is exactly centred at 0.5 under this null (label linked to noise level), so z_m and
d_excess_m remain secondary.
Expected effect (reasoned): Contrast_m compares event and pseudo scores with the same reference-set size
(4 years). The old contrast compared AUC(d_raw) (5-year reference, less noisy) with AUC(p_Y) (4-year).
When AUCs exceed 0.5, the less noisy reference tends to push AUC(d_raw) further from 0.5, so the old
contrast is expected to be equal to or larger than Contrast_m; size UNVERIFIED. d_event_m averages five
4-year-reference distances, so its AUC is expected to be close to the d_raw AUC; direction not
predictable. z_m removes the systematic negative shift of z_parcel (d_raw is closer to its 5-year centroid
than p_Y to its 4-year one).

## F2 — two-stage bootstrap (62be6c9)

(a) `agg_eval.make_two_stage_draws` (:325) draws, for replicate r and a district k drawn n_rk times,
n_rk independent class-stratified stage-2 resamples, seed `default_rng([42, r, k_code, j, class])`
(`_stage2_counts`, :368); `_two_stage_core` (:378) adds w_k·AUC for every copy. Stage 1 and CI_fixed
are unchanged; `run_unit_checks` (a)–(c) pass.
(b) `agg_eval.cluster_two_stage_stratified_auc` (:696): stage 1 districts, stage 2 parcels within every
drawn district copy (positives and negatives separately), a parcel's count multiplies all its
year-stratum rows; the n1·n0-weighted stratified AUC is recomputed on each resample (district copies are
separate pseudo-districts when the strata contain OKRES_KOD, pooled for the (Y) level). Used by
`controls.a1_cluster_auc` for every A1 analysis (overall, by class, event-time profile, pixel item).
Check (test_v2_F2.py, 200 simulations, B = 200; pass criterion fixed before the full run: new coverage
≥ 0.90): Part 0 reproducible draws, rows per district = Σ stage-1 counts, 0 identical copies within a
replicate.

| Design | target AUC | old coverage (mean width) | new coverage (mean width) |
|---|---|---|---|
| A: 15 districts, district-level heterogeneity | 0.5985 | 1.000 (0.1490) | **0.975 (0.1262)** |
| B: positive control, negatives in 5 year strata, shared parcel + district effects | 0.6220 | 0.890 (0.0840) | **0.945 (0.1100)** |

Note: in A the old CI was *wider*, because one stage-2 resample reused for every copy of a district
makes the copies perfectly correlated. Red flag E.7 had expected "too narrow"; that expectation was wrong
for (a). The two-stage design is conservative in A for both versions.
Expected effect: (a) main two-stage CIs (E1, E2, all MAIN rows) somewhat narrower; lower bounds move up
by a fraction of the width (A: mean width −15 %). (b) A1 positive-control CIs wider (B: +31 %), lower
bounds move down. Point estimates unchanged by F2.
Observed in R2 (D17, 2026-10-27; the prediction above is not edited): (b) A1 overall parcel-mean cosine,
two-stage CIs wider but the lower bounds moved **up**, not down. Sensitivity set 2019-2024 (same positives
as R1; R1 vs R2 also differ by F3): AEF lower bound 0.6483403795334087 -> 0.6689430408989578, upper
0.7422924658122473 -> 0.8374619304767185; TESSERA lower 0.6250198255810723 -> 0.6466992784602174, upper
0.7230310607837718 -> 0.8460944536103567. Primary set 2020-2024 (also F7): AEF [0.654545036966226,
0.8332075931720487], TESSERA [0.6327726733670103, 0.8441714518535601]. The widening is in the upper bound;
one district (3704) holds 0.827027 of the A1 n1*n0 weight (09 sections 1.2, 10.3). Sources:
runs/R1_20261023/results/{13_controls_ci,tessera/t05_controls_ci}/A1_positive_control.csv and the R2
counterparts, rows overall / parcel_mean_cosine; 08_r1_vs_r2.csv C45a.

## F4 — decision rule (44e20f3)

`agg_eval.DECISION_RULE_LABEL` (:95) = "DECISION RULE (formulated 2026-10-07/12, after preliminary results)";
`agg_eval.decision_rule_conditions` (:825) gives (i)–(iii) under the point-estimate and the
two-stage-lower-bound reading plus `all_point`/`all_ci_low`. Used by 13/t05 `decision_rule_row`
(MAIN_decision_rule.csv replaces MAIN_verdict.csv), A2 summary rows (controls.py), 12/t04
`step6_verdict` (AGG_verdict.csv gains point-reading columns; the "CONCLUSION … IS/NOT considered"
log lines are replaced by a neutral line with both readings). All "PRE-DECLARED" strings and the
`step0_predeclared_rules` name are gone. A1 levels `[(Y, OKRES_KOD, KULTURANAZ), (Y, OKRES_KOD), (Y)]`
in 13:112 and t05:81 (v1: `(Y, KULTURANAZ)`); t05's copy of the A1 rule text said "(Y, KULTURANAZ)"
and now matches 13's text.
Check: truth table (5 cases incl. NaN and equality at the threshold); no `pre-?declared` left in src/;
12/13/t04/t05 log the label; 13/t05 write MAIN_decision_rule.csv; A1 levels via `ast.literal_eval`;
synthetic pool with 6 eligible (Y, OKRES_KOD) strata but too few at level 0 selects `(Y, OKRES_KOD)`.
Expected effect: no number changes; reporting only. The A1 fallback was never triggered in v1 (63 strata at
level 0, 13 run_log.txt:226).

## F7 — positive-control years (be9bdbe)

13:119 and t05:88 `A1_CHANGE_YEARS`: primary "2020-2024 (primary, D6)", sensitivity "2019-2024".
Item 1 (parcel-mean cosine, overall and by class) runs for both; items 2 (event-time profile) and 3
(pixel) use the primary set; every A1 row carries `change_years`. The two stability definitions are
documented in `controls.derive_stability_groups` (controls.py:116-124) and logged in A2: stable_full
(PLATNYOD and KULTURAOD ≤ 2019-01-01; = 01's stability_flag / 04's `stable`) for negatives;
culture_change (KULTURAOD > 2019-01-01) for positives and the C33 subset `excl_culture_change`.
Check: synthetic dates give the documented groups; `A1_CHANGE_YEARS` literal in both scripts; label-free
counts in the common population (original lpis_dates.csv): positives by change year
{2019: 713, 2020: 736, 2021: 712, 2022: 784, 2023: 861, 2024: 616}; primary 3,709, sensitivity 4,422;
negatives (stable_full) 6,190.
Expected effect: the primary A1 analysis loses the 713 change-year-2019 positives (16 %); CI wider. AUC
direction not predictable (2019 positives were scored with loo_d_2019).

## F8 — L2 normalisation (d96e6ff)

`embed_eval.l2_normalise` (new). 04:395-402 forms the d_mahal change vectors from normalised vectors;
05:371-375 the same for d_mahal_B4; t02:583-590 computes the Euclidean scores and d_mahal from normalised
vectors, the cosine scores from the raw vectors.
Check: t02 `compute_tessera_scores` at be9bdbe vs working tree on synthetic vectors with norms 4–28:
cosine max |Δ| = 0.000e+00; Euclidean equal to a normalised reference (0.000e+00) and different from v1
(6.367e+01); d_mahal finite. 04/05: the `cosine_distance(` lines are unchanged (4 and 3 lines).
Expected effect: every cosine score is bit-identical. TESSERA Euclidean scores no longer scale with the
vector norm (4.45–28.61), so they should behave more like the cosine scores; AEF d_mahal changes slightly
(norms 0.898–0.999). Directions not predictable.

## F9 — hygiene (4cf973a)

(a) 06:745-773 `strict_loso_predict`: the regression is refitted without the left-out station
(closed-form 2-parameter OLS), residuals of the other stations come from that refit, IDW of the k nearest
other stations; 06:802 uses it for the CV only (parcel fields unchanged). (b) 06:82
`GDD_END_MD_STEP3 = (4, 16)`. (c) new `src/14_descriptives.py` → `results/14_descriptives/`
`C05_declared_area_ratio.csv`, `C14_event_window_share.csv`, run_log (all and common population).
(d)/(e) 00c reads `GEE_PROJECT`, `AEF_COLLECTION`, `ALL_YEARS` from config.py and writes
`results/00c/aef_versions.csv`. (f) stale 12 docstring ("has NOT been run"), README CI values,
import-time run-log notes in 05/07/10/t02/t03/11 updated.
Check: perturbing val_i leaves the strict prediction at i unchanged (1.8e-15) while the v1 rule moves
(0.624); regression part equals the hat-matrix LOO (1.1e-11); both GDD end dates (4, 16); 14 run as a
subprocess with `FROST_OUT` = scratch on synthetic tables reproduces hand values; "[redacted: GEE project]" only in
config.py; stale texts gone.
Expected effect: (a) interp_cv.csv RMSE equal or larger (honest CV; v1 1.3869–2.0796 and 1.2664);
frost_dose_parcels.csv unchanged. (b) gdd_by_year.csv values increase by one day of GDD (diagnostic only).
(c) C05 and C14 become COMPUTED_BY_CODE.
Observed in R2 (D17, 2026-10-27; the prediction above is not edited): (a) every one of the 20 RMSE rows of
interp_cv.csv is **smaller** in R2 than in R1 (R2 - R1 from -0.276882043172062 to -0.007066272476465629);
tmi 1.3869325745986623-2.079562270282659 -> 1.3793157996559984-2.0679585696835825, event window
1.2664434015340607 -> 1.2593771290575952. Sources: runs/R1_20261023/results/06_chmi/interp_cv.csv and
runs/R2_20261023/results/06_chmi/interp_cv.csv col rmse; 08_r1_vs_r2.csv C10b.

## F5 — AEF grid sensitivity (ab5f02c)

`tools/verify/ee_f5_grid_sensitivity.py`; outputs `runs/F5_20261023/` (`ee_calls.log` sha256 398ef6e7…a764d,
`f5_summary.csv` b215ed0b…ebe, `f5_raw.json` c9d8ebb0…99b0, `f5_sample.csv` 9e1efdb4…f5e9,
`f5_decision.txt` 1dea3756…a42e). 200 common orchards (100 claimed / 100 unclaimed by the R1 SZIF table,
seed 42; 192 in 32633, 8 in 32634), years 2019–2024; 7 EE calls (Initialize + 6 getInfo), read-only.

| Quantity | Spearman ρ (a) vs (b) | max \|Δ\| |
|---|---|---|
| d_event_m | 0.9989979749493738 | 0.002913360692 |
| p_Y pooled (n = 1,000) | 0.9991585831585832 | 0.007140310814 |
| p_Y per year (min, 2023) | 0.9974454361359036 | 0.003831750073 |
| m_Y per year (min, 2022) | 0.998939473487 | 0.003282789012 |

Variant (a) reproduces the exported CSVs to 4.746e-15; no NaN band values. Rule ρ ≥ 0.99 holds for
d_event_m and for p_Y (pooled and every year): **no re-export; the EPSG:4326 grid of the AEF parcel means
is documented as a limitation.** 12 has `--exclude-east-of-18` (12:595-631): drops parcels with centroid
lon > 18° E, writes `results/12_aggregation_test/sens_excl_east18/`, skips the reproduction gate;
default runs unchanged. It is listed in run_plan_R2.md.

## F10 — gap-matched, placebo and baseline-sensitivity contrasts (D15, 2c)

Prompt `docs/prompts/04_amendment_R2_3b.md` (F10, rationale 1–3). Parcel level, cosine, AEF and TESSERA,
common orchards, eligible districts asserted against `common_eligible_districts.csv`.
- Scores: `embed_eval.f10_scores` (src/common/embed_eval.py:189) with constants :166-170 and
  `embed_eval.matched_scores` (:173). Columns `fd_{2020..2024}`, `plc_p_{2019..2022}`, `plc_m_{…}`,
  `plc_d_event_m`, `x21_p_{2019,2020,2022,2023}`, `x21_m_{…}`, `x21_d_event_m`: 04 `parcel_scores.csv`
  (src/04_validate_szif.py:439-444); t02 `tessera_parcel_scores.csv` with suffix `_cosine`
  (src/tessera/t02_validate.py:616-618, :640-641; raw vectors, as the other cosine scores).
- Evaluation: `controls.f10_evaluate` (src/common/controls.py:751-), called by 13 `part1_aef`
  (src/13_controls_ci.py:367-374) and t05 `part1_tessera` for cosine only (src/tessera/t05_controls_ci.py:377-385).
  AUC rows (two-stage, E1's draws reused) go to `MAIN_auc_two_stage.csv` with `kind` = `fd_event (F10a)`,
  `fd_pseudo (F10a)`, `placebo_event|placebo_pseudo|placebo_matched_event (F10b)`,
  `excl_2021_event|excl_2021_pseudo|excl_2021_matched_event (F10c)`. Contrast rows go to `MAIN_contrast.csv`
  with `contrast_type` `fd (F10a)` (`agg_eval.contrast_vs_pseudo`, fd_2024 vs fd_2020..2023),
  `placebo_2023 (F10b)` and `excl_2021 (F10c)` (`agg_eval.contrast_matched`), `D_placebo (F10b)` = E2 −
  Contrast_m_placebo with the CI from the difference of the paired two-stage replicates
  (`contrast_matched(..., return_reps=True)`, src/common/agg_eval.py; same label/district arrays and seed,
  so the same draws; asserted equal n). (d) `MAIN_label_noise_bound.csv` (13, t05): U = upper two-stage
  bound of E2 and of Contrast_fd, U / (1 − a − b) for a, b ∈ {0, 0.1, 0.2, 0.3}, column `assumption`
  (non-differential misclassification).
Check (`PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/test_v2_F10.py`,
200 simulations per scenario; 12 districts × 25 claimed × 25 unclaimed, dim 16). Part A: 23 columns equal an
explicit loop reference, max |Δ| = 7.772e-16; call sites present. Part B: D_placebo = E2 − placebo exactly,
CI from paired replicates reproduced, Contrast_fd = hand value (0.000100), 32 label-noise rows, 23 AUC rows.
Part C, mean (SE):

| Scenario | Contrast_m | Contrast_fd | Contrast_m_placebo | D_placebo | Criteria |
|---|---|---|---|---|---|
| S1 label-linked variance | +0.00048 (0.00098) | +0.00002 (0.00108) | +0.00018 (0.00105) | +0.00031 (0.00147) | all \|mean\| < 3 SE: PASS |
| S2 label-linked linear trend | +0.01717 (0.00129) | −0.00216 (0.00137) | +0.01144 (0.00143) | +0.00573 (0.00198) | fd −1.58 SE, D_placebo +2.89 SE: PASS |
| S3 2024 event, claimed only | +0.01745 (0.00125) | +0.00931 (0.00130) | −0.00278 (0.00131) | +0.02023 (0.00178) | +14.01 / +7.14 / +11.36 SE, placebo −2.12 SE: PASS |

Note on S2: D_placebo passes the criterion only narrowly (+2.89 SE; +0.00573 is 33 % of the Contrast_m
bias +0.01717). Reasoned cause: the placebo design does not match the main design's gaps (mean |gap| of
m_Y / p_Y 3.0 / 1.5 years in the main design, 2.5 / 1.33 in the placebo design), so under a linear trend
D_placebo removes most but not all of the trend bias. Contrast_fd (gap 1 for every term) is unbiased in S2.
Expected effect on R2: none on existing rows (new columns and rows only; existing calls unchanged apart
from `return_reps=True`, which only adds replicate arrays that are removed before the row is written).

## Open items

1. D10 evidence copy not done (permission refused); needs the user to allow writing into
   `_frozen/2026-10-23_evidence/` or to copy the files.
2. Dose-response (07, t02 D, 10 Step 4) and the A1 2024 stratum keep d_raw (within-year comparisons);
   confirm that this is intended for v2.
3. S2 dose-response keeps its NOBS-only population (not intersected with the common set).
4. Pixel level (11, t03, 12, t04) unchanged: unmatched 5-year centroid and unmatched contrast remain;
   to be stated as a limitation.
