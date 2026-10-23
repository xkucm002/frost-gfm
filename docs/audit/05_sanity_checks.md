# 05 — Sanity checks on R1, SZIF join completeness, blind recomputation (Phase 3a)

Verifier: results-verifier, 2026-10-23. Data: `runs/R1_20261023/`, raw inputs in `data/raw/` (read only).
Nothing in `src/` was imported or executed. Commands (repo root):
`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/<script>.py --run runs/R1_20261023`, with
`<script>` = `sanity_checks` (A), `szif_join_check` (B), `blind_recompute` (C), `claims_adhoc` (C05/C14/C26/C36
values in the ledger). Every number below is copied from the output of these commands. Because R1 is
byte-identical to the original (03_comparison.md), every check holds for the original outputs as well.

## A. Sanity checks (task 3)

| # | Check | Result | Verdict |
|---|---|---|---|
| A1 | Parcel counts per class | gpkg, `parcel_scores.csv`, `s2_parcel_scores.csv`: 18,718 = vinice 11,470, ovocný sad 4,800, chmelnice 2,448. `tessera_parcel_scores.csv`: 18,633 = 11,428 / 4,792 / 2,413. `frost_dose_parcels.csv`: 112,308 rows = 18,718 IDs × 6 years, per-year class counts as gpkg, 0 IDs outside the gpkg | pass |
| A2 | Unique IDs, no duplicate parcel-year rows | duplicate ID_DPB = 0 in gpkg, parcel_scores, tessera_parcel_scores, s2_parcel_scores. Frost dose: duplicate (ID_DPB, year) = 0. AEF CSVs: 10 files and 18,718 rows / 18,718 unique IDs per year, ID sets identical across years and equal to the gpkg. TESSERA parquets: 18,718 rows / unique IDs per year. Pixel parquets: AEF 3,244,838 rows, 18,717 parcels; TESSERA 3,215,843 rows, 18,606 parcels; duplicate (ID, pixel) = 0 in both. ID sets gpkg = parcel_scores = s2 = frost dose: True. TESSERA set = gpkg minus the 85 excluded: True | pass |
| A3 | Claimed-orchard count | label ∈ {0, 1}, NaN 0. Claimed: ovocný sad 2,221, vinice 0, chmelnice 0 (AEF and S2 tables); 2,218 in the TESSERA set. Orchard prevalence 0.46270833333333333 (AEF), 0.4628547579298831 (TESSERA). `szif_ground_truth_by_dpb.csv` has 2,359 IDs, 2,221 of them in the gpkg; {label = 1} = SZIF ∩ gpkg: True | pass |
| A4 | Vector norms (L2, parcel means, all 18,718 parcels) | **AEF**, min / p1 / median / p99 / max: 2019 0.9009694090043181 / 0.9512662267887396 / 0.9862558330609708 / 0.9968194784107878 / 0.9991539673454162; 2020 0.8980186596567069 / … / 0.9869751567971138 / … / 0.9990965641197328; 2021 0.9094159266430771 / … / 0.9853442926243124 / … / 0.9988356803206625; 2022 0.9181155198286803 / … / 0.9868485303240149 / … / 0.9993947585446991; 2023 0.9205028264189318 / … / 0.986554073555593 / … / 0.9989309684369219; 2024 0.9180178434355385 / 0.9531125289542081 / 0.9866015584763224 / 0.9969009490534055 / 0.9991265662737443. All < 1, as expected for means of unit vectors; per-pixel norms are not available locally (11 run_log.txt:27 reports 0.995015-1.005146 for 200 EE-sampled pixels). **TESSERA**: 2019 4.453979811630222 / 5.088418720903885 / 6.695240999729469 / 13.289732481303611 / 28.61485747040616; 2020 4.71955077397006 / … / 7.025209836699245 / … / 25.567699829159135; 2021 (n = 18,703 finite) 4.842727216502014 / … / 7.220897628832954 / … / 24.350983437912575; 2022 4.825827059184312 / … / 7.24504511776237 / … / 24.336223974464552; 2023 4.6110203509274115 / … / 6.802011741619278 / … / 26.44829083921174; 2024 4.725687649286553 / 5.240524219164756 / 6.916302888279224 / 11.950173191367808 / 17.697573704295355. Not normalised (M01). The 2024 maximum is lower than in every other year | pass (documented; see ledger C06c) |
| A5 | NaN counts per column and year | AEF CSVs: 0 NaN cells in every year. TESSERA parquets: 0 NaN except 2021, which has 1,920 cells = 15 rows × 128; `n_pixels_weighted` < 1 in 1 parcel (2020) and 24 parcels (2021). parcel_scores: only `szif_vymera_ha_total` (16,497 = unclaimed parcels; 2,579 orchards). tessera_parcel_scores: none. Frost dose: the `_ev` (event-window) columns are NaN for all 18,718 parcels in 2019-2023 (by design, 2024 only); 2024 has none. s2_parcel_scores: score-specific NaN from the NOBS / baseline filters, e.g. orchards `lvl_NDVI_POST1` 614, `did_NDVI_POST1` 728, `lvl_*_SUMMER` 4, `lvl_*_POST1_pseudo2021` 1,401 (full list in the `sanity_checks.py` output; NDVI and CIre have identical NaN counts for every score). Pixel parquets: 0 NaN in d2019-d2024 and edge_dist_m | pass |
| A6 | Geometry CRS | `lpis_filtered_national.gpkg` EPSG:5514, 18,718 Polygon; `lpis_filtered_national_with_szif.gpkg` EPSG:5514, 18,718; raw shapefile EPSG:5514, 675,167 features. gpkg geometries: invalid 0, empty 0, null 0, area < 1000 m²: 0 | pass |
| A7 | Year coverage and validity filter | AEF CSVs present for all six years (10 each); S2 CSVs 10 per year; frost dose six years. TESSERA validity filter recomputed from its definition: invalid = NaN in any year, or `n_pixels_weighted` < 0.5 × the parcel's own six-year median in any year (02_methods_facts M06). This gives **85** parcels, the **identical ID set** to `excluded_parcels.csv`. By class: vinice 42, chmelnice 35, ovocný sad 8. By reason: low-npw only 70, NaN and low-npw 15, NaN only 0. Flags by year: 2019 0, 2020 1, 2021 79, 2022 0, 2023 6, **2024 0**. The filter therefore uses 2024 data but excludes no parcel because of 2024 | pass |
| A8 | Cosine distances in [0, 2] | parcel_scores loo_d/d_raw: min 0.0038233573308811275, max 0.3839016600922236. TESSERA cosine loo_d/d_raw: 0.011127066341261704 to 0.5395856833424677. AEF pixel d2019-d2024: 0.003143999958410859 to 0.43885499238967896. TESSERA pixel: 0.008166015148162842 to 0.7235196828842163. 0 values outside [0, 2], 0 negative | pass |
| A9 | AUC orientation | Pooled orchard Mann-Whitney AUC with label 1 = positive and higher score = damaged, recomputed: d_raw 0.476250266456167 (A_auc.csv 0.476250266456167), z_parcel 0.46011258111309805 (same), d_excess 0.42630664779548877 (A_auc.csv 0.42630664779548866, Δ 1.1e-16), d_mahal 0.3420296828241962 (same). The stratified AUCs of section C also match exactly. Orientation is "higher = claimed" everywhere, with no flipped sign | pass |
| A10 | Bootstrap reproducibility (same seed twice) | (1) The pipeline was run twice with seed 42 (original 2026-09-30 to 10-12 and R1 2026-10-23). Every bootstrap CI column in A_auc, R2, D3, S2_auc, T_auc, AGG_*, MAIN_*, A1_*, A2_* is byte-identical (03_comparison.md file table). (2) The verifier's own district bootstrap, run twice with seed 42, gives identical bounds: AEF d_raw [0.4782724661558469, 0.5675800248340936] both times; TESSERA [0.5328953765622134, 0.6175781515265382] both times. Step 14 attempt 1 left no separate output to compare (overwritten, 03 section 4.3) | pass |
| A11 | District eligibility and prevalence (orchards) | 75 districts have orchards and 67 have at least one claim. n1 ≥ 20: 31 districts; n0 ≥ 20: 28; **eligible (both): 19**. They hold 3,046 of 4,800 orchards (0.6345833333333334) and 1,291 of 2,221 claimed orchards. The other 48 districts with claims hold 930 claimed orchards; they are mostly ineligible for lack of unclaimed orchards (e.g. 3602 n = 116, n1 = 100, n0 = 16; 3507 101/93/8; 3203 97/89/8). Prevalence in the eligible districts ranges from 0.163135593220339 (3705) to 0.867816091954023 (3604). The TESSERA population has the same 19 eligible districts | pass; note the pooled-vs-stratified contrast (C27/C28) reflects this strong between-district prevalence variation |

Eligible districts (OKRES_KOD n n1 n0 prevalence): 3205 75 46 29 0.6133333333333333; 3306 226 175 51
0.7743362831858407; 3505 105 74 31 0.7047619047619048; 3506 189 120 69 0.6349206349206349; 3604 174 151 23
0.867816091954023; 3605 56 29 27 0.5178571428571429; 3606 71 50 21 0.704225352112676; 3608 70 46 24
0.6571428571428571; 3703 129 50 79 0.3875968992248062; 3704 364 109 255 0.29945054945054944; 3705 472 77 395
0.163135593220339; 3706 288 54 234 0.1875; 3708 105 25 80 0.23809523809523808; 3711 172 31 141
0.18023255813953487; 3713 159 50 109 0.31446540880503143; 3801 82 33 49 0.4024390243902439; 3805 160 102 58
0.6375; 3808 100 44 56 0.44; 3809 49 25 24 0.5102040816326531.

## B. SZIF join completeness (additional task b)

`tools/verify/szif_join_check.py` re-implements the join independently:
- key = `ctverec | zkod_dpb` after strip and removal of a trailing "/";
- LPIS attributes come from `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp`, read with `read_geometry=False`
  and only the columns ID_DPB, CTVEREC, ZKOD_DPB, KULTURANAZ, VYMERA, area;
- geometry is read only for the 34 in-class candidate parcels, via an SQL `where`;
- the gpkg is read for ID_DPB only.

The national LPIS key is unique (0 duplicates among 675,167 features). 67,879 LPIS `ZKOD_DPB` values start with "0".

### B.1 Record level (3,044 SZIF rows)

| Outcome | Records | Notes |
|---|---|---|
| Total SZIF records | 3,044 | 0 NaN in ctverec / zkod_dpb / vymera_ha; 171 records had a trailing "/" removed; 654 records share a key with another record (several crops per block) |
| Matched to LPIS | **3,006** | |
| Unmatched: leading zeros | **2** | key found only after padding the block number to 4 digits |
| Unmatched: absent from LPIS 2024-12-31 | **36** | the ctverec exists in LPIS for all 36, but no block of that number/part exists (with or without zero padding) |
| Unmatched: ctverec absent | 0 | |

### B.2 Parcel level (unique matched ID_DPB)

| Outcome | Parcels | Records | Notes |
|---|---|---|---|
| Unique matched ID_DPB | **2,359** | 3,006 | same ID set as the pipeline's `szif_ground_truth_by_dpb.csv` (True) |
| In the study sample (labelled 1) | **2,221** | 2,858 | all ovocný sad |
| Outside the three classes | **104** | 104 | standardní orná půda 101, plocha s kontejnery 2, jiná kultura 1 |
| Below the area filter (in class, geometric area < 1,000 m²) | **34** | 44 | all ovocný sad; 0 invalid geometries; list below |
| Other | **0** | 0 | |

2,221 + 104 + 34 = 2,359. Matched records 2,858 + 104 + 44 = 3,006.

Below-area-filter parcels, as ID_DPB (geometric area m², VYMERA ha): [redacted: list of 34 parcel IDs with their geometric area and VYMERA; release audit 2026-12-04, see docs/audit/REDACTIONS.md].

### B.3 Every unmatched record (counts only)

The record-level table of this section (ctverec, zkod_dpb, crop, vymera_ha, reason and LPIS candidate of
each of the 38 records) was replaced by counts in the release audit (2026-12-04, docs/audit/REDACTIONS.md).

| Reason | Records |
|---|---|
| leading zero: key found only after padding the block number to 4 digits (both → a study orchard) | 2 |
| absent: no LPIS block with this number in the square | 31 |
| absent: the block exists in the square, but not with this part number | 5 |
| Total unmatched | 38 |

The 5 records with same-block LPIS neighbours have no matching part, so no ID can be assigned without
guessing.

### B.4 Effect on labels (correction to 01_inventory.md E.8)

- **[redacted: parcel ID]** (ovocný sad, OKRES 3306): its only SZIF record is one of the two leading-zero records, so it is a **claimed orchard labelled 0**
  (`parcel_scores.csv` label 0; not in `szif_ground_truth_by_dpb.csv`). It is in the AEF and TESSERA orchard
  populations, and district 3306 is eligible.
- **[redacted: parcel ID]** (ovocný sad, OKRES 3210): the other leading-zero record is unmatched, but two other records of the same applicant,
  block and parcel match. It is **labelled 1**, so only the declared area of the unmatched record is lost
  [crops and areas redacted in the release audit].
- 01_inventory.md E.8 says both parcels "are study orchards now labelled unclaimed"; that holds for the first parcel only.
- Net label error from the crosswalk: **1 orchard** (false negative).
- The 36 absent records cannot be linked to any 2024-12-31 LPIS block.

## C. Blind recomputation (task 4)

Implemented in `tools/verify/blind_recompute.py` from the definitions in claims_from_draft.md (C16, C18).
This was done before the pipeline's evaluation code (`src/common/embed_eval.py`, `src/common/agg_eval.py`,
the 13/t05 verdict blocks) was read.

### C.1 (a) Within-district stratified AUC from the rerun parcel score tables

Definition used:
- orchards only;
- eligible district (OKRES_KOD) = ≥ 20 claimed and ≥ 20 unclaimed orchards with a finite score;
- per-district AUC = rank-based Mann-Whitney with average ranks for ties (scipy `rankdata`, not sklearn);
- pooled with weights n1·n0.

Dropped non-finite scores: 0 for every score.

| Model | Score | n | eligible | share covered | blind AUC | pipeline AUC (file) | equal |
|---|---|---|---|---|---|---|---|
| AEF | d_raw (2024) | 4800 | 19 | 0.6345833333333334 | 0.519745775649421 | 0.519745775649421 (R2_stratified_auc.csv, MAIN_auc_two_stage.csv) | exact |
| AEF | loo_d_2019 | 4800 | 19 | 0.6345833333333334 | 0.5029769317917031 | 0.5029769317917031 (R2) | exact |
| AEF | loo_d_2020 | 4800 | 19 | | 0.5019645339354154 | 0.5019645339354154 | exact |
| AEF | **loo_d_2021 (pseudo-year)** | 4800 | 19 | | 0.5079425022296857 | 0.5079425022296857 | exact |
| AEF | loo_d_2022 | 4800 | 19 | | 0.5052829491310252 | 0.5052829491310252 | exact |
| AEF | loo_d_2023 | 4800 | 19 | | 0.48756598664599016 | 0.48756598664599016 | exact |
| AEF | z_parcel | 4800 | 19 | | 0.5249925677141503 | 0.5249925677141503 (MAIN) | exact |
| AEF | d_excess | 4800 | 19 | | 0.5102324497617651 | 0.5102324497617651 (MAIN) | exact |
| AEF | d_mahal | 4800 | 19 | | 0.5075568268558619 | 0.5075568268558619 (MAIN) | exact |
| TESSERA | d_raw_cosine (2024) | 4792 | 19 | 0.6343906510851419 | 0.5801499608552128 | 0.5801499608552128 (T_auc.csv, t05 MAIN) | exact |
| TESSERA | loo_d_2019_cosine | 4792 | 19 | | 0.5769699513313263 | 0.5769699513313263 (T_pseudo_years.csv) | exact |
| TESSERA | loo_d_2020_cosine | 4792 | 19 | | 0.5744194868400875 | 0.5744194868400875 | exact |
| TESSERA | **loo_d_2021_cosine (pseudo-year)** | 4792 | 19 | | 0.5639593539899435 | 0.5639593539899435 | exact |
| TESSERA | loo_d_2022_cosine | 4792 | 19 | | 0.5452102115432732 | 0.5452102115432732 | exact |
| TESSERA | loo_d_2023_cosine | 4792 | 19 | | 0.5267839127030888 | 0.5267839127030888 | exact |
| TESSERA | z_parcel_cosine | 4792 | 19 | | 0.5104318840345765 | 0.5104318840345765 (T_auc.csv) | exact |

Agreement: 16 / 16 exact (float64 repr equal).

Own CI (seed 42, eligible districts resampled with `rng.integers`, per-district AUC fixed, 2,000 replicates):
- AEF d_raw [0.4782724661558469, 0.5675800248340936]; pipeline CI_fixed [0.47762182850377316, 0.5666128001476337].
- TESSERA [0.5328953765622134, 0.6175781515265382]; pipeline CI_fixed [0.5318842977976836, 0.6159492928252404].
- Largest |Δ| of a bound = 0.0016288587012978084 (TESSERA upper bound), below 0.002.

### C.2 (b) d_raw for 5 random orchards from the extracted embeddings

The orchards were drawn as `numpy.random.default_rng(42).choice(sorted orchard ID_DPB, 5, replace=False)`:
[redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID]. Sources:
- AEF from `data/raw/gee_exports/aef_national_{year}_chunk*.csv` (A00-A63, float64);
- TESSERA from `runs/R1_20261023/data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet` (T000-T127, float32 → float64).

d_raw = 1 − cos(e_2024, c). c is computed three ways: (i) plain mean of 2019-2023; (ii) (i) renormalised to unit
length; (iii) per-year L2-normalised vectors averaged and renormalised (an alternative definition, for information).

| ID_DPB | AEF (i) | AEF (ii) | AEF (iii) | AEF pipeline | TESSERA (i) | TESSERA (ii) | TESSERA (iii) | TESSERA pipeline |
|---|---|---|---|---|---|---|---|---|
| [redacted: parcel ID] | 0.030757602602843437 | 0.030757602602843326 | 0.030737475319313146 | 0.03075760260284366 | 0.0846817642096106 | 0.0846817642096106 | 0.08486869107446549 | 0.0846817642096106 |
| [redacted: parcel ID] | 0.011119337808328522 | 0.011119337808328522 | 0.011114525297029498 | 0.011119337808328744 | 0.03613703262562329 | 0.0361370326256234 | 0.03669127459327426 | 0.03613703262562329 |
| [redacted: parcel ID] | 0.01864091271682422 | 0.01864091271682411 | 0.018633534706068877 | 0.01864091271682422 | 0.03939332082015312 | 0.039393320820153344 | 0.03936036534824283 | 0.039393320820153344 |
| [redacted: parcel ID] | 0.017595359599177685 | 0.017595359599177796 | 0.017674050506802597 | 0.017595359599177796 | 0.033130104450838416 | 0.03313010445083853 | 0.03264874915494298 | 0.03313010445083864 |
| [redacted: parcel ID] | 0.06026918264653769 | 0.06026918264653769 | 0.060078311669368056 | 0.0602691826465378 | 0.10984042289145168 | 0.10984042289145168 | 0.10937971465592156 | 0.1098404228914519 |

Max |(i) − pipeline|: AEF 2.220446049250313e-16, TESSERA 2.220446049250313e-16. Max |(i) − (ii)|: AEF
1.1102230246251565e-16, TESSERA 2.220446049250313e-16. Max |(i) − (iii)|: AEF 0.00019087097716963264, TESSERA
0.0005542419676509702.

### C.3 Explanation of differences, after reading the pipeline code

- **Point AUCs, exact agreement.** `embed_eval.stratified_auc` (embed_eval.py:132-148) and
  `agg_eval._two_stage_core` (agg_eval.py:316-321, 379-382) use the same eligibility (≥ 20 / ≥ 20 on the
  analysed population), n1·n0 weights and Mann-Whitney ties = 0.5 as the blind version.
  `auc_point` uses sklearn `roc_auc_score` and asserts agreement with the tie-aware weighted AUC
  (embed_eval.py:57-61).
- **CI differences (≤ 0.0016).** The pipeline resamples districts with `rng.multinomial(D, 1/D)` counts
  (`make_weights`, embed_eval.py:26-34); the blind version uses `rng.integers` index draws. The distributions are
  the same but the random streams differ, so the percentile bounds differ by Monte-Carlo noise. Not a discrepancy.
- **d_raw ~1e-16.** The pipeline computes `centroid5 = sum5 / 5` (04:336-337; t02:530-531), not
  renormalised; the blind version computes `mean(axis=0)`. The summation order differs, which gives last-bit
  differences. Renormalising has no effect because cosine distance divides by both norms (embed_eval.py:20-23;
  02_methods_facts M02). The per-year-normalised variant (iii) is **not** what the pipeline does. It would
  change d_raw by up to 5.5e-4 for TESSERA, whose vectors are far from unit length.
