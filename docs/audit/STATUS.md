# Audit status

| Phase | Status | Date | Key outputs |
|---|---|---|---|
| 0 Freeze | done | 2026-10-23 | 00_file_timestamps_original.tsv (6505 files), 00_environment.md, 00_manifest_original.csv (6464 files, sha256), snapshot commit bb6103f, _frozen/2026-10-23/ (448 MB, read-only) |
| 1 Static audit | done | 2026-10-23 | docs/PIPELINE.md, 01_inventory.md, 02_methods_facts.md; commit 76fe538 |
| 2a Path refactor + R1 | done | 2026-10-23 | 3e84cd5 mission list; 671c326 path refactor (147/147 paths equal); 3585216 shapefile /mnt/c → data/raw (sha256 identical); 423eaf0 path_table fix + incident; eb180e5 M16 EE probe; b20fedc run_plan.md; runs/R1_20261023/RUN_REPORT.md (15/15 steps exit 0, F.1 no writes outside the run dir) |
| 3a Verification of R1 | done | 2026-10-23 | 03_comparison.md, 04_claims_ledger.csv (79 rows: 68 MATCH, 3 MISMATCH, 4 AMBIGUOUS, 3 NOT_COMPUTED_BY_CODE, 1 NOT_FOUND), 05_sanity_checks.md, tools/verify/* |
| 2b v2 fixes + R2 | fixes done, **R2 not run** | 2026-10-23 | housekeeping 8e5aa2f; F0 86717e3; F6 dc0e7e6; F3 d86f331; F1 7f3782f; F2 5caa82f; F4 0552468; F7 4e14d52; F8 9f14d22; F9 6eb052c; F5 7e5ef16; 07_v2_changes.md + PIPELINE 8af85df; **v2_analysis_plan.md eedbcdd (committed alone, before any v2 2024 value)**; run_plan_R2.md |
| 2c F10 + amendment A | done | 2026-10-23 | v2-F10 5cb4d67 (test_v2_F10.py PASS); **amendment A e58ac70 (v2_analysis_plan.md §7, committed alone, before any v2 2024 value)**; run_plan_R2.md updated (D13, D14, F10) |
| R2 run | done | 2026-10-23 | runs/R2_20261023/RUN_REPORT.md: HEAD 3183e06, 15/15 run steps exit 0 (+2 REUSE), ~14 min, F.1–F.7 PASS; first attempt stopped at P0.5 (test_v2_F8 stub, fixed 3183e06) |
| 3b Verification of R2 | done | 2026-10-23 | 08_r1_vs_r2.csv (79 rows; expected effect yes 34 / no 2 / n.a. 43), 09_primary_results.md, 09_blind_v2_*.csv, 09_evidence/, tools/verify/blind_v2*.py, blind_a1.py, r1_vs_r2.py, build_09.py |
| 3c Cleanup + post-hoc + R2b | done | 2026-10-27 | D16 3960ca4 (12 on common orchards); D18 422f471 (A1 rule text, A2 pseudo label); D21 src/**/__pycache__ deleted (no commit); CLAUDE.md 95a3959; step 15 post hoc f2b630c (test_15 PASS); 07 D17 notes fd6cd00; run_plan_R2b.md e6bbd40; runs/R2b_20261027/RUN_REPORT.md (16 run steps exit 0, F.1–F.9 PASS); 11_r2_vs_r2b.md; 09 and 08 moved to R2b; 10_methods_facts_v2.md. **Manuscript numbers come from R2b.** |
| 3c addendum: post hoc P1/P2 + 15 fix | done | 2026-10-27 | 15 round_trip fix dbb3677, 15 rerun into R2b (only lodo_summary.csv `pipeline_value` changed, 4 cells); step 16 post hoc 7ea06a8 (test_16 PASS); R2b steps 18_15 rerun and 19_16 in runs/R2b_20261027/RUN_REPORT.md "Addendum (post hoc)"; 09 section 12; 11 §4 east-of-18 scatter code check |
| 4a Methods facts | done | 2026-11-16 | step 17 `src/17_methods_facts.py` (D23, descriptive, not in the analysis plan) bb1712e + 53c1cec (test_17 PASS), run into runs/R2b_20261027/results/17_methods_facts/ (6 CSV + run_log, all gates pass); EE probe 10e81ab (D24, 2 getInfo, `runs/R2b_20261027/ee_calls_17.log`): 09_evidence/aef_versions_cz.csv, s2_grid_probe.json; 11_methods_facts_addendum.md |
| Release R1 audit, R2 preparation | R2 done | 2026-12-04 | public-release edits 978cf8b…aeaaea2 (one commit each, no history rewrite): .gitignore, FROST_GEE_PROJECT, absolute paths, Fig. 2 ↔ Fig. 3 labels, svg.hashsalt, tools/release/check_public.py, redactions (docs/audit/REDACTIONS.md), tools/manuscript/, data/derived/ (tools/release/build_derived.py), requirements-lock.txt, figures/, LICENSE, LICENSE-DATA, CITATION.cff, docs/DATA_DICTIONARY.md, README.md |
| Release R3 history rewrite | done (not pushed, no remote) | 2026-12-04 | git-filter-repo 2.47.0 outside .venv; backups (bundle + .git copy) outside the repo; 88/88 commits rewritten, HEAD tree identical; hashes in tracked .md remapped c553fdb; old → new map docs/audit/COMMIT_MAP.md 7302746 |
| Release R4 history rewrite | done (not pushed) | 2026-12-07 | symmetric district rule (≥ 5 claimed and ≥ 5 unclaimed orchards; Fig. 1b, fig01b, district_table.csv: 27 districts suppressed, was 14) 1252003, fcdda15; check_public district-cell + binary allowlist b216aa0; ORCIDs 2674900; git-filter-repo `--strip-blobs-with-ids` (6 blobs: old Fig. 1 PNG/PDF, old fig01b and district_table.csv); 34/101 commits rewritten from 4dafc83 on, 67 unchanged incl. all manuscript-cited hashes; backups (bundle + .git copy) outside the repo; --all-history no findings, fsck clean, make_all 79/79 PASS; map docs/audit/COMMIT_MAP.md; pre-R4 hashes in STATUS, REDACTIONS and the R3 part of COMMIT_MAP remapped to R4 hashes in one commit (36 whole-token references) |

## Release preparation R2 (2026-12-04; evidence: README.md, docs/audit/REDACTIONS.md, docs/DATA_DICTIONARY.md)
- `tools/release/check_public.py` on the tracked files: no findings (parcel IDs, LPIS codes, claim columns,
  claimed counts 1-4, values in rounding intervals of 1-4 parcels, paths, secrets, project id). Earlier commits
  held the removed content until the history rewrite (release R3, below).
- data/derived: 107 files from runs/R2b_20261027 and tools/manuscript/out; 99 byte copies; 8 files with
  disclosure-control cells (data/derived/CHANGES.csv): claim-group order statistics rounded, 6 cells one
  decimal coarser (13 in the first build; the 7 IQR cells were exempted on 2026-12-04, item A1), 14 districts
  with 1-4 claimed orchards suppressed in district_table.csv. Three copies differ from the R2b manifest because
  the run folder was updated after the manifest was written (both MAIN_label_noise_bound.csv, lodo_summary.csv;
  old/new sha256 and commits in data/derived/MANIFEST_ADDENDUM.md; reconstruction of the old files reproduces the
  manifest sha256; tools/verify/verify_ms_table3_s1_s10.py 82 PASS / 0 FAIL).
- Figures: make_all 74/74 checks PASS; against the build before the release audit only README_figures.md,
  phase0_inputs.csv / phase0_checks.csv (figure column: Fig2 <-> Fig3 swap only; 3 of 28 and 9 of 74 rows) and
  fig03_workflow.svg (svg.hashsalt) differ. A rebuild at the end of R2 reproduced the committed figures/ byte for
  byte (SVG included); tools/verify/verify_fig5_s8.py: ALL CHECKS PASSED.
- Public clone (no data): 10 unit tests PASS (test_15, test_16, test_17, test_v2_F0/F1/F2/F4/F8/F9/F10);
  F3, F5, F6, F7 and verify_fig5_s8 need the private data.
- Notes: 58cee3b also added five prompt files (05_cleanup_R2b.md, 05b_posthoc_calibration.md,
  06_methods_facts.md, results_checks_prompt.md, results_digest_prompt.md; decision 6 publishes them), which were
  scanned afterwards (one path fixed in a1a607e). The message of 75d6873 (old 99c44a5) said that manuscript v8 Table 1 gives the
  AEF collection ID; v8 does not contain it; the source is config.py:7. Corrected in the history rewrite (R3).
- Observation for the manuscript (not changed here): Table S6.1, "Increase over the parcel mean, range over
  years", TESSERA 0.015-0.033; the per-year V0 minus parcel-mean AUC differences (figures/fig04_auc_by_year_data.csv)
  give 0.0138 for 2024 (range 0.014-0.033); the paired 2024 difference in AGG_diff_vs_parcel_mean.csv is 0.015.
  Item A3 (2026-12-04): per year, V0 mean minus parcel mean (fig04 data, `auc` of series "V0 pixel mean" minus
  "parcel mean"): AEF 2019-2024 0.0215, 0.0242, 0.0169, 0.0248, 0.0250, 0.0204 (range 0.017-0.025, as printed);
  TESSERA 0.0284, 0.0187, 0.0262, 0.0184, 0.0333, 0.0138. In 2024 the parcel-mean series of Fig. 4 is m-bar
  (d_event_m) and V0 the five-year centroid; the like-for-like value (pmean_V0 vs d_raw, the parcel mean to the
  same five-year centroid; tessera/t04_aggregation_test/AGG_diff_vs_parcel_mean.csv `diff`, equal to AGG_auc.csv
  pmean_V0 minus parcel_mean) is 0.0151, which gives the printed 0.015-0.033.
  Corrected 2026-12-07: the cause of the 0.0138 vs 0.0151 gap (0.0013411540388126308) is the different 2024
  reference (t05 MAIN_auc_two_stage.csv cosine 2024: d_event_m 0.5813418003781085, d_raw 0.5800006463392958),
  not the orchard count (4,792 vs 4,791). The orchard without a TESSERA V0 value lies in a district that is not
  eligible (fewer than 20 orchards in one class; src/common/agg_eval.py:340), so `auc_b` of
  AGG_diff_vs_parcel_mean.csv (4,791 orchards) equals AGG_auc.csv parcel_mean 2024 (4,792) at full precision.
  AEF, with 4,792 orchards in both series, shows the same reference effect: 0.020367767059317754 (Fig. 4 data)
  vs 0.020456638712492148 (AGG_diff `diff`). README.md, Table S6.1 row, now names AGG_auc.csv as the source of
  the range row.
- Items A1, A2, A4 (2026-12-04, before the history rewrite): f969192 (IQR not tested), f86cf53 (data/derived
  rebuilt: 7 IQR cells back to quantile precision, 6 cells remain coarsened, none printed in v8),
  3fc6e70 (MANIFEST_ADDENDUM.md, verify_ms_table3_s1_s10.py), cd3fb3b (CHMI reading times, steps.csv writer,
  Copernicus attribution).

## Release R3: history rewrite (2026-12-04; evidence: docs/audit/COMMIT_MAP.md)
- Backups before the rewrite, outside the repository and never pushed: two `git bundle --all` files and two
  copies of `.git` (before and after the last pre-rewrite fixes); both bundles pass `git bundle verify` and their
  sha256 list; both copies pass `git fsck`.
- git-filter-repo 2.47.0, installed outside the project environment; `--file-info-callback` and
  `--message-callback`, expressions in `--replace-text` format kept outside the repository (they contain the
  identifiers). Replacement counts per rule class, protected files and the two changed messages: COMMIT_MAP.md.
  The probe files `tools/verify/ee_17_probe.py` and `docs/audit/09_evidence/s2_grid_probe.json` were excluded
  from the global expressions; data/derived/ and every checksum list are unchanged in all 88 commits.
- Commit hashes in the tracked Markdown files remapped in one commit (c553fdb; 271 whole-token references in 24
  files). Manuscript v8 and its Supplementary cite old hashes; the new ones are in COMMIT_MAP.md (plan eedbcdd,
  amendment A e58ac70, correction note c3f28a3, eleven S3 hashes).
- Checks after the rewrite: `tools/release/check_public.py --all-history` no findings (573 text items);
  on HEAD no findings (296); `git fsck --full` clean; `src/figures/make_all.py` 74/74 checks PASS, figures/
  byte-identical to the committed files; `tools/verify/verify_fig5_s8.py` ALL CHECKS PASSED; data/derived
  `sha256sum -c SHA256SUMS` OK (108 files); `tools/verify/verify_ms_table3_s1_s10.py` 82 PASS / 0 FAIL;
  relative Markdown links 32 / 0 broken; no remote.

## Phase 2b results (evidence: docs/audit/07_v2_changes.md, tools/verify/test_v2_F*.py)
- All unit checks PASS (synthetic / invariance / label-free counts only); no pipeline run on real data,
  no 2024 AUC/contrast/z/verdict computed with v2 code. Analysis plan committed alone: eedbcdd.
- F6: 3,008 matched / 36 unmatched SZIF records, 2,222 claimed study orchards ([redacted: parcel ID] now claimed).
- F3: common population 18,633 parcels / 4,792 orchards (label-free check).
- F1 (200 exchangeable sims): mean contrast old −0.00213 (SE 0.00125), new Contrast_m +0.00156 (SE 0.00118).
- F2 (200 sims, B = 200): coverage A old 1.000 / new 0.975; B (positive control) old 0.890 / new 0.945.
- F5 (read-only EE, 200 orchards): Spearman rho d_event_m 0.99900, p_Y pooled 0.99916 (min/year 0.99745)
  -> no re-export, limitation. Outputs runs/F5_20261023/.
- D10 evidence copy NOT done: refused by the permission classifier (empty folders in
  _frozen/2026-10-23_evidence/).

## Phase 2a/3a results (evidence in the files named)
- R1 reproduces every original data output byte for byte. The orchestrator's own `cmp` over
  runs/R1_20261023/{data/processed,results,outputs} vs _frozen gives 93 identical and 13 different
  files: 12 run logs (paths, timestamps, line numbers) and `lpis_filtered_national_with_szif.gpkg`
  (only `gpkg_contents.last_change`). No numeric difference (03_comparison.md §2-3).
- Not reproduced (run_plan.md §5): 01 (gpkg staged), 09, 11 export side, CHMU download, TESSERA
  extraction loops (parts staged, merges rerun), diagnostics.
- M16: AEF parcel mean = EPSG:4326 grid at 10 m scale (≈ 10 × 6.5 m), coverage-weighted, partial pixels
  included; TESSERA = native UTM, exactextract coverage-weighted. Same rule, different grid → sampling
  not identical (02_methods_facts.md M16 addendum).
- Discrepancy classes (03_comparison.md §4): no C/D/E between runs. Step 10 EE task status 0/28 COMPLETED
  (orig. 26/28), classed B; it affects only a log check, not the parquet (11:1124 disk glob).
- Ledger MISMATCH C21b, C21c, C25a: the draft contradicts the code and every rule text; none was flagged
  stale. The verifier labelled them "class E (draft-side)". Orchestrator note: classes A–E are for
  run-vs-run discrepancies; these are draft errors with full evidence, not unexplained results.
- Decision rule: under the coded reading (lower CI bounds) no model passes. Under the point-estimate
  reading (draft C21) TESSERA parcel d_raw and the TESSERA pixel primary pmean_V0 pass; AEF and all S2
  scores fail both (03_comparison.md §5).
- SZIF join: 3,044 records, 3,006 matched, 38 unmatched (2 leading zeros, 36 absent from LPIS). Only
  ID_DPB [redacted: parcel ID] is a claimed orchard mislabelled 0. This corrects 01_inventory.md E.8 (05_sanity_checks.md B).
- Blind recomputation: 16/16 within-district AUCs exact; d_raw for 5 orchards within 2.2e-16 (05_sanity_checks.md C).

## Incidents in Phase 2a (repaired, documented in 06_refactor_note.md C and E)
- `py_compile` overwrote `src/**/__pycache__/*.pyc` (Phase 1 evidence). The originals remain in
  <windows-sync-copy>/src/**/__pycache__.
- The first path_table.py truncated 6 original results/*/run_log.txt. Restored from _frozen; all 6464
  manifest files were re-verified OK.

## Phase 3c results (evidence: docs/audit/11_r2_vs_r2b.md, 09_primary_results.md, 10_methods_facts_v2.md)
- R2b vs R2: 90 identical, 32 different, 5 only in R2b (15 outputs). Differences: 12 outputs (main + east-of-18, D16),
  t04 COMPARE_aggregation.csv (AEF rows from 12), both A2_stability.csv (score label of 15 pseudo rows only, D18),
  12 run logs, lpis_filtered_national_with_szif.gpkg (gpkg_contents.last_change only). No unexplained difference.
- E1/E2 identical to R2 (AEF E1 0.5194952090099698, E2 0.01758204469436242; TESSERA E1 0.5813418003781085,
  E2 0.021479470648116727).
- 12 on common orchards (4,792 / 2,219): pmean_V0 2024 AUC 0.5403516391596693 -> 0.5398629760692876; AGG parcel_mean
  now equals 13 d_raw (0.5194063373567954). Flags changed: exc_V1 cond3_point True -> False; east-of-18 pmean_V0
  cond1_ci_low True -> False (lower bound 0.4995722406251282).
- Post hoc (D22, step 15): largest weight share E1 district 3705 0.24573012102703315, A1 district 3704
  0.8270268134079581; verifier's independent LODO (tools/verify/lodo_check.py) matches exactly.
- Orchestrator trace check: every number with >= 4 decimals in 09, 10, 11 found in run outputs / audit evidence,
  except values derived by commands stated in the text (1289/2219, max area 975.810852330719 m², a pandas
  parse difference -2.0816681711721685e-17, a file mtime).
- 10_methods_facts_v2.md: 14 draft statements wrong/obsolete (W1–W14); 3.8 diagnostics: baseline without 2021 done,
  label-noise bound partly (grid 0–0.3 vs draft 0.1–0.4), four not done.

## Post hoc P1/P2 (evidence: docs/audit/09_primary_results.md section 12, runs/R2b_20261027/results/16_posthoc_calibration/)
- POST HOC, not in the analysis plan; replaces no planned number. B = 2,000, seed 42. 86 gates |diff| 0 (P1 vs
  A1_event_time_profile / A1_positive_control; P2 points and two-stage CIs vs MAIN_auc_two_stage = E1's draws).
- P1 Inc overall: AEF 0.05807022926317462 [0.030649714892209197, 0.1100640015413133], TESSERA 0.048211757060255156
  [0.03297577356111265, 0.09492787498700324]; by class in 09 §12.1 (chmelnice 75/2,000 replicates undefined).
- P2: AEF b_fd -0.005477725532018018, Dev_fd 0.013920532583577727 [-0.03459435666832815, 0.06464313769932052],
  b_p -0.002813999709147319, Dev_p 0.027728763714512272 [-0.02145187411222564, 0.07343683650676305];
  TESSERA b_fd -0.02123305379158792, Dev_fd 0.03328647373438298 [-0.027800259554581777, 0.07944544936682776],
  b_p -0.012811252767140114, Dev_p 0.06233376961235815 [-0.009742689381859005, 0.11924547877241794] (P2_trend.csv).

## Phase 4a results (evidence: docs/audit/11_methods_facts_addendum.md, runs/R2b_20261027/results/17_methods_facts/)
- Descriptive only (D23-D25): no AUC, contrast, bootstrap, model fit or p-value; runs/R2b_20261027 unchanged except the 7
  new 17 files and ee_calls_17.log (sha256 of all 184 earlier files equal before / after).
- LPIS 2024-12-31, all → ≥ 1,000 m²: vinice 12,431 → 11,470, ovocný sad 5,191 → 4,800, chmelnice 2,453 → 2,448 (20,075 → 18,718;
  32554.193982437682 → 32462.155526737344 ha geometric). Gate: frame and geom_area_m2 of the gpkg reproduced (max |diff| 0.0).
- CHMI: qualifying-station counts equal interp_cv.csv (20/20); inter-station NN median TMI 2024 and event window
  11.655535405593692 km; parcel → nearest station (common) 7.878364951032653 km (recomputed = 06, max |diff| 0.0).
- Event window, common orchards, TMI minimum median: claimed −3.2 °C, unclaimed −2.4 °C (rounded in the release audit: disclosure control).
- EE: all 126 AEF tiles in the Czechia bbox (21 per year) are 1.0 / 2.1; the S2 parcel values were reduced on an EPSG:4326
  grid at 10 m scale (8.983152841195215e-05°, ≈ 6.4-6.6 × 9.99 m), 20 m bands by nearest neighbour; probe reproduces the
  2024 export of 3 orchards (max |diff| 1.7763568394002505e-15).
- No district boundary layer in data/raw (district names unavailable); no CHMI document defines the TMI 20:00 period;
  meta4.csv defines QUALITY codes 2 (Poor, do not use) and 4 (Missing); SVAZITOST unit UNVERIFIED.

## Open questions after 3c (user decision)
1. RESOLVED 2026-10-27: 15 reads its reference CSVs with `float_precision='round_trip'` (dbb3677); rerun into R2b changed
   only the 4 `pipeline_value` cells of lodo_summary.csv; all other 15 outputs byte-identical (RUN_REPORT addendum).
2. RESOLVED 2026-10-27 (code check, no re-render; 11_r2_vs_r2b.md §4): the east-of-18 scatter plots d_raw 2024 vs pmean_V0
   2024 of the east-filtered orchards; R2 vs R2b differ by 7 plotted non-common orchards west of 18 deg E, so identity is not
   implied by the code, only by overplotting (as for the main figure); observed sha256 identical in both runs.
3. UNVERIFIED items listed at the end of 10_methods_facts_v2.md: updated in 11_methods_facts_addendum.md section 4 (phase 4a).

## Phase 3b results (evidence: docs/audit/09_primary_results.md, 09_blind_v2_comparison.csv)
- Blind recomputation (tools/verify/blind_v2.py, written before reading 13/t05 outputs; 09 §1.1): points max |Δ|
  2.1e-15 (scores), ≤ 1.8e-16 (E1, E2, F10 quantities); own two-stage CIs within 0.004916241098384955 (E1/E2).
- Primary (two-stage 95 % CI): AEF E1 0.5194952090099698 [0.4690549345136519, 0.5767030264283335], E2 0.01758204469436242
  [-0.025539864439479466, 0.053099828647664646]; TESSERA E1 0.5813418003781085 [0.5250053420532047, 0.6251973697818519],
  E2 0.021479470648116727 [-0.03721600508507253, 0.07626121384555472].
- Orchestrator trace check: every number of ≥ 4 decimals in 09 found verbatim in R2/R1 outputs, the ledger or
  09_evidence/ (blind A1 logs copied from the session scratchpad); exception: one file mtime string.
- Deviations V1–V4 and process incidents: 09 deviations section.

## Open questions after 3b (user decision)
1. V1: AEF pixel level (12) uses all 4,800 orchards, plan §1 says common population vs §4.6 "unchanged v1 method".
2. 07_v2_changes.md expected effects that did not hold: F9a CV RMSE (all 20 rows smaller, C10b), F2b A1 lower
   bounds (moved up, C45a); correct the text?
3. A1 weight concentration (district 3704: 0.827027 of n1·n0 weight, primary): report next to the A1 CI?
4. 13's logged A1 rule text still says 2019–2024 (V2): update or keep verbatim with a note?
5. 08 omits M01–M20 (no R1/R2 values): acceptable?
6. src/**/__pycache__ directories exist (dated 14:50, before this phase): remove (needs approval to delete)?

## Open questions (user decision, before 2c; items 2–4 resolved by D12/D13, item 1 by D14)
1. D10: allow writing the evidence copy into _frozen/2026-10-23_evidence/ (or copy it yourself).
2. Dose-response (07, t02 D, 10 Step 4) and the A1 2024 stratum keep d_raw (within-year only): confirm.
3. S2 dose-response keeps its NOBS-only population: confirm.
4. R2 needs approval of the t02 Step 0b network read (and optionally the 00c EE read); see run_plan_R2.md §4.
(Resolved by D6-D11 on 2026-10-23: rule readings, 2019 in the positive control, v2 fix list, ledger label.)
