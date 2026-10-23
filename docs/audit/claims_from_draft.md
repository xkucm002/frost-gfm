# Claims from the manuscript draft (Article_261016_MK, working draft of 16 Oct 2026)

Every number and method statement below appears in the draft. They are what the audit
tests. They are NOT a source of truth for parameter values: if the code says otherwise,
the code wins and the draft gets corrected.

Ledger status values: MATCH / MISMATCH / NOT_FOUND / NOT_COMPUTED_BY_CODE / AMBIGUOUS / DRAFT
(DRAFT = the draft wording is wrong and the code behaviour is intended; decision D11, 2026-10-23).
Ledger column `resolution`: FIX_DRAFT / FIX_CODE / PENDING (empty for MATCH).

## Part 1 — Numeric and factual claims

| ID | Sect. | Claim in draft |
|----|-------|----------------|
| C01 | 2.2 | LPIS land parcels (DPB), state as of 31 Dec 2024; classes vineyards, orchards, hop gardens; parcels ≥ 1,000 m² |
| C02 | 2.2 | n = 18,718 parcels: 11,470 vineyards, 4,800 orchards, 2,448 hop gardens |
| C03 | 2.2 | The 2024 parcel geometry is applied to all years 2019–2024 |
| C04 | 2.3 | SZIF claims linked to LPIS by ČTVEREC and ZKOD_DPB: 2,359 parcels linked, 2,221 in the sample, all orchards, = 46% of sample orchards |
| C05 | 2.3 | Declared area / parcel area: median share 1.00 |
| C06 | 2.4 | AEF annual embeddings V1 (dataset 1.0, model 2.1), 64 dims, 10 m, 2019–2024, from GEE; unit-length vectors |
| C07 | 2.4 | TESSERA v1.1 ("dclimate run"), 128 dims, 10 m, 2019–2024, via geotessera |
| C08 | 2.5 | Sentinel-2 SR Harmonized; Cloud Score+ mask cs_cdf ≥ 0.6; NDVI and CIre median composites in windows PRE 15 Mar–16 Apr, POST1 May, POST2 June, SUMMER 1 Jul–15 Aug |
| C09 | 2.6 | CHMI TMI (2 m) and TPM (5 cm) daily minima; ~255 stations with ≥ 90% complete records; typical spacing ~8 km |
| C10 | 2.6 | Interpolation: regression on elevation + IDW of residuals; leave-one-station-out RMSE of TMI 1.39–2.08 °C, 1.27 °C in the event window |
| C11 | 2.6 | GDD base 5 °C, 1 Jan–16 Apr; air-frost dose = TMI degree-days below 0 °C, 1 Apr–15 May; ground dose same from TPM |
| C12 | 2.7 | GDD parcel median: 347 °C·d in 2024 vs 78–157 °C·d in 2019–2023 |
| C13 | 2.7 | Air-frost dose parcel median: 5.4 (2024), 3.6 (2019), 14–28 °C·d (2020–2023); ground-level dose 24.3 (2024) vs 32–97 °C·d |
| C14 | 2.7 | In 2024 the entire frost dose of the window fell between 17 and 27 April in 99.4–100% of parcels |
| C15 | 3.1 | AEF parcel extraction: GEE reduceRegions mean; TESSERA: exactextract coverage-weighted mean; validity filter excludes 85 parcels |
| C16 | 3.1 | Per parcel: centroid of baseline embeddings 2019–2023; cosine distance; d_raw = 2024 vs centroid of all five baseline years; loo_d_Y = year Y vs centroid of the other four baseline years |
| C17 | 3.1 | Variants z_parcel, d_excess, d_mahal (Ledoit–Wolf covariance of the baseline change vectors of orchards) |
| C18 | 3.2 | Eligible districts: ≥ 20 claimed and ≥ 20 unclaimed orchards; district weights n1·n0 |
| C19 | 3.2 | Pooled AUC with a district block bootstrap (context only) |
| C20 | 3.2 | Two-stage bootstrap: districts, then parcels within districts; B = 2,000; seed 42 |
| C21 | 3.2 | Decision rule: (i) lower CI bound of 2024 AUC > 0.5; (ii) contrast against pseudo-years > 0; (iii) z-version > 0.5 |
| C22 | 3.3 | S2 scores lvl (level anomaly vs baseline) and did (difference-in-differences vs PRE); damage = lower index; NOBS ≥ 2 per window; ≥ 3 valid baseline years |
| C23 | 3.4 | Mixed models per class × year: M0 vs M1 (+ dose + GDD × dose), random intercept for district |
| C24 | 3.5 | Per-pixel distances aggregated per parcel: mean, median, P90, share above τ; τ = 95th percentile of orchard pixel distances in the pseudo-years; interior pixels = ≥ 10 m from boundary |
| C25 | 3.6 | Positive control: parcels whose land-use category took effect 2020–2024 (KULTURAOD) vs stable parcels; strata year × district × class |
| C26 | 4.1 | Orchards event-window TMI median −2.8 °C (P10–P90 −4.5 to −1.6); 69% < −2 °C; 43% < −3 °C; TPM median −5.8 °C; claimed vs unclaimed TMI −3.2 vs −2.4 °C; vineyards TMI −1.8 °C, 17% < −2 °C; hop gardens TMI −5.3 °C |
| C27 | 4.2 | Pooled AUC of AEF scores in 2024: 0.34–0.48 |
| C28 | 4.2 | Pseudo-year 2021: pooled 0.655, within districts 0.508 |
| C29 | 4.2 | 19 of 75 districts eligible, covering 63% of orchards |
| C30 | 4.3 | AEF d_raw within-district AUC 2024: 0.520 [0.461, 0.583] |
| C31 | 4.3 | TESSERA d_raw: 0.580 [0.519, 0.633]; its pseudo-years 0.53–0.58; z-version 0.510 (lower bound 0.430) |
| C32 | 4.3 | S2: 0.46–0.48 for all 12 scores; two-stage lower bounds 0.41–0.43; z-versions 0.45–0.49 |
| C33 | 4.3 | Excluding orchards with recorded land-use change: AEF 0.552 [0.484, 0.620]; TESSERA 0.599 [0.528, 0.663], its pseudo-years 0.54–0.61 |
| C34 | 4.4 | Pseudo-year AUCs: TESSERA 0.53–0.58 (parcel), 0.56–0.61 (per pixel); AEF 0.49–0.51 (parcel), 0.51–0.53 (per pixel) |
| C35 | 4.4 | S2 2024 vs baseline NDVI: PRE +0.07 / +0.10, POST2 +0.04 / +0.03 (claimed / unclaimed) |
| C36 | 4.5 | Per-pixel change raises AUC in every year: AEF +0.02, TESSERA +0.015 (draft flags conflict with ~+0.03 implied by C34) |
| C37 | 4.5 | Contrast 2024 vs pseudo-years: AEF +0.017 [−0.032, 0.061]; TESSERA +0.013 [−0.047, 0.074] |
| C38 | 4.5 | Interior-pixel restriction gives the same result |
| C39 | 4.6 | Frost dose vs claim: pooled AUC 0.61–0.69; within districts 0.41–0.47 |
| C40 | 4.6 | Within districts, claimed orchards have higher GDD (AUC 0.575) |
| C41 | 4.6 | Dose terms in embedding models "significant" also in non-event years |
| C42 | 4.7 | AEF median change of vineyards: 2024 0.034, 2021 0.037 (highest) |
| C43 | 4.7 | Hop gardens 2021 anomaly in both models; AEF 0.067 vs 0.021–0.026 in other years |
| C44 | 4.7 | TESSERA peak for vineyards and orchards in 2022 |
| C45 | 4.8 | Positive control: AEF 0.699 [0.648, 0.742], TESSERA 0.674 [0.625, 0.723]; by class hops 0.86–0.87, orchards 0.65–0.69, vineyards 0.67–0.70; AUC peaks in the recorded year of change, 0.58–0.65 one to two years before/after |

## Part 2 — Method facts the draft leaves open (answer from code, with path:line)

| ID | Question |
|----|----------|
| M01 | Dequantisation and normalisation applied to AEF and to TESSERA (dtype as read, scaling, L2 normalisation: where and when) |
| M02 | Is the AEF baseline centroid renormalised to unit length before the cosine distance? Same question for TESSERA |
| M03 | Exact definitions of z_parcel and d_excess (formula, reference distribution, which years) |
| M04 | Decision-rule conditions (ii) and (iii): point estimate or lower CI bound? How is the 2024-vs-pseudo-year contrast computed (difference to mean of pseudo-year AUCs? within each bootstrap replicate?) |
| M05 | What "75 districts" counts; district identifier and source |
| M06 | Validity filter: exact criteria, n excluded per class, n after filter |
| M07 | LPIS land-use codes used for the three classes; area filter implementation |
| M08 | What "dclimate run" means in the TESSERA retrieval (geotessera dataset/version string, registry) |
| M09 | ICERS Z-score: is its implementation still in the code, and what did it compute? |
| M10 | Pooled AUC bootstrap: resampling unit and B |
| M11 | Within-district AUC implementation: weights, handling of ties, orientation, district inclusion |
| M12 | S2: exact lvl and did formulas; which 12 scores (indices × windows × types); Cloud Score+ band and threshold; compositing |
| M13 | Dose-response models: package, formula, estimation method, how GDD × dose is centred/scaled |
| M14 | Interior pixels: implementation of the 10 m criterion (negative buffer? pixel centres? all-touched?) |
| M15 | Positive control: definition of "changed" (KULTURAOD year), strata and weights |
| M16 | GEE extraction details: scale, crs, tileScale, reducer, handling of partial pixels, assets used |
| M17 | TESSERA extraction: tiles, CRS reprojection, coverage weighting |
| M18 | CHMI processing: station completeness filter, interpolation code, LOSO RMSE computation, elevation source |
| M19 | Where and when the decision rule was first written down (evidence of pre-declaration) |
| M20 | All random seeds and every stochastic step |
