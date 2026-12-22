# Do annual geospatial foundation-model embeddings detect false-spring frost damage in orchards? A national parcel-level benchmark in Czechia

**Status:** v1.0.0 · code and derived data for a manuscript in preparation for submission to *Science of Remote Sensing* · **Code:** [github.com/xkucm002/frost-gfm](https://github.com/xkucm002/frost-gfm) · **Archive:** [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25529187.svg)](https://doi.org/10.5281/zenodo.25529187)

Code, analysis plan, audit reports and anonymised derived tables for the article of the same title
(Martin Kučera, ORCID [0009-0007-3423-4293](https://orcid.org/0009-0007-3423-4293); Ondřej Lhotka, ORCID
[0000-0001-5129-1272](https://orcid.org/0000-0001-5129-1272)).

## Summary

In April 2024, frosts after Czechia's warmest February and March since 1961 prompted national aid to
fruit growers. We tested whether annual embeddings of two geospatial foundation models, AlphaEarth
Foundations (AEF) and TESSERA, detect this false-spring frost in 4,792 orchards. The reference was paid
aid claims, which indicate damage above 50% as estimated by the paying agency. Within districts, we
compared the cosine distance of the 2024 embedding from the 2019–2023 baseline with matched
pseudo-events in each baseline year. The event-specific excess was about two percentage points for both
products, with 95% intervals including zero and no support from the temporal controls. Sentinel-2 indices
did not separate claimed from unclaimed orchards either. As a positive control, the pipeline detected
recorded land-use change. Annual embeddings showed no event-specific frost signal in orchards.

## Pipeline and manuscript sections

The boxes of the workflow in Fig. 2a of the manuscript (section numbers in brackets) and the code that
implements them. The execution order, inputs and outputs of every step are in
[docs/PIPELINE.md](docs/PIPELINE.md).

| Fig. 2a box (section) | Code |
|---|---|
| LPIS 2024 parcels (2.2) | `src/01_lpis_national_to_ee.py` (selection of the parcels, AEF export); `src/common/population.py` (common AEF/TESSERA population, written by step 04) |
| SZIF claims (2.3) | `src/02b_join_szif_ground_truth.py` |
| AEF and TESSERA 2019–2024 (2.4) | `src/01_lpis_national_to_ee.py` (AEF parcel means, Earth Engine export), `src/00c_check_dataset_version.py` (AEF versions); `src/tessera/t01_extract.py` (TESSERA) |
| Sentinel-2 NDVI and CIre (2.5) | `src/09_s2_export.py` (Earth Engine export), `src/10_s2_validate.py` |
| CHMI stations → GDD and frost doses (2.6) | `src/CHMU_export.py` (download), `src/06_chmi_frost_dose.py` |
| Parcel embeddings and change scores (3.2) | `src/04_validate_szif.py` (AEF), `src/tessera/t02_validate.py` (TESSERA), `src/common/embed_eval.py` |
| E1, within-district AUC (3.3) | `src/13_controls_ci.py` (AEF, Sentinel-2), `src/tessera/t05_controls_ci.py` (TESSERA), `src/common/controls.py` |
| E2 and temporal controls (3.4) | as for E1 (`MAIN_contrast.csv`, `MAIN_label_noise_bound.csv`) |
| Sentinel-2 comparison and dose–response models (3.5) | `src/10_s2_validate.py`, `src/07_dose_response.py`, `src/13_controls_ci.py` / `src/tessera/t05_controls_ci.py` (`MAIN_s2_paired.csv`), `src/tessera/t02_validate.py` (`T_dose_response.csv`) |
| Per-pixel distances and aggregation (3.6) | `src/11_aef_pixel_distances.py`, `src/12_aggregation_test.py`; `src/tessera/t03_pixel_distances.py`, `src/tessera/t04_aggregation_test.py`; `src/common/agg_eval.py` |
| Positive control (3.7) | `src/13_controls_ci.py`, `src/tessera/t05_controls_ci.py` (`A1_*.csv`) |
| Post hoc diagnostics (4.7) | `src/15_district_influence.py`, `src/16_posthoc_calibration.py` |
| Descriptive facts for the Methods | `src/14_descriptives.py`, `src/17_methods_facts.py` |

`src/05_robustness.py` writes robustness checks (B4 baseline variant, stratified AUC) that later steps
read; `src/00*.py` and `src/02a_*.py` are diagnostics. Steps 03 and 08 do not exist.

## Repository structure

```
config.py              paths and parameters (FROST_ROOT, FROST_OUT, FROST_GEE_PROJECT from the environment)
src/                   numbered pipeline steps; src/common/ shared code; src/tessera/ TESSERA steps;
                       src/figures/ manuscript figures (make_all.py)
tools/verify/          verification code: unit tests, run comparisons, blind re-implementation, probes
tools/manuscript/      scripts behind manuscript tables and statements that no pipeline step writes
tools/release/         release checks: check_public.py (disclosure check), build_derived.py (data/derived)
data/derived/          anonymised aggregated tables of the final run R2b and of tools/manuscript
figures/               manuscript figures (PDF, PNG; Fig. 2 also SVG), their data tables and check files
docs/PIPELINE.md       pipeline map: execution order, lineage, runtimes
docs/DATA_DICTIONARY.md  files and columns of data/derived, LPIS attributes, disclosure control
docs/audit/            analysis plan, audit reports, run plans, status, redaction list
docs/prompts/          prompts of the audit phases (AI-assisted workflow)
CLAUDE.md, .claude/, .cursorrules   instructions for the AI coding assistants used in the audit
requirements-lock.txt  exact package versions (Python 3.14.4)
```

File names of two figures keep their build numbering: `figures/fig03_workflow.*` is Fig. 2 and
`figures/fig02_gdd_frost_dose.*` is Fig. 3 of the manuscript.

## Data sources

| Data | Provider; access | Used by |
|---|---|---|
| LPIS land parcels (DPB), state of 31 December 2024 | Ministry of Agriculture of the Czech Republic (MZe); public export ([eAGRI / MZe](https://mze.gov.cz/public/portal/mze/farmar/LPIS/uzivatelske-prirucky/prirucky-pro-verejny-lpis/export-dat-lpis)) | 01, 02b, 13, 17 |
| SZIF paid claims "Spring frosts 2024" (Jarní mrazy 2024) | State Agricultural Intervention Fund (SZIF), on request; **not included** | 02b |
| AEF annual embeddings, `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` | Google / Google DeepMind; Google Earth Engine | 01, 00c, 11 |
| TESSERA v1.1 embeddings (variant dclimate) | University of Cambridge; geotessera 0.11.0 | t00–t03 |
| Sentinel-2 `COPERNICUS/S2_SR_HARMONIZED` with Cloud Score+ `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED` | Copernicus (ESA); Google Earth Engine | 09 |
| Daily station data (TMI, TPM, T) | Czech Hydrometeorological Institute (CHMI), [opendata.chmi.cz](https://opendata.chmi.cz) | CHMU_export, 06 |
| District and state boundaries (Fig. 1 only) | RÚIAN, ČÚZK | src/figures |

Licences and attribution of these data: [LICENSE-DATA](LICENSE-DATA).

### What is not included

> The parcel-level SZIF claim records were provided by SZIF on request and cannot be shared, because
> together with the public LPIS they allow the claims to be linked to individual land users.

For the same reason the repository does not contain the parcel-level tables of the pipeline (scores,
labels and doses per parcel), the archived runs (`runs/`), the original outputs (`_frozen/`), the raw
downloads (`data/raw/`: LPIS, CHMI, Earth Engine exports, TESSERA extracts) or manuscript drafts.

The published tables in `data/derived/` are aggregates. Order statistics (medians, quantiles, IQR) of
groups defined by claim status are rounded to the precision printed in the manuscript (one decimal fewer
where the rounding interval still held 1–4 parcels), and the claimed and unclaimed orchard counts (and the
claimed share) of a district are given only where it has at least 5 claimed and at least 5 unclaimed
orchards; otherwise, 0 included, they are left empty. Every changed cell is listed in
[data/derived/CHANGES.csv](data/derived/CHANGES.csv); the rules are in
[docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md). Parcel identifiers and claim-related details were
removed from the audit reports and logs; [docs/audit/REDACTIONS.md](docs/audit/REDACTIONS.md) lists the
files, lines and reasons.

## Reproduction

Environment (Linux / WSL2, Python 3.14.4):

```bash
git clone https://github.com/xkucm002/frost-gfm.git
cd frost-gfm
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
export PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache   # keep caches out of src/
```

**From the public repository alone** the following runs:

- the unit tests on synthetic data (all print `RESULT: PASS`):
  ```bash
  for t in test_15_district_influence test_16 test_17 test_v2_F0 test_v2_F1 test_v2_F2 test_v2_F4 test_v2_F8 test_v2_F10; do
      .venv/bin/python -B tools/verify/$t.py; done
  .venv/bin/python -B tools/verify/test_v2_F9.py --scratch /tmp/f9_scratch
  ```
- the integrity check of the published tables: `cd data/derived && sha256sum -c SHA256SUMS`.

No script reads `data/derived/`; the tables are provided for inspection and re-use.

**The full pipeline** needs the SZIF claim file (`data/raw/szif_jarni_mrazy_2024.csv`, not shared), the
LPIS shapefile (`data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.*`), a Google Earth Engine project
(`export FROST_GEE_PROJECT=<project>`; steps 01, 09 and 11 export to Google Drive, and the CSV files are
downloaded by hand into `data/raw/gee_exports/`, `data/raw/s2_exports/` and `data/raw/gee_exports_pixel/`),
network access for geotessera and the CHMI download. Outputs go below `FROST_OUT` (default: the
repository root). The steps, their command lines, dependencies and manual downloads are listed in
[docs/PIPELINE.md](docs/PIPELINE.md). An order that satisfies the dependencies: 01 (and download), 00c,
02b, CHMU_export, 06 `--step4`, 09 (and download), t01 and t01 `--merge-only`, 04, 05, 07, 10, 14, t02,
t03, 11 (`--export`, download, `--parse`), t04, 12, 12 `--exclude-east-of-18`, t04 `--compare-only`, 13,
t05, 15, 16, 17. Each step is run from the repository root, for example
`FROST_OUT=runs/<RUN_ID> .venv/bin/python -B src/04_validate_szif.py`.

The final run R2b, like the first run with the final code R2, executed 02b, 04, 05, 06 `--step4`, 07, 10,
14, t02, t04, 12, 12 `--exclude-east-of-18`, t04 `--compare-only`, 13, t05, 00c and (R2b only) 15;
steps 16 and 17 were run into the R2b folder afterwards. The LPIS selection (01), the merged TESSERA
tables (t01), the TESSERA pixel distances (t03) and the parsed AEF pixel distances (11) were reused from
the re-execution R1, because their code had not changed ([docs/audit/run_plan_R2.md](docs/audit/run_plan_R2.md)).
Commands and timings of R2: [data/derived/R2_20261023/steps.csv](data/derived/R2_20261023/steps.csv);
files and checksums of R2b: [data/derived/R2b_20261027/manifest.csv](data/derived/R2b_20261027/manifest.csv)
(three files changed after the manifest was written: [data/derived/MANIFEST_ADDENDUM.md](data/derived/MANIFEST_ADDENDUM.md)).

**Figures and manuscript scripts** read the archived final run `runs/R2b_20261027/`, which contains the
claim labels and is not published: `.venv/bin/python -B src/figures/make_all.py` (all figures, with 74
input and value checks, see [figures/README_figures.md](figures/README_figures.md)) and the scripts in
[tools/manuscript/](tools/manuscript/README.md).

## Manuscript items and their sources

Paths of result tables are relative to `data/derived/R2b_20261027/results/`; `manuscript/` means
`data/derived/manuscript/`. Figures: inputs, checks and captions in
[figures/README_figures.md](figures/README_figures.md).

| Item | Script | Source table (rows; columns) |
|---|---|---|
| Fig. 1 | `src/figures/fig01_study_area.py` | plotted values: `data/derived/figures/fig01a_parcels_data.csv` (panel a: centroids of the common-population parcels by class and CHMI stations; no claim information) and `data/derived/figures/fig01b_districts_data.csv` (panel b: `n_orchards`, `n_claimed`, `n_unclaimed`, `share`, `eligible` per district; `n_claimed`, `n_unclaimed` and `share` empty in the 27 districts with fewer than 5 claimed or fewer than 5 unclaimed orchards); inputs: common population (not published), `R2b_20261027/data/processed/common_eligible_districts.csv`, CHMI station positions and `06_chmi/interp_cv.csv`, RÚIAN boundaries |
| Fig. 2 | `src/figures/fig03_workflow.py` | schematic; text in `figures/fig03_workflow_data.csv` |
| Fig. 3 | `src/figures/fig02_gdd_frost_dose.py` | per-parcel doses (not published); gate and values: `17_methods_facts/season_by_year_class.csv`; `figures/fig02_gdd_frost_dose_data.csv` |
| Fig. 4 | `src/figures/fig04_auc_by_year.py` | `13_controls_ci/MAIN_auc_two_stage.csv`, `tessera/t05_controls_ci/MAIN_auc_two_stage.csv`; V0 pixel mean: `12_aggregation_test/AGG_auc.csv`, `tessera/t04_aggregation_test/AGG_auc.csv` |
| Fig. 5, Fig. S8 | `src/figures/fig05_sentinel2_vs_embeddings.py` | `13_controls_ci/MAIN_s2_paired.csv`, `tessera/t05_controls_ci/MAIN_s2_paired.csv`; check: `tools/verify/verify_fig5_s8.py` |
| Fig. 6 | `src/figures/fig06_change_by_class.py` | parcel tables (not published); gate: `04_validate_szif/descriptive_by_class.csv`, `tessera/t02_validate/T_year_level.csv`; `figures/fig06_change_by_class_data.csv` |
| Fig. 7 | `src/figures/fig07_positive_control.py` | `13_controls_ci/A1_event_time_profile.csv`, `tessera/t05_controls_ci/A1_event_time_profile.csv`, `15_district_influence/district_weights.csv` |
| Table 1 | none | AEF versions: `00c/aef_versions.csv` (`DATASET_VERSION`, `MODEL_VERSION`); qualifying stations: `06_chmi/interp_cv.csv` (`n_qualifying_stations`); parcel size threshold and resolutions: [docs/audit/10_methods_facts_v2.md](docs/audit/10_methods_facts_v2.md) |
| Table 2 | `tools/manuscript/check_results.py` | `manuscript/table2_exposure.csv` (from `manuscript/descriptives/b_event_window_exposure.csv`; same values in `17_methods_facts/event_by_class_claim.csv`) |
| Table 3 | none | see the next table |
| Table S1.1 | none (algebra) | numerical check: `tools/manuscript/appA_check.py` → `manuscript/appA_check.txt` |
| Table S2.1 | `tools/manuscript/appB_rerun.py` | `manuscript/appB_summary.csv` (per simulation: `appB_per_sim.csv`) |
| Table S3.1 | none | [docs/audit/v2_analysis_plan.md](docs/audit/v2_analysis_plan.md) and its version history, audit reports in `docs/audit/` |
| Tables S4.1–S4.3 | `tools/manuscript/appD_tables.py` | `manuscript/appD_long.csv` (`lr`; `b`, `b_se`; `i`, `i_se`) from `07_dose_response/D1_*.csv`, `10_s2/S2_dose_response.csv`, `tessera/t02_validate/T_dose_response.csv` |
| Table S5.1 | none | LPIS rows: `17_methods_facts/lpis_class_totals.csv` and [docs/audit/11_methods_facts_addendum.md](docs/audit/11_methods_facts_addendum.md) (lines 35–41); claim linkage rows: [docs/audit/10_methods_facts_v2.md](docs/audit/10_methods_facts_v2.md) (lines 76–84); land-use change row: `13_controls_ci/A2_stability.csv` (`n`, `n_damaged` of `parcel_set` = all minus excl_culture_change); area ratio: `14_descriptives/C05_declared_area_ratio.csv` |
| Table S6.1 | none | `12_aggregation_test/` and `tessera/t04_aggregation_test/`: "Paired increase over the parcel mean, 2024": `AGG_diff_vs_parcel_mean.csv` (`score` = pmean_V0, `kind` = raw; `diff`, `ci_low_two_stage`, `ci_high_two_stage`); "Increase over the parcel mean, range over years": `AGG_auc.csv` (`auc` of pmean_V0 minus parcel_mean, `kind` = raw, 2019–2024; in 2024 parcel_mean is `d_raw`, the distance to the same five-year centroid as pmean_V0); other rows: `AGG_auc.csv` (AUC), `AGG_contrast.csv` (contrasts), `tau.txt` (τ); east of 18° E: `12_aggregation_test/sens_excl_east18/`. Fig. 4 (`figures/fig04_auc_by_year_data.csv`) plots m̄ (`d_event_m`) as the 2024 parcel mean, so its 2024 V0 minus parcel-mean difference for TESSERA is 0.014 (range 0.014–0.033), not the 0.015 of this table |
| Table S7.1 | none | `13_controls_ci/MAIN_auc_two_stage.csv`, `tessera/t05_controls_ci/MAIN_auc_two_stage.csv` (`kind` = event, `year` 2024; scores `d_event_m`, `d_raw`, `d_mahal`; TESSERA Euclidean: `metric` = euclidean); pooled AUCs in the text: `04_validate_szif/A_auc.csv`, `tessera/t02_validate/T_auc.csv` (`auc_pooled`) |
| S9 (text) | none | station counts: `06_chmi/interp_cv.csv`, `17_methods_facts/station_network.csv`; files per element and the Earth Engine grid: [docs/audit/11_methods_facts_addendum.md](docs/audit/11_methods_facts_addendum.md), [docs/audit/10_methods_facts_v2.md](docs/audit/10_methods_facts_v2.md) |
| Table S10.1 | none | positive control: `13_controls_ci/A1_positive_control.csv`, `A1_event_time_profile.csv` and the t05 equivalents; district influence: `15_district_influence/lodo_summary.csv`, `equal_weights.csv`; increment: `16_posthoc_calibration/P1_increment.csv`; trend: `16_posthoc_calibration/P2_trend.csv`; class weights in the text: `tools/manuscript/calc_1a_a1_class_weights.py` → `manuscript/1a_weight_by_class.csv` |

Table 3 (AEF from `13_controls_ci/`, TESSERA from `tessera/t05_controls_ci/`; TESSERA rows with
`metric` = cosine; intervals from the `*_two_stage` columns):

| Table 3 rows | File | Rows | Columns |
|---|---|---|---|
| E1: AUC of m̄, 2024 | `MAIN_auc_two_stage.csv` | `score` = d_event_m, `kind` = event, `year` = 2024 | `auc`, `ci_low_two_stage`, `ci_high_two_stage` |
| AUC of p_Y, 2019–2023 (range) | `MAIN_auc_two_stage.csv` | `kind` = pseudo, `score` = loo_d_Y (TESSERA loo_d_Y_cosine) | `auc` (min–max) |
| E2, Contrast_fd, Contrast_placebo, D_placebo | `MAIN_contrast.csv` | `contrast_type` = matched (v2-F1, E2) / fd (F10a) / placebo_2023 (F10b) / D_placebo (F10b) | `contrast`, `ci_low_two_stage`, `ci_high_two_stage` |
| Upper bounds under label errors | `MAIN_label_noise_bound.csv` | `quantity` = E2 Contrast_m / Contrast_fd, `a` = `b` = 0.1 / 0.3 | `U_adjusted` |
| Baseline without 2021 | `MAIN_auc_two_stage.csv`; `MAIN_contrast.csv` | `kind` = excl_2021_event (F10c); `contrast_type` = excl_2021 (F10c) | `auc`; `contrast` (with CIs) |
| Without land-use changes since 2019 | `A2_stability.csv` | `parcel_set` = excl_culture_change; E1: `kind` = event; E2: `kind` = summary | `auc`; `contrast` (with CIs) |
| Pooled AUC of m̄, 2024 | AEF `04_validate_szif/A_auc.csv`; TESSERA `tessera/t02_validate/T_auc.csv` | `subset` = all, `score` = d_event_m; `score` = d_event_m, `metric` = cosine | `auc`, `ci_low`, `ci_high`; `auc_pooled`, `ci_low_pooled`, `ci_high_pooled` |

## Verification

The code was written iteratively with AI coding assistants and audited before the manuscript numbers
were taken (manuscript Section 3.8 and Supplementary S3). Audit reports, in `docs/audit/`:

| Report | Content |
|---|---|
| `00_environment.md`, `00_manifest_original.csv` | environment and checksums of the original outputs |
| `01_inventory.md`, `02_methods_facts.md` | static audit: script inventory, lineage, method facts with `path:line` evidence |
| `03_comparison.md`, `04_claims_ledger.csv`, `05_sanity_checks.md` | re-execution R1 against the original outputs; claims ledger; sanity checks |
| `06_refactor_note.md`, `07_v2_changes.md` | path refactor; the v2 fixes (one commit each) |
| `08_r1_vs_r2.csv`, `09_primary_results.md`, `09_blind_v2_*.csv` | first run with the final code (R2) and its verification, including the blind re-implementation |
| `10_methods_facts_v2.md`, `11_methods_facts_addendum.md`, `11_r2_vs_r2b.md` | method facts of the final code; final run R2b against R2 |
| `run_plan*.md`, `STATUS.md` | run plans and phase status |
| `v2_analysis_plan.md` | analysis plan, Amendment A and correction note (see below) |
| `REDACTIONS.md` | what was removed for the public release |

Verification code is in `tools/verify/`: unit tests of the v2 fixes and of steps 15–17 on synthetic data
(`test_*.py`), run comparisons (`compare_runs.py`, `r1_vs_r2.py`, `compare_r2_r2b.py`), the blind
re-implementation of the primary estimands (`blind_v2.py`, `blind_v2_compare.py`), read-only Earth Engine
probes and `verify_fig5_s8.py` (Fig. 5 and Fig. S8 against their source tables). The figure build checks
74 quantities and the checksums of its inputs (`figures/phase0_checks.csv`, `figures/phase0_inputs.csv`).

## Analysis plan and amendment

| Document | Commit | Date (commit) |
|---|---|---|
| Analysis plan, `docs/audit/v2_analysis_plan.md` | eedbcdd | 2026-10-23 16:57:49 +0200 |
| Amendment A (same file, §7) | e58ac70 | 2026-10-23 20:46:35 +0200 |
| Correction note to Amendment A item 15 | c3f28a3 | 2026-10-27 16:01:27 +0100 |

The plan was written after preliminary within-district AUCs for 2024 had been computed (manuscript
Section 3.8). The first run with the final code, R2, started at 2026-10-23T18:52:46Z
([steps.csv](data/derived/R2_20261023/steps.csv)); the final run R2b ran at commit e6bbd40 on
2026-10-27 (first step 12:02:48Z). Additions to and deviations from the plan are listed in Supplementary
Table S3.1 of the manuscript.

The history of this repository was rewritten twice before its publication: on 2026-12-04 to remove parcel
identifiers, SZIF record details and personal paths from earlier versions of files, and on 2026-12-07 to
remove earlier versions of Fig. 1 and of the district tables that did not meet the current disclosure rule
([docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md), §2). Contents of the current files and all commit dates
are unchanged. The commit hashes quoted in the manuscript refer to the current history;
[docs/audit/COMMIT_MAP.md](docs/audit/COMMIT_MAP.md) maps every old hash to the new one.

## Citation

Please cite the article and, for the code and tables, this archive (see [CITATION.cff](CITATION.cff)):

- Kučera, M., Lhotka, O. Do annual geospatial foundation-model embeddings detect
  false-spring frost damage in orchards? A national parcel-level benchmark in Czechia. In preparation for submission to
  Science of Remote Sensing.
- Kučera, M. 2026. frost-gfm: code and derived data, version 1.0.0. Zenodo. https://doi.org/10.5281/zenodo.25529187.

## Licence

Code: MIT ([LICENSE](LICENSE)). Derived tables, figures and documentation: CC BY 4.0
([LICENSE-DATA](LICENSE-DATA)), together with the terms of the third-party data listed there.

## Funding

This work was supported by the Internal Grant Agency of the Faculty of Environmental Sciences, Czech
University of Life Sciences Prague (project No. 2026B0016), and by the Czech Science Foundation (GA ČR;
project No. 26-22280S, Emerging off-season heat waves in Europe).

## Declaration of generative AI and AI-assisted technologies

During the preparation of this work the authors used Cursor and Claude Code (Anthropic) to write and audit
the analysis code, and Claude (Anthropic) to draft, edit and check the manuscript text. After using these
tools, the authors reviewed and edited the content as needed and take full responsibility for the content
of the published article.

The instructions and prompts given to the assistants are part of the repository (`CLAUDE.md`, `.claude/`,
`.cursorrules`, `docs/prompts/`).

## Contact

Martin Kučera, kuceramartin@fzp.czu.cz, ORCID [0009-0007-3423-4293](https://orcid.org/0009-0007-3423-4293)
