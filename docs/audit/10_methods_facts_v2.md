# 10 — Method facts v2 (code at HEAD e6bbd40, realised values from run R2b)

Phase 3c task 5, static audit, written 2026-10-27 by the pipeline-auditor. Read-only: no pipeline script
was run or imported, no EE or network call was made, nothing outside this file was written.

**Sources and conventions**
- Code = git HEAD `e6bbd40` (`git status`: only `docs/prompts/05_cleanup_R2b.md` untracked; `src/`, `config.py`
  clean). `path:line` refers to that code.
- `R2b/` = `runs/R2b_20261027/` (RUN_REPORT.md: HEAD e6bbd40, all 16 steps exit 0). Every realised number is
  copied at the precision stored in the file. "log:N" = line N of the named log file.
- v1 facts = `docs/audit/02_methods_facts.md` (M01–M20). Fix IDs = `docs/audit/07_v2_changes.md` (F0–F10);
  decisions D6–D8 (`docs/prompts/03_v2_implement.md`), D12–D15 (`docs/prompts/04_amendment_R2_3b.md`),
  D16–D22 (`docs/prompts/05_cleanup_R2b.md`).
- Draft = `<cloud-drive>/PhD/ARTICLE_/odeslani/Article_261016_MK.docx`
  (working draft 16 Oct 2026; text read with Python `zipfile`, read-only). Headings below are the draft's.
  Claim IDs (C..) refer to `docs/audit/claims_from_draft.md`. Draft values are never used as facts.
- Draft-statement status: **CORRECT**, **INCOMPLETE** (true, but omits a fact Methods needs),
  **OBSOLETE** (true for v1, false for v2), **WRONG** (false for the code that produced R2b),
  **NOT CODE** (literature or interpretation; the code cannot confirm it). Wrong/obsolete items carry an
  ID **W1…W14**; the list is in section "Summary of wrong / obsolete draft statements".
- Not re-executed in R1, R2 or R2b (outputs staged from the original runs, `docs/audit/run_plan_R2b.md` §2, §6):
  `01` (LPIS gpkg + AEF export), `09` (S2 export), `11` export/parse, `CHMU_export.py`, the `t01`/`t03`
  extraction loops. Their code at HEAD differs from the producing code only by the path refactor (F0, D2)
  and comments (F9f); that the HEAD versions would reproduce the data is UNVERIFIED (not run).

---

## 2.2 Parcel sample

**Implemented (code at HEAD)**
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Source | `data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp`; CRS asserted EPSG:5514 | config.py:30; src/01_lpis_national_to_ee.py:149-153 |
| Classes | by **name** `KULTURANAZ ∈ {"vinice", "ovocný sad", "chmelnice"}`, not by land-use code | 01:72, 157 |
| Geometry repair | `buffer(0)` if any invalid geometry; abort if still invalid | 01:162-172 |
| Area filter | **geometric** area in EPSG:5514 `geom_area_m2 = geometry.area ≥ 1000` (not attribute VYMERA) | 01:74, 185, 195 |
| Attributes kept | ID_DPB, KULTURANAZ, geom_area_m2, width_proxy_m, VYMERA, VYSKA, SVAZITOST, KU_KOD, OKRES_KOD, PRISL_OPZL, stability_flag | 01:78-90 |
| One geometry for all years | the same chunk FeatureCollections are reduced for every year 2019–2024 | 01:480-494 |
| Analysis population (v2-F3) | common AEF/TESSERA population = TESSERA-valid (section 3.1) AND finite AEF in all six years | src/common/population.py:37-54; src/04_validate_szif.py:321-350 |

**Realised (R2b)**
- National shapefile: 675,167 rows (R2b/results/13_controls_ci/run_log.txt:28).
- Sampling frame: 18,718 parcels = vinice 11,470, ovocný sad 4,800, chmelnice 2,448 (R2b/results/04_validate_szif/run_log.txt:23).
  The gpkg was staged unchanged from the original 01 run (sha256 4fcb15eb…a934, R2b/staged_inputs.csv row 2).
- Common population: 18,633 of 18,718 = vinice 11,428, ovocný sad 4,792, chmelnice 2,413; excluded 42 / 8 / 35
  (04 run_log.txt:32-38). Common orchards 4,792 = 2,219 claimed / 2,573 unclaimed, 75 districts (04 run_log.txt:39, 64).
- Class counts before the area filter: UNVERIFIED (01 prints them to stdout only; no saved log).

**Changes vs v1:** F3 — every parcel-level analysis now uses the 18,633-parcel common population
(v1: AEF 18,718 / 4,800 orchards, TESSERA 18,633 / 4,792). D16 — this also holds for AEF pixel level (12).

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "LPIS land parcels (DPB), state of 31 December 2024; vineyards, orchards and hop gardens; parcels ≥ 1,000 m², about ten 10 m pixels. [ADD: LPIS land-use codes.]" | INCOMPLETE | No land-use codes are used; classes are selected by KULTURANAZ name (01:72, 157). Area is geometric area in EPSG:5514 (01:185). "About ten 10 m pixels" holds for 10 × 10 m pixels; on the AEF parcel-mean grid (EPSG:4326, ≈ 10 × 6.5 m, section 3.1) the 1,000.35 m² probe parcel had a weight sum of 15.207843137255 cells (02_methods_facts.md, M16 addendum). |
| "n = 18,718 parcels: 11,470 vineyards, 4,800 orchards and 2,448 hop gardens. [ADD: n after the validity filter in Section 3.1.]" | INCOMPLETE (ADD answerable) | Frame correct (04 run_log.txt:23). Analysed n = 18,633: 11,428 / 4,792 / 2,413 (04 run_log.txt:34-38), for AEF **and** TESSERA (F3). |
| "Orchards are evaluated against the administrative reference; vineyards and hop gardens serve as context." | INCOMPLETE | All three classes also enter the positive control A1 and the dose-response models (13:653-712; 07 CONFIG `classes`, 07:73). |
| "The 2024 geometry is applied to all years …" | CORRECT | 01:480-494. |

---

## 2.3 Administrative reference

**Implemented**
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Input | `data/raw/szif_jarni_mrazy_2024.csv`, columns zadatel_kod_anon, komodita, ctverec, zkod_dpb, vymera_ha; read with `dtype=str` for ctverec/zkod_dpb | src/02b_join_szif_ground_truth.py:36, 52 |
| Key normalisation (v2-F6) | `strip().rstrip("/").lstrip("0")` on both SZIF `zkod_dpb` and LPIS `ZKOD_DPB` | 02b:45-48, 55, 65 |
| Join key | `CTVEREC.strip() + "|" + zkod_norm`, against the **whole national** shapefile; abort if the national key is not unique | 02b:59, 63-73 |
| Join | left merge SZIF → ID_DPB; unmatched rows logged with reason | 02b:76-105 |
| Aggregation | per ID_DPB: sum of vymera_ha, n commodities, n applicants | 02b:108-118 |
| Label | `label = ID_DPB ∈ szif_ground_truth_by_dpb.csv`; all labelled parcels must be orchards (hard check); expected 2,222 | src/04_validate_szif.py:63, 309-317 |
| Declared-area ratio (v2-F9c) | `szif_vymera_ha_total × 1e4 / geom_area_m2`, claimed orchards; median, quartiles, share > 1.05 | src/14_descriptives.py:62-79 |

**Realised (R2b)** — R2b/logs/01_02b.log:
- 3,044 SZIF records (log:1); 436 keys changed by normalisation (log:2); national key duplicates 0 (log:4).
- Matched 3,008 / 3,044 (98.8 %), unmatched 36, all `zkod_dpb_absent_in_ctverec` (log:6, 50-51).
- 2,360 unique DPB with a claim (log:92); 2,222 in the study set, all ovocný sad (log:96-102).
- Command `.venv/bin/python -I -c` (read-only, this audit): 538 anonymised applicants, 16 commodities; of the 138
  matched DPB outside the study set, 101 are "standardní orná půda", 34 "ovocný sad", 2 "plocha s kontejnery",
  1 "jiná kultura"; all 34 orchards have geometric area < 1,000 m² (max 975.810852330719 m²).
- In the common population: 2,219 claimed orchards; 3 claimed orchards are outside it (04 run_log.txt:39).
- Declared/parcel area, claimed orchards: all n = 2,222, median 0.9998, q25 0.9982,
  q75 1.0007, share > 1.05 0.0013501350135013501; common n = 2,219, median 0.9998
  (R2b/results/14_descriptives/C05_declared_area_ratio.csv rows 2-3) (values rounded in the release audit: disclosure control).

**Changes vs v1:** F6 (leading zeros) — 2,359 → 2,360 DPB, 2,221 → 2,222 claimed orchards (ID_DPB [redacted: parcel ID]);
F9c — C05 is now computed by code (v1: not computed); F3 — 2,219 claimed orchards in the analysed population.

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Linked to LPIS by ČTVEREC and ZKOD_DPB: 2,359 parcels, of which 2,221 are in the sample, all of them orchards, that is 46% of the orchards in the sample." | **OBSOLETE (W1)** | v2-F6: 2,360 DPB, 2,222 in the sample (01_02b.log:92, 96); 2,222/4,800 = 0.46291666666666664; analysed: 2,219/4,792 = 0.4630634390651085 (08_r1_vs_r2.csv C04c). Key normalisation (`rstrip("/")`, `lstrip("0")`) not described. |
| "The declared area usually equals the parcel area (median share 1.00), so a claim labels the whole parcel." | CORRECT | median 0.9998 (C05 file row 2). Ratio uses the sum over commodity rows of a DPB (02b:112). |
| "[ADD: eligible crops, damage threshold, verification by SZIF.]" | NOT CODE | The data contain 16 commodities incl. jahodník (strawberry; 104 records, matched DPB on "standardní orná půda", 01_02b.log:17, 35); threshold/verification UNVERIFIED. |

---

## 2.4 Embeddings

**Implemented**
| Item | AEF | TESSERA | Evidence |
|---|---|---|---|
| Product | `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`, bands A00–A63, EE project `[redacted: GEE project]` | geotessera `DATASET_VERSION="v1.1"`, `DATASET_VARIANT="dclimate"`, columns T000–T127 | config.py:1-4; src/tessera/config_tessera.py:20, 27, 31-35 |
| Annual image | `filter(calendarRange(y,y,"year")).mosaic()` | zarr store per UTM zone (`open_zone(lon=tile_lon)`), `read_region` per year | 01:480-483; src/tessera/extract_lib.py:149, 165 |
| Dequantisation | none in code; EE band type `double` | int8 + per-pixel scale dequantised **inside** geotessera `read_region`; the code does not rescale | results/11_aef_pixel_distances/run_log.txt:25; extract_lib.py:12-16 |
| Read dtype | CSV → float64 | parquet float32 → float64 | 04:148; 02_methods_facts.md M01 |
| Unit length | per pixel ≈ 1 (200 px, 2024: min 0.995015, max 1.005146); **parcel means not unit length** | parcel means not unit length | results/11_aef_pixel_distances/run_log.txt:27; R2b 04 run_log.txt:17-22; R2b t02 run_log.txt:115-135 |
| L2 normalisation (v2-F8) | only before `d_mahal` (and 05 `d_mahal_B4`); cosine scores on raw vectors | before Euclidean scores and `d_mahal`; cosine scores on raw vectors | 04:394-401; 05:370-375; src/tessera/t02_validate.py:584-588 |

**Realised (R2b)**
- AEF parcel-mean L2 norms (min / median / max): 2019 0.900969 / 0.986256 / 0.999154 … 2020 min 0.898019 …
  2022 max 0.999395 (04 run_log.txt:17-22).
- TESSERA parcel-mean L2 norms before the filter: 2019 min 4.453980, max 28.614857 (2021 NaN present); after the
  filter 2021 4.842727–24.350983 (t02 run_log.txt:115-135).
- AEF version per year (00c, first image of the global collection per year): DATASET_VERSION 1.0,
  MODEL_VERSION 2.1 for 2019–2024 (R2b/results/00c/aef_versions.csv rows 2-7).
- TESSERA registry: section "External-data facts".

**Changes vs v1:** F8 (normalisation before d_mahal / Euclidean); F9d/e (00c now writes `aef_versions.csv`; v1
printed only, so C06 "dataset 1.0, model 2.1" was UNVERIFIED in v1).

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "AEF annual embeddings (V1; dataset 1.0, model 2.1): 64 dimensions, 10 m, 2019–2024 … unit-length vectors." | **WRONG in part (W2)** | Versions now evidenced (aef_versions.csv). 64 bands (04 run_log.txt:6). "Unit-length" holds per pixel only; the analysed parcel means have norms 0.898019–0.999395 (04 run_log.txt:17-22). Caveat: 00c reads `filterDate(...).first()` (00c:58), i.e. one image per year, not the Czech tiles. Inputs at inference (S2 L1C, S1 GRD, Landsat 8/9): NOT CODE. |
| "TESSERA v1.1 (dclimate run [ADD: explain the term]): 128 dimensions, 10 m, 2019–2024, retrieved with geotessera; computed for each pixel independently …" | INCOMPLETE | "dclimate" = geotessera registry variant described as "Complete global run" (results/tessera/t00_pilot/run_log.txt:59-60); 128 bands (t00 log:66). Per-pixel independence: NOT CODE. |
| "AEF encodes the neighborhood of each pixel, whereas TESSERA is computed per pixel …" | NOT CODE | Literature claim. |
| "v1.1 is used because TESSERA v2 is still under development; a v2 dataset for Czechia has been requested and will be run as a robustness check." | NOT CODE (pending) | t00 probe: v2.0/2B-L~beta1 valid at the Czech probe points only in 2024, nodata 2019–2023 (t00 log:34, 46-50). No v2 run exists (section 3.8). |
| "[ADD: dequantization and normalization applied to each product.]" | ADD answerable | Table above. |

---

## 2.5 Sentinel-2

**Implemented** (src/09_s2_export.py; run once, 2026-10-05, not re-executed)
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Collections | `COPERNICUS/S2_SR_HARMONIZED` linked with `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`, both `filterBounds` bbox [12.0, 48.5, 19.0, 51.1] | 09:72-73, 82, 249-255 |
| Cloud mask | `cs_cdf ≥ 0.60` per pixel | 09:74-75, 261 |
| Reflectance | × 0.0001 (B4, B5, B8, B8A) | 09:76-77, 262 |
| Indices (per image) | NDVI = normalizedDifference(B8, B4); CIre = B8A / B5 − 1 | 09:263-264 |
| Windows (end inclusive, +1 day) | PRE 03-15..04-16, POST1 05-01..05-31, POST2 06-01..06-30, SUMMER 07-01..08-15 | 09:85-90, 273 |
| Composite | per-pixel **median** of the per-image indices; `NOBS_w` = per-pixel count of valid NDVI observations | 09:274-282 |
| Parcel value | `reduceRegions(mean, scale=10, tileScale=4)`, no `crs`: NOBS is a parcel **mean** of pixel counts | 09:415-416 |
| Reduction grid | not set in code; by analogy with the AEF probe (EE default projection of a composite) probably EPSG:4326 at 10 m scale | UNVERIFIED (no probe for S2) |
| Export | 6 years × 10 chunks to Drive `frost_gfm_2026_s2`; manual download to `data/raw/s2_exports/` (60 CSV + 1 other file in the folder) | 09:98, 415-425; `ls data/raw/s2_exports \| wc -l` = 62 |

**Changes vs v1:** none in 09 (F0/F9f text only). **Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Sentinel-2 SR Harmonized in Google Earth Engine, clouds masked with Cloud Score+ (cs_cdf ≥ 0.6)." | CORRECT | 09:72-75, 261. |
| "NDVI and CIre median composites in four windows per year: PRE (15 March–16 April), POST1 (May), POST2 (June) and SUMMER (1 July–15 August)." | CORRECT, INCOMPLETE | Median of per-image indices (not index of a reflectance median); NOBS is a parcel-mean pixel count (09:274-282, 415-416). |
| Table 1 "10–20 m" | CORRECT | B5/B8A are 20 m bands; resampling method not set in code (EE default; UNVERIFIED which). |

---

## 2.6 Meteorological fields

**Implemented** (src/06_chmi_frost_dose.py, run `--step4`)
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Elements | dose: TMI (median sensor height 2.000 m) and TPM (0.050 m); GDD: T (`TIMEFUNC == "AVG"`) | 06:101, 400; R2b/results/06_chmi/run_log.txt:59, 65, 71 |
| Reading time | TMI `TIMEFUNC=20:00`, used as stamped (24 h ending 20:00 = the code author's reading; against CHMI documentation UNVERIFIED); TPM 06:00 | 06 run_log.txt:150-152 |
| Quality | values with QUALITY ∈ {2, 4} dropped; letter flags not used | 06:75, 403; run_log.txt:130, 142 |
| Station positions / elevation | meta1 `GEOGR1/GEOGR2`, `ELEVATION` for the period valid in 2019–2024; **no clip to Czechia** (bbox flag only) | 06:222-279; run_log.txt:40-47 |
| Completeness | station enters an element × year × window only if it has a valid value on ≥ 90 % of the window's days | 06:85, 525-534 |
| Interpolation (per day) | OLS `value ~ a + b·elevation`, plus IDW of residuals (k = 8, power 2), at the parcel **centroid** (EPSG:5514); parcel elevation = LPIS `VYSKA`; days with < 5 stations skipped | 06:87-88, 686, 705-714, 717-742, 776-799, 837 |
| CV (v2-F9a) | strict leave-one-station-out: regression refitted without station i, residuals of the other stations from that refit, IDW of the k nearest other stations; RMSE pooled over all (day, station) errors of the window | 06:745-773, 802-805, 886-892 |
| Frost dose | `fdd = Σ_days max(0, −T_day)` of the interpolated daily field; also min and days < −2 °C | 06:906-913 |
| Windows | frost window 1 Apr–15 May (all years); event window 17–27 Apr 2024 (`_ev` columns, separately interpolated with its own qualifying stations) | 06:77-78, 102-105, 855-858 |
| GDD | Σ max(0, T − 5) over 1 Jan–16 Apr per station, the station sums interpolated with the same regression + IDW; Step-3 diagnostic now also ends 16 Apr (v2-F9b) | 06:79-83, 106, 918-940 |
| Nearest station | distance parcel centroid → nearest station with any 2019–2024 TMI/TPM data | 06:841-848 |

**Realised (R2b)**
- Stations ≥ 90 % complete: TMI 245, 250, 254, 255, 255, 255 (2019–2024); TPM 231, 235, 237, 237, 239, 239;
  T (GDD) 244, 250, 254, 254, 254, 256; event window TMI 255, TPM 239 (R2b/results/06_chmi/interp_cv.csv
  col n_qualifying_stations, rows 2-21).
- Strict LOSO RMSE (°C), TMI frost window: 1.75872480435142 (2019), 2.0679585696835825 (2020),
  1.4664952094617831 (2021), 1.6933804556438363 (2022), 1.3793157996559984 (2023), 1.8373690989249922 (2024);
  TMI event window 1.2593771290575952; TPM 1.620214081677666–2.1383664771551003, TPM event 1.6600154802755138
  (interp_cv.csv col rmse, rows 2-15).
- Parcel → nearest station: median 7.900 km, P10 3.413, P90 12.455, min 0.097, max 21.085 (06 run_log.txt:534).
- frost_dose_parcels.csv: 112,308 rows (18,718 × 6) (06 run_log.txt:449); identical to R1 (RUN_REPORT F.3).

**Changes vs v1:** F9a (CV now strict LOSO; every RMSE row decreased, 07_v2_changes.md F9 "Observed in R2");
F9b (Step-3 GDD diagnostic end date 15 → 16 Apr); parcel fields unchanged.

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "… about 255 stations with at least 90% complete records, typically about 8 km apart." | **WRONG in part (W3)** | "90 % complete" is per element × year × window, and the count varies: TMI 245–255, TPM 231–239, T 244–256 (interp_cv.csv). "About 8 km apart" is not what the code measures: 7.900 km is the median **parcel-to-nearest-station** distance (06:841-848; run_log.txt:534); inter-station spacing is not computed (UNVERIFIED). |
| "Interpolation to parcels: regression on elevation plus inverse-distance weighting of the residuals; leave-one-station-out RMSE of TMI 1.39–2.08 °C, and 1.27 °C in the event window." | **OBSOLETE (W4)** | Method correct (k = 8, power 2, centroid, VYSKA). v2-F9a strict LOSO: TMI 1.3793157996559984–2.0679585696835825, event 1.2593771290575952 (interp_cv.csv); the draft values are the v1 semi-LOSO values. |
| "Derived per parcel and year: growing degree days (GDD; base 5 °C, 1 January–16 April), the air-frost dose (TMI degree-days below 0 °C, 1 April–15 May) and the ground-level frost dose computed in the same way from TPM." | CORRECT, INCOMPLETE | 06:79-83, 106, 906-913; GDD is interpolated from station sums of daily mean T, the dose from daily interpolated minima. |
| Table 1 "About 255 stations, interpolated to parcels" | INCOMPLETE | as W3. |

---

## 2.7 The April 2024 event

**Implemented:** parcel distributions in `06 step4_report` over **all 18,718 parcels, all classes** (06:979-1027);
C14 share in src/14_descriptives.py:82-104 (`np.isclose(dose, dose_ev, rtol=0, atol=1e-9)`, 2024, per class,
all and common population).

**Realised (R2b/results/06_chmi/run_log.txt:500-519; R2b/results/14_descriptives/C14_event_window_share.csv)**
| Quantity | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|
| GDD median (°C·d) | 156.515241 | 154.734166 | 78.311383 | 116.553386 | 137.035153 | 346.884802 |
| tmi_fdd median | 3.599751 | 27.868300 | 24.789877 | 17.300462 | 14.171023 | 5.436583 |
| tpm_fdd median | 32.043618 | 97.487360 | 72.627402 | 49.971898 | 39.001882 | 24.336185 |

Share of 2024 parcels whose whole frost-window dose lies in 17–27 Apr: **TMI** all classes 0.9985575381985254;
chmelnice 1.0, ovocný sad 0.994375, vinice 1.0 (rows 2-5); **TPM** all 0.5045410834490864, chmelnice
0.1417483660130719, ovocný sad 0.3120833333333333, vinice 0.6625108979947689 (rows 10-13).

**Changes vs v1:** F9c (C14 computed by code; v1 NOT_COMPUTED_BY_CODE). Values unchanged.

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "GDD, parcel median: 347 °C·d in 2024 against 78–157 °C·d in 2019–2023." | CORRECT | table above; medians over all 18,718 parcels, all classes (not orchards, not the common population). |
| "Air-frost dose, parcel median: 5.4 °C·d in 2024, 3.6 °C·d in 2019 and 14–28 °C·d in 2020–2023; the ground-level dose was the lowest of the six years (24.3 against 32–97 °C·d)." | CORRECT | table above (same population caveat). |
| "In 2024 the entire frost dose of the window fell between 17 and 27 April in 99.4–100% of parcels." | **WRONG as worded (W5)** | Holds for the **air** dose (TMI: 0.994375–1.0 by class); for the ground dose (TPM) only 0.1417483660130719–0.6625108979947689 (C14 file). The sentence must name TMI. |

---

## 3.1 Change scores (Fig. 3: workflow)

**Implemented**
| Step / parameter | Implementation | Evidence |
|---|---|---|
| AEF parcel extraction | `reduceRegions(Reducer.mean(), scale=10)`, no `crs`, no `tileScale`, client-side literal FCs of 2,000 parcels in EPSG:4326 → EE default grid EPSG:4326 at 10 m scale (≈ 10 × 6.4–6.6 m), coverage-weighted, partial pixels with weights in steps of 1/255 | 01:95, 314, 488; 02_methods_facts.md M16 addendum |
| AEF grid sensitivity (v2-F5, read-only EE, 200 orchards) | Spearman ρ native-UTM vs default grid: d_event_m 0.9989979749493738, p_Y pooled 0.9991585831585832, min per year 0.9974454361359035 → no re-export, limitation | runs/F5_20261023/f5_summary.csv rows 2-13; f5_decision.txt |
| TESSERA parcel extraction | parcels grouped by the 0.1° tile of their centroid (587 tiles); bbox + 20 m read in the tile's native UTM zone; exactextract `mean` (coverage-weighted) and `count` (= n_pixels_weighted); raster not reprojected | extract_lib.py:9-21, 43, 46-79, 145-201; results/tessera/t01_extract/run_log.txt:11 |
| Validity rule (shared, v2-F3) | valid ⇔ in **all six years incl. 2024**: no NaN embedding AND `n_pixels_weighted ≥ 0.5 ×` own six-year median; label-free; defines the common population for AEF and TESSERA | population.py:34-54; 04:321-350; t02:464-479 |
| Centroids | c_−Y = mean of e_b over B∖{Y} (4 years); c_B = 5-year mean; **never renormalised** | 04:385-392; embed_eval.py:173-186 |
| p_Y (= loo_d_Y, pseudo score) | cos_dist(e_Y, c_−Y), Y ∈ 2019–2023 | 04:391 |
| m_Y (v2-F1) | cos_dist(e_2024, c_−Y) | 04:392 |
| **d_event_m** (primary, E1) | mean_Y m_Y | 04:410 |
| z_m, d_excess_m (secondary) | z_m = (d_event_m − mean_Y p_Y) / sd_Y(p_Y, ddof = 1), NaN if sd = 0; d_excess_m = d_event_m − mean_Y p_Y | 04:402-413 |
| d_raw, z_parcel, d_excess (descriptive) | d_raw = cos_dist(e_2024, c_B); z_parcel = (d_raw − mean p_Y)/sd(p_Y); d_excess = d_raw − mean p_Y | 04:393, 406-408 |
| d_mahal | change vectors of **L2-normalised** parcel vectors (v2-F8); Ledoit–Wolf fit on the pooled baseline change vectors of the **common orchards** (labels not used); Mahalanobis norm of the 2024 change vector | 04:396-424; t02:584-614 |
| Cosine | 1 − a·b/(‖a‖‖b‖) on raw vectors | embed_eval.py:21-24 |
| TESSERA Euclidean | on L2-normalised parcel vectors, centroids of the normalised vectors (not renormalised) | t02:531-536, 584-588 |
| F10 scores (amendment A) | fd_Y = cos_dist(e_Y, e_{Y−1}), Y = 2020–2024; placebo plc_* (event 2023, B_p = 2019–2022); x21_* (B' = 2019, 2020, 2022, 2023) | embed_eval.py:166-208; 04:441-444; t02:617 |
| Orientation | higher score = more change = damage-like; no sign flip | v2_analysis_plan.md §2; embed_eval.py:102-104 |

**Realised (R2b):** sd(p_Y) = 0 for 0 parcels (04 run_log.txt:58; t02 run_log.txt:233-234); Ledoit–Wolf
AEF 23,960 × 64, shrinkage 0.000528 (04 run_log.txt:60-61); TESSERA 23,960 × 128, shrinkage 0.001099
(t02 run_log.txt:236-237); TESSERA excluded 85 / 18,718 (vinice 42, ovocný sad 8, chmelnice 35;
t02 run_log.txt:122-127); 25 flagged parcel-years in 6 tile-years re-read over the network (Step 0b): all confirmed
source nodata (t02 run_log.txt:65-107; R2b/network_calls.log).

**Changes vs v1:** F1 (matched scores; d_event_m primary, d_raw descriptive); F3 (validity rule shared, common
population, LW fit on common orchards); F8 (L2 normalisation before d_mahal / Euclidean; cosine bit-identical);
F10 (fd, placebo, excl-2021 score columns); F5 (grid limitation documented, no re-export).

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Parcel extraction: AEF by GEE reduceRegions mean; TESSERA by exactextract coverage-weighted mean." | INCOMPLETE | AEF on EPSG:4326 grid ≈ 10 × 6.5 m, coverage-weighted; TESSERA on native UTM (M16 addendum; F5). |
| "The validity filter excludes 85 parcels." | **OBSOLETE (W6)** | Count correct, but v2-F3 applies it to **both** models (common population 18,633), it uses all six years incl. 2024, and it removes 8 orchards (t02 run_log.txt:122-127; 04 run_log.txt:32-38). |
| "For each parcel, a centroid of the baseline embeddings (2019–2023); cosine distance to it." | **OBSOLETE (W7)** | Primary scores use leave-one-out 4-year centroids c_−Y for both event (m_Y) and pseudo (p_Y) scores (04:389-392, 410); the 5-year centroid is used only for the descriptive d_raw. |
| "d_raw: distance of 2024 to the centroid of all five baseline years. loo_d_Y (pseudo-years): distance of year Y to the centroid of the other four baseline years (leave-one-out)." | **OBSOLETE (W8)** | Definitions correct, but the primary event score is d_event_m = mean_Y cos_dist(e_2024, c_−Y) (v2-F1, plan §2–3); d_raw is descriptive (13:323-326). |
| "Variants: z_parcel, d_excess, d_mahal (Ledoit–Wolf covariance of the baseline change vectors of orchards). [ADD: define z_parcel and d_excess.]" | **OBSOLETE (W9)** | v2: z_m, d_excess_m are the secondary variants; their AUCs are descriptive and not compared with 0.5 (plan §7.2); z_parcel / d_excess descriptive; d_mahal uses L2-normalised vectors and the common orchards (04:396-424). Formulas: table above. |
| "Why the ICERS Z-score … was replaced …" | NOT CODE | No "ICERS" anywhere in src/ (M09; re-checked with `grep -rni` on src/ and tools/ at HEAD, no hit). |
| "Metric: for two unit vectors, the spectral angle …, squared Euclidean distance … and change-vector magnitude … give identical AUCs; for AEF, this holds only if the baseline centroid is renormalized [ADD: state whether it is] …" | **WRONG implication (W10)** | Centroids are **not** renormalised (04:387; embed_eval.py:175) and parcel vectors are not unit length for either model (AEF 0.898019–0.999395; TESSERA 4.453980–28.614857). The equivalence therefore does not hold; empirically TESSERA E1 cosine 0.5813418003781085 vs Euclidean 0.5801622311632492 (R2b/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv rows 2, 5). Cosine is invariant to vector scale, so renormalising would change no cosine score (02_methods_facts.md M02). |

---

## 3.2 Validation design

**Implemented**
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Label | claimed = ID_DPB in the SZIF table; orchards only | 04:309-317 |
| District | LPIS `OKRES_KOD` (from the 2019 AEF CSV = gpkg attribute); no district names in the data | 04:52, 178-179; R2b/results/15_district_influence/run_log.txt:4 |
| Eligible districts | ≥ 20 claimed AND ≥ 20 unclaimed common orchards; fixed once (`common_eligible_districts.csv`) and asserted for every AEF/TESSERA score, contrast and F10 row | population.py:84-98; 04:342-349; 13:285-290, 331, 349; t02:662-666; controls.py:778-779 |
| Within-district AUC | AUC_k = Mann–Whitney with ties 0.5; point = Σ w_k AUC_k / Σ w_k, w_k = n1_k·n0_k | embed_eval.py:81-162; agg_eval.py:413-416, 476-478 |
| **E1** | within-district AUC of d_event_m (2024) | 13:325-336; t05:325-337 |
| **E2** (v2-F1) | Contrast_m = Σ_k w_k mean_Y [AUC_k(m_Y) − AUC_k(p_Y)] / Σ_k w_k, one set of two-stage draws for all 10 arrays (paired) | agg_eval.py:631-697; 13:345-354 |
| Two-stage bootstrap (v2-F2a) | stage 1: multinomial draw of the K eligible districts, `default_rng(42)`; stage 2: for every drawn copy j of district k in replicate r an **independent** class-stratified multinomial resample, `default_rng([42, r, k_code, j, class])`; each copy weighted w_k; B = 2,000; 95 % percentile interval; CI_fixed (stage 1 only) also reported | agg_eval.py:325-375, 378-435, 441-499; 13:105-107 |
| Pooled AUC (context) | 04: all common orchards (75 districts), district block bootstrap (districts multinomial, each parcel weighted by its district's draw count), B = 2,000, seed 42; 05 R2: pooled AUC over the eligible-district orchards only | 04:204-212, 459-491; 05:540 |
| Decision rule (v2-F4, D8) | label "DECISION RULE (formulated 2026-10-07/12, after preliminary results)"; (i) 2024 AUC > 0.5, (ii) contrast > 0, (iii) z-version AUC > 0.5, each under the point and the two-stage-lower-bound reading; NaN → False; **secondary table**, no binary verdict | agg_eval.py:91-95, 832-849; 13:378-394 |
| Interpretation rule (amendment A) | E2 read as event-specific only if E2, Contrast_fd and D_placebo all point positive | v2_analysis_plan.md §7.2 |
| F10 contrasts | Contrast_fd (fd_2024 vs fd_2020..2023, `contrast_vs_pseudo`); placebo_2023 (matched, B_p); D_placebo = E2 − placebo with CI from paired replicates; excl_2021 (matched, B'); same label/district arrays and seed as E1/E2 | controls.py:762-850; 13:368-374 |
| Label-noise translation (F10d) | U / (1 − a − b), U = upper two-stage bound of E2 and of Contrast_fd, a, b ∈ {0, 0.1, 0.2, 0.3} | controls.py:757-759, 840-850 |

**Realised (R2b)** — eligible districts 19 (list in "External-data facts"); E1/E2 population n = 4,792, 2,219 claimed,
share covered 0.6343906510851419 (MAIN_auc_two_stage.csv rows 2):
| Estimand | AEF | TESSERA | Evidence |
|---|---|---|---|
| E1 | 0.5194952090099698 [0.4690549345136519, 0.5767030264283335] | 0.5813418003781085 [0.5250053420532047, 0.6251973697818519] | 13 / t05 MAIN_auc_two_stage.csv row 2 |
| E2 | 0.01758204469436242 [-0.025539864439479466, 0.053099828647664646] | 0.021479470648116727 [-0.03721600508507253, 0.07626121384555472] | 13 / t05 MAIN_contrast.csv row 2 |
| Contrast_fd | 0.00022621875353467935 [-0.054004904946638066, 0.054410023751259716] | -0.019796160744582902 [-0.08064517388858113, 0.038376417343418685] | MAIN_contrast.csv rows 4 / 6 |
| D_placebo | 0.03824874367799391 [-0.020294504170736593, 0.08981615882365196] | 0.06285124501106865 [-0.0014234585581348082, 0.12251082746186805] | rows 6 / 8 |
| Decision rule | all_point True, all_ci_low False | cosine: all_point True, all_ci_low False (cond1 CI True) | MAIN_decision_rule.csv row 2 |
These equal R2 (RUN_REPORT F.8: 13/t05 MAIN files identical). Pooled AUCs 2024 (04, all common orchards):
0.341468 (d_mahal) – 0.479250 (d_event_m) (04 run_log.txt:75-81). Pooled 2021 pseudo-year: 04 all orchards
0.6549126042322191 (A_control_pseudo_years.csv row 4) vs 05 eligible-district orchards 0.6553528760468915
(R2_stratified_auc.csv row 4): two different "pooled" definitions exist.

**Changes vs v1:** F1 (E1/E2 replace d_raw and the unmatched contrast); F2a (independent stage-2 copies); F3
(common population, fixed eligible set); F4 (rule label, both readings, secondary); F10 (Contrast_fd, placebo,
D_placebo, excl_2021, label noise). Plan §3: no binary verdict, no p-value threshold.

**Draft statements**
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Label = SZIF claim (orchards only)." | CORRECT | 04:309-317. |
| "Pooled AUC with a district block bootstrap is reported only for context." | CORRECT | 04:459-491 (B = 2,000, seed 42). |
| "Primary: AUC stratified within districts. Eligible districts have ≥ 20 claimed and ≥ 20 unclaimed orchards; weights n1·n0." | INCOMPLETE | Primary estimands are E1 (AUC of d_event_m) and E2 (matched contrast) (plan §3); the eligible set is fixed once on the common orchards (19) and asserted. |
| "Pseudo-year controls: each year 2019–2023 is treated as a pseudo-event year." | INCOMPLETE | p_Y vs the matched event score m_Y with the same reference years (E2), plus F10 controls. |
| "Two-stage bootstrap (districts, then parcels within districts; B = 2,000; seed 42)." | CORRECT, INCOMPLETE | v2-F2a independent stage-2 resamples per drawn copy, seeds `[42, r, k, j, class]` (agg_eval.py:368-375). |
| "Pre-declared decision rule [ADD: when and where it was declared], with three conditions: the lower CI bound of the 2024 AUC > 0.5; the contrast against the pseudo-years > 0 [ADD: point estimate or lower CI bound]; the z-version > 0.5 [ADD …]." | **OBSOLETE (W11)** | v2-F4/D8: not pre-declared; labelled "formulated 2026-10-07/12, after preliminary results" (agg_eval.py:95; first written for the pixel test, 02_methods_facts.md M19); reported under both readings as a secondary table (agg_eval.py:832-849); the primary result is E1/E2 with CIs and no verdict (plan §3), read with the amendment-A rule (§7.2). |

---

## 3.3 Sentinel-2 comparison

**Implemented** (src/10_s2_validate.py, src/13_controls_ci.py)
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Exclusion | NDVI_w and CIre_w set to NaN if NOBS_w < 2 or either index is missing (joint mask) | 10:105, 342-373 (356) |
| lvl | X_w,2024 − nanmean_b X_w,b; NaN if < 3 valid reference years | 10:106, 386-400 |
| did | (X_w,2024 − X_PRE,2024) − nanmean_b (X_w,b − X_PRE,b); NaN if < 3 valid | 10:402-410 |
| 12 scores | {lvl, did} × {NDVI, CIre} × {POST1, POST2, SUMMER}; PRE is the did reference only | 10:102-104, 119-120 |
| Pseudo-years | Y vs B∖{Y} (leave-one-out) | 10:427-429; confirmed by 13:449-471 |
| Matched event (v2-F1) | `{score}_event{Y}` = 2024 vs B∖{Y}; `{score}_eventm` = mean of the five, NaN unless all five finite | 10:433-473 |
| Direction | damage_score = −score, fixed in advance | 10:34-39, 566; 13:502 |
| Population (D7) | per score: common orchards with a finite score; eligible districts per population (not the common 19) | 10:544; 13:412, 481, 499-504 |
| S2 E1 / E2 analogues | AUC of `{score}_eventm`; matched contrast of `{score}_event{Y}` vs `{score}_pseudo{Y}` on orchards with all 10 arrays finite | 13:498-540 |
| Constructed z_m | (eventm − mean pseudo) / sd(pseudo, ddof = 1), ≥ 3 non-NaN pseudo-years; damage_z = −z | controls.py:437-470; 13:544-558 |
| Paired with AEF (D7) | AEF d_event_m (13) and TESSERA d_event_m_cosine (t05) on each S2 population with the same draws, plus the paired difference | 13:505-520; MAIN_s2_paired.csv |

**Realised (R2b/results/13_controls_ci/MAIN_auc_two_stage.csv, `kind = event`, `*_eventm` rows):** n 3,827–4,758,
eligible districts 17–19; AUC 0.45890207035544156 (did_NDVI_POST1, row 91) – 0.477567639560105 (did_CIre_POST2,
row 123); matched-contrast populations n 2,647–4,580 with 13–19 eligible districts (MAIN_contrast.csv rows 8-19);
orchards with < 3 pseudo-years for z_m: 109–2,645 per score (13 run_log.txt:167-189).

**Changes vs v1:** F1 (eventm, matched contrast, z_m from eventm); F3/D7 (common orchards ∩ finite score; AEF paired
on the same parcels). Draft statements:
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "lvl: level anomaly against the baseline. did: difference-in-differences against the PRE window." | INCOMPLETE | Formulas above; the event score of record is the matched `{score}_eventm`; the 5-year-reference score is descriptive (`kind = event_unmatched`). |
| "Direction fixed in advance (damage = lower index)." | CORRECT | 10:34-39. |
| "Requires at least two valid observations per window (NOBS ≥ 2) and ≥ 3 valid baseline years." | CORRECT, INCOMPLETE | NOBS is the parcel mean of per-pixel NDVI counts (09:281, 415); eventm additionally needs all five matched versions finite. |

---

## 3.4 Dose–response

**Implemented** (src/07_dose_response.py; TESSERA analogue t02 Analysis D; S2 analogue 10 Step 4)
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Response | log(dist); dist = p_Y (loo_d_Y) for 2019–2023, **d_raw** for 2024 (D12: within-year comparisons) | 07:267-279, 297 |
| Population | common population (v2-F3): 111,798 parcel-years; all three classes | 07:299-304; R2b 07 run_log.txt:20 |
| Standardisation | tmi_fdd, tpm_fdd, gdd, SVAZITOST z-scored within (year, class), ddof = 1; `_ev` doses within class, 2024 only | 07:316-335 |
| Models | `smf.mixedlm(..., groups=OKRES_KOD).fit(reml=False)` (ML), one fit per class × year; M0 `log_dist ~ gdd_z + SVAZITOST_z`; M1 `log_dist ~ gdd_z + dose_z + gdd_z:dose_z + SVAZITOST_z`, dose = tmi_fdd or tpm_fdd (2024 also tmi_fdd_ev, tpm_fdd_ev); VYSKA excluded | 07:377-405, 441-479 |
| Test | LRT χ², df = 2 (difference of fixed-effect counts) | 07:481-497 |
| 2024 vs pseudo-year slopes | per-year coefficients written (D1_coefficients.csv) and plotted; **no formal comparison** | 07:520-526, 653-679 |
| D3 (label vs dose) | orchards 2024: pooled AUC (district block bootstrap) and within-district AUC (19 districts, CI_fixed) of tmi_fdd, tpm_fdd, _ev, −tmi_min, gdd | 07:562-647 |

**Realised (R2b/results/07_dose_response):** orchards n = 4,792, 75 districts per year; vinice 11,428 / 38;
chmelnice 2,413 / 10 (run_log.txt:164-251); 1 M0 fit (chmelnice 2023) needed an lbfgs retry that was rejected as
degenerate (run_log.txt:228). D3 within-district AUC: tmi_fdd 0.46991290577988915, tpm_fdd 0.42050026661495954,
gdd 0.5735534118635578; pooled tmi_fdd 0.6101022736368433, tpm_fdd_ev 0.6941637663769092 (D3_label_vs_dose.csv).

**Changes vs v1:** F0, F3 (common population). Method unchanged (D12).
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Mixed models per class × year: M0 vs M1 (+ dose + GDD × dose), random intercept for district." | CORRECT, INCOMPLETE | Not stated: log response, SVAZITOST covariate, ML, z within (year, class), two dose variables fitted separately, 2024 response = d_raw (unmatched). |
| "The dose is interpolated from about 255 stations, so the parcel-level p-values are not interpretable." | NOT CODE | Interpretation; station counts as in 2.6. |
| "The 2024 slope is compared with the pseudo-year slopes." | INCOMPLETE | Descriptive only (coefficient table, figure); no test in code (07:653-679). |

---

## 3.5 Aggregation test

**Implemented** (11, t03 per-pixel distances; 12, t04 aggregation; src/common/agg_eval.py)
| Step / parameter | AEF | TESSERA | Evidence |
|---|---|---|---|
| Pixel distance | cosine per pixel; 2019–2023 vs LOO 4-year pixel centroid; **2024 vs 5-year centroid** (unmatched; plan §4.6 limitation) | same | 11:311-321; t03:426-442 |
| Validity | pixel valid in all six years | pixel coverage ≥ 0.5 in all years | 11:304-305; t03:120, 494 |
| Grid / membership | one EPSG:32633 10 m grid for all of Czechia, `toList` (pixel centre in polygon), tileScale 4 (retries 8) | native UTM of the tile, exactextract coverage ≥ 0.5 | 11:168-170, 518-519; t03:20, 120 |
| Storage | int32 round(d·1e6) → /1e6 | float | 11:337 |
| Aggregates | pmean, pmed, p90, exc = share of pixels with d > τ; V0 all pixels, V1 pixel centre ≥ 10 m from the parcel boundary (Shapely distance in EPSG:5514, no negative buffer); n_px < 5 → NaN | same | agg_eval.py:97-163; 11:1227-1251; t03:776-800 |
| τ | 95th percentile of V0 orchard pixel distances pooled over 2019–2023 (no label, no 2024) | same | agg_eval.py:169-191; 12:312-321; t04:406 |
| z | (s_2024 − mean s_B)/sd(s_B, ddof = 1); NaN if any year NaN | same | agg_eval.py:197-236 |
| Evaluation | stratified AUC with two-stage CI; contrast = **unmatched** `contrast_vs_pseudo`; primary score pmean_V0; decision rule under both readings | same | 12:100, 463-495; agg_eval.py:561-625 |
| Population (D16) | common orchards with ≥ 1 pixel row; eligible districts asserted = common 19 | t02-valid orchards (= common) | 12:211-299; t04 run_log.txt:188-206 |
| Sensitivity (v2-F5) | `--exclude-east-of-18`: drop parcels with centroid lon > 18.0 | — | 12:122-126, 647-660 |

**Realised (R2b)**
- AEF: pixel rows of common parcels 3,229,616 (18,632 parcels); orchard rows 1,215,068 (4,792 orchards); τ =
  0.09826000034809113 (R2b/results/12_aggregation_test/run_log.txt:39-40; tau.txt). pmean_V0 contrast n = 4,792,
  19 districts; pmean_V1 n = 3,891, **16** districts (AGG_contrast.csv rows 3, 7).
- East-of-18 sensitivity: 273 parcels dropped, orchards 4,792 → 4,521, 19 districts, τ = 0.09839800000190735
  (sens_excl_east18/run_log.txt:41-44; tau.txt).
- TESSERA: 112 parcels with no valid pixel in any year (t04 run_log.txt:33-34); orchard rows 1,211,960 (4,792
  orchards); τ = 0.22246361076831817; 1 orchard NaN in 2024 (n_px < 5) → pmean_V0 contrast n = 4,791; pmean_V1
  n = 3,892, 16 districts (t04 run_log.txt:192, 211, 222; AGG_contrast.csv rows 3, 7).
- One AEF parcel has zero pixels (ID [redacted: parcel ID], vinice; results/11_aef_pixel_distances/zero_pixel_parcels.csv).

**Changes vs v1:** D16 (AEF pixel analysis on the 4,792 common orchards; R2 used 4,800); F4 (both readings); F5
(east-of-18 sensitivity). Pixel definitions unchanged (F1 not applied at pixel level, 07 open item 4).
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Per-pixel distances first, then aggregation per parcel: mean, median, 90th percentile, share of pixels above τ." | CORRECT, INCOMPLETE | 2024 pixel distances use the unmatched 5-year centroid. |
| "τ = 95th percentile of orchard pixel distances in the pseudo-years." | CORRECT | agg_eval.py:169-191 (V0, 2019–2023 LOO distances). |
| "All pixels vs interior pixels only (≥ 10 m from the parcel boundary)." | CORRECT, INCOMPLETE | Pixel-centre distance, no negative buffer; membership rules differ by model (centre-in-polygon vs coverage ≥ 0.5). |
| "Framing … Corley et al. (2026) …"; "Interpretation: the interior-pixel restriction removes mixed boundary pixels for TESSERA …" | NOT CODE | Literature / interpretation. |
| "Same evaluation and decision rule as in 3.2." | **WRONG in part (W12)** | Same two-stage machinery, but the pixel contrast is the unmatched contrast (12:480), not E2; V1 populations have 16 eligible districts, not the fixed 19 (AGG_contrast.csv row 7); the rule is a both-readings secondary table (F4). |

---

## 3.6 Positive control

**Implemented** (13 Part 3 / t05 Part 3; src/common/controls.py)
| Step / parameter | Implementation | Evidence |
|---|---|---|
| Dates | PLATNYOD, KULTURAOD from the national shapefile, `pd.to_datetime(errors="coerce")`; saved `lpis_dates.csv` | controls.py:155-221 |
| Positives | culture_change = KULTURAOD > 2019-01-01, change_year = year(KULTURAOD); **primary 2020–2024 (D6, v2-F7)**, sensitivity 2019–2024 | controls.py:135-143; 13:119, 675-679 |
| Negatives | stable_full = KULTURAOD ≤ 2019-01-01 AND PLATNYOD ≤ 2019-01-01; every negative repeated once per year Y | controls.py:137, 386-430 |
| Population | common population, all three classes | 13:662-665 |
| Score | p_Y (loo_d_Y) for Y ≤ 2023, **d_raw** for 2024 (D12); TESSERA loo_d_{y}_cosine / d_raw_cosine; secondary item pmean_V0 | controls.py:602-614; 13:686; t05:569-570 |
| Strata | (Y, OKRES_KOD, KULTURANAZ), ≥ 10 positives and ≥ 10 negatives, ≥ 5 eligible strata, else (Y, OKRES_KOD), then (Y) (v2-F4); by class (Y, OKRES_KOD), then (Y) | 13:110-113; controls.py:341-380 |
| AUC / CI | n1·n0-weighted stratified AUC; two-stage **cluster** bootstrap (stage 1 districts, stage 2 parcels; a parcel keeps all its year rows), B = 2,000, seed 42 (v2-F2b) | agg_eval.py:703-826; controls.py:654-663 |
| Event-time profile | k = −2…2, positives scored at Y + k ∈ [2019, 2024] | controls.py:723-748 |

**Realised (R2b/results/13_controls_ci/run_log.txt:262-322; A1_positive_control.csv):** positives by change year
2019 713, 2020 736, 2021 712, 2022 784, 2023 861, 2024 616; primary 3,709, sensitivity 4,422; negatives 6,190
(chmelnice 740, ovocný sad 957, vinice 4,493). Primary pool 34,659 rows (3,709 + 5 × 6,190), level
(Y, OKRES_KOD, KULTURANAZ), 52 eligible strata; sensitivity 63 strata. AEF 0.6906797098462075
[0.654545036966226, 0.8332075931720487], TESSERA 0.6661851752549068 [0.6327726733670103, 0.8441714518535601]
(A1 files row 2). Post hoc (D22): 12 districts carry eligible strata; district 3704 holds 0.8270268134079581 of the
A1 weight (R2b/results/15_district_influence/run_log.txt:12, 20).

**Changes vs v1:** F7 (2019 positives moved to sensitivity), F4 (fallback order as written), F2b (cluster bootstrap),
F3 (common population), D18 (rule text in the log only).
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Parcels whose current land-use category took effect in 2020–2024 (LPIS attribute KULTURAOD) vs stable parcels." | CORRECT (now) | Matches the v2 primary set (F7; v1 included 2019, C25a). "Stable" must be defined: both PLATNYOD and KULTURAOD ≤ 2019-01-01 (controls.py:137). |
| "Same scores and the same stratified evaluation." | **WRONG (W13)** | Scores are p_Y / d_raw, not d_event_m (controls.py:602-614; D12); strata (Y, OKRES_KOD, KULTURANAZ) with 10/10 and fallback instead of districts with 20/20; all classes; negatives reused per year; cluster bootstrap (agg_eval.py:703-826). |
| "Annual land-cover change has been detected with AEF before …" | NOT CODE | Literature. |

---

## 3.7 Software and reproducibility

**Realised (R2b/RUN_MANIFEST.md):** python 3.14.4, earthengine-api 1.7.43, geotessera 0.11.0, numpy 2.5.3,
pandas 3.0.5, geopandas 1.1.4, scikit-learn 1.9.1, statsmodels 0.15.0, exactextract 0.3.0; also imported by the
pipeline: scipy 1.18.1, shapely 2.1.2, pyproj 3.8.0, geemap 0.38.5, matplotlib 3.11.2, zarr 3.4.0, xarray
2026.7.0 (docs/audit/00_environment.md:66-199, captured 2026-10-23). Seeds: 42 everywhere (02_methods_facts.md
M20; F2 stage-2 seeds above); `PYTHONHASHSEED` unset. Run: HEAD e6bbd40, 2026-10-27T12:02:48Z–12:16:08Z,
`FROST_OUT=runs/R2b_20261027` (RUN_MANIFEST.md). The environment of the original EE / download / extraction runs
(2026-09-30 – 2026-10-09) is UNVERIFIED (00_environment.md was captured later).
| Draft (quoted) | Status | Why / evidence |
|---|---|---|
| "Google Earth Engine; Python (geopandas, exactextract, scikit-learn, statsmodels); geotessera." | INCOMPLETE | numpy, pandas, scipy, shapely, pyproj, geemap, matplotlib, zarr/xarray also used; versions above. |
| "Code and derived tables to be released in a public GitHub repository." | NOT CODE | — |

---

## 3.8 Exploratory diagnostics (proposed, not yet run; outside the pre-declared decision rule)

Heading status: **OBSOLETE (W14)** — two of the proposals have been run (F10c, F10d), and "pre-declared" is no
longer the label of the rule (v2-F4, agg_eval.py:95).

| Proposed diagnostic (draft) | Status | Where / evidence |
|---|---|---|
| Inter-annual distance on stable parcels vs acquisition density: loo_d_Y ~ log(clear S2 observations) + year + (1 \| district) | **not done** | No model uses NOBS or acquisition counts as a predictor (`grep -niE nobs` in 07, 13, t05: no hit). |
| Constellation change (S1B end 2021, Landsat 9 from 2022): compare stable-parcel distances 2019–2021 vs 2022–2024 | **not done** | No code (`grep -rniE "constellation\|sentinel-1b\|landsat"` src/, tools/: no hit). |
| Repeat with TESSERA v2 | **not done** | Only the t00 coverage probe: v2.0/2B-L~beta1 valid in Czechia for 2024 only (results/tessera/t00_pilot/run_log.txt:46-50). |
| Label-noise bound | **partly done** (planned, F10d) | U/(1 − a − b) for the upper two-stage bound of E2 and Contrast_fd, a, b ∈ {0, 0.1, 0.2, 0.3} (draft: {0.1, 0.2, 0.3, 0.4}; grid set by D15, 04_amendment_R2_3b.md:45); 32 rows per model; e.g. AEF E2 a = b = 0.3: 0.13274957161916162, TESSERA 0.1906530346138868 (13 / t05 MAIN_label_noise_bound.csv row 17). The draft's AUC_true form is not tabulated. |
| Baseline sensitivity without 2021 (baseline and pseudo-years) | **done** (planned, F10c) | B' = {2019, 2020, 2022, 2023}, matched scores, pseudo-years Y ∈ B': AEF 0.01856003684133989 [-0.01699754852940124, 0.05450798687074078]; TESSERA 0.025964661399001332 [-0.033780722530944336, 0.08059627113739065] (MAIN_contrast.csv rows 7 / 9). Older descriptive variant: 05 R1 (B4). |
| Optional EMD between pixel-embedding sets | **not done** | No code (`grep -rniE "emd\|wasserstein"`: no hit). |
| *Not in the draft:* first differences (F10a), placebo end year 2023 + D_placebo (F10b) | done (planned, amendment A) | 13 / t05 MAIN_contrast.csv rows 4-6 / 6-8. |
| *Not in the draft:* district influence — weight shares, leave-one-district-out, equal weights | **done, post hoc (D22)** | `src/15_district_influence.py`; R2b/results/15_district_influence/ (`post_hoc = "post hoc"` in every row). E1 largest share 3705 0.24573012102703315; LODO E1 AEF [0.5079861219641797, 0.5413618397797748], TESSERA [0.5655373343759038, 0.5907161619148678]; equal-weight E1 AEF 0.5449957356871042, TESSERA 0.551879912726672 (lodo_summary.csv rows 2, 6; equal_weights.csv rows 2, 6). |
| *Not in the draft:* AEF grid sensitivity (F5), east-of-18 pixel sensitivity, A2 stability split, S2 paired with AEF (D7) | done | runs/F5_20261023/; 12 sens_excl_east18/; A2_stability.csv; MAIN_s2_paired.csv. |

---

## External-data facts for Methods

| Item | Value | Evidence |
|---|---|---|
| AEF collection / project | `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`; EE project `[redacted: GEE project]` | config.py:1, 3 |
| AEF versions (00c, first image per year) | 2019 x001gs19ypt8c0ntb, 2020 x004v46wqu1anmarl, 2021 x002dlz1j9lnpvwzt, 2022 x00920034vfz5gqvy, 2023 x00618hgwwi1t3g70, 2024 x006zcaick3lfyjv2; all DATASET_VERSION 1.0, MODEL_VERSION 2.1 | R2b/results/00c/aef_versions.csv rows 2-7; R2b/ee_calls.log |
| AEF exports | 60 CSV `data/raw/gee_exports/aef_national_{2019..2024}_chunk{01..10}.csv` (folder holds 61 entries) | 04:46, 53-54, 132-135; `ls \| wc -l` = 61 |
| TESSERA | geotessera 0.11.0; `DATASET_VERSION="v1.1"`, `DATASET_VARIANT="dclimate"`; store `https://data.source.coop/tessera/tessera/zarr/v1.1-dclimate` (from `zarr_store_url("1.1", "dclimate")`) | RUN_MANIFEST.md; config_tessera.py:20, 27; t02:383-386; R2b t02 run_log.txt:71; R2b/network_calls.log |
| TESSERA registry record | `Dataset(version='1.1', variant='dclimate', description='Complete global run', npy=None, zarr='v1.1-dclimate', icechunk='s3://tessera-embeddings/v1.1/dclimate.icechunk', tile_registry='s3://tessera-embeddings/v1.1/dclimate.registry/parts')`; model_version 'https://geotessera.org/model/1.1'; build_version '0.10.3'; n_bands 128; store years 2017–2025 | results/tessera/t00_pilot/run_log.txt:59-68 (original run 2026-10-05; not rerun) |
| TESSERA extraction | 587 0.1° tiles; merged parquets staged from R1 (sha256 = original manifest) | t01 run_log.txt:11; R2b/staged_inputs.csv rows 3-8 |
| Sentinel-2 | `COPERNICUS/S2_SR_HARMONIZED` + `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED` (cs_cdf); collection versions / processing baselines not recorded | 09:72-75; UNVERIFIED |
| LPIS | `DPB_VEREJNY_GUI_2024-12-31_epsg5514`, 675,167 parcels, EPSG:5514 | 13 run_log.txt:26-28; 01:153 |
| SZIF join | 3,044 records, 538 applicants, 16 commodities; matched 3,008, unmatched 36 (all `zkod_dpb_absent_in_ctverec`); 2,360 DPB; 2,222 claimed orchards in the frame; 2,219 in the common population | 01_02b.log:1-6, 50-51, 92-102; 04 run_log.txt:39; audit command (section 2.3) |
| CHMI | stations with a daily temperature file 710 of 1,562 in meta1; 710 / 710 in the Czechia bbox; files TMI 555, TMInoc 261, TPM 433, T 709; with any 2019–2024 data TMI 260, TMInoc 255, TPM 243, T 260; ≥ 90 % complete: TMI 245–255, TPM 231–239, T 244–256 | R2b 06 run_log.txt:42-47, 79-83, 209-215; interp_cv.csv |
| CHMI download | `src/CHMU_export.py --preset frost` from opendata.chmi.cz, original run 2026-09-30; 1,962 files in `data/raw/chmi` | docs/PIPELINE.md step 6d; `find data/raw/chmi -type f \| wc -l` = 1962 |
| LOSO RMSE v2 (strict) | TMI 1.3793157996559984–2.0679585696835825 (2019–2024), event 1.2593771290575952; TPM 1.620214081677666–2.1383664771551003, event 1.6600154802755138; GDD 16.788497666308803–31.425603386049385 | R2b/results/06_chmi/interp_cv.csv col rmse |
| Eligible districts (19) | 3205, 3306, 3505, 3506, 3604, 3605, 3606, 3608, 3703, 3704, 3705, 3706, 3708, 3711, 3713, 3801, 3805, 3808, 3809 | R2b/data/processed/common_eligible_districts.csv; 04 run_log.txt:40 |
| Coverage of eligible districts | common orchards 3,040 of 4,792 (0.6343906510851419); claimed 1,289 of 2,219 (0.5808922938260478); unclaimed 1,751 of 2,573; all 4,800 orchards: 3,046 (0.6345833333333334). Orchards span 75 OKRES_KOD (as do all classes) | MAIN_auc_two_stage.csv col share_covered; audit command on common_population.csv (read-only) |
| District weights (E1) | n1/n0 and w_k/Σw for the 19 districts; largest 3705 (77/395, 0.24573012102703315), 3704 (109/255, 0.22456250908914635), 3706 (54/234, 0.10208929177371662) | R2b/results/15_district_influence/district_weights.csv rows 2-20 (post hoc) |
| Common population sizes | 18,633 parcels (vinice 11,428, ovocný sad 4,792, chmelnice 2,413); orchards 2,219 / 2,573; A1 pool 18,633: positives 3,709 (primary) / 4,422, negatives 6,190; AEF pixel orchards 4,792; TESSERA pixel orchards 4,792 (4,791 in the 2024 contrast) | 04 run_log.txt:32-39; 13 run_log.txt:262-267; 12 / t04 run_logs |

---

## Summary of wrong / obsolete draft statements

| ID | Section | Draft statement (short) | Correct (v2 / R2b) |
|---|---|---|---|
| W1 | 2.3 | 2,359 linked, 2,221 in sample | 2,360 / 2,222 (F6); analysed 2,219 of 4,792 |
| W2 | 2.4 | AEF "unit-length vectors" | per pixel only; parcel means 0.898019–0.999395 |
| W3 | 2.6 | ~255 stations, "about 8 km apart" | per element/window 231–256; 7.900 km = parcel-to-nearest-station median |
| W4 | 2.6 | LOSO RMSE 1.39–2.08 / 1.27 °C | strict LOSO 1.3793157996559984–2.0679585696835825 / 1.2593771290575952 (F9a) |
| W5 | 2.7 | whole dose in 17–27 Apr for 99.4–100 % | TMI only; TPM 0.1417483660130719–0.6625108979947689 |
| W6 | 3.1 | validity filter excludes 85 parcels (TESSERA) | defines the common population of both models (F3) |
| W7 | 3.1 | one 2019–2023 centroid per parcel | LOO 4-year centroids for event and pseudo scores (F1) |
| W8 | 3.1 | d_raw as the event score | d_event_m primary; d_raw descriptive (F1) |
| W9 | 3.1 | variants z_parcel, d_excess, d_mahal | z_m, d_excess_m (descriptive AUCs); d_mahal on L2-normalised vectors (F8) |
| W10 | 3.1 | metric equivalence for unit vectors | vectors and centroids not unit length; equivalence does not hold |
| W11 | 3.2 | "pre-declared" decision rule with 3 conditions | formulated 2026-10-07/12 after preliminary results; both readings; secondary (F4, D8) |
| W12 | 3.5 | same evaluation and rule as 3.2 | unmatched pixel contrast; V1 16 districts; both readings |
| W13 | 3.6 | same scores and same stratified evaluation | p_Y/d_raw; (Y, OKRES_KOD, KULTURANAZ) 10/10 strata; cluster bootstrap |
| W14 | 3.8 | heading "not yet run; pre-declared" | F10c/F10d run; rule not pre-declared |

UNVERIFIED items in this file: LPIS class counts before the area filter; inputs used at AEF inference and TESSERA
per-pixel independence (literature); the S2 reduction grid and B5/B8A resampling; S2 collection versions; the TMI
20:00 day convention against CHMI documentation; inter-station spacing; SZIF eligible crops / threshold / verification;
whether 00c's first image per year represents the Czech tiles; the software environment of the original export and
extraction runs; reproduction of the not-re-executed steps (01, 09, 11 export/parse, CHMU_export, t01/t03 loops).
