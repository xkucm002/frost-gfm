# Prompt: Results digest from the final run (read-only)

## Objective
Produce one read-only digest, reports/results_digest/results_digest_final.md, containing every number needed to write Section 4 (Results) of the manuscript, taken from the FINAL run outputs, each with its source file. The manuscript's current Results outline predates the final run and uses superseded estimands (d_raw as primary score, the old three-condition decision rule), so none of its numbers may be reused.

## Context
Repo: <repo>. The final run follows the version-controlled analysis plan and its dated amendment (temporal controls); audit reports exist. Read the analysis plan and audit reports first to identify the final outputs.

Definitions as fixed in the final Methods:
- Common population: 18,633 parcels (11,428 vineyards, 4,792 orchards, 2,413 hop gardens); 2,219 claimed orchards; 19 of 75 districts eligible (≥20 claimed and ≥20 unclaimed orchards), covering 3,040 orchards.
- Scores: p_Y, m_Y, m̄ (primary), d_raw, z_m, d_excess, d_mahal, TESSERA Euclidean versions.
- E1 = n1·n0-weighted within-district AUC of m̄ in 2024. E2 = matched contrast (Eq. 4). Contrast_fd (first differences, Eq. 5). Contrast_placebo (2023 as event year, 2019–2022 baseline). D_placebo = E2 − Contrast_placebo. Baseline without 2021. Label-noise translation U/(1−a−b), a,b ∈ {0, 0.1, 0.2, 0.3}.
- Two-stage bootstrap (districts, then parcels), B = 2,000, seed 42, 95% percentile CIs; pooled AUCs use a district block bootstrap.
- Sentinel-2: 12 scores (NDVI, CIre × POST1, POST2, SUMMER × lvl, did), matched design, paired differences against AEF and TESSERA on the same parcels and replicates.
- Mixed models per class × year: M0 (GDD + slope) vs M1 (+ dose + dose×GDD), LRT with 2 df; air and ground doses and the 2024 event-window doses fitted separately.
- Per-pixel aggregates: mean, median, P90, share > τ; V0 (all pixels) and V1 (interior pixels); V0 mean is the primary pixel score.
- Positive control: 52 strata (year × district × class), by class, event-time profile −2…+2.

## Target State
One markdown file with sections A–L in this order. Each table has a "source" line: file path plus git commit of that file. Report AUCs and contrasts to 3 decimals as point [lower, upper]. Write "NOT FOUND" where a value does not exist. Report numbers only: no interpretation sentences.

- **A. Provenance and populations:** final run identifier, commit and date; plan version and amendment date; n per class; n claimed; eligible districts and orchards covered; confirm that 75 = districts with ≥1 common-population orchard; n parcels and n eligible districts for each Sentinel-2 score, each pixel population (V0, V1; 16 districts expected for V1) and the AEF pixel run without the 273 parcels east of 18° E; positive control: positives by year × class, negatives, strata; deviations from the plan as recorded in the repo (Supplementary S1).
- **B. Exposure and the claim label (2024):** event-window (17–27 April) minimum TMI and TPM per parcel, if the final pipeline computed them: median, P10, P90, share < −2 °C and < −3 °C, by class and for claimed vs unclaimed orchards (state explicitly whether these minima exist in the final outputs); the same summaries for event-window air and ground doses; for orchards, pooled AUC [CI] and within-district AUC [CI] of GDD, air dose, ground dose and both event-window doses against the claim label, with the orientation used.
- **C. E1 and per-year AUCs (orchards, AEF and TESSERA):** table of within-district AUC [CI] and pooled AUC [CI] for m̄, d_raw, d_mahal, z_m, d_excess and the TESSERA Euclidean versions (use code names); table of per-year within-district and pooled AUCs of p_Y (2019–2023) and m_Y [CI]; median (IQR) of p_Y per year and of m̄ and d_raw, claimed vs unclaimed.
- **D. Event specificity (both products):** E2, Contrast_fd, Contrast_placebo, D_placebo [CI]; for E2, Contrast_fd and D_placebo the sign of the point estimate and whether the CI excludes 0; E1 and E2 with 2021 removed from the baseline; label-noise table for the upper bounds of E2 and Contrast_fd; the old three-condition rule under both readings (point estimates and lower bounds) as a secondary table.
- **E. Sentinel-2 (orchards):** for each of the 12 scores: n orchards, n districts, 2024 within-district AUC [CI], per-year pseudo-event AUCs, the E2 analogue [CI] if computed, and paired differences S2 − AEF m̄ and S2 − TESSERA m̄ [CI]. Descriptive: median 2024 NDVI and CIre anomalies (lvl and did) per window including PRE, for claimed orchards, unclaimed orchards, vineyards and hop gardens; median NOBS per window and year.
- **F. Dose–response:** per class × year × dose variant × response (AEF, TESSERA, each fitted S2 score): n parcels, n districts, standardised coefficients ± SE of the dose and dose×GDD terms in M1, LRT χ² and p, convergence warnings; summary table of the 2024 dose coefficient against the min–max of the baseline-year coefficients.
- **G. Per-pixel aggregation:** τ per product; number of parcel-years set missing (< 5 pixels); per product × V0/V1 × aggregate: 2024 within-district AUC [CI], per-year p_Y AUCs, and the 2024-versus-pseudo-year contrast as implemented [CI], quoting its exact definition from the code; per-year difference between the V0-mean AUC and the parcel-level AUC; the AEF run without parcels east of 18° E.
- **H. Positive control:** overall stratified AUC [CI] per product; by class [CI]; event-time profile −2…+2 [CI]; sensitivity analysis including 2019 changes.
- **I. Vineyards and hop gardens (descriptive):** median (IQR) of p_Y (2019–2023) and of d_raw and m̄ (2024) per class and product.
- **J. Sensitivity and post hoc:** orchards excluding land-use changes since 2019 (E1, E2, Contrast_fd, D_placebo); stable-record restriction (n districts and n orchards only); post hoc S5 diagnostics: leave-one-district-out min–max of E1 and E2 and the districts at the extremes, event-time increment of the positive control, deviation of 2024 from the linear trend in per-year AUCs.
- **K. Figures and tables:** existing figure and table files intended for the paper: path, content, and whether they were generated from the final outputs (commit or timestamp). Do not regenerate them.
- **L. Issues:** all NOT FOUND items; ambiguous or duplicate outputs from different runs; inconsistencies between output files; any mismatch with the counts listed under Context.

## Scope
- Write only inside reports/results_digest/ (create it if needed).
- Do NOT modify, move or delete any pipeline code, data, outputs, the analysis plan or audit reports. No git commits, branch changes or stashes.

## Constraints
- Use only final-run outputs. If several runs exist, use the final one and list the others under L.
- Descriptive statistics (counts, medians, percentiles, shares) that are missing may be computed from final derived tables in ONE script, reports/results_digest/compute_descriptives.py, and labelled "computed for digest" with the script path.
- Do NOT compute any new AUC, bootstrap, contrast or model fit. If one is missing, mark it NOT FOUND under L.
- No Earth Engine, network or pipeline re-runs.

## Acceptance Criteria
- [ ] Every number carries a source path or the "computed for digest" label.
- [ ] Section A identifies the final run unambiguously.
- [ ] `git status` shows only new files under reports/results_digest/.
- [ ] The count checks under Context either match or are listed under L.

## Action Boundaries
Stop and ask before extracting anything if the final-run outputs cannot be identified unambiguously; report the candidate runs. Stop and ask before any action outside Scope.

## Progress Evidence
After each section, output one line: ✅ [section letter] – [n values extracted, n NOT FOUND]. Final message: file path, total NOT FOUND count, and the list from section L.

## Session Strategy
New session.
