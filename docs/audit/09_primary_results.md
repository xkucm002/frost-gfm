# 09 Primary results of run R2 (Phase 3b, task 3b.1 c-d)

Run `runs/R2_20261023/` (HEAD 0a97ec9; `runs/R2_20261023/RUN_REPORT.md`). Analysis plan
`docs/audit/v2_analysis_plan.md` (4ddfbe1) with amendment A (a12c6d1). Written by the
results-verifier on 2026-10-23. Sections 1.3-9 are generated from the output files by
`tools/verify/build_09.py` (numbers copied as the strings stored in the CSVs, read with
`dtype=str`; no rounding). No interpretation. Paths are relative to the repo root; every
`results/...` path below is under `runs/R2_20261023/`.

## 1. Blind recomputation (task 3b.1 a)

### 1.1 What was read, in time order (local time, +0200)

Evidence: verifier read log `docs/audit/09_evidence/readlog.txt` (copied from the session scratchpad)
(appended with `date` at each step) and file mtimes (`stat -c '%y'`).

| Time | Action |
|---|---|
| 21:08:20-21:08:25 | read docs/prompts/04_amendment_R2_3b.md, v2_analysis_plan.md (incl. section 7), claims_from_draft.md, 07_v2_changes.md, RUN_REPORT.md |
| 21:08:43 | read `src/04_validate_szif.py:114-203` (`load_embeddings`, `cosine_distance`) and `:296-312` (label = ID in SZIF file) for file format only |
| 21:08:53 | read `src/tessera/t02_validate.py:197-305` (`load_and_align`: parquet columns T000..T127, float32 cast to float64, sorted ID order) |
| 21:10:23 | `tools/verify/blind_v2.py` last modified (mtime 2026-10-23 21:10:23.594763905; sha256 prefix 62f383b0a8638642); not edited afterwards |
| 21:10:27 | point run (`--no-boot`) written to scratch `blind_points.csv` |
| 21:10:55 | read pipeline score tables `results/04_validate_szif/parcel_scores.csv`, `results/tessera/t02_validate/tessera_parcel_scores.csv` (bootstrap running) |
| 21:10:59 | blind bootstrap (B = 2,000) finished; output copied to `docs/audit/09_blind_v2_results.csv` |
| 21:11:16 | first read of `results/13_controls_ci/*` and `results/tessera/t05_controls_ci/*` |
| 21:12:01 | `docs/audit/09_blind_v2_comparison.csv` written by `tools/verify/blind_v2_compare.py` |
| 21:13:18 | first read of `src/common/agg_eval.py`; later `src/common/controls.py` (A1 parts, :321-437, :601-722) |

Not read at any time: `src/common/embed_eval.py` `f10_scores` / `matched_scores`, the F10 parts of
04/t02/13/t05, `controls.f10_evaluate`. Access times of the MAIN files before 21:11 were
21:04:10 (13) and 21:06:36 (t05), the runner's manifest hashing; with `relatime` (`mount`: ext4
rw,relatime) these do not prove non-reading, the read log and mtimes are the evidence.

### 1.2 Method and checks of the blind code

`tools/verify/blind_v2.py` implements plan sections 1-3 and 7.1 directly from the embedding tables
(AEF: 60 CSVs `data/raw/gee_exports/aef_national_{year}_chunk*.csv`, columns A00..A63; TESSERA:
`runs/R2_20261023/data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet`, T000..T127), float64,
centroids not renormalised, Mann-Whitney AUC with ties 0.5, weights n1*n0, and its own two-stage
bootstrap (`numpy.random.default_rng(42)`; stage 1 = 19 districts with replacement; stage 2 = claimed
and unclaimed parcels with replacement, independently for every drawn district copy; the same draws for
all 32 score columns; 95 % percentile, numpy linear). Command:
`PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/blind_v2.py --run runs/R2_20261023 --out <csv> --B 2000`.
Its log (`docs/audit/09_evidence/blind_boot.log`) shows the input checks:

- labels from `szif_ground_truth_by_dpb.csv` (2,360 rows): 2,222 claimed, 0 mismatches against `common_population.csv` col `label`;
- AEF 6 years x 10 chunks x 18,718 rows, 64 dims, IDs unique and equal across years; TESSERA float32, 18,718 rows/year;
- common population recomputed from the rule of plan section 1 (TESSERA no NaN and n_pixels_weighted >= 0.5 x own 6-year median in all years, AEF finite in all years): 18,633, 0 mismatches against `in_common`; KULTURANAZ / OKRES_KOD 0 mismatches against the AEF CSV meta;
- 2024 vector norms: AEF 0.918018 / 0.986602 / 0.999127, TESSERA 4.725688 / 6.916303 / 17.697574 (min / median / max);
- common orchards 4,792 (2,219 claimed, 2,573 unclaimed); eligible districts recomputed = the 19 of `common_eligible_districts.csv` (equal: True); 3,040 orchards (1,289 claimed) in them; 0 non-finite scores.

Parcel level (`tools/verify/blind_v2_scores_check.py`, output `docs/audit/09_blind_v2_scores_check.txt`): all 70 score columns (p_Y, m_Y, d_event_m, plc_*,
x21_*, fd_Y, d_raw; AEF and TESSERA cosine) equal the pipeline columns on the 18,633 common parcels,
overall max |delta| = 2.1094237467877974e-15, no NaN on either side.

Explanation of differences after reading the pipeline code: point estimates agree to <= 1.8041124150158794e-16
(floating-point summation order). CI bounds differ by <= 0.004916241098384955 (E1/E2) and <= 0.0061185448508697116
(all 90 rows) because the random draws differ (pipeline: stage 1 `embed_eval.make_weights` multinomial with
`default_rng(42)`, stage 2 `default_rng([42, r, district, copy, class])` per copy, `src/common/agg_eval.py:325-376`;
blind: one `default_rng(42)` stream); the percentile rule is the same (`embed_eval.ci95`, `np.percentile` 2.5/97.5,
`src/common/embed_eval.py:76-78`). Tolerances (|delta| < 1e-9 points, < 0.01 CI) hold for every row.

Positive control A1 (extra check, `tools/verify/blind_a1.py`, written from plan 4.8 after the A1 table was
read): the point AUCs equal the pipeline strings exactly (AEF 0.6906797098462075 / 0.6989493416243641,
TESSERA 0.6661851752549068 / 0.6736173221702145, primary / sensitivity); blind two-stage CIs AEF primary
[0.65785769935582, 0.8352782464884025], sensitivity [0.6698061167764121, 0.8360412051012893]; TESSERA primary
[0.6338413218529925, 0.8440110294032167], sensitivity [0.6474715366225418, 0.8459424643407737] (B = 2,000,
`docs/audit/09_evidence/a1_*.log`), all within 0.0045 of the pipeline bounds. District 3704 holds 0.827027 (primary) /
0.819216 (sensitivity) of the n1*n0 weight of the eligible strata (AUC_d 0.690102 AEF primary); see section 10.3.

<!-- GENERATED BELOW -->

### 1.3 Blind vs pipeline, estimands (`docs/audit/09_blind_v2_comparison.csv`)

| model | quantity | pipeline_point | blind_point | abs_delta_point | pipeline_ci | blind_ci | abs_delta_ci_lo | abs_delta_ci_hi | pipeline_key |
|---|---|---|---|---|---|---|---|---|---|
| AEF | E1 | 0.5194952090099698 | 0.5194952090099698 | 0.0 | [0.4690549345136519, 0.5767030264283335] | [0.47145839189588046, 0.5748518486855957] | 0.00240345738222858 | 0.0018511777427377973 | score=d_event_m |
| AEF | E2 | 0.01758204469436242 | 0.0175820446943623 | 1.214306433183765e-16 | [-0.025539864439479466, 0.053099828647664646] | [-0.025789374488095995, 0.053573375707320584] | 0.00024951004861652887 | 0.0004735470596559377 | contrast_type=matched (v2-F1, E2) |
| AEF | AUC_fd_2024 | 0.49467578005073765 | 0.49467578005073765 | 0.0 | [0.4488001504195165, 0.5663125793422499] | [0.4488570959287795, 0.5669474627461613] | 5.6945509262995575e-05 | 0.0006348834039113793 | score=fd_2024 |
| AEF | Contrast_fd | 0.00022621875353467935 | 0.00022621875353467935 | 0.0 | [-0.054004904946638066, 0.054410023751259716] | [-0.05340131453303936, 0.05423448717091354] | 0.000603590413598705 | 0.0001755365803461778 | contrast_type=fd (F10a) |
| AEF | E1_placebo | 0.4877841873091279 | 0.4877841873091279 | 0.0 | [0.41198206493207484, 0.5685501214037126] | [0.41477549777767736, 0.5638293172229356] | 0.002793432845602517 | 0.004720804180777027 | score=plc_d_event_m |
| AEF | Contrast_m_placebo | -0.020666698983631493 | -0.020666698983631437 | 5.551115123125783e-17 | [-0.054844426799595274, 0.015805997408456875] | [-0.057066446141782794, 0.014184033935467494] | 0.00222201934218752 | 0.0016219634729893809 | contrast_type=placebo_2023 (F10b) |
| AEF | E1_excl2021 | 0.5198022201754812 | 0.5198022201754812 | 0.0 | [0.4686832375931046, 0.5766395802332414] | [0.47050402323274837, 0.5767772717644021] | 0.0018207856396437738 | 0.00013769153116072186 | score=x21_d_event_m |
| AEF | Contrast_m_excl2021 | 0.01856003684133989 | 0.018560036841339875 | 1.3877787807814457e-17 | [-0.01699754852940124, 0.05450798687074078] | [-0.014841556940307931, 0.054084994537346956] | 0.0021559915890933083 | 0.00042299233339382347 | contrast_type=excl_2021 (F10c) |
| AEF | AUC_d_raw | 0.5194063373567954 | 0.5194063373567954 | 0.0 | [0.46968575983703814, 0.5759118706083077] | [0.47120617864021164, 0.5733633156510978] | 0.0015204188031734955 | 0.0025485549572099586 | score=d_raw |
| AEF | D_placebo | 0.03824874367799391 | 0.03824874367799373 | 1.8041124150158794e-16 | [-0.020294504170736593, 0.08981615882365196] | [-0.01715242519495729, 0.09156365153447521] | 0.003142078975779304 | 0.0017474927108232507 | contrast_type=D_placebo (F10b) |
| TESSERA | E1 | 0.5813418003781085 | 0.5813418003781085 | 0.0 | [0.5250053420532047, 0.6251973697818519] | [0.5299215831515897, 0.6248606119257446] | 0.004916241098384955 | 0.000336757856107317 | score=d_event_m |
| TESSERA | E2 | 0.021479470648116727 | 0.021479470648116727 | 0.0 | [-0.03721600508507253, 0.07626121384555472] | [-0.03823166729120562, 0.07684936474845178] | 0.0010156622061330903 | 0.0005881509028970583 | contrast_type=matched (v2-F1, E2) |
| TESSERA | AUC_fd_2024 | 0.5327855607801315 | 0.5327855607801315 | 0.0 | [0.4791838916029124, 0.5827289461758949] | [0.4816497049059948, 0.5801584620937371] | 0.002465813303082376 | 0.0025704840821577646 | score=fd_2024_cosine |
| TESSERA | Contrast_fd | -0.019796160744582902 | -0.019796160744582902 | 0.0 | [-0.08064517388858113, 0.038376417343418685] | [-0.08045375921594282, 0.0352364602289675] | 0.00019141467263830703 | 0.0031399571144511834 | contrast_type=fd (F10a) |
| TESSERA | E1_placebo | 0.5308546221338892 | 0.5308546221338892 | 0.0 | [0.48857457971277424, 0.5780257504535213] | [0.4895694983356014, 0.5769607471520117] | 0.00099491862282719 | 0.0010650033015096039 | score=plc_d_event_m_cosine |
| TESSERA | Contrast_m_placebo | -0.04137177436295192 | -0.041371774362951835 | 8.326672684688674e-17 | [-0.07401322812132326, -0.00385433388265571] | [-0.07395512678392493, -0.004326806421433483] | 5.810133739832246e-05 | 0.00047247253877777265 | contrast_type=placebo_2023 (F10b) |
| TESSERA | E1_excl2021 | 0.5854864511125115 | 0.5854864511125115 | 0.0 | [0.5327191117363819, 0.6274803074968227] | [0.536946009747586, 0.6273950529541348] | 0.004226898011204128 | 8.52545426879292e-05 | score=x21_d_event_m_cosine |
| TESSERA | Contrast_m_excl2021 | 0.025964661399001332 | 0.025964661399001387 | 5.551115123125783e-17 | [-0.033780722530944336, 0.08059627113739065] | [-0.033373828807576444, 0.08132045685964716] | 0.0004068937233678918 | 0.0007241857222565068 | contrast_type=excl_2021 (F10c) |
| TESSERA | AUC_d_raw | 0.5800006463392958 | 0.5800006463392958 | 0.0 | [0.5233738485019357, 0.6245922505615782] | [0.5283732080811843, 0.623990590535516] | 0.0049993595792485745 | 0.0006016600260622118 | score=d_raw |
| TESSERA | D_placebo | 0.06285124501106865 | 0.06285124501106856 | 8.326672684688674e-17 | [-0.0014234585581348082, 0.12251082746186805] | [-0.002740322498783095, 0.12156845383625978] | 0.0013168639406482868 | 0.0009423736256082699 | contrast_type=D_placebo (F10b) |


The same file has 70 further rows (every per-year AUC term: p_Y, m_Y, plc_*, x21_*, fd_Y); all point |delta| = 0.0, all CI |delta| < 0.0062.

## 2. Primary estimands (plan section 3)

| estimand | model | point | ci_low_two_stage | ci_high_two_stage | n | n_damaged | n_eligible | source |
|---|---|---|---|---|---|---|---|---|
| E1 | AEF | 0.5194952090099698 | 0.4690549345136519 | 0.5767030264283335 | 4792 | 2219 | 19 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv: model=AEF, score=d_event_m, metric=cosine, kind=event; cols auc, ci_low_two_stage, ci_high_two_stage |
| E2 | AEF | 0.01758204469436242 | -0.025539864439479466 | 0.053099828647664646 | 4792 | 2219 | 19 | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv: model=AEF, score=d_event_m, metric=cosine, contrast_type=matched (v2-F1, E2); cols contrast, ci_low_two_stage, ci_high_two_stage |
| E1 | TESSERA | 0.5813418003781085 | 0.5250053420532047 | 0.6251973697818519 | 4792 | 2219 | 19 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv: model=TESSERA, score=d_event_m, metric=cosine, kind=event; cols auc, ci_low_two_stage, ci_high_two_stage |
| E2 | TESSERA | 0.021479470648116727 | -0.03721600508507253 | 0.07626121384555472 | 4792 | 2219 | 19 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv: model=TESSERA, score=d_event_m, metric=cosine, contrast_type=matched (v2-F1, E2); cols contrast, ci_low_two_stage, ci_high_two_stage |


`n` is the common-orchard population (4,792); the AUCs use the 19 eligible districts (3,040 orchards, 1,289 claimed; tools/verify/blind_v2.py log). 95 % two-stage percentile interval, B = 2,000, seed 42 (src/13_controls_ci.py:106-107).

## 3. F10 (amendment A, analyses 12-14)

### 3.1 Contrasts (`MAIN_contrast.csv`, cosine)

| model | contrast_type | score | contrast | ci_low_two_stage | ci_high_two_stage | auc_event | auc_event_mean | auc_pseudo_mean | contrast_e2 | contrast_placebo | file |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AEF | matched (v2-F1, E2) | d_event_m | 0.01758204469436242 | -0.025539864439479466 | 0.053099828647664646 |  | 0.5177904891172622 | 0.5002084444228998 |  |  | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| AEF | fd (F10a) | fd_2024 | 0.00022621875353467935 | -0.054004904946638066 | 0.054410023751259716 | 0.49467578005073765 |  | 0.49444956129720297 |  |  | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| AEF | placebo_2023 (F10b) | plc_d_event_m | -0.020666698983631493 | -0.054844426799595274 | 0.015805997408456875 |  | 0.4881356343012264 | 0.5088023332848579 |  |  | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| AEF | D_placebo (F10b) | d_event_m - plc_d_event_m | 0.03824874367799391 | -0.020294504170736593 | 0.08981615882365196 |  |  |  | 0.01758204469436242 | -0.020666698983631493 | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| AEF | excl_2021 (F10c) | x21_d_event_m | 0.01856003684133989 | -0.01699754852940124 | 0.05450798687074078 |  | 0.5169381291709083 | 0.4983780923295684 |  |  | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| AEF | unmatched d_raw (v1, descriptive) | d_raw | 0.01919789293389562 | -0.023679984132555988 | 0.05551676863269292 | 0.5194063373567954 |  | 0.5002084444228998 |  |  | runs/R2_20261023/results/13_controls_ci/MAIN_contrast.csv |
| TESSERA | matched (v2-F1, E2) | d_event_m | 0.021479470648116727 | -0.03721600508507253 | 0.07626121384555472 |  | 0.5789212597152875 | 0.5574417890671708 |  |  | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |
| TESSERA | fd (F10a) | fd_2024_cosine | -0.019796160744582902 | -0.08064517388858113 | 0.038376417343418685 | 0.5327855607801315 |  | 0.5525817215247144 |  |  | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |
| TESSERA | placebo_2023 (F10b) | plc_d_event_m_cosine | -0.04137177436295192 | -0.07401322812132326 | -0.00385433388265571 |  | 0.5290569909674083 | 0.5704287653303602 |  |  | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |
| TESSERA | D_placebo (F10b) | d_event_m_cosine - plc_d_event_m_cosine | 0.06285124501106865 | -0.0014234585581348082 | 0.12251082746186805 |  |  |  | 0.021479470648116727 | -0.04137177436295192 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |
| TESSERA | excl_2021 (F10c) | x21_d_event_m_cosine | 0.025964661399001332 | -0.033780722530944336 | 0.08059627113739065 |  | 0.5812973645515213 | 0.5553327031525199 |  |  | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |
| TESSERA | unmatched d_raw (v1, descriptive) | d_raw | 0.022558857272125143 | -0.037330819921593775 | 0.07792628572654545 | 0.5800006463392958 |  | 0.5574417890671707 |  |  | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_contrast.csv |


### 3.2 F10 AUC rows (`MAIN_auc_two_stage.csv`, cosine; E1's draws)

| model | kind | score | year | auc | ci_low_two_stage | ci_high_two_stage | file |
|---|---|---|---|---|---|---|---|
| AEF | fd_pseudo (F10a) | fd_2020 | 2020 | 0.49975762276407 | 0.42822387887731883 | 0.5769756299770239 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | fd_pseudo (F10a) | fd_2021 | 2021 | 0.49512821755780695 | 0.41410663931018205 | 0.5791906795771564 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | fd_pseudo (F10a) | fd_2022 | 2022 | 0.504556692035484 | 0.4595510771742198 | 0.5681313924111717 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | fd_pseudo (F10a) | fd_2023 | 2023 | 0.4783557128314509 | 0.4125766081029349 | 0.5478272232185223 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | fd_event (F10a) | fd_2024 | 2024 | 0.49467578005073765 | 0.4488001504195165 | 0.5663125793422499 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_event (F10b) | plc_d_event_m | 2023 | 0.4877841873091279 | 0.41198206493207484 | 0.5685501214037126 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_pseudo (F10b) | plc_p_2019 | 2019 | 0.5124743484091974 | 0.4572529918453245 | 0.5761749154546302 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_matched_event (F10b) | plc_m_2019 | 2019 | 0.49817409148932734 | 0.4249282756998832 | 0.5765442026403057 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_pseudo (F10b) | plc_p_2020 | 2020 | 0.5027065458012183 | 0.4188778911047685 | 0.5868613973672152 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_matched_event (F10b) | plc_m_2020 | 2020 | 0.4769176078982662 | 0.3971389588011966 | 0.5601940357966566 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_pseudo (F10b) | plc_p_2021 | 2021 | 0.5107049945869084 | 0.44669951291957266 | 0.5965296983076335 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_matched_event (F10b) | plc_m_2021 | 2021 | 0.4891253413479406 | 0.41995628956590464 | 0.564368652528717 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_pseudo (F10b) | plc_p_2022 | 2022 | 0.5093234443421074 | 0.4696086847048166 | 0.5480178450991459 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | placebo_matched_event (F10b) | plc_m_2022 | 2022 | 0.4883254964693716 | 0.4200905537513186 | 0.5621005882039529 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_event (F10c) | x21_d_event_m | 2024 | 0.5198022201754812 | 0.4686832375931046 | 0.5766395802332414 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_pseudo (F10c) | x21_p_2019 | 2019 | 0.4868227576066056 | 0.41758727489778386 | 0.5645151466138049 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_matched_event (F10c) | x21_m_2019 | 2019 | 0.5068188795708307 | 0.46880339021931894 | 0.5587916879694501 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_pseudo (F10c) | x21_p_2020 | 2020 | 0.5111412736115823 | 0.44442072073168887 | 0.5862601595792808 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_matched_event (F10c) | x21_m_2020 | 2020 | 0.5199718842406321 | 0.470759752802642 | 0.5756092306030175 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_pseudo (F10c) | x21_p_2022 | 2022 | 0.5064229967521451 | 0.45906363828309116 | 0.5498180879363304 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_matched_event (F10c) | x21_m_2022 | 2022 | 0.5182590851067268 | 0.46253919255780823 | 0.5776266671517838 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_pseudo (F10c) | x21_p_2023 | 2023 | 0.4891253413479406 | 0.41995628956590464 | 0.564368652528717 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | excl_2021_matched_event (F10c) | x21_m_2023 | 2023 | 0.5227026677654435 | 0.46640294781602765 | 0.584757922343698 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | fd_pseudo (F10a) | fd_2020_cosine | 2020 | 0.5851390437410119 | 0.5375801320758592 | 0.633795127053685 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | fd_pseudo (F10a) | fd_2021_cosine | 2021 | 0.56239597976958 | 0.5048397791015587 | 0.6210477288129024 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | fd_pseudo (F10a) | fd_2022_cosine | 2022 | 0.5414465073440302 | 0.5000878074755356 | 0.5924699942166028 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | fd_pseudo (F10a) | fd_2023_cosine | 2023 | 0.5213453552442354 | 0.4795780637830435 | 0.5722672665330572 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | fd_event (F10a) | fd_2024_cosine | 2024 | 0.5327855607801315 | 0.4791838916029124 | 0.5827289461758949 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_event (F10b) | plc_d_event_m_cosine | 2023 | 0.5308546221338892 | 0.48857457971277424 | 0.5780257504535213 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_pseudo (F10b) | plc_p_2019_cosine | 2019 | 0.5808408874238532 | 0.52905100743397 | 0.6231999266686372 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_matched_event (F10b) | plc_m_2019_cosine | 2019 | 0.5242134858694072 | 0.48465062934936354 | 0.5747295099037864 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_pseudo (F10b) | plc_p_2020_cosine | 2020 | 0.5828122222760839 | 0.5309743187632237 | 0.637290685480699 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_matched_event (F10b) | plc_m_2020_cosine | 2020 | 0.5362353967715352 | 0.49557560238155274 | 0.576126396484022 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_pseudo (F10b) | plc_p_2021_cosine | 2021 | 0.5670657811818314 | 0.5261887724826013 | 0.6090899180752006 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_matched_event (F10b) | plc_m_2021_cosine | 2021 | 0.5283985328097985 | 0.4896116874586175 | 0.5777605227071071 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_pseudo (F10b) | plc_p_2022_cosine | 2022 | 0.5509961704396723 | 0.5109122150674176 | 0.5960409999976539 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | placebo_matched_event (F10b) | plc_m_2022_cosine | 2022 | 0.5273805484188925 | 0.4780489322062226 | 0.5825592894748965 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_event (F10c) | x21_d_event_m_cosine | 2024 | 0.5854864511125115 | 0.5327191117363819 | 0.6274803074968227 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_pseudo (F10c) | x21_p_2019_cosine | 2019 | 0.5690694329988527 | 0.5166079017619827 | 0.6160532627357006 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_matched_event (F10c) | x21_m_2019_cosine | 2019 | 0.5771082779905311 | 0.523310394514095 | 0.6221058313926611 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_pseudo (F10c) | x21_p_2020_cosine | 2020 | 0.5734403024867905 | 0.5238568772928135 | 0.6322296149371045 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_matched_event (F10c) | x21_m_2020_cosine | 2020 | 0.5774395268796355 | 0.5214943715419583 | 0.6251180446856536 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_pseudo (F10c) | x21_p_2022_cosine | 2022 | 0.550422544314638 | 0.508373543381227 | 0.5956129199801784 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_matched_event (F10c) | x21_m_2022_cosine | 2022 | 0.5840564254205245 | 0.5342496134538507 | 0.6228296001760304 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_pseudo (F10c) | x21_p_2023_cosine | 2023 | 0.5283985328097985 | 0.4896116874586175 | 0.5777605227071071 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | excl_2021_matched_event (F10c) | x21_m_2023_cosine | 2023 | 0.5865852279153941 | 0.5340378465857069 | 0.6274195591664453 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |


E1_placebo = row `placebo_event (F10b)`; E1_excl2021 = row `excl_2021_event (F10c)`; AUC of fd_2024 = row `fd_event (F10a)`.


### 3.3 Per-year rows of the main design (`kind` pseudo / matched_event, cosine)

| model | kind | score | year | auc | ci_low_two_stage | ci_high_two_stage | file |
|---|---|---|---|---|---|---|---|
| AEF | pseudo | loo_d_2019 | 2019 | 0.5027469420072067 | 0.44303923082555624 | 0.5715193893486137 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | matched_event | m_d_2019 | 2019 | 0.5217735550277118 | 0.482603171659934 | 0.5737201827012381 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | pseudo | loo_d_2020 | 2020 | 0.5011957276972546 | 0.42343565213320644 | 0.5830058937800171 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | matched_event | m_d_2020 | 2020 | 0.5133307479761501 | 0.46133250098477147 | 0.5719534108699463 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | pseudo | loo_d_2021 | 2021 | 0.5061886987574127 | 0.44455033862077675 | 0.5878293782943477 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | matched_event | m_d_2021 | 2021 | 0.5201415483057831 | 0.47161928579904194 | 0.5752246911692667 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | pseudo | loo_d_2022 | 2022 | 0.503272092685055 | 0.4591159107341829 | 0.5440130569147452 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | matched_event | m_d_2022 | 2022 | 0.514833486838916 | 0.4593263420032626 | 0.5740968860069758 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | pseudo | loo_d_2023 | 2023 | 0.4876387609675699 | 0.4136798593917971 | 0.5665165633512129 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| AEF | matched_event | m_d_2023 | 2023 | 0.5188731074377494 | 0.46309533583286966 | 0.5785010943577775 | runs/R2_20261023/results/13_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | pseudo | loo_d_2019_cosine | 2019 | 0.5770194063373568 | 0.5257842873554719 | 0.6162381876936979 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | matched_event | m_d_2019_cosine | 2019 | 0.5722445747895357 | 0.5140700332292181 | 0.6196067598243893 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | pseudo | loo_d_2020_cosine | 2020 | 0.5742805435713477 | 0.5189638287613413 | 0.6338452806705415 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | matched_event | m_d_2020_cosine | 2020 | 0.5746117924604521 | 0.5152758700700252 | 0.6237395292223814 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | pseudo | loo_d_2021_cosine | 2021 | 0.5631150322361724 | 0.5212987089757188 | 0.6042880663352272 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | matched_event | m_d_2021_cosine | 2021 | 0.5837170972902225 | 0.5303961551722806 | 0.6262656090982842 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | pseudo | loo_d_2022_cosine | 2022 | 0.5453810978072939 | 0.5075132425925192 | 0.5927217843220988 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | matched_event | m_d_2022_cosine | 2022 | 0.5805661932231325 | 0.5274003339950213 | 0.621305780624601 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | pseudo | loo_d_2023_cosine | 2023 | 0.5274128653836831 | 0.48614541423661584 | 0.5750078061686876 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |
| TESSERA | matched_event | m_d_2023_cosine | 2023 | 0.5834666408130949 | 0.5261224971777593 | 0.6265207371117683 | runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv |


## 4. Label-noise translation (`MAIN_label_noise_bound.csv`, analysis 15)


AEF, E2 Contrast_m (`contrast_type` matched (v2-F1, E2)): estimate 0.01758204469436242, U = 0.053099828647664646; cells = U_adjusted, rows a, columns b. Source runs/R2_20261023/results/13_controls_ci/MAIN_label_noise_bound.csv.


| a \ b | b=0.0 | b=0.1 | b=0.2 | b=0.3 |
|---|---|---|---|---|
| 0.0 | 0.053099828647664646 | 0.05899980960851627 | 0.0663747858095808 | 0.07585689806809236 |
| 0.1 | 0.05899980960851627 | 0.0663747858095808 | 0.07585689806809236 | 0.08849971441277439 |
| 0.2 | 0.0663747858095808 | 0.07585689806809234 | 0.08849971441277439 | 0.10619965729532929 |
| 0.3 | 0.07585689806809236 | 0.08849971441277442 | 0.1061996572953293 | 0.13274957161916162 |


AEF, Contrast_fd (`contrast_type` fd (F10a)): estimate 0.00022621875353467935, U = 0.054410023751259716; cells = U_adjusted, rows a, columns b. Source runs/R2_20261023/results/13_controls_ci/MAIN_label_noise_bound.csv.


| a \ b | b=0.0 | b=0.1 | b=0.2 | b=0.3 |
|---|---|---|---|---|
| 0.0 | 0.054410023751259716 | 0.06045558194584413 | 0.06801252968907465 | 0.07772860535894245 |
| 0.1 | 0.06045558194584413 | 0.06801252968907465 | 0.07772860535894245 | 0.09068337291876619 |
| 0.2 | 0.06801252968907465 | 0.07772860535894244 | 0.09068337291876619 | 0.10882004750251943 |
| 0.3 | 0.07772860535894245 | 0.0906833729187662 | 0.10882004750251945 | 0.1360250593781493 |


Assumption column (all rows): "U / (1 - a - b); a = P(claimed | undamaged), b = P(unclaimed | damaged); assumes non-differential label misclassification".



TESSERA, E2 Contrast_m (`contrast_type` matched (v2-F1, E2)): estimate 0.021479470648116727, U = 0.07626121384555472; cells = U_adjusted, rows a, columns b. Source runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_label_noise_bound.csv.


| a \ b | b=0.0 | b=0.1 | b=0.2 | b=0.3 |
|---|---|---|---|---|
| 0.0 | 0.07626121384555472 | 0.08473468205061635 | 0.09532651730694339 | 0.10894459120793532 |
| 0.1 | 0.08473468205061635 | 0.09532651730694339 | 0.10894459120793532 | 0.1271020230759245 |
| 0.2 | 0.09532651730694339 | 0.1089445912079353 | 0.1271020230759245 | 0.15252242769110944 |
| 0.3 | 0.10894459120793532 | 0.12710202307592453 | 0.15252242769110946 | 0.1906530346138868 |


TESSERA, Contrast_fd (`contrast_type` fd (F10a)): estimate -0.019796160744582902, U = 0.038376417343418685; cells = U_adjusted, rows a, columns b. Source runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_label_noise_bound.csv.


| a \ b | b=0.0 | b=0.1 | b=0.2 | b=0.3 |
|---|---|---|---|---|
| 0.0 | 0.038376417343418685 | 0.04264046371490965 | 0.047970521679273355 | 0.05482345334774098 |
| 0.1 | 0.04264046371490965 | 0.047970521679273355 | 0.05482345334774098 | 0.06396069557236446 |
| 0.2 | 0.047970521679273355 | 0.054823453347740976 | 0.06396069557236446 | 0.07675283468683737 |
| 0.3 | 0.05482345334774098 | 0.06396069557236447 | 0.07675283468683738 | 0.09594104335854672 |


Assumption column (all rows): "U / (1 - a - b); a = P(claimed | undamaged), b = P(unclaimed | damaged); assumes non-differential label misclassification".



## 5. Decision-rule table under both readings (secondary, plan 4.10)


`runs/R2_20261023/results/13_controls_ci/MAIN_decision_rule.csv`


| model | score | metric | z_score | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low | auc_2024 | auc_2024_ci_low_two_stage | contrast | contrast_ci_low_two_stage | z_auc_2024 | z_auc_2024_ci_low_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AEF | d_event_m | cosine | z_m | True | False | True | False | True | False | True | False | 0.5194952090099698 | 0.4690549345136519 | 0.01758204469436242 | -0.025539864439479466 | 0.5245124177937208 | 0.46904783805734696 |
| Sentinel-2 | lvl_NDVI_POST1_eventm | NDVI | lvl_NDVI_POST1_z_m | False | False | False | False | False | False | False | False | 0.47045315199821636 | 0.4147769917270544 | -0.04563597396724273 | -0.10259084449018682 | 0.4950448692937963 | 0.4176874692016207 |
| Sentinel-2 | lvl_NDVI_POST2_eventm | NDVI | lvl_NDVI_POST2_z_m | False | False | False | False | False | False | False | False | 0.4735872184651818 | 0.4070284819896672 | -0.023921738711387308 | -0.1141940215249718 | 0.4821510469217748 | 0.41650808646730936 |
| Sentinel-2 | lvl_NDVI_SUMMER_eventm | NDVI | lvl_NDVI_SUMMER_z_m | False | False | False | False | False | False | False | False | 0.47835436591024844 | 0.43514639331560173 | -0.013450066520750148 | -0.059470658178894555 | 0.4918550975367228 | 0.45215079891231225 |
| Sentinel-2 | lvl_CIre_POST1_eventm | CIre | lvl_CIre_POST1_z_m | False | False | False | False | False | False | False | False | 0.47266038682347694 | 0.42249616083947056 | -0.043834916140702784 | -0.09136214503959965 | 0.4922691042862717 | 0.43053694720178415 |
| Sentinel-2 | lvl_CIre_POST2_eventm | CIre | lvl_CIre_POST2_z_m | False | False | False | False | False | False | False | False | 0.4740291687165932 | 0.40668764517071027 | -0.014782420124331397 | -0.0984394145347671 | 0.48083353485152974 | 0.411818142292277 |
| Sentinel-2 | lvl_CIre_SUMMER_eventm | CIre | lvl_CIre_SUMMER_z_m | False | False | False | False | False | False | False | False | 0.4694212470795573 | 0.42136480535074844 | -0.027514698939959725 | -0.07377177964678612 | 0.48185485500860975 | 0.4406276362842985 |
| Sentinel-2 | did_NDVI_POST1_eventm | NDVI | did_NDVI_POST1_z_m | False | False | False | False | False | False | False | False | 0.45890207035544156 | 0.42336446602127675 | -0.06138844418570816 | -0.10375192972218124 | 0.4568408757786735 | 0.4166025161980433 |
| Sentinel-2 | did_NDVI_POST2_eventm | NDVI | did_NDVI_POST2_z_m | False | False | False | False | False | False | False | False | 0.4597302028235473 | 0.41084841832519264 | -0.03210084281686815 | -0.09122648072132573 | 0.4502359298299022 | 0.40672481593777415 |
| Sentinel-2 | did_NDVI_SUMMER_eventm | NDVI | did_NDVI_SUMMER_z_m | False | False | False | False | False | False | False | False | 0.468469788699499 | 0.4175751522275459 | -0.024186387434554923 | -0.0743199284223623 | 0.4663631950614118 | 0.4249573385832311 |
| Sentinel-2 | did_CIre_POST1_eventm | CIre | did_CIre_POST1_z_m | False | False | False | False | False | False | False | False | 0.47445263832905826 | 0.4370092587982471 | -0.04665155830924994 | -0.09169307585927329 | 0.4824454928545255 | 0.44136546974620683 |
| Sentinel-2 | did_CIre_POST2_eventm | CIre | did_CIre_POST2_z_m | False | False | False | False | False | False | False | False | 0.477567639560105 | 0.4151100432324621 | -0.006341053004472297 | -0.07455232925376154 | 0.48143955249438714 | 0.42574167138335184 |
| Sentinel-2 | did_CIre_SUMMER_eventm | CIre | did_CIre_SUMMER_z_m | False | False | False | False | False | False | False | False | 0.4741026369056887 | 0.42162534947845615 | -0.02173403141361263 | -0.07818453067763546 | 0.46819501561627025 | 0.423638025550263 |


`runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_decision_rule.csv`


| model | score | metric | z_score | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low | auc_2024 | auc_2024_ci_low_two_stage | contrast | contrast_ci_low_two_stage | z_auc_2024 | z_auc_2024_ci_low_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TESSERA | d_event_m | cosine | z_m_cosine | True | True | True | False | True | False | True | False | 0.5813418003781085 | 0.5250053420532047 | 0.021479470648116727 | -0.03721600508507253 | 0.5125874577859647 | 0.4334346615264207 |
| TESSERA | d_event_m | euclidean | z_m_euclidean | True | True | True | False | True | False | True | False | 0.5801622311632492 | 0.5238020803616721 | 0.021325965065361108 | -0.03862321771720885 | 0.5077075961025741 | 0.4262339059152139 |


`runs/R2_20261023/results/12_aggregation_test/AGG_verdict.csv`


| score | is_primary | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low | auc_2024 | auc_2024_ci_low_two_stage | contrast | contrast_ci_low_two_stage | z_auc_2024 | z_auc_2024_ci_low_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| parcel_mean | False | True | False | True | False | True | False | True | False | 0.5199787665283274 | 0.47117672391293586 | 0.01896213364218391 | -0.02408339204829534 | 0.5254077791718946 | 0.4700306681039897 |
| pmean_V0 | True | True | False | True | False | True | False | True | False | 0.5403516391596693 | 0.49236884452065033 | 0.016803397355467653 | -0.026410739863378968 | 0.5233085609497152 | 0.4653304493587635 |
| pmed_V0 | False | True | False | True | False | True | False | True | False | 0.5372751986616479 | 0.4876237580645441 | 0.018814142779011056 | -0.024132293770486778 | 0.5253032204098703 | 0.46723508383743007 |
| p90_V0 | False | True | True | True | False | True | False | True | False | 0.5533571405591481 | 0.5090615623085342 | 0.0135492069620049 | -0.029339218576552896 | 0.5149358170060805 | 0.45752572877694153 |
| exc_V0 | False | True | False | False | False | False | False | False | False | 0.5031126339156452 | 0.4826330211343363 | -0.025046649293826273 | -0.04574984424187973 | 0.4761546723952739 | 0.36895670484598725 |
| pmean_V1 | False | True | False | True | False | True | False | True | False | 0.5517911407199626 | 0.4971283180017894 | 0.027986208508648858 | -0.014177856869628663 | 0.5238867461430575 | 0.4690295635197972 |
| pmed_V1 | False | True | False | True | False | True | False | True | False | 0.5506223702664796 | 0.4943637352208798 | 0.02950561009817665 | -0.012717109063655623 | 0.5286056568489949 | 0.4724574137285267 |
| p90_V1 | False | True | True | True | False | True | False | True | False | 0.5654511453950444 | 0.5140183119900886 | 0.024476975222066266 | -0.020656759455388734 | 0.5192554932211314 | 0.4604838509133143 |
| exc_V1 | False | True | False | False | False | True | False | False | False | 0.5021841397849462 | 0.47792425739244054 | -0.015613312295465143 | -0.035042863713682294 | 0.5077380952380952 | 0.36069940476190476 |


`runs/R2_20261023/results/12_aggregation_test/sens_excl_east18/AGG_verdict.csv`


| score | is_primary | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low | auc_2024 | auc_2024_ci_low_two_stage | contrast | contrast_ci_low_two_stage | z_auc_2024 | z_auc_2024_ci_low_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| parcel_mean | False | True | False | True | False | True | False | True | False | 0.5295865029485134 | 0.4788598270669387 | 0.02369212054968406 | -0.02403294410545139 | 0.5247119800435446 | 0.46984408518669996 |
| pmean_V0 | True | True | True | True | False | True | False | True | False | 0.5496399199626257 | 0.5001771228819193 | 0.02120108949553534 | -0.0266137067728221 | 0.5210009960598341 | 0.46508476208673794 |
| pmed_V0 | False | True | False | True | False | True | False | True | False | 0.5461008224104648 | 0.494024712312957 | 0.022556788632577374 | -0.02412863970083671 | 0.5228080072633036 | 0.4670350906494757 |
| p90_V0 | False | True | True | True | False | True | False | True | False | 0.5601382143203434 | 0.5151832459646035 | 0.016420002291819058 | -0.029339218576552896 | 0.5119659400424867 | 0.45712871528990134 |
| exc_V0 | False | True | False | False | False | False | False | False | False | 0.5050816680917081 | 0.4822328812677014 | -0.025529983163944392 | -0.045621024530324836 | 0.48308311575282853 | 0.3800179910116657 |
| pmean_V1 | False | True | True | True | False | True | False | True | False | 0.5599415659093029 | 0.5067810025707719 | 0.030370186180959213 | -0.014361286789149167 | 0.5212445218039972 | 0.4684656686228479 |
| pmed_V1 | False | True | True | True | False | True | False | True | False | 0.558651664439126 | 0.5021254654684915 | 0.0317859696018401 | -0.013647056159084158 | 0.5267926522239145 | 0.47228425764938653 |
| p90_V1 | False | True | True | True | False | True | False | True | False | 0.5704472694495384 | 0.518941991746896 | 0.024107170608895556 | -0.021194887638083207 | 0.5137848506511671 | 0.46022110803567345 |
| exc_V1 | False | True | False | False | False | False | False | False | False | 0.5024010816523171 | 0.47724537305906384 | -0.016565132253753334 | -0.03633197118363319 | 0.4928571428571429 | 0.3481845238095238 |


`runs/R2_20261023/results/tessera/t04_aggregation_test/AGG_verdict.csv`


| score | is_primary | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low | auc_2024 | auc_2024_ci_low_two_stage | contrast | contrast_ci_low_two_stage | z_auc_2024 | z_auc_2024_ci_low_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| parcel_mean | False | True | True | True | False | True | False | True | False | 0.5800006463392958 | 0.5233738485019357 | 0.022558857272125143 | -0.037330819921593775 | 0.5104626173509784 | 0.4319722194793327 |
| pmean_V0 | True | True | True | True | False | True | False | True | False | 0.5951411443437232 | 0.5391167543739768 | 0.012689256225055345 | -0.04431363251828465 | 0.5045486127942863 | 0.4208969820651987 |
| pmed_V0 | False | True | True | True | False | True | False | True | False | 0.5920063987590286 | 0.5343046911429414 | 0.012130172734176714 | -0.04547776432549742 | 0.504508216588298 | 0.42161160149006455 |
| p90_V0 | False | True | True | True | False | True | False | True | False | 0.5980577504160809 | 0.5433037648146618 | 0.007242231809588384 | -0.046585947998997554 | 0.5001373471003603 | 0.41919073653909694 |
| exc_V0 | False | True | False | False | False | False | False | False | False | 0.5295336661980706 | 0.4961692858603735 | -0.004710197618239764 | -0.044388378586108286 | 0.41347626339969373 | 0.3330962573104784 |
| pmean_V1 | False | True | True | True | False | True | False | True | False | 0.5979117270223702 | 0.5400816663307414 | 0.022732427138712707 | -0.0360318946339795 | 0.5163542111541464 | 0.43381042130991737 |
| pmed_V1 | False | True | True | True | False | True | False | True | False | 0.5923302357775061 | 0.5365031559274984 | 0.02157194822025532 | -0.03650508809061563 | 0.5143219003578634 | 0.43155109000810343 |
| p90_V1 | False | True | True | True | False | True | False | True | False | 0.6095901506560829 | 0.5524346263606134 | 0.020703061720395266 | -0.03634274141435782 | 0.5202273831789465 | 0.44137362432275185 |
| exc_V1 | False | True | False | False | False | False | False | False | False | 0.5108684446931653 | 0.47817405585790695 | -0.017167135472659467 | -0.045768481158046694 | 0.48302954116907604 | 0.35190131992457574 |


`runs/R2_20261023/results/13_controls_ci/A2_stability.csv` (rows kind = summary)


| parcel_set | model | score | n | n_damaged | n_eligible_districts | auc | ci_low_two_stage | ci_high_two_stage | contrast | contrast_ci_low_two_stage | contrast_ci_high_two_stage | z_score | z_auc | z_ci_low_two_stage | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | AEF | d_event_m | 4792 | 2219 | 19 | 0.5194952090099698 | 0.4690549345136519 | 0.5767030264283335 | 0.01758204469436242 | -0.025539864439479466 | 0.053099828647664646 | z_m | 0.5245124177937208 | 0.46904783805734696 | True | False | True | False | True | False | True | False |
| excl_culture_change | AEF | d_event_m | 3408 | 1799 | 15 | 0.5532391654356233 | 0.4883483053399721 | 0.6103609075295894 | 0.03711056152173542 | -0.01454688859799608 | 0.0869369285295409 | z_m | 0.5308812057031885 | 0.46998223971722525 | True | False | True | False | True | False | True | False |
| stable_full_only | AEF | d_event_m | 957 | 404 | 3 | 0.5767850735557948 | 0.4900966985098196 | 0.6544983490472213 | 0.015321133835665579 | -0.1414323943010454 | 0.12409832997237599 | z_m | 0.4947972730534625 | 0.3012191358024692 | True | False | True | False | False | False | False | False |


`runs/R2_20261023/results/tessera/t05_controls_ci/A2_stability.csv` (rows kind = summary)


| parcel_set | model | score | n | n_damaged | n_eligible_districts | auc | ci_low_two_stage | ci_high_two_stage | contrast | contrast_ci_low_two_stage | contrast_ci_high_two_stage | z_score | z_auc | z_ci_low_two_stage | cond1_auc2024_point_gt_0p5 | cond1_auc2024_ci_low_gt_0p5 | cond2_contrast_point_gt_0 | cond2_contrast_ci_low_gt_0 | cond3_z_auc2024_point_gt_0p5 | cond3_z_auc2024_ci_low_gt_0p5 | all_point | all_ci_low |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | TESSERA | d_event_m_cosine | 4792 | 2219 | 19 | 0.5813418003781085 | 0.5250053420532047 | 0.6251973697818519 | 0.021479470648116727 | -0.03721600508507253 | 0.07626121384555472 | z_m_cosine | 0.5125874577859647 | 0.4334346615264207 | True | True | True | False | True | False | True | False |
| excl_culture_change | TESSERA | d_event_m_cosine | 3408 | 1799 | 15 | 0.600876392185503 | 0.5362203859588717 | 0.6595190269046587 | 0.024290006141384657 | -0.037123982783679906 | 0.09107334457264712 | z_m_cosine | 0.5113117665609906 | 0.4301563531779169 | True | True | True | False | True | False | True | False |
| stable_full_only | TESSERA | d_event_m_cosine | 957 | 404 | 3 | 0.5617151058485828 | 0.46966740575866006 | 0.6583149882240584 | -0.07753857194115521 | -0.15431525241675614 | -0.013661259390719745 | z_m_cosine | 0.3500179404377467 | 0.2536961097233787 | True | False | False | False | False | False | False | False |


## 6. Positive control A1 (plan 4.8)


`runs/R2_20261023/results/13_controls_ci/A1_positive_control.csv`


| model | score_source | split_type | split_value | change_years | level_used | n_eligible_strata | n_pos | n_neg | auc | ci_low_fixed | ci_high_fixed | ci_low_two_stage | ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AEF | parcel_mean_cosine | overall | all | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6906797098462075 | 0.6589094806900877 | 0.8332656315557581 | 0.654545036966226 | 0.8332075931720487 |
| AEF | parcel_mean_cosine | by_class | chmelnice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 11 | 404 | 3700 | 0.8492745356671776 | 0.7682599355531686 | 0.8586314276588949 | 0.740544886432834 | 0.8781321110000394 |
| AEF | parcel_mean_cosine | by_class | ovocný sad | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 20 | 1129 | 4785 | 0.6430925624429178 | 0.5424866295105443 | 0.7315239117973189 | 0.5359438902363479 | 0.749589971977147 |
| AEF | parcel_mean_cosine | by_class | vinice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 21 | 2176 | 22465 | 0.6866202488423265 | 0.6548146470708123 | 0.810334065714571 | 0.6461335756082696 | 0.8148516354030295 |
| AEF | parcel_mean_cosine | overall | all | 2019-2024 (sensitivity) | (Y, OKRES_KOD, KULTURANAZ) | 63 | 4422 | 37140 | 0.6989493416243641 | 0.6706243848489083 | 0.8353733110363606 | 0.6689430408989578 | 0.8374619304767185 |
| AEF | parcel_mean_cosine | by_class | chmelnice | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 13 | 458 | 4440 | 0.8565456320463564 | 0.7769510582010583 | 0.8653225806451613 | 0.7483242303510044 | 0.8833647201105735 |
| AEF | parcel_mean_cosine | by_class | ovocný sad | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 24 | 1384 | 5742 | 0.6494460311980164 | 0.5296101818278105 | 0.732281394689711 | 0.5225369419110746 | 0.7496968661848457 |
| AEF | parcel_mean_cosine | by_class | vinice | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 26 | 2580 | 26958 | 0.695095836987784 | 0.6674911337847758 | 0.8069342094890122 | 0.6595927839915708 | 0.8119911365350767 |
| AEF | pmean_V0 | overall | all | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30945 | 0.7010972601990658 | 0.6665315475216816 | 0.8470245608971562 | 0.6634833801852411 | 0.846697768336707 |
| AEF | pmean_V0 | by_class | chmelnice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 11 | 404 | 3700 | 0.8635788385440805 | 0.793859649122807 | 0.8715765729798787 | 0.7679747294608156 | 0.8911360111881476 |
| AEF | pmean_V0 | by_class | ovocný sad | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 20 | 1129 | 4785 | 0.6420204105944486 | 0.5405473050636158 | 0.7368918112292595 | 0.533782484503427 | 0.7523776664930023 |
| AEF | pmean_V0 | by_class | vinice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 21 | 2176 | 22460 | 0.6970005705835318 | 0.6621753209991168 | 0.8263757115749526 | 0.6537680518910176 | 0.8304338007021187 |


`runs/R2_20261023/results/tessera/t05_controls_ci/A1_positive_control.csv`


| model | score_source | split_type | split_value | change_years | level_used | n_eligible_strata | n_pos | n_neg | auc | ci_low_fixed | ci_high_fixed | ci_low_two_stage | ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TESSERA | parcel_mean_cosine | overall | all | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6661851752549068 | 0.6353907218429399 | 0.844378569543734 | 0.6327726733670103 | 0.8441714518535601 |
| TESSERA | parcel_mean_cosine | by_class | chmelnice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 11 | 404 | 3700 | 0.8690331895476097 | 0.7841031149301826 | 0.9011904761904762 | 0.7664736456176673 | 0.9051660113157874 |
| TESSERA | parcel_mean_cosine | by_class | ovocný sad | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 20 | 1129 | 4785 | 0.6743835126871303 | 0.577723077623768 | 0.7708113730815394 | 0.5663044493023941 | 0.7831434943076208 |
| TESSERA | parcel_mean_cosine | by_class | vinice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 21 | 2176 | 22465 | 0.6605675804452237 | 0.6287923186666364 | 0.7896219463281315 | 0.6191434104750242 | 0.7941772468614408 |
| TESSERA | parcel_mean_cosine | overall | all | 2019-2024 (sensitivity) | (Y, OKRES_KOD, KULTURANAZ) | 63 | 4422 | 37140 | 0.6736173221702145 | 0.649704478372209 | 0.8440688451981361 | 0.6466992784602174 | 0.8460944536103567 |
| TESSERA | parcel_mean_cosine | by_class | chmelnice | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 13 | 458 | 4440 | 0.8709532657303017 | 0.7883597883597884 | 0.9011904761904762 | 0.7715684289962507 | 0.9047694826368665 |
| TESSERA | parcel_mean_cosine | by_class | ovocný sad | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 24 | 1384 | 5742 | 0.6911898559367251 | 0.5920613544197153 | 0.7769242099076754 | 0.582959571833087 | 0.7891769736496739 |
| TESSERA | parcel_mean_cosine | by_class | vinice | 2019-2024 (sensitivity) | (Y, OKRES_KOD) | 26 | 2580 | 26958 | 0.6682623998983546 | 0.6434749118552295 | 0.7886596579980503 | 0.6365518984782403 | 0.795973849413489 |
| TESSERA | pmean_V0 | overall | all | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3675 | 30750 | 0.6815386687778651 | 0.6529714341551487 | 0.8526711648486096 | 0.6500081892282644 | 0.8540227929812331 |
| TESSERA | pmean_V0 | by_class | chmelnice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 11 | 404 | 3700 | 0.8784000570389647 | 0.8180272108843537 | 0.8857142857142857 | 0.7978847533165313 | 0.9083432539682539 |
| TESSERA | pmean_V0 | by_class | ovocný sad | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 20 | 1129 | 4780 | 0.6697375213437636 | 0.557571972905427 | 0.7788643527651601 | 0.5451369739543461 | 0.7904852133802832 |
| TESSERA | pmean_V0 | by_class | vinice | 2020-2024 (primary, D6) | (Y, OKRES_KOD) | 21 | 2142 | 22270 | 0.6760569367982422 | 0.6466658709614854 | 0.806752846567209 | 0.6377107672232191 | 0.8087332975199937 |


`runs/R2_20261023/results/13_controls_ci/A1_event_time_profile.csv` (primary change years)


| model | k | change_years | level_used | n_eligible_strata | n_pos | n_neg | auc | ci_low_two_stage | ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|
| AEF | -2 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 43 | 2973 | 24760 | 0.629616530991124 | 0.6002229645589311 | 0.6734106744872927 |
| AEF | -1 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6540110309177594 | 0.6341849788052003 | 0.7675018740361693 |
| AEF | 0 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6906797098462075 | 0.654545036966226 | 0.8332075931720487 |
| AEF | 1 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 42 | 3093 | 24760 | 0.6326349111545737 | 0.6012060664396492 | 0.7095449650759232 |
| AEF | 2 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 31 | 2232 | 18570 | 0.6141754492686742 | 0.5949976698471594 | 0.7936003314863432 |


`runs/R2_20261023/results/tessera/t05_controls_ci/A1_event_time_profile.csv` (primary change years)


| model | k | change_years | level_used | n_eligible_strata | n_pos | n_neg | auc | ci_low_two_stage | ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|
| TESSERA | -2 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 43 | 2973 | 24760 | 0.6486979034316993 | 0.6020882530133317 | 0.7193208659310356 |
| TESSERA | -1 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6497500212387881 | 0.6100167277259572 | 0.7812370226514029 |
| TESSERA | 0 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 52 | 3709 | 30950 | 0.6661851752549068 | 0.6327726733670103 | 0.8441714518535601 |
| TESSERA | 1 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 42 | 3093 | 24760 | 0.5939382280831872 | 0.5567480846815172 | 0.7441767400979215 |
| TESSERA | 2 | 2020-2024 (primary, D6) | (Y, OKRES_KOD, KULTURANAZ) | 31 | 2232 | 18570 | 0.5795075200249319 | 0.559536404414926 | 0.780743204503628 |


`n_pos` / `n_neg` are pool rows before restriction to eligible strata (src/common/controls.py:681-683).


## 7. Sentinel-2 paired table (`MAIN_s2_paired.csv`, plan 4.5 / D7)


`runs/R2_20261023/results/13_controls_ci/MAIN_s2_paired.csv`


| s2_score | n | n_damaged | n_eligible | s2_auc | s2_ci_low_two_stage | s2_ci_high_two_stage | aef_auc | aef_ci_low_two_stage | aef_ci_high_two_stage | diff_s2_minus_aef | diff_ci_low_two_stage | diff_ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lvl_NDVI_POST1_eventm | 3912 | 1842 | 17 | 0.47045315199821636 | 0.4147769917270544 | 0.5162153151119789 | 0.5276963379967672 | 0.46924962373890605 | 0.5747242115273858 | -0.05724318599855083 | -0.13539094234734253 | 0.0237529623965092 |
| lvl_NDVI_POST2_eventm | 4608 | 2133 | 18 | 0.4735872184651818 | 0.4070284819896672 | 0.523554936277607 | 0.5207257990543932 | 0.4698498542805775 | 0.5741563451702376 | -0.04713858058921139 | -0.12316986302801416 | 0.021985304740220816 |
| lvl_NDVI_SUMMER_eventm | 4758 | 2216 | 19 | 0.47835436591024844 | 0.43514639331560173 | 0.532900552948405 | 0.5196003136696928 | 0.4692037200540307 | 0.5767030264283335 | -0.0412459477594444 | -0.09085102868235091 | 0.010303493523007603 |
| lvl_CIre_POST1_eventm | 3912 | 1842 | 17 | 0.47266038682347694 | 0.42249616083947056 | 0.5179375520348282 | 0.5276963379967672 | 0.46924962373890605 | 0.5747242115273858 | -0.05503595117329024 | -0.12646110159034685 | 0.021927345532127433 |
| lvl_CIre_POST2_eventm | 4608 | 2133 | 18 | 0.4740291687165932 | 0.40668764517071027 | 0.5309559818349281 | 0.5207257990543932 | 0.4698498542805775 | 0.5741563451702376 | -0.04669663033780003 | -0.1287797053399924 | 0.02976415666548929 |
| lvl_CIre_SUMMER_eventm | 4758 | 2216 | 19 | 0.4694212470795573 | 0.42136480535074844 | 0.533529244535682 | 0.5196003136696928 | 0.4692037200540307 | 0.5767030264283335 | -0.050179066590135546 | -0.09684831036701737 | 0.007225031868071848 |
| did_NDVI_POST1_eventm | 3827 | 1807 | 17 | 0.45890207035544156 | 0.42336446602127675 | 0.5096274142275905 | 0.5260168559912056 | 0.45827685379080196 | 0.575422150381656 | -0.06711478563576406 | -0.13658089345778737 | 0.03515525800175152 |
| did_NDVI_POST2_eventm | 4295 | 2045 | 18 | 0.4597302028235473 | 0.41084841832519264 | 0.5228918208301965 | 0.5282925529890787 | 0.46969573012813376 | 0.5764606127859192 | -0.06856235016553142 | -0.1344235838125142 | 0.011993089194398563 |
| did_NDVI_SUMMER_eventm | 4434 | 2100 | 19 | 0.468469788699499 | 0.4175751522275459 | 0.5359419251219171 | 0.528269570712853 | 0.4764247136381105 | 0.5768878397683799 | -0.05979978201335395 | -0.12199633907255729 | 0.015855927922388408 |
| did_CIre_POST1_eventm | 3827 | 1807 | 17 | 0.47445263832905826 | 0.4370092587982471 | 0.5257447177323155 | 0.5260168559912056 | 0.45827685379080196 | 0.575422150381656 | -0.05156421766214736 | -0.12235453282211257 | 0.04249160819740196 |
| did_CIre_POST2_eventm | 4295 | 2045 | 18 | 0.477567639560105 | 0.4151100432324621 | 0.5509318901702737 | 0.5282925529890787 | 0.46969573012813376 | 0.5764606127859192 | -0.05072491342897373 | -0.12437519506677701 | 0.039489448525035845 |
| did_CIre_SUMMER_eventm | 4434 | 2100 | 19 | 0.4741026369056887 | 0.42162534947845615 | 0.5490792802582264 | 0.528269570712853 | 0.4764247136381105 | 0.5768878397683799 | -0.05416693380716425 | -0.11150962056532597 | 0.02227382974975223 |


`runs/R2_20261023/results/tessera/t05_controls_ci/MAIN_s2_paired.csv`


| s2_score | n | n_damaged | n_eligible | s2_auc | tessera_auc | tessera_ci_low_two_stage | tessera_ci_high_two_stage | diff_s2_minus_tessera | diff_ci_low_two_stage | diff_ci_high_two_stage |
|---|---|---|---|---|---|---|---|---|---|---|
| lvl_NDVI_POST1_eventm | 3912 | 1842 | 17 | 0.47045315199821636 | 0.5515746056518589 | 0.49760341045504947 | 0.5975252207126074 | -0.08112145365364254 | -0.16806720377819967 | 0.0004292247454713736 |
| lvl_NDVI_POST2_eventm | 4608 | 2133 | 18 | 0.4735872184651818 | 0.5823820284682671 | 0.5263670496709446 | 0.6302318459339387 | -0.10879481000308533 | -0.16795500697739546 | -0.048578571616292095 |
| lvl_NDVI_SUMMER_eventm | 4758 | 2216 | 19 | 0.47835436591024844 | 0.5812994656297242 | 0.5250053420532047 | 0.6261937078936514 | -0.1029450997194758 | -0.17413272600745067 | -0.01800920860601184 |
| lvl_CIre_POST1_eventm | 3912 | 1842 | 17 | 0.47266038682347694 | 0.5515746056518589 | 0.49760341045504947 | 0.5975252207126074 | -0.07891421882838195 | -0.15540356771312808 | -0.004284365089065771 |
| lvl_CIre_POST2_eventm | 4608 | 2133 | 18 | 0.4740291687165932 | 0.5823820284682671 | 0.5263670496709446 | 0.6302318459339387 | -0.10835285975167397 | -0.16621214566810502 | -0.04503241661934493 |
| lvl_CIre_SUMMER_eventm | 4758 | 2216 | 19 | 0.4694212470795573 | 0.5812994656297242 | 0.5250053420532047 | 0.6261937078936514 | -0.11187821855016694 | -0.18672699320163394 | -0.018159411164950425 |
| did_NDVI_POST1_eventm | 3827 | 1807 | 17 | 0.45890207035544156 | 0.5484838768779773 | 0.48845594897462324 | 0.5958798045040774 | -0.08958180652253572 | -0.1562695737504229 | 0.008585810010529268 |
| did_NDVI_POST2_eventm | 4295 | 2045 | 18 | 0.4597302028235473 | 0.5681247383842613 | 0.5193453029618205 | 0.6138747231480819 | -0.10839453556071393 | -0.17026277969411618 | -0.03379697832376326 |
| did_NDVI_SUMMER_eventm | 4434 | 2100 | 19 | 0.468469788699499 | 0.5679101675199898 | 0.5198525562219203 | 0.6112802610398538 | -0.09944037882049078 | -0.17104555731805174 | -0.011712370127037519 |
| did_CIre_POST1_eventm | 3827 | 1807 | 17 | 0.47445263832905826 | 0.5484838768779773 | 0.48845594897462324 | 0.5958798045040774 | -0.07403123854891902 | -0.13632134965288714 | 0.01807255154865912 |
| did_CIre_POST2_eventm | 4295 | 2045 | 18 | 0.477567639560105 | 0.5681247383842613 | 0.5193453029618205 | 0.6138747231480819 | -0.09055709882415625 | -0.15271132594073758 | -0.012764917984140818 |
| did_CIre_SUMMER_eventm | 4434 | 2100 | 19 | 0.4741026369056887 | 0.5679101675199898 | 0.5198525562219203 | 0.6112802610398538 | -0.09380753061430108 | -0.16331360247738816 | -0.008011040882729858 |


S2 matched contrasts and z_m rows: `MAIN_contrast.csv` / `MAIN_auc_two_stage.csv` of 13, model Sentinel-2.


## 8. Pixel level (12, 12 --exclude-east-of-18, t04; plan 4.6)


`runs/R2_20261023/results/12_aggregation_test/AGG_contrast.csv` (tau = 0.09812399744987488, `runs/R2_20261023/results/12_aggregation_test/tau.txt`)


| score | contrast | auc_event | auc_pseudo_mean | ci_low_two_stage | ci_high_two_stage | n | n_damaged | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | 0.01896213364218391 | 0.5199787665283274 | 0.5010166328861435 | -0.02408339204829534 | 0.05546739257298926 | 4800 | 2222 | 19 |
| pmean_V0 | 0.016803397355467653 | 0.5403516391596693 | 0.5235482418042017 | -0.026410739863378968 | 0.05391076986991031 | 4800 | 2222 | 19 |
| pmed_V0 | 0.018814142779011056 | 0.5372751986616479 | 0.5184610558826368 | -0.024132293770486778 | 0.054475176536889984 | 4800 | 2222 | 19 |
| p90_V0 | 0.0135492069620049 | 0.5533571405591481 | 0.5398079335971432 | -0.029339218576552896 | 0.05248240820915562 | 4800 | 2222 | 19 |
| exc_V0 | -0.025046649293826273 | 0.5031126339156452 | 0.5281592832094715 | -0.04574984424187973 | -0.008084944073021365 | 4800 | 2222 | 19 |
| pmean_V1 | 0.027986208508648858 | 0.5517911407199626 | 0.5238049322113137 | -0.014177856869628663 | 0.07254029436027833 | 3898 | 2070 | 16 |
| pmed_V1 | 0.02950561009817665 | 0.5506223702664796 | 0.521116760168303 | -0.012717109063655623 | 0.07233425715542836 | 3898 | 2070 | 16 |
| p90_V1 | 0.024476975222066266 | 0.5654511453950444 | 0.5409741701729781 | -0.020656759455388734 | 0.0708319704116922 | 3898 | 2070 | 16 |
| exc_V1 | -0.015613312295465143 | 0.5021841397849462 | 0.5177974520804114 | -0.035042863713682294 | -0.00042031863447747776 | 3898 | 2070 | 16 |


`runs/R2_20261023/results/12_aggregation_test/AGG_auc.csv` (year 2024)


| score | kind | year | n | n_damaged | auc | ci_low_two_stage | ci_high_two_stage | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | raw | 2024 | 4800 | 2222 | 0.5199787665283274 | 0.47117672391293586 | 0.5767958052587782 | 19 |
| pmean_V0 | raw | 2024 | 4800 | 2222 | 0.5403516391596693 | 0.49236884452065033 | 0.595994585273094 | 19 |
| pmed_V0 | raw | 2024 | 4800 | 2222 | 0.5372751986616479 | 0.4876237580645441 | 0.5936186239908922 | 19 |
| p90_V0 | raw | 2024 | 4800 | 2222 | 0.5533571405591481 | 0.5090615623085342 | 0.6062779393380031 | 19 |
| exc_V0 | raw | 2024 | 4800 | 2222 | 0.5031126339156452 | 0.4826330211343363 | 0.5276008059773958 | 19 |
| pmean_V1 | raw | 2024 | 3898 | 2070 | 0.5517911407199626 | 0.4971283180017894 | 0.6159055715041009 | 16 |
| pmed_V1 | raw | 2024 | 3898 | 2070 | 0.5506223702664796 | 0.4943637352208798 | 0.6149207882389416 | 16 |
| p90_V1 | raw | 2024 | 3898 | 2070 | 0.5654511453950444 | 0.5140183119900886 | 0.6270008172732301 | 16 |
| exc_V1 | raw | 2024 | 3898 | 2070 | 0.5021841397849462 | 0.47792425739244054 | 0.525414052984478 | 16 |
| parcel_mean_z | z | 2024 | 4800 | 2222 | 0.5254077791718946 | 0.4700306681039897 | 0.5750110457249685 | 19 |
| pmean_V0_z | z | 2024 | 4800 | 2222 | 0.5233085609497152 | 0.4653304493587635 | 0.5737296223013334 | 19 |
| pmed_V0_z | z | 2024 | 4800 | 2222 | 0.5253032204098703 | 0.46723508383743007 | 0.5766058240585129 | 19 |
| p90_V0_z | z | 2024 | 4800 | 2222 | 0.5149358170060805 | 0.45752572877694153 | 0.5664798296738115 | 19 |
| exc_V0_z | z | 2024 | 1803 | 1078 | 0.4761546723952739 | 0.36895670484598725 | 0.5508407679370089 | 4 |
| pmean_V1_z | z | 2024 | 3898 | 2070 | 0.5238867461430575 | 0.4690295635197972 | 0.5804484542301707 | 16 |
| pmed_V1_z | z | 2024 | 3898 | 2070 | 0.5286056568489949 | 0.4724574137285267 | 0.5855173856259219 | 16 |
| p90_V1_z | z | 2024 | 3898 | 2070 | 0.5192554932211314 | 0.4604838509133143 | 0.5803046018158153 | 16 |
| exc_V1_z | z | 2024 | 1062 | 687 | 0.5077380952380952 | 0.36069940476190476 | 0.6595535714285713 | 1 |


`runs/R2_20261023/results/12_aggregation_test/sens_excl_east18/AGG_contrast.csv` (tau = 0.09826280176639537, `runs/R2_20261023/results/12_aggregation_test/sens_excl_east18/tau.txt`)


| score | contrast | auc_event | auc_pseudo_mean | ci_low_two_stage | ci_high_two_stage | n | n_damaged | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | 0.02369212054968406 | 0.5295865029485134 | 0.5058943823988293 | -0.02403294410545139 | 0.06828956230082794 | 4528 | 2194 | 19 |
| pmean_V0 | 0.02120108949553534 | 0.5496399199626257 | 0.5284388304670904 | -0.0266137067728221 | 0.0691757026072397 | 4528 | 2194 | 19 |
| pmed_V0 | 0.022556788632577374 | 0.5461008224104648 | 0.5235440337778874 | -0.02412863970083671 | 0.06744208298645259 | 4528 | 2194 | 19 |
| p90_V0 | 0.016420002291819058 | 0.5601382143203434 | 0.5437182120285243 | -0.029339218576552896 | 0.06403452587495786 | 4528 | 2194 | 19 |
| exc_V0 | -0.025529983163944392 | 0.5050816680917081 | 0.5306116512556525 | -0.045621024530324836 | -0.0067499667976878225 | 4528 | 2194 | 19 |
| pmean_V1 | 0.030370186180959213 | 0.5599415659093029 | 0.5295713797283437 | -0.014361286789149167 | 0.0799101531983456 | 3737 | 2047 | 16 |
| pmed_V1 | 0.0317859696018401 | 0.558651664439126 | 0.5268656948372858 | -0.013647056159084158 | 0.07943856764382287 | 3737 | 2047 | 16 |
| p90_V1 | 0.024107170608895556 | 0.5704472694495384 | 0.5463400988406428 | -0.021194887638083207 | 0.07625945701885024 | 3737 | 2047 | 16 |
| exc_V1 | -0.016565132253753334 | 0.5024010816523171 | 0.5189662139060705 | -0.03633197118363319 | -0.0007572451312784959 | 3737 | 2047 | 16 |


`runs/R2_20261023/results/12_aggregation_test/sens_excl_east18/AGG_auc.csv` (year 2024)


| score | kind | year | n | n_damaged | auc | ci_low_two_stage | ci_high_two_stage | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | raw | 2024 | 4528 | 2194 | 0.5295865029485134 | 0.4788598270669387 | 0.5770902967505053 | 19 |
| pmean_V0 | raw | 2024 | 4528 | 2194 | 0.5496399199626257 | 0.5001771228819193 | 0.5969718365277523 | 19 |
| pmed_V0 | raw | 2024 | 4528 | 2194 | 0.5461008224104648 | 0.494024712312957 | 0.5947856395024349 | 19 |
| p90_V0 | raw | 2024 | 4528 | 2194 | 0.5601382143203434 | 0.5151832459646035 | 0.6081051285897714 | 19 |
| exc_V0 | raw | 2024 | 4528 | 2194 | 0.5050816680917081 | 0.4822328812677014 | 0.5285849207742404 | 19 |
| pmean_V1 | raw | 2024 | 3737 | 2047 | 0.5599415659093029 | 0.5067810025707719 | 0.6166493383401319 | 16 |
| pmed_V1 | raw | 2024 | 3737 | 2047 | 0.558651664439126 | 0.5021254654684915 | 0.6163838643369123 | 16 |
| p90_V1 | raw | 2024 | 3737 | 2047 | 0.5704472694495384 | 0.518941991746896 | 0.6292290438430226 | 16 |
| exc_V1 | raw | 2024 | 3737 | 2047 | 0.5024010816523171 | 0.47724537305906384 | 0.5265372780288479 | 16 |
| parcel_mean_z | z | 2024 | 4528 | 2194 | 0.5247119800435446 | 0.46984408518669996 | 0.5825041254088821 | 19 |
| pmean_V0_z | z | 2024 | 4528 | 2194 | 0.5210009960598341 | 0.46508476208673794 | 0.5801391595489757 | 19 |
| pmed_V0_z | z | 2024 | 4528 | 2194 | 0.5228080072633036 | 0.4670350906494757 | 0.5804562191493747 | 19 |
| p90_V0_z | z | 2024 | 4528 | 2194 | 0.5119659400424867 | 0.45712871528990134 | 0.5702217277721149 | 19 |
| exc_V0_z | z | 2024 | 1750 | 1070 | 0.48308311575282853 | 0.3800179910116657 | 0.5590654704243085 | 4 |
| pmean_V1_z | z | 2024 | 3737 | 2047 | 0.5212445218039972 | 0.4684656686228479 | 0.5796188350824192 | 16 |
| pmed_V1_z | z | 2024 | 3737 | 2047 | 0.5267926522239145 | 0.47228425764938653 | 0.5858090071243497 | 16 |
| p90_V1_z | z | 2024 | 3737 | 2047 | 0.5137848506511671 | 0.46022110803567345 | 0.5774745061915115 | 16 |
| exc_V1_z | z | 2024 | 1028 | 682 | 0.4928571428571429 | 0.3481845238095238 | 0.6446577380952381 | 1 |


`runs/R2_20261023/results/tessera/t04_aggregation_test/AGG_contrast.csv` (tau = 0.22246361076831817, `runs/R2_20261023/results/tessera/t04_aggregation_test/tau.txt`)


| score | contrast | auc_event | auc_pseudo_mean | ci_low_two_stage | ci_high_two_stage | n | n_damaged | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | 0.022558857272125143 | 0.5800006463392958 | 0.5574417890671707 | -0.037330819921593775 | 0.07792628572654545 | 4792 | 2219 | 19 |
| pmean_V0 | 0.012689256225055345 | 0.5951411443437232 | 0.5824518881186679 | -0.04431363251828465 | 0.06468136552549314 | 4791 | 2219 | 19 |
| pmed_V0 | 0.012130172734176714 | 0.5920063987590286 | 0.5798762260248519 | -0.04547776432549742 | 0.06442630872300888 | 4791 | 2219 | 19 |
| p90_V0 | 0.007242231809588384 | 0.5980577504160809 | 0.5908155186064925 | -0.046585947998997554 | 0.05494763068811584 | 4791 | 2219 | 19 |
| exc_V0 | -0.004710197618239764 | 0.5295336661980706 | 0.5342438638163104 | -0.044388378586108286 | 0.03469783653835998 | 4791 | 2219 | 19 |
| pmean_V1 | 0.022732427138712707 | 0.5979117270223702 | 0.5751792998836575 | -0.0360318946339795 | 0.08248990286682863 | 3892 | 2067 | 16 |
| pmed_V1 | 0.02157194822025532 | 0.5923302357775061 | 0.5707582875572508 | -0.03650508809061563 | 0.0819620158582561 | 3892 | 2067 | 16 |
| p90_V1 | 0.020703061720395266 | 0.6095901506560829 | 0.5888870889356876 | -0.03634274141435782 | 0.07853549352671954 | 3892 | 2067 | 16 |
| exc_V1 | -0.017167135472659467 | 0.5108684446931653 | 0.5280355801658247 | -0.045768481158046694 | 0.01276940922629889 | 3892 | 2067 | 16 |


`runs/R2_20261023/results/tessera/t04_aggregation_test/AGG_auc.csv` (year 2024)


| score | kind | year | n | n_damaged | auc | ci_low_two_stage | ci_high_two_stage | n_eligible_districts |
|---|---|---|---|---|---|---|---|---|
| parcel_mean | raw | 2024 | 4792 | 2219 | 0.5800006463392958 | 0.5233738485019357 | 0.6245922505615782 | 19 |
| pmean_V0 | raw | 2024 | 4791 | 2219 | 0.5951411443437232 | 0.5391167543739768 | 0.6369953044277182 | 19 |
| pmed_V0 | raw | 2024 | 4791 | 2219 | 0.5920063987590286 | 0.5343046911429414 | 0.6353931229806709 | 19 |
| p90_V0 | raw | 2024 | 4791 | 2219 | 0.5980577504160809 | 0.5433037648146618 | 0.6401863224386368 | 19 |
| exc_V0 | raw | 2024 | 4791 | 2219 | 0.5295336661980706 | 0.4961692858603735 | 0.5616450606966682 | 19 |
| pmean_V1 | raw | 2024 | 3892 | 2067 | 0.5979117270223702 | 0.5400816663307414 | 0.6499434184844997 | 16 |
| pmed_V1 | raw | 2024 | 3892 | 2067 | 0.5923302357775061 | 0.5365031559274984 | 0.6446122843884079 | 16 |
| p90_V1 | raw | 2024 | 3892 | 2067 | 0.6095901506560829 | 0.5524346263606134 | 0.6609029383778918 | 16 |
| exc_V1 | raw | 2024 | 3892 | 2067 | 0.5108684446931653 | 0.47817405585790695 | 0.5433450030026081 | 16 |
| parcel_mean_z | z | 2024 | 4792 | 2219 | 0.5104626173509784 | 0.4319722194793327 | 0.5837019870794783 | 19 |
| pmean_V0_z | z | 2024 | 4791 | 2219 | 0.5045486127942863 | 0.4208969820651987 | 0.582466817411189 | 19 |
| pmed_V0_z | z | 2024 | 4791 | 2219 | 0.504508216588298 | 0.42161160149006455 | 0.5827057372773314 | 19 |
| p90_V0_z | z | 2024 | 4791 | 2219 | 0.5001373471003603 | 0.41919073653909694 | 0.5732618931823432 | 19 |
| exc_V0_z | z | 2024 | 1851 | 1109 | 0.41347626339969373 | 0.3330962573104784 | 0.5032649797241922 | 5 |
| pmean_V1_z | z | 2024 | 3892 | 2067 | 0.5163542111541464 | 0.43381042130991737 | 0.6038204195138156 | 16 |
| pmed_V1_z | z | 2024 | 3892 | 2067 | 0.5143219003578634 | 0.43155109000810343 | 0.6014945060321872 | 16 |
| p90_V1_z | z | 2024 | 3892 | 2067 | 0.5202273831789465 | 0.44137362432275185 | 0.6013897175601887 | 16 |
| exc_V1_z | z | 2024 | 1040 | 675 | 0.48302954116907604 | 0.35190131992457574 | 0.6178582652419861 | 1 |


## 9. Dose-response (07, t02 Analysis D, 10 Step 4; plan 4.7)


`runs/R2_20261023/results/07_dose_response/D1_model_comparison.csv` (AEF, response d_raw / loo_d_Y, common population)


| KULTURANAZ | year | dose_var | n_obs | n_districts | lrt_stat | lrt_p | converged_m0 | converged_m1 |
|---|---|---|---|---|---|---|---|---|
| vinice | 2019 | tmi_fdd | 11428 | 38 | 211.33356691805238 | 1.2867643591153313e-46 | True | True |
| vinice | 2019 | tpm_fdd | 11428 | 38 | 144.6403950041713 | 3.9060454710626795e-32 | True | True |
| vinice | 2020 | tmi_fdd | 11428 | 38 | 85.05905010004062 | 3.385805084275293e-19 | True | True |
| vinice | 2020 | tpm_fdd | 11428 | 38 | 116.45546737858967 | 5.1524829698196184e-26 | True | True |
| vinice | 2021 | tmi_fdd | 11428 | 38 | 260.7496400838281 | 2.3929580027885305e-57 | True | True |
| vinice | 2021 | tpm_fdd | 11428 | 38 | 411.00378028926207 | 5.644988863732585e-90 | True | True |
| vinice | 2022 | tmi_fdd | 11428 | 38 | 95.101213440852 | 2.233746526426423e-21 | True | True |
| vinice | 2022 | tpm_fdd | 11428 | 38 | 96.52061216914444 | 1.0985387288057374e-21 | True | True |
| vinice | 2023 | tmi_fdd | 11428 | 38 | 165.17208686473896 | 1.3593680401826413e-36 | True | True |
| vinice | 2023 | tpm_fdd | 11428 | 38 | 13.295754714665236 | 0.0012967717692438643 | True | True |
| vinice | 2024 | tmi_fdd | 11428 | 38 | 77.26448328389961 | 1.6681328364898646e-17 | True | True |
| vinice | 2024 | tpm_fdd | 11428 | 38 | 58.22929041404859 | 2.2681420176086133e-13 | True | True |
| vinice | 2024 | tmi_fdd_ev | 11428 | 38 | 77.26448328389961 | 1.6681328364898646e-17 | True | True |
| vinice | 2024 | tpm_fdd_ev | 11428 | 38 | 57.28871867348789 | 3.630051633131063e-13 | True | True |
| ovocný sad | 2019 | tmi_fdd | 4792 | 75 | 4.132952494517667 | 0.1266312135341282 | True | True |
| ovocný sad | 2019 | tpm_fdd | 4792 | 75 | 9.87645582218829 | 0.007167288197144086 | True | True |
| ovocný sad | 2020 | tmi_fdd | 4792 | 75 | 51.968491852938314 | 5.190215349409117e-12 | True | True |
| ovocný sad | 2020 | tpm_fdd | 4792 | 75 | 8.490028238578816 | 0.014335531270067741 | True | True |
| ovocný sad | 2021 | tmi_fdd | 4792 | 75 | 321.7256255071479 | 1.374573850276035e-70 | True | True |
| ovocný sad | 2021 | tpm_fdd | 4792 | 75 | 156.56492138603062 | 1.0054472513973567e-34 | True | True |
| ovocný sad | 2022 | tmi_fdd | 4792 | 75 | 42.61448114871746 | 5.576773345143996e-10 | True | True |
| ovocný sad | 2022 | tpm_fdd | 4792 | 75 | 18.97983702052443 | 7.561026449421412e-05 | True | True |
| ovocný sad | 2023 | tmi_fdd | 4792 | 75 | 8.952940990871866 | 0.011373485163693199 | True | True |
| ovocný sad | 2023 | tpm_fdd | 4792 | 75 | 11.249635895124811 | 0.0036072197793959307 | True | True |
| ovocný sad | 2024 | tmi_fdd | 4792 | 75 | 27.950226947235933 | 8.524822291158087e-07 | True | True |
| ovocný sad | 2024 | tpm_fdd | 4792 | 75 | 17.603505355553352 | 0.00015046911996626102 | True | True |
| ovocný sad | 2024 | tmi_fdd_ev | 4792 | 75 | 29.05148342809116 | 4.915305640489159e-07 | True | True |
| ovocný sad | 2024 | tpm_fdd_ev | 4792 | 75 | 19.509760980545252 | 5.8010850329207385e-05 | True | True |
| chmelnice | 2019 | tmi_fdd | 2413 | 10 | 121.12253151908953 | 4.995471246501941e-27 | True | True |
| chmelnice | 2019 | tpm_fdd | 2413 | 10 | 8.395321311239968 | 0.015030697702740384 | True | True |
| chmelnice | 2020 | tmi_fdd | 2413 | 10 | 38.43662024204241 | 4.503954172428671e-09 | True | True |
| chmelnice | 2020 | tpm_fdd | 2413 | 10 | 12.201726181487174 | 0.002240932756262565 | True | True |
| chmelnice | 2021 | tmi_fdd | 2413 | 10 | 26.499879639763094 | 1.7604522531934922e-06 | True | True |
| chmelnice | 2021 | tpm_fdd | 2413 | 10 | 93.0320197890178 | 6.285699033466661e-21 | True | True |
| chmelnice | 2022 | tmi_fdd | 2413 | 10 | 10.18957004800177 | 0.006128624000311383 | True | True |
| chmelnice | 2022 | tpm_fdd | 2413 | 10 | 54.87862107382534 | 1.211319884834041e-12 | True | True |
| chmelnice | 2023 | tmi_fdd | 2413 | 10 | 12.845929954986786 | 0.0016238344574706605 | True | True |
| chmelnice | 2023 | tpm_fdd | 2413 | 10 | 36.30631794506189 | 1.3067220787234535e-08 | True | True |
| chmelnice | 2024 | tmi_fdd | 2413 | 10 | 9.62906859497889 | 0.008110998510856912 | True | True |
| chmelnice | 2024 | tpm_fdd | 2413 | 10 | 53.53582749486304 | 2.370515325656777e-12 | True | True |
| chmelnice | 2024 | tmi_fdd_ev | 2413 | 10 | 9.62906859497889 | 0.008110998510856912 | True | True |
| chmelnice | 2024 | tpm_fdd_ev | 2413 | 10 | 48.85471606977808 | 2.4622559635220267e-11 | True | True |


`runs/R2_20261023/results/07_dose_response/D3_label_vs_dose.csv`


| score | n_damaged | n_undamaged | auc_pooled | ci_low_pooled | ci_high_pooled | n_eligible_districts | auc_stratified | ci_low_stratified | ci_high_stratified |
|---|---|---|---|---|---|---|---|---|---|
| tmi_fdd | 2219 | 2573 | 0.6101022736368433 | 0.5385239044373792 | 0.6567576029459268 | 19 | 0.46991290577988915 | 0.3956430285234535 | 0.5506269850139716 |
| tpm_fdd | 2219 | 2573 | 0.687109192121814 | 0.5927055015716316 | 0.7332498435304464 | 19 | 0.42050026661495954 | 0.3713174785159851 | 0.5018467419417332 |
| tmi_fdd_ev | 2219 | 2573 | 0.6101348509944938 | 0.5385422444106941 | 0.6567678099546539 | 19 | 0.4698967472974938 | 0.3956142955351779 | 0.5506048500702737 |
| tpm_fdd_ev | 2219 | 2573 | 0.6941637663769092 | 0.597656765278484 | 0.7406553718785434 | 19 | 0.4130916024366991 | 0.36053081129137193 | 0.4984414244075433 |
| tmi_min_rev | 2219 | 2573 | 0.6316718121960869 | 0.5594254273860112 | 0.6806808074911866 | 19 | 0.46214067574773376 | 0.38024856466908397 | 0.5505039042033273 |
| gdd | 2219 | 2573 | 0.43714102510435704 | 0.3727336876495002 | 0.5296671842605775 | 19 | 0.5735534118635578 | 0.5256062682101361 | 0.6074322766403327 |


`runs/R2_20261023/results/tessera/t02_validate/T_dose_response.csv` (TESSERA, rows model = M1, term = tmi_fdd_z)


| KULTURANAZ | year | term | coef | p | n_obs | n_districts | converged | lrt_stat | lrt_p |
|---|---|---|---|---|---|---|---|---|---|
| vinice | 2019 | tmi_fdd_z | -0.10314132330057929 | 2.491522092501329e-44 | 11428 | 38 | True | 216.83831387752434 | 8.2065082209653e-48 |
| vinice | 2020 | tmi_fdd_z | -0.054663122051331156 | 3.2290494194003484e-25 | 11428 | 38 | True | 111.72922957553237 | 5.474016019500905e-25 |
| vinice | 2021 | tmi_fdd_z | -0.026564627156691844 | 1.5225828965999823e-05 | 11428 | 38 | True | 36.335160966264084 | 1.2880124075417134e-08 |
| vinice | 2022 | tmi_fdd_z | -0.006598806661352586 | 0.14040101109511197 | 11428 | 38 | True | 44.71677269312204 | 1.9492887907959768e-10 |
| vinice | 2023 | tmi_fdd_z | 0.033137681058280605 | 9.339603303743002e-10 | 11428 | 38 | True | 97.53457605448784 | 6.616615719588123e-22 |
| vinice | 2024 | tmi_fdd_z | -0.05333009084160401 | 1.3856011920044552e-33 | 11428 | 38 | True | 165.3181255532545 | 1.2636452139491382e-36 |
| ovocný sad | 2019 | tmi_fdd_z | 0.0058399479949144935 | 0.6900148101904391 | 4792 | 75 | True | 4.360179049399449 | 0.11303141108434468 |
| ovocný sad | 2020 | tmi_fdd_z | -0.04901804941554874 | 0.003716423890122369 | 4792 | 75 | True | 32.86551236973901 | 7.300366548980475e-08 |
| ovocný sad | 2021 | tmi_fdd_z | -0.10081143099090557 | 1.8110604050814475e-09 | 4792 | 75 | True | 37.69889951542427 | 6.51310355537402e-09 |
| ovocný sad | 2022 | tmi_fdd_z | -0.03949357058969702 | 0.04615331982119581 | 4792 | 75 | True | 4.154349601900321 | 0.12528366396608404 |
| ovocný sad | 2023 | tmi_fdd_z | -0.06075126618843086 | 5.893162462880601e-05 | 4792 | 75 | True | 16.071541467652423 | 0.00032367496704773473 |
| ovocný sad | 2024 | tmi_fdd_z | 0.005699993200740462 | 0.7615372465951803 | 4792 | 75 | True | 4.602481797905057 | 0.10013450978752587 |
| chmelnice | 2019 | tmi_fdd_z | -0.06985373246029647 | 5.881972120205932e-07 | 2413 | 10 | False | 27.034706471764366 | 1.3473737428490968e-06 |
| chmelnice | 2020 | tmi_fdd_z | -0.004791423560431228 | 0.6504964550826842 | 2413 | 10 | True | 5.314608966720698 | 0.07013702268400292 |
| chmelnice | 2021 | tmi_fdd_z | -0.04992960915624508 | 0.00017490156271725234 | 2413 | 10 | True | 18.91385874274056 | 7.814618088144821e-05 |
| chmelnice | 2022 | tmi_fdd_z | 0.05180089470111675 | 0.004678827606888295 | 2413 | 10 | True | 37.2078767830244 | 8.32553622692001e-09 |
| chmelnice | 2023 | tmi_fdd_z | 0.04372289670409449 | 0.004408864972269471 | 2413 | 10 | True | 8.197476454311982 | 0.016593599551521687 |
| chmelnice | 2024 | tmi_fdd_z | 0.044608255058453096 | 0.022553864921014435 | 2413 | 10 | True | 5.256560952755535 | 0.07220250947775383 |


`runs/R2_20261023/results/10_s2/S2_dose_response.csv` (S2, NOBS population; rows model = M1, term = Intercept, carrying the LRT)


| score | KULTURANAZ | year | n_obs | n_districts | converged | lrt_stat | lrt_p |
|---|---|---|---|---|---|---|---|
| lvl_NDVI_POST1 | vinice | 2019 | 11216 | 32 | True | 23.931464124892955 | 6.3584109500798905e-06 |
| lvl_NDVI_POST1 | vinice | 2020 | 11256 | 32 | True | 56.50979765041848 | 5.358624846694032e-13 |
| lvl_NDVI_POST1 | vinice | 2021 | 7595 | 31 | True | 9.98751672742219 | 0.0067801343356318575 |
| lvl_NDVI_POST1 | vinice | 2022 | 11276 | 33 | True | 1.0713825092825573 | 0.5852645834235417 |
| lvl_NDVI_POST1 | vinice | 2023 | 11264 | 33 | True | 1.9883685042732395 | 0.3700251687026746 |
| lvl_NDVI_POST1 | vinice | 2024 | 11372 | 36 | True | 15.609633301995927 | 0.00040776617391420075 |
| lvl_NDVI_POST1 | ovocný sad | 2019 | 3751 | 71 | True | 3.477751625701785 | 0.17571782934840557 |
| lvl_NDVI_POST1 | ovocný sad | 2020 | 4137 | 71 | True | 10.301610969119793 | 0.005794735276715536 |
| lvl_NDVI_POST1 | ovocný sad | 2021 | 3399 | 72 | True | 9.73387552620261 | 0.0076968989646737625 |
| lvl_NDVI_POST1 | ovocný sad | 2022 | 4148 | 72 | True | 2.9040668779016414 | 0.23409378836402664 |
| lvl_NDVI_POST1 | ovocný sad | 2023 | 4167 | 72 | True | 5.077836088952608 | 0.07895177590581351 |
| lvl_NDVI_POST1 | ovocný sad | 2024 | 4186 | 73 | True | 1.8987433356087422 | 0.38698410164983893 |
| did_NDVI_POST1 | vinice | 2019 | 11148 | 32 | True | 27.476193221547874 | 1.0804892493221715e-06 |
| did_NDVI_POST1 | vinice | 2020 | 11188 | 32 | True | 212.1768663191906 | 8.440708166951482e-47 |
| did_NDVI_POST1 | vinice | 2021 | 7584 | 30 | True | 47.70274276789132 | 4.380069706504813e-11 |
| did_NDVI_POST1 | vinice | 2022 | 11205 | 33 | True | 12.465680703200633 | 0.0019638658976493875 |
| did_NDVI_POST1 | vinice | 2023 | 11156 | 29 | True | 32.2111074324057 | 1.0126209146607289e-07 |
| did_NDVI_POST1 | vinice | 2024 | 11355 | 36 | True | 48.62441283359658 | 2.7627584143808552e-11 |
| did_NDVI_POST1 | ovocný sad | 2019 | 3578 | 71 | True | 4.154555052082287 | 0.1252707948513062 |
| did_NDVI_POST1 | ovocný sad | 2020 | 3949 | 70 | True | 15.325972886785166 | 0.00046990197756088776 |
| did_NDVI_POST1 | ovocný sad | 2021 | 3294 | 71 | True | 15.434790478877403 | 0.00044501826155459416 |
| did_NDVI_POST1 | ovocný sad | 2022 | 3959 | 71 | True | 4.024444706345093 | 0.13369123514282402 |
| did_NDVI_POST1 | ovocný sad | 2023 | 3802 | 70 | True | 7.908002021591528 | 0.019177817415854902 |
| did_NDVI_POST1 | ovocný sad | 2024 | 4072 | 71 | True | 7.658160764240165 | 0.02172958936324145 |
| lvl_CIre_POST1 | vinice | 2019 | 11216 | 32 | True | 61.89963404722221 | 3.6196389319417606e-14 |
| lvl_CIre_POST1 | vinice | 2020 | 11256 | 32 | True | 33.87076736436575 | 4.41627712503648e-08 |
| lvl_CIre_POST1 | vinice | 2021 | 7595 | 31 | True | 26.954738355256268 | 1.40233875251494e-06 |
| lvl_CIre_POST1 | vinice | 2022 | 11276 | 33 | True | 2.6915649020811543 | 0.2603359280287161 |
| lvl_CIre_POST1 | vinice | 2023 | 11264 | 33 | True | 11.704210746436729 | 0.0028738422737675405 |
| lvl_CIre_POST1 | vinice | 2024 | 11372 | 36 | True | 3.7060808661335614 | 0.15675982326635585 |
| lvl_CIre_POST1 | ovocný sad | 2019 | 3751 | 71 | True | 2.4361419317137916 | 0.2958002256506847 |
| lvl_CIre_POST1 | ovocný sad | 2020 | 4137 | 71 | True | 7.430359868099913 | 0.02435105913611083 |
| lvl_CIre_POST1 | ovocný sad | 2021 | 3399 | 72 | True | 14.840287598617579 | 0.0005990629944756894 |
| lvl_CIre_POST1 | ovocný sad | 2022 | 4148 | 72 | True | 3.014685467205709 | 0.2214977752417143 |
| lvl_CIre_POST1 | ovocný sad | 2023 | 4167 | 72 | True | 12.860773928456183 | 0.001611826994403863 |
| lvl_CIre_POST1 | ovocný sad | 2024 | 4186 | 73 | True | 0.7171182935417164 | 0.6986822998145664 |
| did_CIre_POST1 | vinice | 2019 | 11148 | 32 | True | 59.42187417158857 | 1.2494071054216931e-13 |
| did_CIre_POST1 | vinice | 2020 | 11188 | 32 | True | 184.49685477900493 | 8.650018184997254e-41 |
| did_CIre_POST1 | vinice | 2021 | 7584 | 30 | True | 32.30395547046646 | 9.666854853372529e-08 |
| did_CIre_POST1 | vinice | 2022 | 11205 | 33 | True | 6.514169956702972 | 0.038500464287270615 |
| did_CIre_POST1 | vinice | 2023 | 11156 | 29 | True | 1.749064616888063 | 0.417057028123463 |
| did_CIre_POST1 | vinice | 2024 | 11355 | 36 | True | 17.310900522512384 | 0.00017417495746505933 |
| did_CIre_POST1 | ovocný sad | 2019 | 3578 | 71 | False | 1.6583987247213372 | 0.43639854358836827 |
| did_CIre_POST1 | ovocný sad | 2020 | 3949 | 70 | True | 10.773429463370121 | 0.004576985287831886 |
| did_CIre_POST1 | ovocný sad | 2021 | 3294 | 71 | True | 20.039455829126382 | 4.4513060629440296e-05 |
| did_CIre_POST1 | ovocný sad | 2022 | 3959 | 71 | True | 6.585658415264334 | 0.03714859947831727 |
| did_CIre_POST1 | ovocný sad | 2023 | 3802 | 70 | True | 18.227209144064545 | 0.00011015693005009565 |
| did_CIre_POST1 | ovocný sad | 2024 | 4072 | 71 | True | 2.3667878538763034 | 0.3062376247442137 |

<!-- GENERATED END -->

## 10. Deviations from the analysis plan and process deviations (task 3b.1 d)

### 10.1 Deviations found in what was run or output

| # | Plan text | What was run / output | Evidence | Reason (as documented) |
|---|---|---|---|---|
| V1 | Section 1: "Frost-damage analyses: orchards of the common population." | AEF pixel level (12 and 12 `--exclude-east-of-18`) uses all 4,800 orchards (2,222 claimed); TESSERA pixel level (t04) uses 4,792 (4,791 with pixel data). The AEF `parcel_mean` row of `AGG_*` (2024 AUC 0.5199787665283274) is therefore not the 13 d_raw value (0.5194063373567954). | `results/12_aggregation_test/AGG_contrast.csv` cols n, n_damaged (4800, 2222); `results/tessera/t04_aggregation_test/AGG_contrast.csv` (4792 / 4791) | 07_v2_changes.md F3: "12:213 only the reproduction gate uses common orchards ...; the pixel analysis itself is unchanged"; plan 4.6 "unchanged v1 method". Sections 1 and 4.6 of the plan conflict; not resolved before R2. |
| V2 | Section 4.8 / D6: primary change years 2020-2024. | The A1 rule text logged by 13 still says "change_year in 2019–2024" and contains a pass criterion ("considered sensitive ... if the ... two-stage CI lower bound is > 0.5"). The A1 tables carry `change_years` and run both sets as planned. | `results/13_controls_ci/run_log.txt:20`; `results/13_controls_ci/A1_positive_control.csv` col change_years | 07 F4/F7: the A1 rule is kept verbatim "as written"; the primary set follows D6. Documentation only; plan section 3 states no binary verdict (A1 is secondary). |
| V3 | Section 4.9: A2 per subset. | `A2_stability.csv` pseudo-year rows are labelled `score = d_event_m` (AEF) / `d_event_m_cosine` (TESSERA) with `kind = pseudo`; the values are the p_Y AUCs (e.g. AEF all 2019 0.5027469420072067 = MAIN `loo_d_2019`). | `results/13_controls_ci/A2_stability.csv` rows parcel_set=all, kind=pseudo; `results/13_controls_ci/MAIN_auc_two_stage.csv` row loo_d_2019 | Labelling only. UNVERIFIED in code. |
| V4 | Section 4.9: "stable_full_only is expected to have too few" | Computed and written with 3 eligible districts (957 orchards) for both models, including the decision-rule columns. | `A2_stability.csv` rows parcel_set=stable_full_only, col n_eligible_districts = 3 | Plan does not say to suppress; reported as is. |

No other deviation was found: E1/E2 rows, F10 kinds and contrast types (plan 7.1), 32 label-noise rows per
model, MAIN_decision_rule.csv with both readings and the after-the-fact label (13 run_log.txt:7), A1 levels
and both change-year sets, MAIN_s2_paired.csv for both models, east-of-18 sensitivity, B = 2,000 / seed 42
(`src/13_controls_ci.py:106-107`), eligible districts asserted equal to the common file (13 run_log.txt:84).
Dose-response populations: 07 and t02 common population (`D1_model_comparison.csv` n_obs vinice 11428),
10 Step 4 NOBS population (as plan 4.7; same table shape as R1, 385 lines).

### 10.2 Process deviations

1. R2 first attempt at HEAD c75d541 stopped in P0.5: `tools/verify/test_v2_F8.py` exit 1, NameError
   `f10_scores` (the test's stub namespace lacked the new function, t02_validate.py:617). No pipeline step
   had run. Fixed in 0a97ec9 (tools/verify only, no src change); F8 and F10 PASS; run restarted from P0 in
   the same directory, partial P0 logs overwritten (`runs/R2_20261023/RUN_REPORT.md`, Incidents 1-2).
2. Steps 9 (t03 merge) and 10 (11 --parse) were REUSE of staged R1 files S3/S4, as specified in
   `docs/audit/run_plan_R2.md:47-48, 66-67`; hashes equal (`runs/R2_20261023/staged_inputs.csv`).
3. External calls: t02 Step 0b network read (6 tile-years) and 00c EE read (6 getInfo), approved by D13
   (`runs/R2_20261023/network_calls.log`, `ee_calls.log`).
4. D10 evidence copy: only existence of `_frozen/2026-10-23_evidence/MANIFEST.sha256` was checked (D14, RUN_REPORT P0.0).

### 10.3 Verification observations (not plan deviations)

- Expected effects of 07_v2_changes.md that did not hold (08_r1_vs_r2.csv rows C10b, C45a):
  F9a predicted interpolation CV RMSE "equal or larger"; all 20 rows of `results/06_chmi/interp_cv.csv` are
  smaller than in R1 (e.g. TMI 2020 2.079562270282659 -> 2.0679585696835825, tmi_ev 1.2664434015340607 ->
  1.2593771290575952; R1 `runs/R1_20261023/results/06_chmi/interp_cv.csv`). F2b predicted wider A1 CIs with
  lower bounds moving down; the CIs are wider but the lower bounds moved up (AEF 0.6483403795334087 ->
  0.654545036966226) and the upper bounds up (0.7422924658122473 -> 0.8332075931720487).
- A1 CIs are right-skewed (AEF primary point 0.6906797098462075, two-stage [0.654545036966226,
  0.8332075931720487]); the independent recomputation reproduces this shape (section 1.2), and the weight
  share of district 3704 (0.827027) gives the mechanism: replicates without 3704 are dominated by districts
  with higher AUC_d (3706 0.651430, 3507 0.858631, 3713 0.797907; `docs/audit/09_evidence/a1_AEF_2020-2024.log`). Not a code defect.
- `ci_low_fixed` of the unmatched parcel contrast is the same string (-0.013491693300242207) in 13
  `MAIN_contrast.csv` (d_raw), 12 `AGG_contrast.csv` (parcel_mean) and 12 sens_excl_east18 (parcel_mean),
  while the points and upper bounds differ. The east-of-18 filter changes one eligible district only (3705: 99
  of 272 removed orchards; others in non-eligible 3802, 3803, 3804, 3806, 3807, 3810; check with the gpkg
  centroids), and 13 vs 12 differ by 6 orchards in 3506 and 2 in non-eligible districts
  (`excluded_parcels.csv`); consistent with low-tail stage-1 replicates that omit those districts. Not checked
  replicate by replicate (UNVERIFIED).
- `MAIN_*` column `n` is the common-orchard population (4,792), not the 3,040 orchards in eligible districts.
