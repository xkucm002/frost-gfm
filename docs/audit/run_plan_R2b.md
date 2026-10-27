# Run plan — R2b (v2 code after the 3c cleanup; the manuscript numbers come from this run)

**Not run yet.** Written 2026-10-27 for phase 3c (`docs/prompts/05_cleanup_R2b.md`) as a copy of
`run_plan_R2.md` (R2 = `runs/R2_20261023/`, HEAD 0a97ec9). Differences to R2, and nothing else:
- code: D16 ad466d3 (12 on the common orchards), D18 2f4fd8d (A1 rule text, A2 pseudo-row label; text
  only), post-hoc step 15 744dc41 (D22), CLAUDE.md e07a392, 07_v2_changes.md 80a8eb7 (docs only);
- RUN_ID `R2b_<YYYYMMDD>`; new step 18 (`src/15_district_influence.py`, after t05, post hoc);
- P0.5 also runs `tools/verify/test_15_district_influence.py`;
- F.8: list of files that differ from R2 (expected: `results/12_aggregation_test/**`, t04
  `COMPARE_aggregation.csv`, the `score` column of both `A2_stability.csv` pseudo rows, run logs, new 15 outputs).
The external calls are the same as R2 (D13: t02 Step 0b network read, 00c EE read) and stay approved for R2b
(05_cleanup_R2b.md constraints).

- Code: git HEAD at run start, containing the v2 fixes (27c03e1 … ab5f02c), the change report 29c16fa
  and the analysis plan 4ddfbe1 (`docs/audit/v2_analysis_plan.md`, fixed before R2), v2-F10 9b5a2bf and
  amendment A a12c6d1. `git status --short src config.py` must be empty.
- What R2 computes and how it is read: `docs/audit/v2_analysis_plan.md`. Changes: `07_v2_changes.md`.
- Every step whose code or input changed in v2 runs. Steps whose code is unchanged (apart from comments)
  and whose inputs are unchanged are staged from R1 (`runs/R1_20261023/`, byte-identical to the
  originals per 03_comparison.md).

## 0. Environment

| Variable | Value | Note |
|---|---|---|
| `RUN_ID` | `R2b_<YYYYMMDD>` (date of the run start, e.g. `R2b_20261027`) | below written `R2b_<date>` |
| `FROST_OUT` | `runs/R2b_<date>` | relative to FROST_ROOT (config.py) |
| `FROST_ROOT` | unset | repo root: code + `data/raw` |
| `PYTHONPYCACHEPREFIX` | `/tmp/frost-gfm-pycache` | CLAUDE.md hard rule; also `PYTHONDONTWRITEBYTECODE=1` and `python -B` |
| `MPLBACKEND` | `Agg` | |
| `PYTHONHASHSEED` | unset (recorded) | as R1 |

Every command runs from the repo root as `.venv/bin/python -B …` with `set -o pipefail` and
`| tee runs/R2b_<date>/logs/<step>.log`. Versions (python, earthengine-api, geotessera, numpy, pandas,
geopandas, scikit-learn, statsmodels, exactextract) and the git hash go to `RUN_MANIFEST.md`.

## 1. Pre-flight (P0) — no writes outside the run directory

| ID | Action | Pass condition |
|---|---|---|
| P0.0 | D14: `test -f _frozen/2026-10-23_evidence/MANIFEST.sha256` → RUN_MANIFEST.md (report only; never write into that folder) | recorded (exists / missing); not a stop condition |
| P0.1 | `git rev-parse HEAD`; `git status --short` → RUN_MANIFEST.md | HEAD contains 4ddfbe1, 9b5a2bf, a12c6d1, ad466d3, 2f4fd8d and 744dc41; `src/`, `config.py` clean; no `src/**/__pycache__` (D21) |
| P0.2 | package versions → RUN_MANIFEST.md | recorded |
| P0.3 | path check: `FROST_OUT=runs/R2b_<date> .venv/bin/python -B -c "import config; print(config.FROST_OUT, config.PROCESSED_DIR, config.RESULTS_DIR, config.RAW_DIR)"` | outputs under the run dir; RAW_DIR = repo `data/raw` |
| P0.4 | sha256 of every input read in place (LPIS shapefile ×6, SZIF csv, `gee_exports` ×60, `s2_exports` ×60, `chmi/**`) vs `docs/audit/00_manifest_original.csv` | all equal; else stop |
| P0.5 | all v2 unit checks: `tools/verify/test_v2_F{0,1,2,3,4,6,7,8,10}.py`, `test_v2_F9.py --scratch <scratchpad>`, `test_v2_F5.py`, `test_15_district_influence.py` | every `RESULT: PASS`; else stop |
| P0.6 | `touch runs/R2b_<date>/.run_start_marker` | for F.1 |

## 2. Staged inputs (copied with `cp --preserve=timestamps`; sha256 recorded in `staged_inputs.csv`)

| ID | Source | Destination (under runs/R2b_<date>/) | Files | Why staged |
|---|---|---|---|---|
| S1 | `_frozen/2026-10-23/data/processed/lpis_filtered_national.gpkg` | `data/processed/lpis_filtered_national.gpkg` | 1 | 01 not rerun (always calls EE) |
| S2 | `runs/R1_20261023/data/raw/tessera/v1.1_dclimate/tessera_{2019..2024}.parquet` | same relative path | 6 | t01 changed only in log handling (F0); merge output byte-identical to the original (manifest). Needed **before 04** (v2-F3) |
| S3 | `runs/R1_20261023/data/processed/tessera/tessera_pixel_distances.parquet` | same relative path | 1 | t03 changed only in a docstring (F9f); its input `excluded_parcels.csv` keeps the same 85 parcels (test_v2_F3 Part B). Check after step 8 that R2's `excluded_parcels.csv` has the same ID set, else stop and rerun `t03 --merge-only` with staged pixel parts |
| S4 | `runs/R1_20261023/data/processed/agg/aef_pixel_distances.parquet`, `runs/R1_20261023/results/11_aef_pixel_distances/zero_pixel_parcels.csv` | same relative paths | 2 | 11 changed only in a comment (F9f); `--parse` would call EE (getTaskStatus) |

sha256 of S2–S4 must equal R1's `manifest.csv` (and, for S2, `docs/audit/00_manifest_original.csv`).

## 3. Steps

Mode: RUN; REUSE = staged (§2); SKIP. "Fix" = v2 change that affects the step.

| # | Step | Fix | Mode | Command | Inputs (R = data/raw in place, O = run dir) | Outputs (under runs/R2b_<date>/) | Expected runtime | Max wait |
|---|---|---|---|---|---|---|---|---|
| 1 | 02b SZIF labels | F6 | RUN | `.venv/bin/python -B src/02b_join_szif_ground_truth.py` | R shapefile, R SZIF csv, O gpkg | `data/processed/szif_ground_truth_by_dpb.csv`, `…_with_szif.gpkg` | 3–10 min | 30 min |
| 2 | 04 AEF scores, common population | F0 F6 F3 F1 F8 | RUN | `.venv/bin/python -B src/04_validate_szif.py` | R gee_exports, O SZ, O S2 parquets | `results/04_validate_szif/*` (parcel_scores.csv with `in_common`, `m_d_*`, `d_event_m`, `z_m`, `d_excess_m`, F10 `fd_*`, `plc_*`, `x21_*`), `data/processed/common_population.csv`, `common_eligible_districts.csv` | 2–5 min | 20 min |
| 3 | 05 robustness | F3 F8 | RUN | `.venv/bin/python -B src/05_robustness.py` | R gee_exports, O 04 outputs | `results/05_robustness/*` | 1–5 min | 20 min |
| 4 | 06 CHMI frost dose | F9a F9b | RUN | `.venv/bin/python -B src/06_chmi_frost_dose.py --step4` | R chmi/**, O gpkg | `data/processed/{chmi_daily_2019_2024.parquet, frost_dose_parcels.csv}`, `results/06_chmi/*` | 10–30 min | 60 min |
| 5 | 07 dose-response | F0 F3 | RUN | `.venv/bin/python -B src/07_dose_response.py` | O PS, O FD | `results/07_dose_response/*` | 2–10 min | 30 min |
| 6 | 10 S2 scores | F0 F3 F1 | RUN | `.venv/bin/python -B src/10_s2_validate.py` | R s2_exports, O SZ, O PS, O FD | `results/10_s2/*` (s2_parcel_scores.csv with `{score}_event{Y}`, `{score}_eventm`, `in_common`) | 2–10 min | 30 min |
| 7 | 14 descriptives | F9c | RUN | `.venv/bin/python -B src/14_descriptives.py` | O PS, O FD | `results/14_descriptives/*` | < 1 min | 10 min |
| 8 | t02 TESSERA scores | F0 F3 F1 F8 | RUN (network read, §4) | `.venv/bin/python -B src/tessera/t02_validate.py` | O S2 parquets, O PS, O FD, O `S2_auc.csv`, O gpkg; HTTP Step 0b | `results/tessera/t02_validate/*` (tessera_parcel_scores.csv with F10 `fd_*_cosine`, `plc_*_cosine`, `x21_*_cosine`) | 5–20 min | 45 min |
| 9 | t03 pixel merge | (docstring) | REUSE (S3) | — | — | — | — | — |
| 10 | 11 --parse | (comment) | REUSE (S4) | — | — | — | — | — |
| 11 | t04 TESSERA aggregation | F4 (+ new t02 outputs) | RUN | `.venv/bin/python -B src/tessera/t04_aggregation_test.py` | O S3, O t02 outputs, O PS, O gpkg | `results/tessera/t04_aggregation_test/*` | 1–10 min | 30 min |
| 12 | 12 AEF aggregation | F3 F4 D16 | RUN | `.venv/bin/python -B src/12_aggregation_test.py` | O S4, O PS, O gpkg, O `R2_stratified_auc.csv` | `results/12_aggregation_test/*` (D16: common orchards, 4,792; log line "Eligible districts on the common orchards = common_eligible_districts.csv (19): True") | 1–5 min | 20 min |
| 13 | 12 sensitivity east of 18° E | F5 D16 | RUN | `.venv/bin/python -B src/12_aggregation_test.py --exclude-east-of-18` | as 12 | `results/12_aggregation_test/sens_excl_east18/*` | 1–5 min | 20 min |
| 14 | t04 compare | F4 | RUN | `.venv/bin/python -B src/tessera/t04_aggregation_test.py --compare-only` | O 12 + t04 `AGG_verdict.csv` | `results/tessera/t04_aggregation_test/COMPARE_aggregation.csv` | < 1 min | 10 min |
| 15 | 13 AEF + S2 main, A2, A1 | F3 F1 F2 F4 F7 | RUN | `.venv/bin/python -B src/13_controls_ci.py` | R shapefile, O gpkg, O PS, O R2, O 10 outputs, O S4, O common_*.csv | `data/processed/lpis_dates.csv`, `results/13_controls_ci/{MAIN_auc_two_stage, MAIN_contrast, MAIN_decision_rule, MAIN_s2_paired, MAIN_label_noise_bound, A2_stability, A1_positive_control, A1_event_time_profile}.csv`, figure; F10 rows (amendment A): MAIN_auc_two_stage `kind` `fd_* (F10a)`, `placebo_* (F10b)`, `excl_2021_* (F10c)` (23 AEF rows); MAIN_contrast `contrast_type` `fd (F10a)`, `placebo_2023 (F10b)`, `D_placebo (F10b)`, `excl_2021 (F10c)`; MAIN_label_noise_bound 32 rows | 10–40 min (v1: 72 s; v2 has more two-stage calls and the cluster bootstrap) | 90 min |
| 16 | t05 TESSERA main, A2, A1 | F3 F1 F2 F4 F7 | RUN | `.venv/bin/python -B src/tessera/t05_controls_ci.py` | O lpis_dates.csv, O gpkg, O t02 outputs, O S3, O 13 profile, O 10 `s2_parcel_scores.csv` / `S2_auc.csv`, O common_*.csv | `results/tessera/t05_controls_ci/*` incl. `MAIN_s2_paired.csv`, `MAIN_label_noise_bound.csv` (32 rows); F10 rows as in 15 for TESSERA cosine (23 AUC + 4 contrast rows) | 10–40 min | 90 min |
| 17 | 00c AEF versions | F9d | RUN (approved, D13) | `.venv/bin/python -B src/00c_check_dataset_version.py` | EE read | `results/00c/aef_versions.csv` | < 2 min | 10 min |
| 18 | 15 district influence (**post hoc**, D22) | — | RUN | `.venv/bin/python -B src/15_district_influence.py` | O PS, O t02 `tessera_parcel_scores.csv`, O common_*.csv, O lpis_dates.csv, O gpkg, O 13/t05 `MAIN_auc_two_stage.csv`, `MAIN_contrast.csv`, `A1_positive_control.csv` | `results/15_district_influence/{district_weights,lodo,lodo_summary,equal_weights}.csv`, `run_log.txt` (gate lines: recomputed = pipeline, \|diff\| < 1e-12) | < 1 min | 10 min |

Order constraints: S2 before 2; 2 before 3, 5, 6, 7, 8, 12, 15; 4 before 5, 6, 7, 8; 6 before 8, 15, 16;
8 before 11, 16; 11 and 12 before 14; 15 before 16; 16 before 18. Total expected 1–3 h; steps over 10 min run in the
background. Any failed hard check, assertion (e.g. eligible districts ≠ common file) or exit ≠ 0 → stop
and report; no workaround.

## 4. External calls (approved for R2 by the user, D13, 2026-10-23; same calls for R2b, 05_cleanup_R2b.md)

- **Network (step 8):** t02 Step 0b re-reads the flagged TESSERA tile-years from
  `https://data.source.coop/tessera/tessera/zarr/v1.1-dclimate` (read-only, in memory). Log the store URL and
  the tile-years to `runs/R2b_<date>/network_calls.log`.
- **EE (step 17, approved D13):** `ee.Initialize(project=[redacted: GEE project])` + six `getInfo()`; log to
  `runs/R2b_<date>/ee_calls.log`. No export, no asset, no Drive write.
No other EE or network call is allowed.

## 5. Final checks (F)

| ID | Check | Pass condition |
|---|---|---|
| F.1 | `find results data/processed outputs data/raw _frozen -newer runs/R2b_<date>/.run_start_marker -print` | no output |
| F.2 | re-hash P0.4 inputs; re-hash S1–S4 | unchanged |
| F.3 | invariances vs R1 (cosine scores are unchanged by v2): `loo_d_{Y}` and `d_raw` of `parcel_scores.csv` equal R1 for all 18,718 parcels; TESSERA `loo_d_{Y}_cosine`, `d_raw_cosine` equal R1 on the common parcels; `frost_dose_parcels.csv` equal R1 (F9a changes only the CV) | max \|Δ\| < 1e-12 |
| F.4 | populations: `common_population.csv` 18,633 parcels / 4,792 orchards in common; claimed orchards in SZ = 2,222 before the common filter; the same eligible-district set in 04 (file), 05 R2, t02, 13 and t05 logs | equal |
| F.5 | `excluded_parcels.csv` (R2) ID set = R1 | equal (else S3 invalid, see §2) |
| F.6 | `manifest.csv` (path, size, sha256) and `RUN_REPORT.md` | written |
| F.7 (info) | F10 rows present: 13 and t05 MAIN_contrast have the four F10 `contrast_type` values; both MAIN_label_noise_bound.csv have 32 rows | present (missing → stop) |
| F.8 (info) | `cmp` of every file under `runs/R2b_<date>/{data/processed,results,outputs}` against `runs/R2_20261023/` (same relative path); list identical / different / only-in-one in RUN_REPORT.md | listed (the verifier explains every difference) |
| F.9 | 15 outputs: every row has `post_hoc = post hoc`; 4 gate lines per model in `results/15_district_influence/run_log.txt` | present |

## 6. Not run in R2

| Step | Reason | Instead |
|---|---|---|
| 01 LPIS + AEF export | always calls EE; F5 passed, so no re-export | S1 gpkg; `data/raw/gee_exports` |
| 09 S2 export, 11 smoke/export/retry, CHMU_export | EE/HTTP writes or downloads; code unchanged | inputs in `data/raw` |
| t01 / t03 extraction loops and merges | network; code unchanged apart from F0/comments | S2, S3 |
| 11 --parse | EE getTaskStatus; code unchanged apart from a comment | S4 |
| 00, 00b, 02a, t00 | diagnostics | SKIP |
