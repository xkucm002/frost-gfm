# 11 — Methods facts addendum (phase 4a, 2026-11-16)

Closes the factual gaps listed at the end of `docs/audit/10_methods_facts_v2.md` and adds the descriptive tables that
Methods and Fig. 1-2 need. Prompt: `docs/prompts/06_methods_facts.md`, decisions D23-D25 (approved by the user).
**Descriptive only:** no AUC, contrast, bootstrap, model fit or p-value was computed; no existing output was changed.

**Sources and conventions**
- Code: `src/17_methods_facts.py` + `src/common/methods_facts.py` (commits 1fb83b7, 11cd75c), EE probe
  `tools/verify/ee_17_probe.py` (7f4e3a6); pipeline code at HEAD as in 10 (`path:line`).
- `R2b/` = `runs/R2b_20261027/`; `17/` = `R2b/results/17_methods_facts/` (written by
  `FROST_OUT=runs/R2b_20261027 PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B src/17_methods_facts.py`,
  exit 0, about 10 s). Every 17 output row has `note = "descriptive (Methods), not part of the analysis plan"`.
- "row N" = line N of the CSV (header = row 1); "log:N" = line N of `17/run_log.txt`.
- Population and labels (D25): common population `R2b/data/processed/common_population.csv` (`in_common`, 18,633
  parcels: vinice 11,428, ovocný sad 4,792, chmelnice 2,413); label = ID_DPB in `R2b/data/processed/szif_ground_truth_by_dpb.csv`
  (equal to the file's `label` column for all 18,718 rows; 2,219 claimed common orchards) (log:3-4).
- Quantiles: linear interpolation (numpy/pandas default, as 06's report). NaN counts are logged; every table here had 0.
- Numbers are copied at file precision.

## 1. Facts

### 1.1 Task 1 — inventory

| item | manuscript section | value | source (file:row or path:line) |
|---|---|---|---|
| 1a `docs/audit/09_evidence/aef_versions_cz.csv` before this phase | 2.4 | did not exist (listing of `docs/audit/09_evidence/` held only the a1_*.log, blind_boot.log, readlog.txt, test_v2_F10.out files) → task 4a was run | `ls -la docs/audit/09_evidence/` (2026-11-16, before 4a) |
| 1b district (okres) boundary layer under `data/raw` | 3.2, Fig. 1 | **none**. `data/raw` holds one vector layer, the LPIS shapefile (fields include `OKRES_KOD`, no district name); the only file with "okres" in its name is `data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` (TESSERA pilot embeddings, not a boundary). File types under `data/raw`: csv 2,135, parquet 4,116, one shp/dbf/shx/prj/cpg/xml, 87 `:Zone.Identifier`. So no CRS, code attribute or OKRES_KOD match can be reported, and `district_name` in `17/district_table.csv` is empty | commands C1, C2 (section 3) |
| 1c CHMI documentation of TIMEFUNC | 2.6 | **no readme or definition.** `data/raw/chmi` holds `metadata/meta1-4.csv` and 1,958 daily files. `meta2.csv` gives only the reading time in column `SCHEDULE`, e.g. `data/raw/chmi/metadata/meta2.csv:127` `DLY,0-20000-0-11406,2021-02-01T00:00Z,3999-12-31T23:59Z,TMI,Teplota min,°C,2.08,"20:00",`. All 270 DLY TMI rows of meta2 that are valid in 2019-2024 have SCHEDULE `"20:00"` (TMInoc 261 × `06:00`, 4 × `20:00`; TPM 284 × `06:00`; T 273 × `AVG,06:00,13:00,20:00`). The daily files repeat it as `TIMEFUNC`, e.g. `data/raw/chmi/data/daily/temperature/dly-0-20000-0-11406-TMI.csv:2` `0-20000-0-11406,TMI,20:00,1865-06-01T20:00Z,12.8,,0.0,`. Which 24 h the 20:00 TMI value covers is stated nowhere (06 also logs "Time convention: NOT explicitly stated by any metadata field or file", R2b/results/06_chmi/run_log.txt:149) | commands C3, C4 |
| 1c CHMI QUALITY codes 2 and 4 | 2.6 | `data/raw/chmi/metadata/meta4.csv:1` `FLAG2,DESCRIPTION,`; `:4` `2,Poor/Hodnota s nízkou kvalitou, podezřelá, zatím nepoužívat,`; `:6` `4,Missing/Chybějící hodnota,` (codes 0 Good, 1 Suspect, 3 Estimated, 5 Unknown on lines 2, 3, 5, 7). That meta4's `FLAG2` codes are the daily files' `QUALITY` column is not stated in any file; it is the code author's reading (src/06_chmi_frost_dose.py:72-75). In 2019-2024 the daily files hold only QUALITY 0, 3 and 4: TMI {0: 524005, 3: 31214, 4: 113}, TPM {0: 508143, 3: 12203, 4: 174}, T {0: 2217293, 3: 5105, 4: 385}; code 2 does not occur, so the exclusion {2, 4} removed only "Missing" values | R2b/results/06_chmi/run_log.txt:130-134 |

### 1.2 Task 2 — descriptive tables (`17/`)

| item | manuscript section | value | source |
|---|---|---|---|
| National LPIS 2024-12-31 | 2.2 | 675,167 parcels, EPSG:5514; the three classes 20,075 parcels, 0 invalid geometries (no buffer(0) needed) | log:7-8 |
| Class totals, all parcels → ≥ 1,000 m² (count; geometric area ha) | 2.2 | vinice 12,431; 15116.423257995468 → 11,470; 15049.517920876146. ovocný sad 5,191; 12225.75604758537 → 4,800; 12200.944323262176. chmelnice 2,453; 5212.01467685685 → 2,448; 5211.693282599015. All three 20,075; 32554.193982437682 → 18,718; 32462.155526737344 | 17/lpis_class_totals.csv rows 2-9, cols n_parcels, area_geom_ha |
| Sum of VYMERA (ha), all → ≥ 1,000 m² | 2.2 | vinice 15118.05 → 15051.02; ovocný sad 12225.619999999999 → 12200.83; chmelnice 5212.08 → 5211.77; all 32555.75 → 32463.620000000003 | same rows, col area_vymera_sum |
| Share retained by the 1,000 m² filter (count / geometric area / VYMERA) | 2.2 | all three 0.9324034869240349 / 0.9971727619565703 / 0.9971700851616074; vinice 0.9226932668329177 / 0.9955739968392368 / 0.995566227125853; ovocný sad 0.9246773261413985 / 0.997970536609219 / 0.9979722909758361; chmelnice 0.9979616795760293 / 0.9999383358877973 / 0.9999405227855291 | rows 3, 5, 7, 9, cols share_retained_* |
| VYMERA unit | 2.2 | ha, **inferred**: median VYMERA × 1e4 / geometric area = 1.0000576032532138 over the 20,075 parcels (0 NaN); the shapefile metadata gives only the field type (`.shp.xml`: `VYMERA ... 7 Float 2 6`), no unit; code comment `src/00b_test_parcel_geometry.py:56` "VYMERA je v ha" | log:18; 17/lpis_class_totals.csv col median_vymera_x1e4_over_geom_area |
| Gate: frame of 01 reproduced | 2.2 | the ≥ 1,000 m² set equals the gpkg frame (18,718; 11,470 / 4,800 / 2,448), max \|geom_area_m2 − gpkg\| = 0.0 m² | log:9 |
| Districts (OKRES_KOD) | 3.2, Fig. 1 | 75 districts with common parcels, all 75 with common orchards (2-472 orchards per district, median 27); 67 with ≥ 1 claimed orchard; 19 eligible (3,040 common orchards); totals 18,633 / 4,792 (2,219 / 2,573) | log:22-23; 17/district_table.csv (75 rows; command C5) |
| Largest E1 weight shares (post hoc, D22) | 3.2 | 3705 (472 orchards, 77 claimed / 395 unclaimed) 0.24573012102703315; 3704 (364; 109 / 255) 0.22456250908914635; 3706 (288; 54 / 234) 0.10208929177371662; sum over the 19 = 1.0; equal for AEF and TESSERA (checked) | 17/district_table.csv rows 55, 54, 56, col E1_weight_share_post_hoc; log:22, 25 |
| District names | Fig. 1 | not available (see 1b) | log:24 |
| CHMI stations with positions | 2.6 | 710 stations with a daily file, 710 positions (meta1 period with the largest 2019-2024 overlap, 06:222-275); latitude = GEOGR2, longitude = GEOGR1 | log:29; R2b/results/06_chmi/run_log.txt:37, 42 |
| Qualifying stations (≥ 90 % complete) | 2.6 | TMI 245, 250, 254, 255, 255, 255 (2019-2024), event window 255; TPM 231, 235, 237, 237, 239, 239, event 239; T (GDD) 244, 250, 254, 254, 254, 256 — **equal to interp_cv.csv for all 20 rows** (gate) | 17/station_network.csv col n_stations, kind inter_station_nn; log:31-50 |
| Inter-station nearest-neighbour distance, TMI (median [P10, P90] km) | 2.6 | 2019 12.134003609961889 [5.293249122671307, 18.70062641425161]; 2020 11.936946894771566; 2021 11.720753866642431; 2022-2024 11.655535405593692 [4.956677375496988, 18.61074338389956]; **event window 2024: 11.655535405593692 [4.956677375496988, 18.61074338389956]** (the same 255 stations); min 1.4914330948306467, max 27.430862938282814 | 17/station_network.csv rows 6, 11, 16, 21, 26, 31, 66 |
| Inter-station NN distance, TPM and T (median km) | 2.6 | TPM 12.619173380244007 (2019) … 12.314358403676577 (2023, 2024, event); T 12.314358403676577 (2019) … 11.635213876558495 (2024). Over all 20 element × window × year rows the medians span 11.635213876558495-12.619173380244007 km; no two qualifying stations share a position | rows 36-101 (kind inter_station_nn) |
| Parcel centroid → nearest station (pipeline definition: 260 stations with any TMI/TPM value 2019-2024), common population, median [P10, P90] km | 2.6 | all 7.878364951032653 [3.411398809997218, 12.456053013996305]; vinice 7.98872406149636 [3.684355099577032, 12.451682646459878]; ovocný sad 7.80219042032941 [3.067810104319772, 12.754981524862378]; chmelnice 7.502950795535688 [2.7188651634379033, 11.748920324926061]. (All 18,718 parcels: 7.900 km, 06 log:534.) Gate: recomputed distances equal frost_dose_parcels.csv, max \|diff\| 0.0 km | 17/station_network.csv rows 2-5; log:30 |
| Parcel → nearest **qualifying** TMI station 2024 (= event window), median [P10, P90] km | 2.6 | all 7.908964937745313 [3.4281706739342472, 12.456053013996305]; ovocný sad 7.9284279158656386 [3.1553904102946775, 12.754981524862378] | rows 35, 33 (event: 70, 68) |
| Event window 17-27 Apr 2024, orchards by claim status: TMI minimum, median [P10, P90] °C | 2.7 | claimed (n 2,219) −3.2 [−4.6, −1.6]; unclaimed (n 2,573) −2.4 [−4.3, −1.5] (rounded in the release audit: disclosure control) | 17/event_by_class_claim.csv rows 6-7 |
| Same, share TMI min < −2 °C / < −3 °C | 2.7 | claimed 0.7773771969355565 / 0.5651194231635872; unclaimed 0.6202876020209872 / 0.312475709288768 | rows 6-7 |
| Same, TPM minimum median; air / ground dose median (°C·d) | 2.7 | claimed TPM −6.3, doses 7.4 / 27.1; unclaimed −5.5, 5.7 / 20.5 (rounded in the release audit: disclosure control) | rows 6-7 |
| Event window by class: TMI min median; share < −2 / < −3 | 2.7 | vinice −1.7909564264082445; 0.16555827791389569 / 0.031151557577878894. ovocný sad −2.7678750346221346; 0.6930300500834724 / 0.42946577629382304. chmelnice −5.299103626277846; 0.9084127641939495 / 0.8881060920016577. All classes −1.8883271404039716; 0.3974131916492245 / 0.2445660924166801 | rows 2-5 |
| Season 2019-2024 (Fig. 2), common population, medians, orchards | 2.7, Fig. 2 | GDD 2024 300.16029748285985 vs 2019-2023 67.12340084370005-135.22547170969227; air-frost dose 2024 6.680305180230381, 2019 4.002810140678495, 2020-2023 14.913997272485194-22.74724838375704; ground dose 2024 25.075218496542654 vs 35.47551623759948-96.72027792660954 (P25/P75 in the file) | 17/season_by_year_class.csv rows 5-7, 17-19, 29-31, 41-43, 53-55, 65-67 |
| Same, all classes | 2.7, Fig. 2 | GDD 2024 347.0606361099135 vs 78.35071731491648-156.6028562887608; air dose 2024 5.43709032097773, 2019 3.6002947037670716, 2020-2023 14.17318702908157-27.919976682686293; ground dose 2024 24.326284989309563 vs 32.034997759164696-97.58295293924789 | rows 11-13, 23-25, 35-37, 47-49, 59-61, 71-73 |
| Cross-check of the season fields | 2.7 | medians over all 18,718 parcels reproduce 06's report (e.g. 2024 tmi_fdd 5.436583, tpm_fdd 24.336185, gdd 346.884802) | log:65-73 vs R2b/results/06_chmi/run_log.txt:500-519 |
| AEF parcel-mean L2 norms, common population (2019-2024) | 2.4 | min 0.8980186596567067 (2020) … 0.9205028264189316 (2023); P1 0.9509503592152202-0.9556332147234099; median 0.985365698555825-0.9869908535997962; P99 0.9963309155173413-0.9969375091844074; max 0.9988356803206624-0.9993947585446987 (2022) | 17/embedding_norms.csv rows 2, 4, 6, 8, 10, 12 |
| TESSERA parcel-mean L2 norms, common population | 2.4 | min 4.453979811630222 (2019) … 4.842727216502014 (2021); P1 5.0881420722459545-5.571402285414725; median 6.69054296206444-7.2433644984483205; P99 11.951828859878452-14.124218907748338; max 17.697573704295355 (2024) … 28.61485747040616 (2019) | rows 3, 5, 7, 9, 11, 13 |
| Gate for the norms | 2.4 | min/median/max at 6 decimals equal the logged values: AEF frame of 18,718 (R2b 04 run_log.txt:17-22), TESSERA common population (R2b t02 run_log.txt:129-135) | log:89 |
| AEF pixel norms (cited, not recomputed) | 2.4 | 200 random pixels, 2024: min 0.995015, median 1.000002, max 1.005146; band type double | results/11_aef_pixel_distances/run_log.txt:27 (and :25; original 11 smoke run, not rerun) |

### 1.3 Task 3 — code facts

| item | manuscript section | value | source |
|---|---|---|---|
| d_mahal: 2024 change vector | 3.1 | L2-normalised e_2024 minus the **5-year** (2019-2023) mean of the L2-normalised baseline vectors, i.e. relative to c_B, not to the leave-one-out centroids c_−Y of d_event_m | AEF src/04_validate_szif.py:396-397, 400; TESSERA src/tessera/t02_validate.py:584-588 → compute_deltas t02:542-549 on the normalised vectors |
| d_mahal: change vectors in the Ledoit-Wolf fit | 3.1 | the five baseline change vectors per parcel, e_Y − c_−Y (normalised vectors, leave-one-out 4-year mean), Y = 2019-2023, pooled over the common orchards: 23,960 × 64 (AEF) and 23,960 × 128 (TESSERA) = 4,792 × 5; labels not used | 04:398-399, 337, 417-421; t02:547-548, 603-608, 1087-1092; R2b 04 run_log.txt:60; R2b t02 run_log.txt:236 |
| d_mahal: does 2024 enter the fit | 3.1 | **no**: X stacks only the base years; the 2024 vector enters only the distance, sqrt(dc' P dc) with dc = delta_2024 − lw.location_ (location = mean of the pooled baseline change vectors, P = LW precision) | 04:418-424; t02:604-611 |
| d_mahal: consequence of the two reference sets (fact) | 3.1 | the fit uses 4-year leave-one-out deviations, the 2024 vector a 5-year deviation (as d_raw); d_mahal is a descriptive variant (pooled AUC in 04 only), not part of E1/E2 | 04:399-400; 10_methods_facts_v2.md section 3.1 |
| VYSKA left out of the dose-response models: stated reason | 3.4 | 07 logs: "VYSKA is NOT included in M0/M1: both tmi_fdd/tpm_fdd (and their _ev variants) were interpolated to parcel centroids via an elevation (VYSKA) regression ...; including VYSKA alongside a field that is itself partly a function of VYSKA would reintroduce that same elevation signal as a near-collinear covariate." Same reason in t02 and 10. Origin: the user's Cursor specification for 07: "VYSKA is NOT included (both dose fields were interpolated with an elevation regression; log this reason)." | src/07_dose_response.py:442-446; src/tessera/t02_validate.py:860-861; src/10_s2_validate.py:634-638; `_frozen/2026-10-23_evidence/transcripts/3fe1a824-04c1-46a2-be32-5606a7d21061/3fe1a824-04c1-46a2-be32-5606a7d21061.jsonl` line 1 (role user) |
| VYSKA: context (fact) | 3.4 | GDD is interpolated with the same elevation regression (06:705, 930) but gdd_z stays in M0/M1; the stated reason covers the dose fields only. Spearman ρ 2024 (07 D0, common population): gdd-VYSKA vinice −0.8135838068592975, ovocný sad −0.8666426974748261, chmelnice −0.8841871870142041; tmi_fdd-VYSKA 0.30554375060005134 / 0.5115424610898284 / 0.3913552386238332 | R2b/results/07_dose_response/D0_collinearity_spearman.csv rows 253, 269, 285, 245, 261, 277 |
| SVAZITOST dtype | 3.4 | float64 (shapefile field `SVAZITOST ... 5 Float 2 4` in `.shp.xml`, read as float64; gpkg float64; parcel_scores.csv float64); values have ≤ 2 decimals | command C6 |
| SVAZITOST in the common population (n 18,633, 0 NaN) | 3.4 | min 0.0, median 4.15, max 36.24; P1 0.46, P10 1.22, P90 8.49, P99 14.23; 2 zeros, none > 45. By class min / median / max: ovocný sad 0.00 / 4.15 / 25.73; vinice 0.18 / 4.73 / 36.24; chmelnice 0.19 / 1.51 / 7.83 | command C6 (R2b/results/04_validate_szif/parcel_scores.csv) |
| SVAZITOST unit | 3.4 | **UNVERIFIED**: no unit in the data, the shapefile metadata or the code; the only hint is the 07 docstring word "slope" (src/07_dose_response.py:11); a Cursor-transcript search found no unit. Values 0-36.24 fit degrees or percent | command C6; src/07_dose_response.py:10-11 |
| S2: how B5 / B8A combine with 10 m bands | 2.5 | they do not mix within an index: per image, NDVI = normalizedDifference(B8, B4) uses only 10 m bands and CIre = B8A / B5 − 1 only 20 m bands; the 10 m cs_cdf mask (≥ 0.60) and × 0.0001 are applied to all four bands first; the window composite is the per-pixel median of the per-image indices | src/09_s2_export.py:74-77, 258-265, 268-282 |
| S2: resampling setting | 2.5 | none in code (no resample / reproject / setDefaultProjection / crs in 09's EE calls; only `scale=10, tileScale=4`) → EE default. Probe (1.4): the per-image CIre band is 20 m EPSG:32633 and its values on the 10 m reduction grid are all native 20 m values (nearest neighbour) | src/09_s2_export.py:327, 416 (`grep -n -i "resample\|reproject\|setDefaultProjection\|crs\|projection\|scale=" src/09_s2_export.py`: lines 200-205 are client-side `to_crs`, 325-327 / 416 the reductions); docs/audit/09_evidence/s2_grid_probe.json `summary.img0_resampling` |

### 1.4 Task 4 — read-only Earth Engine (D24)

| item | manuscript section | value | source |
|---|---|---|---|
| AEF images intersecting the Czechia bbox [12.0, 48.5, 19.0, 51.1] (11:121, 260-268) | 2.4 | 126 images = 21 per year 2019-2024 (per year 12 in EPSG:32633, 6 in EPSG:32634, 3 in EPSG:32632); **all DATASET_VERSION 1.0 and MODEL_VERSION 2.1** | docs/audit/09_evidence/aef_versions_cz.csv rows 2-127 (raw: aef_versions_cz_raw.json) |
| 00c's first image per year | 2.4 | none of the six images in R2b/results/00c/aef_versions.csv is among the 126 Czech tiles (00c reads the first image of the global collection, 00c:25); the Czech tiles are now evidenced directly | command C7 |
| S2: one 2024 image (20240328T100631_20240328T100900_T33UVR, CLOUDY_PIXEL_PERCENTAGE 6.497189, the least cloudy PRE-window image over orchard [redacted: parcel ID]) | 2.5 | B4, cs_cdf and per-image NDVI: EPSG:32633, transform [10, 0, 399960, 0, −10, 5600040], nominalScale 10; B5, B8A and per-image **CIre: EPSG:32633, [20, 0, 399960, 0, −20, 5600040], nominalScale 20** | s2_grid_probe.json `raw.img0_*` |
| S2: 2024 PRE median composite as built in 09 | 2.5 | NDVI_PRE (first band of the 12-band year image) and CIre_PRE: **EPSG:4326, transform [1, 0, 0, 0, 1, 0], nominalScale 111319.49079327357 m** (EE default projection of a composite); `atScale(10)`: EPSG:4326, [8.983152841195215e-05, 0, 0, 0, 8.983152841195215e-05, 0] | s2_grid_probe.json `raw.comp_NDVI_PRE`, `raw.comp_CIre_PRE`, `raw.comp_CIre_PRE_atScale10` |
| S2: grid of `reduceRegions(mean, scale=10, tileScale=4)` without crs (09:416) | 2.5 | **EPSG:4326 lattice of 8.983152841195215e-05°**: pixel centres of the three probe orchards lie on it (max deviation 2.9103830456733704e-11 steps), i.e. ≈ 6.38-6.57 m E-W × 9.99 m N-S (63.9-71.5 m² per pixel); 14 / 171 / 114 pixel centres vs 10 / 108 / 71 on the UTM-33 10 m grid (orchards [redacted: parcel ID], [redacted: parcel ID], [redacted: parcel ID]; 1000.3570257279932, 10928.057022800447, 7443.469570876376 m²). Same grid type as the AEF parcel means (M16) | s2_grid_probe.json `summary.grid` |
| S2: probe reproduces 09's export | 2.5 | 09's exact reduction in the probe equals data/raw/s2_exports/s2_2024_chunk*.csv for the three orchards, all 12 bands: max \|diff\| 1.7763568394002505e-15 ([redacted: parcel ID]), 0.0 ([redacted: parcel ID], [redacted: parcel ID]) | s2_grid_probe.json `summary.reduce_mean_09_vs_export` |
| S2: resampling of the 20 m CIre on the 10 m grid | 2.5 | orchard [redacted: parcel ID]: 171 of 171 values on the EPSG:4326 10 m-scale grid equal one of the 73 native 20 m values (38 distinct) → nearest neighbour (EE default) | s2_grid_probe.json `summary.img0_resampling` |

## 2. Process notes

- EE (D24): 2 `getInfo()` calls, both read-only, no export / asset / Drive write
  (`R2b/ee_calls_17.log`: 2026-11-16T12:45:59Z aef, 12:47:10Z s2). Four `ee.Initialize` session setups are logged: one per
  call, one for a first s2 attempt that failed while the request was built (`copyProperties` returns an `ee.Element`;
  `AttributeError` before any getInfo) and one for a `--build-only` run (request built and serialised locally, no getInfo).
  `geemap.geopandas_to_ee` makes no getInfo (read: .venv geemap/common.py:9013-9060, coreutils.py:726-800).
  The s2 summary first failed locally (single-band `toList` output is named `list`); it was rebuilt from the saved raw
  result with `--summarise-only`, without EE.
- `runs/R2b_20261027`: sha256 of all 184 files before the phase vs after: unchanged; added only
  `ee_calls_17.log` and the 7 files of `results/17_methods_facts/` (192 files). 17 was run twice; the second run
  (11cd75c, integer columns) changed only the formatting of `station_network.csv` (numerically equal; other tables and
  the log byte-identical).
- Unit check `tools/verify/test_17.py`: PASS (quantiles, shares, NN and nearest distances, window lengths,
  qualifying-station rule, station-position rule; hand-computed values).

## 3. Commands (read-only, run 2026-11-16 from the repo root)

- C1 `find data/raw -iname "*okres*" -o -iname "*district*" -o -iname "*hranic*" -o -iname "*ruian*" -o -iname "*admin*" -o -iname "*.gpkg" -o -iname "*.geojson"`
  → `data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` only; `find data/raw -iname "*.shp" -o -iname "*.zip"` → the LPIS shapefile only.
- C2 `find data/raw -type f | sed 's/.*\.//' | sort | uniq -c` → Identifier 87, cpg 1, csv 2135, dbf 1, parquet 4116, prj 1, shp 1, shx 1, xml 1.
- C3 `find data/raw/chmi -maxdepth 2`; files by pattern: `dly-*-T.csv` 709, `-TMI` 555, `-TPM` 433, `-TMInoc` 261, `meta*.csv` 4.
- C4 meta2 schedules: `.venv/bin/python -I -c` with `m = pd.read_csv('data/raw/chmi/metadata/meta2.csv', dtype=str, index_col=False)`,
  rows `OBS_TYPE == 'DLY'`, element in {TMI, TPM, T, TMInoc}, `END_DATE >= '2019-01-01'` and `BEGIN_DATE <= '2024-12-31'`,
  grouped by element × SCHEDULE → T `AVG,06:00,13:00,20:00` 273; TMI `20:00` 270; TMInoc `06:00` 261, `20:00` 4; TPM `06:00` 284.
- C5 district statistics: `pd.read_csv('runs/R2b_20261027/results/17_methods_facts/district_table.csv')` → `n_common_orchards`
  min 2, median 27.0, max 472; `(n_claimed_orchards > 0).sum()` 67.
- C6 SVAZITOST: `pd.read_csv('runs/R2b_20261027/results/04_validate_szif/parcel_scores.csv', usecols=['ID_DPB','KULTURANAZ','SVAZITOST','in_common'])`
  → dtype float64; common n 18633, NaN 0, min 0.0, median 4.15, max 36.24; quantiles {0.01: 0.46, 0.1: 1.22, 0.5: 4.15,
  0.9: 8.49, 0.99: 14.23}; zeros 2, > 45: 0, values with > 2 decimals: 0; `pyogrio.read_info` dtype float64; gpkg float64.
- C7 `aef_versions.csv` `first_image` isin `aef_versions_cz.csv` `system_index` → [False] × 6.

## 4. Items that remain UNVERIFIED

Status of the list at the end of `10_methods_facts_v2.md`:

| # | item (10) | status now |
|---|---|---|
| 1 | LPIS class counts before the area filter | **resolved** (1.2: 12,431 / 5,191 / 2,453) |
| 2 | inputs at AEF inference; TESSERA per-pixel independence | UNVERIFIED (literature, NOT CODE) |
| 3 | S2 reduction grid and B5/B8A resampling | **resolved** (1.4: EPSG:4326 at 10 m scale; nearest neighbour for the per-image 20 m band). That the median composite is computed from per-image values resampled to the request grid is EE's documented evaluation model; it was not probed separately |
| 4 | S2 collection versions / processing baselines | UNVERIFIED (not recorded). The 2026-11-16 probe reproduces the exported 2024 values of three orchards (max \|diff\| 1.7763568394002505e-15) |
| 5 | TMI 20:00 day convention against CHMI documentation | UNVERIFIED: the local CHMI files give the reading time (20:00) but no definition of the period; no documentation under data/raw |
| 6 | inter-station spacing | **resolved** (1.2) |
| 7 | SZIF eligible crops, damage threshold, verification | UNVERIFIED (NOT CODE) |
| 8 | whether 00c's first image per year represents the Czech tiles | **resolved**: it does not (C7), but all 126 Czech tiles are 1.0 / 2.1 (1.4) |
| 9 | software environment of the original export / extraction runs (2026-09-30 – 10-09) | UNVERIFIED |
| 10 | reproduction of the steps never re-executed (01, 09, 11 export/parse, CHMU_export, t01/t03 loops) | UNVERIFIED as a whole. Partial evidence: 01's ≥ 1,000 m² frame and geom_area_m2 reproduced from the shapefile (1.2 gate); 09's reduction reproduced for three orchards in 2024 (1.4) |

New in this phase:

| item | status |
|---|---|
| district boundary layer / district names | not available in the repository (1b); Fig. 1 needs an external layer (UNVERIFIED which) |
| meta4 FLAG2 = daily-file QUALITY | UNVERIFIED (code author's reading, 06:72-75; same 0-5 code range) |
| SVAZITOST unit | UNVERIFIED (1.3) |
| VYMERA unit | inferred from data (ha, 1.2), not documented |
