#!/usr/bin/env python
"""
13_controls_ci.py

Last analysis before the article: positive control (A1), stability split
(A2), and two-stage CIs for the main tables (B15) -- AEF + Sentinel-2.
TESSERA's counterpart is src/tessera/t05_controls_ci.py.

Does NOT modify any existing script or any file in data/ or results/
outside data/processed/lpis_dates.csv (a NEW file, explicitly requested by
the spec) and results/13_controls_ci/. Never deletes anything (no
rm/unlink). RNG seed 42 everywhere, n_boot=2000. The run log is opened
INSIDE main() only.

Reuses src/common/agg_eval.py (two-stage bootstrap, contrast vs
pseudo-years, unit checks) and src/common/embed_eval.py, neither modified.
New helpers live in src/common/controls.py (also new, not modifying
anything existing).

Part 0 (LPIS dates, shared)
----------------------------
PLATNYOD/KULTURAOD are read from the ORIGINAL national LPIS shapefile
(SHP_PATH_LOCAL, read straight out of src/01_lpis_national_to_ee.py's
source text -- 01 itself is never imported, see
src/common/controls.py:get_shp_path_local). Parsed exactly as 01 does,
joined onto the 18,718-parcel national set, saved to
data/processed/lpis_dates.csv (ID_DPB, PLATNYOD, KULTURAOD only -- the
derived group columns are re-derived identically by both this script and
t05_controls_ci.py from controls.derive_stability_groups(), so there is
exactly one place the STABLE_CUTOFF=2019-01-01 rule lives).

Part 1 (B15, main tables)
----------------------------
AEF (results/04_validate_szif/parcel_scores.csv, orchards) and Sentinel-2
(results/10_s2/s2_parcel_scores.csv, orchards) scores, with two-stage CIs
via agg_eval.stratified_auc_two_stage / contrast_vs_pseudo. Reproduction
gates (point estimates must equal results/05_robustness/R2_stratified_auc.csv
for AEF and results/10_s2/{S2_auc,S2_pseudo_years}.csv for Sentinel-2,
tolerance 1e-6) run right after the agg_eval unit checks, before any new
result is computed.

Sentinel-2 has no native z-version (10_s2_validate.py never built one), so
one is CONSTRUCTED here per the supervisor's explicit instruction
(2026-10-12 follow-up): z = (score_2024 - mean(pseudo2019..2023)) /
sd(pseudo2019..2023, ddof=1), per parcel, requiring >= 3 non-NaN
pseudo-year values; damage_z = -z (same fixed sign convention as the raw
scores, never flipped). Confirmed below (STEP 1, Sentinel-2 section) that
10_s2_validate.py's *_pseudoYYYY columns are already leave-one-out (event
year Y excluded from its own baseline), symmetric with AEF/TESSERA's
z_parcel -- logged explicitly, not assumed. These rows are marked
z_source="constructed_in_13" in MAIN_verdict.csv.

v2-F3: Parts 1-3 use the common AEF/TESSERA population (parcel_scores.csv
`in_common`; data/processed/common_population.csv). Every AEF stratified
analysis on the common orchards must reproduce the eligible-district set in
data/processed/common_eligible_districts.csv. Sentinel-2 populations are the
common orchards with a finite S2 score (D7).

Part 2 (A2, stability split) and Part 3 (A1, positive control) are AEF-only
here (orchards for A2, all classes for A1); TESSERA's counterparts are in
t05_controls_ci.py. The A1 rule and the (verbatim, copied unchanged)
B15/12-aggregation-test decision rule are written to the log before any
result in this script is computed (see step0_decision_rules, called first
thing in main()). v2-F4: the rule is labelled
agg_eval.DECISION_RULE_LABEL ("formulated 2026-10-07/12, after preliminary
results") and is evaluated under both readings (D8); A1 falls back to
(Y, OKRES_KOD), then (Y), as the written rule says.
"""
from __future__ import annotations

import datetime as dt
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# src/ on sys.path so sibling packages (common) import cleanly regardless
# of how this script is invoked.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py

from common import agg_eval, controls, population  # noqa: E402
from config import PROCESSED_DIR, RESULTS_DIR  # noqa: E402
from common.embed_eval import stratified_auc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# =============================================================================
# CONFIG
# =============================================================================
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
BASELINE_YEARS = YEARS[:-1]
EVENT_YEAR = YEARS[-1]
ORCHARD = "ovocn\u00fd sad"
ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
DISTRICT_COL = "OKRES_KOD"

MIN_PER_CLASS = 20      # project-wide district-eligibility threshold (Part 1 / Part 2)
N_BOOT = 2000
SEED = 42
DPI = 300

A1_MIN_PER_STRATUM = 10      # spec Part 3: "min 10 positives and 10 negatives per stratum"
A1_MIN_ELIGIBLE_STRATA = 5   # spec Part 3: "if fewer than 5 strata are eligible, fall back..."
A1_LEVELS_FULL = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]   # v2-F4: as the written rule
A1_LEVELS_BY_CLASS = [("Y", "OKRES_KOD"), ("Y",)]
A1_K_RANGE = [-2, -1, 0, 1, 2]
# v2-F7 (D6): primary positive control = change years 2020-2024; 2019-2024 is a
# sensitivity analysis. Negatives stay stable_full (PLATNYOD and KULTURAOD
# <= 2019-01-01). Not merged with 04's `stable` (stability_flag), see
# controls.derive_stability_groups.
A1_CHANGE_YEARS = {"2020-2024 (primary, D6)": (2020, 2024), "2019-2024 (sensitivity)": (2019, 2024)}

LPIS_GPKG = PROCESSED_DIR / "lpis_filtered_national.gpkg"
LPIS_DATES_CSV = PROCESSED_DIR / "lpis_dates.csv"

PARCEL_SCORES_CSV = RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
R2_STRATIFIED_AUC_CSV = RESULTS_DIR / "05_robustness" / "R2_stratified_auc.csv"

S2_PARCEL_SCORES_CSV = RESULTS_DIR / "10_s2" / "s2_parcel_scores.csv"
S2_AUC_CSV = RESULTS_DIR / "10_s2" / "S2_auc.csv"
S2_PSEUDO_CSV = RESULTS_DIR / "10_s2" / "S2_pseudo_years.csv"

AEF_PIXEL_PARQUET = PROCESSED_DIR / "agg" / "aef_pixel_distances.parquet"

COMMON_POPULATION_CSV = PROCESSED_DIR / "common_population.csv"              # v2-F3 (04)
COMMON_DISTRICTS_CSV = PROCESSED_DIR / "common_eligible_districts.csv"       # v2-F3 (04)

OUT = RESULTS_DIR / "13_controls_ci"
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Decision rule and A1 rule (historical text, verbatim; v2-F4: formulated
# 2026-10-07/12, after preliminary results -- see agg_eval.DECISION_RULE_LABEL)
# =============================================================================
# Copied VERBATIM from src/12_aggregation_test.py / src/tessera/t04_aggregation_test.py
# (both scripts define the identical string). Written originally for the
# pixel-aggregation decision; reused here per this task's explicit
# instruction ("Apply the existing decision rule ... copy it verbatim from the
# 12/t04 logs"; prompt of 2026-10-12), with the adapted application documented
# immediately below it (not part of the original string).
DECISION_RULE_VERBATIM = (
    "Primary score per model: pmean, V0. Pixel-first aggregation is "
    "considered to reveal a frost signal for a model only if ALL of the "
    "following hold for the primary score: (1) the 2024 stratified AUC "
    "two-stage CI lower bound is > 0.5; (2) the contrast 2024 - "
    "mean(pseudo-years) two-stage CI lower bound is > 0; (3) the z-version "
    "2024 stratified AUC two-stage CI lower bound is > 0.5. Secondary "
    "scores (pmed, p90, exc, V1) are exploratory: they are reported in "
    "full but cannot change the conclusion on their own. All scores are "
    "reported; none is dropped."
)

# Task-spec text of Part 3 (A1), D18 (2026-10-27): change years as in D6 (v2-F7) and
# no pass criterion (plan sections 3 and 4.8: A1 is secondary, no binary verdict).
A1_RULE_VERBATIM = (
    "Positive control. Positives = parcels with culture_change and change_year "
    "in 2020\u20132024 (primary, D6); 2019\u20132024 as sensitivity. Negatives = "
    "stable_full parcels. Each positive is scored "
    "in its change year Y (loo_d_Y for Y \u2264 2023, d_raw for 2024) and compared "
    "with negatives scored in the same year Y. Strata = (Y, OKRES_KOD, "
    "KULTURANAZ), min 10 positives and 10 negatives per stratum. If fewer "
    "than 5 strata are eligible, fall back to (Y, OKRES_KOD), then to (Y); "
    "the level used is logged. The stratified AUC and its two-stage CI are "
    "reported for the primary score (parcel-mean cosine distance); no "
    "pass/fail verdict is drawn."
)

# =============================================================================
# Logging -- opened inside main() ONLY.
# =============================================================================
_LOG = None


def log(*args) -> None:
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def header(t: str) -> None:
    log("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


def log_df(df: pd.DataFrame) -> None:
    log(df.to_string(index=False))


auc_row = controls.auc_row  # shared helper (src/common/controls.py)


# =============================================================================
# STEP 0 - decision rule + A1 rule (verbatim; logged before any result is computed)
# =============================================================================
def step0_decision_rules() -> None:
    header(f"STEP 0 - {agg_eval.DECISION_RULE_LABEL}; verbatim text, logged before any "
           "result in this script is computed")
    log("\n[B15 decision rule -- copied verbatim from src/12_aggregation_test.py "
        "/ src/tessera/t04_aggregation_test.py's DECISION_RULE]")
    log(DECISION_RULE_VERBATIM)
    log("\nApplication in THIS script (v2-F1/F4; not part of the historical string): "
        "conditions (i)-(iii) are reported under BOTH readings (D8) -- the point "
        "estimate and the two-stage CI lower bound -- in MAIN_decision_rule.csv, a "
        "secondary table; no binary verdict is a primary result. Primary estimands "
        "(docs/audit/v2_analysis_plan.md): E1 = 2024 within-district AUC of d_event_m, "
        "E2 = Contrast_m (matched reference years). Scores: AEF d_event_m with z_m; "
        "Sentinel-2 {score}_eventm with a CONSTRUCTED z_m (supervisor's 2026-10-12 "
        "instruction, event = {score}_eventm); TESSERA in t05_controls_ci.py. "
        "Condition (i) = 2024 AUC of the score, (ii) = Contrast_m, (iii) = 2024 AUC of "
        "the z-version. z_source records each row's provenance.")
    log("\nNote on AEF's pooled AUC (per spec): the pooled AUC (district "
        "block bootstrap, exactly as in 04_validate_szif.py) is left "
        "UNCHANGED here -- it is not recomputed with a two-stage CI. "
        "Resampling whole districts already includes the within-district "
        "parcel-level variance (every parcel in a resampled district is "
        "counted, not just a point estimate), so a second, explicit "
        "within-district resampling stage would not add new information "
        "for the pooled statistic the way it does for the per-district-mean "
        "stratified statistic. MAIN_auc_two_stage.csv therefore reports only "
        "the stratified AUC (with both CI_fixed and CI_two_stage), never a "
        "pooled-AUC column.")

    header("STEP 0 (cont.) - A1 positive-control rule (verbatim)")
    log(A1_RULE_VERBATIM)
    log("v2-F4: the code falls back to (Y, OKRES_KOD), then (Y), as written above "
        "(v1 code used (Y, KULTURANAZ) as the first fallback).")


# =============================================================================
# STEP 0b - Part 0: LPIS dates (shared; built here, read-only by t05)
# =============================================================================
def part0_lpis_dates() -> pd.DataFrame:
    header("PART 0 - LPIS PLATNYOD / KULTURAOD dates and stability groups")
    return controls.compute_lpis_dates(LPIS_GPKG, LPIS_DATES_CSV, log=log)


# =============================================================================
# STEP 1 - unit checks
# =============================================================================
def step1_unit_checks() -> None:
    header("STEP 1 - Unit checks (agg_eval.run_unit_checks)")
    agg_eval.run_unit_checks(seed=SEED, n_boot=N_BOOT, log=log)
    log("  All three unit checks (a)/(b)/(c) PASSED.")


# =============================================================================
# AEF: load + reproduction gate
# =============================================================================
def load_aef():
    header("PART 1 (B15) - AEF: load + reproduction gate")
    meta = pd.read_csv(PARCEL_SCORES_CSV)
    need = [ID_COL, CLASS_COL, DISTRICT_COL, "label", "in_common",
            *[f"loo_d_{y}" for y in BASELINE_YEARS], *[f"m_d_{y}" for y in BASELINE_YEARS],
            "d_event_m", "z_m", "d_excess_m", "d_raw", "z_parcel", "d_excess", "d_mahal"]
    missing = [c for c in need if c not in meta.columns]
    assert not missing, f"{PARCEL_SCORES_CSV}: missing columns {missing}."
    assert meta[ID_COL].is_unique, f"{PARCEL_SCORES_CSV}: {ID_COL} not unique."
    log(f"  Loaded {PARCEL_SCORES_CSV.name}: {len(meta):,} rows (all classes).")

    # v2-F3: common AEF/TESSERA population
    cp = pd.read_csv(COMMON_POPULATION_CSV)
    assert set(cp.loc[cp["in_common"], ID_COL]) == set(meta.loc[meta["in_common"], ID_COL]), (
        f"{COMMON_POPULATION_CSV} in_common set != parcel_scores.csv in_common set.")
    n_all = len(meta)
    meta = meta[meta["in_common"]].reset_index(drop=True)
    log(f"  v2-F3: common population {len(meta):,} of {n_all:,} parcels "
        f"(class counts {meta[CLASS_COL].value_counts().to_dict()}).")

    meta_orch = meta[meta[CLASS_COL] == ORCHARD].reset_index(drop=True)
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()
    log(f"  Common orchards: n={len(meta_orch):,} ({int(label.sum())} damaged / "
        f"{len(meta_orch) - int(label.sum())} undamaged).")
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    population.assert_same_districts(
        population.eligible_districts(label, district, MIN_PER_CLASS), common_codes,
        "AEF common orchards")
    log(f"  Eligible districts on the common orchards = {COMMON_DISTRICTS_CSV.name} "
        f"({len(common_codes)}): True")

    header("Reproduction gate - AEF (tolerance 1e-6)")
    r2 = pd.read_csv(R2_STRATIFIED_AUC_CSV)
    for _, row in r2.iterrows():
        col = row["score_used"]
        assert col in meta_orch.columns, f"{col!r} not found in {PARCEL_SCORES_CSV}."
        ref_auc = float(row["stratified_auc"])
        computed, _lo, _hi, nelig, _share = stratified_auc(
            meta_orch[col].to_numpy(), label, district, MIN_PER_CLASS, N_BOOT, SEED)
        log(f"  {col} ({int(row['year'])}): computed={computed:.6f}  "
            f"reference(R2_stratified_auc.csv)={ref_auc:.6f}  n_eligible={nelig}")
        assert abs(computed - ref_auc) < 1e-6, (
            f"AEF REPRODUCTION GATE FAILED: {col} stratified AUC {computed} "
            f"!= R2_stratified_auc.csv {ref_auc}")
        assert nelig == int(row["n_eligible_districts"]), (
            f"AEF REPRODUCTION GATE FAILED: {col} n_eligible {nelig} != "
            f"R2_stratified_auc.csv {int(row['n_eligible_districts'])}")
    log("\n  AEF REPRODUCTION GATE: PASSED.")
    return meta, meta_orch


# =============================================================================
# AEF: Part 1 (B15) MAIN rows
# =============================================================================
def part1_aef(meta_orch: pd.DataFrame):
    header("PART 1 (B15) - AEF: MAIN tables")
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()
    n, n_damaged = len(meta_orch), int(label.sum())

    auc_rows, contrast_rows, verdict_rows = [], [], []
    # v2-F1: d_event_m (primary, E1), z_m, d_excess_m; d_raw / z_parcel / d_excess
    # (unmatched 5-year centroid) kept as descriptive rows.
    SCORES = {"d_event_m": "cosine", "z_m": "cosine", "d_excess_m": "cosine",
              "d_raw": "cosine", "z_parcel": "cosine", "d_excess": "cosine", "d_mahal": "mahalanobis"}
    res_2024 = {}
    for name, metric in SCORES.items():
        arr = meta_orch[name].to_numpy()
        res = agg_eval.stratified_auc_two_stage(arr, label, district, MIN_PER_CLASS, N_BOOT, SEED)
        population.assert_same_districts(res["draws"].elig_codes, common_codes, f"AEF {name}")
        res_2024[name] = res
        auc_rows.append(auc_row("AEF", name, metric, EVENT_YEAR, "event", n, n_damaged, res))
        log(f"  {name} ({metric}) 2024: auc={res['auc']:.4f}  "
            f"CI_fixed=[{res['ci_low_fixed']:.4f},{res['ci_high_fixed']:.4f}]  "
            f"CI_two_stage=[{res['ci_low_two_stage']:.4f},{res['ci_high_two_stage']:.4f}]")

    for y in BASELINE_YEARS:
        for kind, fmt in (("pseudo", "loo_d_{y}"), ("matched_event", "m_d_{y}")):
            arr = meta_orch[fmt.format(y=y)].to_numpy()
            res = agg_eval.stratified_auc_two_stage(arr, label, district, MIN_PER_CLASS, N_BOOT, SEED)
            auc_rows.append(auc_row("AEF", fmt.format(y=y), "cosine", y, kind, n, n_damaged, res))

    # E2 (v2-F1): matched contrast, paired two-stage replicates for all terms
    cm = agg_eval.contrast_matched(
        {y: meta_orch[f"m_d_{y}"].to_numpy() for y in BASELINE_YEARS},
        {y: meta_orch[f"loo_d_{y}"].to_numpy() for y in BASELINE_YEARS},
        label, district, BASELINE_YEARS, MIN_PER_CLASS, N_BOOT, SEED, return_reps=True)
    population.assert_same_districts(cm.pop("elig_codes"), common_codes, "AEF contrast_m")
    e2_reps = {k: cm.pop(k) for k in ("reps_fixed", "reps_two_stage")}
    contrast_rows.append(dict(model="AEF", score="d_event_m", metric="cosine",
                              contrast_type="matched (v2-F1, E2)", **cm))
    log(f"  Contrast_m (mean_Y AUC(m_Y) - AUC(p_Y)): {cm['contrast']:.4f}  "
        f"CI_two_stage=[{cm['ci_low_two_stage']:.4f},{cm['ci_high_two_stage']:.4f}]")
    # unmatched v1 contrast d_raw vs loo_d_Y, descriptive only
    scores_by_year = {y: meta_orch[f"loo_d_{y}"].to_numpy() for y in BASELINE_YEARS}
    scores_by_year[EVENT_YEAR] = meta_orch["d_raw"].to_numpy()
    cres = agg_eval.contrast_vs_pseudo(scores_by_year, label, district, BASELINE_YEARS, EVENT_YEAR,
                                        MIN_PER_CLASS, N_BOOT, SEED)
    contrast_rows.append(dict(model="AEF", score="d_raw", metric="cosine",
                              contrast_type="unmatched d_raw (v1, descriptive)", **cres))
    log(f"  d_raw contrast (unmatched, descriptive): {cres['contrast']:.4f}  "
        f"CI_two_stage=[{cres['ci_low_two_stage']:.4f},{cres['ci_high_two_stage']:.4f}]")

    verdict_rows.append(decision_rule_row("AEF", "d_event_m", "cosine", "z_m", "existing",
                                          res_2024["d_event_m"], cm, res_2024["z_m"]))

    # v2-F10 (amendment A): fd, placebo 2023, D_placebo, excl 2021, label-noise bound
    header("PART 1 (B15) - AEF: v2-F10 gap-matched, placebo and baseline-sensitivity contrasts")
    f_auc, f_con, noise_rows = controls.f10_evaluate(
        "AEF", meta_orch, lambda k: k, label, district, common_codes, {**cm, **e2_reps},
        res_2024["d_event_m"]["draws"], "cosine", MIN_PER_CLASS, N_BOOT, SEED, log=log)
    auc_rows += f_auc
    contrast_rows += f_con
    return auc_rows, contrast_rows, verdict_rows, res_2024, noise_rows


def decision_rule_row(model: str, score: str, metric: str, z_score: str, z_source: str,
                      res_e: dict, res_c: dict, res_z: dict) -> dict:
    """One row of the decision-rule table (v2-F4, D8): conditions (i)-(iii) under
    the point-estimate and the two-stage-lower-bound reading. Secondary table."""
    conds = agg_eval.decision_rule_conditions(
        res_e["auc"], res_e["ci_low_two_stage"], res_c["contrast"], res_c["ci_low_two_stage"],
        res_z["auc"], res_z["ci_low_two_stage"])
    log(f"  {model} {score} ({metric}) decision-rule conditions: point={conds['all_point']} "
        f"ci_low={conds['all_ci_low']} {conds}")
    return dict(
        model=model, score=score, metric=metric, z_score=z_score, z_source=z_source, **conds,
        auc_2024=res_e["auc"], auc_2024_ci_low_two_stage=res_e["ci_low_two_stage"],
        auc_2024_ci_high_two_stage=res_e["ci_high_two_stage"],
        contrast=res_c["contrast"], contrast_ci_low_two_stage=res_c["ci_low_two_stage"],
        contrast_ci_high_two_stage=res_c["ci_high_two_stage"],
        z_auc_2024=res_z["auc"], z_auc_2024_ci_low_two_stage=res_z["ci_low_two_stage"],
    )


# =============================================================================
# Sentinel-2: load + reproduction gate
# =============================================================================
def load_s2():
    header("PART 1 (B15) - Sentinel-2: load + reproduction gate")
    s2 = pd.read_csv(S2_PARCEL_SCORES_CSV)
    log(f"  Loaded {S2_PARCEL_SCORES_CSV.name}: {len(s2):,} rows, {s2.shape[1]} columns.")
    s2_auc_ref = pd.read_csv(S2_AUC_CSV)
    s2_pseudo_ref = pd.read_csv(S2_PSEUDO_CSV)
    score_names = s2_auc_ref["score"].tolist()
    score_meta = {row["score"]: dict(metric=row["index_name"], window=row["window"])
                  for _, row in s2_auc_ref.iterrows()}
    log(f"  12 Sentinel-2 scores (from S2_auc.csv): {score_names}")

    header("Reproduction gate - Sentinel-2 (tolerance 1e-6)")
    is_orch = ((s2[CLASS_COL] == ORCHARD) & s2["in_common"]).to_numpy()   # v2-F3 / D7
    label_all = s2["label"].to_numpy()
    okres_all = s2[DISTRICT_COL].to_numpy()
    for _, row in s2_auc_ref.iterrows():
        name = row["score"]
        raw = s2[name].to_numpy()
        mask = is_orch & np.isfinite(raw)
        dmg = -raw[mask]
        computed, _lo, _hi, nelig, _share = stratified_auc(
            dmg, label_all[mask], okres_all[mask], MIN_PER_CLASS, N_BOOT, SEED)
        assert abs(computed - float(row["auc_stratified"])) < 1e-6, (
            f"S2 REPRODUCTION GATE FAILED (event): {name} {computed} != "
            f"S2_auc.csv {row['auc_stratified']}")
        assert nelig == int(row["n_eligible_districts"]), (
            f"S2 REPRODUCTION GATE FAILED (event, n_eligible): {name} {nelig} != "
            f"{int(row['n_eligible_districts'])}")
    log(f"  2024 event-year point estimates: PASSED for all {len(s2_auc_ref)} scores.")

    for _, row in s2_pseudo_ref.iterrows():
        name, y = row["score"], int(row["year"])
        col = f"{name}_pseudo{y}"
        raw = s2[col].to_numpy()
        mask = is_orch & np.isfinite(raw)
        dmg = -raw[mask]
        computed, _lo, _hi, nelig, _share = stratified_auc(
            dmg, label_all[mask], okres_all[mask], MIN_PER_CLASS, N_BOOT, SEED)
        assert abs(computed - float(row["auc_stratified"])) < 1e-6, (
            f"S2 REPRODUCTION GATE FAILED (pseudo): {col} {computed} != "
            f"S2_pseudo_years.csv {row['auc_stratified']}")
        assert nelig == int(row["n_eligible_districts"]), (
            f"S2 REPRODUCTION GATE FAILED (pseudo, n_eligible): {col} {nelig} != "
            f"{int(row['n_eligible_districts'])}")
    log(f"  Pseudo-year point estimates: PASSED for all {len(s2_pseudo_ref)} rows.")
    log("\n  SENTINEL-2 REPRODUCTION GATE: PASSED.")
    return s2, score_names, score_meta


def confirm_s2_pseudo_is_loo() -> None:
    """Confirm (read-only; source-text inspection, 10_s2_validate.py is
    never imported or executed) that *_pseudoYYYY columns are leave-one-out
    (event year Y excluded from its own baseline), symmetric with
    AEF/TESSERA's z_parcel -- per the supervisor's explicit instruction to
    verify and log this before constructing the Sentinel-2 z-version."""
    header("Confirming 10_s2_validate.py's *_pseudoYYYY leave-one-out convention "
           "(read-only source inspection; 10 is never imported/executed)")
    src = (ROOT / "src" / "10_s2_validate.py").read_text(encoding="utf-8")
    needle = 'other = [b for b in cfg["baseline_years"] if b != y]'
    found = needle in src
    log(f"  Searched 10_s2_validate.py's run_step2() for: {needle!r}")
    log(f"  Found: {found}")
    assert found, (
        "Could not confirm the leave-one-out convention in 10_s2_validate.py's "
        "source text -- STOPPING rather than guessing (per spec, Sentinel-2's "
        "constructed z must match AEF/TESSERA's z_parcel convention exactly)."
    )
    log("  CONFIRMED: for pseudo-year y, compute_scores_for_point() is called with "
        "baseline = [b for b in baseline_years if b != y] -- i.e. year y is "
        "EXCLUDED from its own reference baseline (true leave-one-out), exactly "
        "symmetric with AEF/TESSERA's loo_d_y / z_parcel convention. No asymmetry "
        "found; the constructed z-version below uses this as-is.")


# =============================================================================
# Sentinel-2: Part 1 (B15) MAIN rows (incl. constructed z-version)
# =============================================================================
def part1_s2(s2: pd.DataFrame, score_names: list[str], score_meta: dict, meta: pd.DataFrame):
    header("PART 1 (B15) - Sentinel-2: MAIN tables (incl. constructed z-version)")
    confirm_s2_pseudo_is_loo()

    is_orch = ((s2[CLASS_COL] == ORCHARD) & s2["in_common"]).to_numpy()   # v2-F3 / D7
    label_all = s2["label"].to_numpy()
    okres_all = s2[DISTRICT_COL].to_numpy()
    # D7: AEF d_event_m aligned to the S2 rows (same parcels, same districts)
    aef_ev = meta.set_index(ID_COL)["d_event_m"].reindex(s2[ID_COL]).to_numpy()

    auc_rows, contrast_rows, verdict_rows, paired_rows = [], [], [], []
    for name in score_names:
        metric = score_meta[name]["metric"]
        # descriptive: the original 2024 score (5-year reference)
        raw2024 = s2[name].to_numpy()
        mask2024 = is_orch & np.isfinite(raw2024)
        res_raw = agg_eval.stratified_auc_two_stage(
            -raw2024[mask2024], label_all[mask2024], okres_all[mask2024], MIN_PER_CLASS, N_BOOT, SEED)
        auc_rows.append(auc_row("Sentinel-2", name, metric, EVENT_YEAR, "event_unmatched",
                                 int(mask2024.sum()), int(label_all[mask2024].sum()), res_raw))

        # v2-F1: matched event score {name}_eventm (E1 analogue)
        evm = s2[f"{name}_eventm"].to_numpy()
        maskm = is_orch & np.isfinite(evm)
        lab_m, dist_m = label_all[maskm], okres_all[maskm]
        res2024 = agg_eval.stratified_auc_two_stage(-evm[maskm], lab_m, dist_m, MIN_PER_CLASS, N_BOOT, SEED)
        auc_rows.append(auc_row("Sentinel-2", f"{name}_eventm", metric, EVENT_YEAR, "event",
                                 int(maskm.sum()), int(lab_m.sum()), res2024))
        # D7: AEF on exactly the same parcels / districts (same draws => paired)
        if not np.isfinite(aef_ev[maskm]).all():
            raise AssertionError(f"AEF d_event_m missing on the {name}_eventm population.")
        res_aef = agg_eval.stratified_auc_two_stage(aef_ev[maskm], lab_m, dist_m, MIN_PER_CLASS,
                                                    N_BOOT, SEED, draws=res2024["draws"])
        dres = agg_eval.stratified_diff(-evm[maskm], aef_ev[maskm], lab_m, dist_m, MIN_PER_CLASS, N_BOOT, SEED)
        paired_rows.append(dict(
            s2_score=f"{name}_eventm", metric=metric, n=int(maskm.sum()), n_damaged=int(lab_m.sum()),
            n_eligible=res2024["n_eligible"],
            eligible_districts=";".join(str(c) for c in res2024["draws"].elig_codes),
            s2_auc=res2024["auc"], s2_ci_low_two_stage=res2024["ci_low_two_stage"],
            s2_ci_high_two_stage=res2024["ci_high_two_stage"],
            aef_score="d_event_m", aef_auc=res_aef["auc"],
            aef_ci_low_two_stage=res_aef["ci_low_two_stage"], aef_ci_high_two_stage=res_aef["ci_high_two_stage"],
            diff_s2_minus_aef=dres["diff"], diff_ci_low_two_stage=dres["ci_low_two_stage"],
            diff_ci_high_two_stage=dres["ci_high_two_stage"]))

        pseudo_by_year, event_by_year = {}, {}
        for y in BASELINE_YEARS:
            col = f"{name}_pseudo{y}"
            rawY = s2[col].to_numpy()
            maskY = is_orch & np.isfinite(rawY)
            resY = agg_eval.stratified_auc_two_stage(
                -rawY[maskY], label_all[maskY], okres_all[maskY], MIN_PER_CLASS, N_BOOT, SEED)
            auc_rows.append(auc_row("Sentinel-2", col, metric, y, "pseudo",
                                     int(maskY.sum()), int(label_all[maskY].sum()), resY))
            pseudo_by_year[y] = -rawY[is_orch]
            event_by_year[y] = -s2[f"{name}_event{y}"].to_numpy()[is_orch]

        orch_idx = np.flatnonzero(is_orch)
        lab_orch, dist_orch = label_all[orch_idx], okres_all[orch_idx]
        cm = agg_eval.contrast_matched(event_by_year, pseudo_by_year, lab_orch, dist_orch,
                                       BASELINE_YEARS, MIN_PER_CLASS, N_BOOT, SEED)
        cm.pop("elig_codes")
        contrast_rows.append(dict(model="Sentinel-2", score=f"{name}_eventm", metric=metric,
                                  contrast_type="matched (v2-F1, E2)", **cm))

        # --- constructed z-version (supervisor's 2026-10-12 instruction), v2-F1:
        # event = the matched {name}_eventm instead of the 5-year-reference score
        pseudo_mat = np.column_stack([s2[f"{name}_pseudo{y}"].to_numpy() for y in BASELINE_YEARS])
        z_raw, n_insufficient = controls.zscore_from_pseudo(evm, pseudo_mat, min_valid=3)
        damage_z = -z_raw  # same fixed sign convention as the raw scores, never flipped
        maskz = is_orch & np.isfinite(damage_z)
        resz = agg_eval.stratified_auc_two_stage(
            damage_z[maskz], label_all[maskz], okres_all[maskz], MIN_PER_CLASS, N_BOOT, SEED)
        zscore_name = f"{name}_z_m"
        auc_rows.append(auc_row("Sentinel-2", zscore_name, metric, EVENT_YEAR, "event",
                                 int(maskz.sum()), int(label_all[maskz].sum()), resz))
        log(f"  {name}: constructed z_m -- {n_insufficient} orchard parcel(s) with "
            f"< 3 non-NaN pseudo-year values (z=NaN there, excluded); z AUC "
            f"n={int(maskz.sum())} orchards.")

        verdict_rows.append(decision_rule_row("Sentinel-2", f"{name}_eventm", metric, zscore_name,
                                              "constructed_in_13", res2024, cm, resz))
    log(f"\n  Computed MAIN rows for all {len(score_names)} Sentinel-2 scores "
        f"(event + {len(BASELINE_YEARS)} pseudo + matched contrast + constructed z_m + D7 AEF pairing).")
    P = pd.DataFrame(paired_rows)
    P.to_csv(OUT / "MAIN_s2_paired.csv", index=False)
    log(f"  Saved MAIN_s2_paired.csv ({len(P)} rows; D7: AEF d_event_m on each S2 population)")
    return auc_rows, contrast_rows, verdict_rows


def write_main_tables(auc_rows, contrast_rows, verdict_rows) -> None:
    header("PART 1 (B15) - Saving MAIN_auc_two_stage.csv / MAIN_contrast.csv / MAIN_decision_rule.csv")
    A = pd.DataFrame(auc_rows)
    A.to_csv(OUT / "MAIN_auc_two_stage.csv", index=False)
    log(f"  Saved MAIN_auc_two_stage.csv ({len(A)} rows)")

    C = pd.DataFrame(contrast_rows)
    C.to_csv(OUT / "MAIN_contrast.csv", index=False)
    log(f"  Saved MAIN_contrast.csv ({len(C)} rows)")
    log_df(C[["model", "score", "metric", "contrast", "ci_low_two_stage", "ci_high_two_stage"]])

    V = pd.DataFrame(verdict_rows)
    V.to_csv(OUT / "MAIN_decision_rule.csv", index=False)   # v2-F4 (D8): secondary table
    log(f"  Saved MAIN_decision_rule.csv ({len(V)} rows; both readings, secondary table)")
    log_df(V[["model", "score", "z_source", "cond1_auc2024_point_gt_0p5", "cond1_auc2024_ci_low_gt_0p5",
               "cond2_contrast_point_gt_0", "cond2_contrast_ci_low_gt_0",
               "cond3_z_auc2024_point_gt_0p5", "cond3_z_auc2024_ci_low_gt_0p5",
               "all_point", "all_ci_low"]])

    # CI-width ratio diagnostic (used in the final summary to the supervisor).
    width_fixed = A["ci_high_fixed"] - A["ci_low_fixed"]
    width_two_stage = A["ci_high_two_stage"] - A["ci_low_two_stage"]
    ok = (width_fixed > 0) & np.isfinite(width_fixed) & np.isfinite(width_two_stage)
    ratio = width_two_stage[ok] / width_fixed[ok]
    log(f"\n  CI width ratio (two_stage / fixed) over all {int(ok.sum())} AEF+Sentinel-2 "
        f"MAIN_auc_two_stage.csv rows with a finite, positive CI_fixed width: "
        f"median={ratio.median():.4f}  mean={ratio.mean():.4f}  "
        f"min={ratio.min():.4f}  max={ratio.max():.4f}")


# =============================================================================
# PART 2 (A2) - frost test by stability group (AEF)
# =============================================================================
def part2_a2_aef(meta: pd.DataFrame, dates_full: pd.DataFrame):
    header("PART 2 (A2) - AEF: frost test by stability group (orchards)")
    orch_groups = dates_full.loc[dates_full[CLASS_COL] == ORCHARD, [ID_COL, "culture_change", "stable_full"]]
    # `meta` is already the common population (v2-F3, load_aef)
    orch = meta[meta[CLASS_COL] == ORCHARD].merge(orch_groups, on=ID_COL, how="left")
    assert orch["culture_change"].notna().all(), "Some AEF orchards have no Part 0 group assignment."
    log(f"  Orchards: n={len(orch):,}; culture_change={int(orch['culture_change'].sum())}; "
        f"stable_full={int(orch['stable_full'].sum())}")

    log("  v2-F7: two stability definitions, not merged: stable_full (PLATNYOD and "
        "KULTURAOD <= 2019-01-01; = 01's stability_flag / 04's `stable`) and "
        "culture_change (KULTURAOD > 2019-01-01 only; used for excl_culture_change, C33).")
    sets = {
        "all": orch,
        "excl_culture_change": orch[~orch["culture_change"]].reset_index(drop=True),
        "stable_full_only": orch[orch["stable_full"]].reset_index(drop=True),
    }
    all_rows = []
    ref_primary = ref_z = None
    for set_name, df in sets.items():
        rows, res_primary, res_z, _cres = controls.stability_split_one_set(
            set_name, "AEF", df, "d_event_m", "z_m", "loo_d_{y}",
            BASELINE_YEARS, EVENT_YEAR, MIN_PER_CLASS, N_BOOT, SEED,
            label_col="label", district_col=DISTRICT_COL, metric="cosine", log=log,
            matched_col_fmt="m_d_{y}")   # v2-F1
        all_rows.extend(rows)
        if set_name == "all":
            ref_primary, ref_z = res_primary, res_z

    return all_rows, ref_primary, ref_z


def check_a2_reproduces_part1(ref_primary, ref_z, part1_res_2024) -> None:
    header("PART 2 (A2) - consistency check: subset 'all' must reproduce Part 1")
    assert abs(ref_primary["auc"] - part1_res_2024["d_event_m"]["auc"]) < 1e-9, (
        "A2 'all' d_event_m AUC does not reproduce Part 1's AEF d_event_m AUC.")
    assert abs(ref_z["auc"] - part1_res_2024["z_m"]["auc"]) < 1e-9, (
        "A2 'all' z_m AUC does not reproduce Part 1's AEF z_m AUC.")
    log("  CONFIRMED: A2 subset 'all' reproduces Part 1's AEF d_event_m / z_m point estimates exactly.")


def write_a2_table(rows: list[dict]) -> None:
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "A2_stability.csv", index=False)
    log(f"\n  Saved A2_stability.csv ({len(df)} rows)")
    log_df(df[df["kind"] == "summary"][
        ["parcel_set", "model", "score", "n", "n_damaged", "auc", "ci_low_two_stage",
         "ci_high_two_stage", "contrast", "all_point", "all_ci_low"]])


# =============================================================================
# PART 3 (A1) - positive control on known land-use change (AEF)
# =============================================================================
def part3_a1_aef(meta: pd.DataFrame, dates_full: pd.DataFrame):
    header("PART 3 (A1) - AEF: positive control on known land-use change")
    log("Caveat (logged before computing anything in this Part, per spec): KULTURAOD "
        "may also change through purely administrative recoding (e.g. a parcel's crop "
        "code is corrected in the registry without any physical change on the ground). "
        "Positives are therefore a NOISY proxy for physical land-use change, which "
        "biases the AUC toward 0.5 (an imperfect positive label set can only weaken, "
        "never artificially inflate, an otherwise-real discrimination signal).")

    # v2-F3: positives and negatives from the common AEF/TESSERA population only
    n_nat = len(dates_full)
    dates_full = dates_full[dates_full[ID_COL].isin(set(meta[ID_COL]))].reset_index(drop=True)
    log(f"  v2-F3: A1 pool restricted to the common population: {n_nat:,} -> {len(dates_full):,} parcels")
    positives = dates_full.loc[
        dates_full["culture_change"] & dates_full["change_year"].notna(),
        [ID_COL, DISTRICT_COL, CLASS_COL, "change_year"]
    ].copy()
    positives["change_year"] = positives["change_year"].astype(int)
    negatives = dates_full.loc[dates_full["stable_full"], [ID_COL, DISTRICT_COL, CLASS_COL]].copy()
    log(f"  Positives (culture_change, change_year in 2019-2024, all classes): {len(positives):,}")
    log("  v2-F7 (D6): the primary analysis uses change years 2020-2024; 2019-2024 is the "
        "sensitivity analysis (item 1 only). Items 2 and 3 use the primary years.")
    pos_sets = {name: positives[positives["change_year"].between(lo, hi)].reset_index(drop=True)
                for name, (lo, hi) in A1_CHANGE_YEARS.items()}
    for name, p in pos_sets.items():
        log(f"    {name}: {len(p):,} positives")
    primary_name = next(iter(A1_CHANGE_YEARS))
    log(f"  Negatives (stable_full, all classes): {len(negatives):,}")
    log_df(positives["change_year"].value_counts().sort_index().rename("n_positives").reset_index())
    log_df(positives.groupby(CLASS_COL).size().rename("n_positives").reset_index())
    log_df(negatives.groupby(CLASS_COL).size().rename("n_negatives").reset_index())

    meta_idx = meta.set_index(ID_COL)
    score_fn_parcel = controls.a1_score_fn_parcel_mean(meta_idx, "loo_d_{y}", "d_raw", EVENT_YEAR)

    rows_primary = []
    for name, pos in pos_sets.items():
        header(f"PART 3 (A1) item 1 - parcel-mean cosine distance, change years {name}")
        rows = controls.a1_overall_and_by_class(
            "AEF", "parcel_mean_cosine", pos, negatives, score_fn_parcel,
            A1_LEVELS_FULL, A1_LEVELS_BY_CLASS, A1_MIN_PER_STRATUM, A1_MIN_ELIGIBLE_STRATA,
            N_BOOT, SEED, class_col=CLASS_COL, log=log)
        rows_primary += [dict(r, change_years=name) for r in rows]

    header(f"PART 3 (A1) item 2 - event-time profile (secondary; {primary_name})")
    rows_profile = controls.a1_event_time_profile(
        "AEF", pos_sets[primary_name], negatives, score_fn_parcel, A1_K_RANGE,
        A1_LEVELS_FULL, A1_MIN_PER_STRATUM, A1_MIN_ELIGIBLE_STRATA, N_BOOT, SEED, log=log)
    rows_profile = [dict(r, change_years=primary_name) for r in rows_profile]

    header(f"PART 3 (A1) item 3 - pixel-level secondary (pmean_V0; {primary_name})")
    pmean_wide = controls.build_pmean_v0_wide(AEF_PIXEL_PARQUET, YEARS, id_col=ID_COL, log=log)
    score_fn_pixel = controls.a1_score_fn_pixel(pmean_wide)
    rows_pixel = controls.a1_overall_and_by_class(
        "AEF", "pmean_V0", pos_sets[primary_name], negatives, score_fn_pixel,
        A1_LEVELS_FULL, A1_LEVELS_BY_CLASS, A1_MIN_PER_STRATUM, A1_MIN_ELIGIBLE_STRATA,
        N_BOOT, SEED, class_col=CLASS_COL, log=log)
    rows_pixel = [dict(r, change_years=primary_name) for r in rows_pixel]

    return rows_primary + rows_pixel, rows_profile


def write_a1_tables(a1_rows: list[dict], profile_rows: list[dict]) -> pd.DataFrame:
    A1 = pd.DataFrame(a1_rows)
    A1.to_csv(OUT / "A1_positive_control.csv", index=False)
    log(f"\n  Saved A1_positive_control.csv ({len(A1)} rows)")
    log_df(A1[A1["split_type"] == "overall"][
        ["model", "score_source", "change_years", "level_used", "n_eligible_strata", "n_pos", "n_neg",
         "auc", "ci_low_two_stage", "ci_high_two_stage"]])

    P = pd.DataFrame(profile_rows)
    P.to_csv(OUT / "A1_event_time_profile.csv", index=False)
    log(f"\n  Saved A1_event_time_profile.csv ({len(P)} rows)")
    log_df(P)
    return P


def make_a1_profile_figure(profile_by_model: dict, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 5))
    colors = {"AEF": "tab:blue", "TESSERA": "tab:orange"}
    for model_name, df in profile_by_model.items():
        df = df.sort_values("k")
        yerr = np.vstack([(df["auc"] - df["ci_low_two_stage"]).clip(lower=0),
                           (df["ci_high_two_stage"] - df["auc"]).clip(lower=0)])
        ax.errorbar(df["k"], df["auc"], yerr=yerr, fmt="o-", capsize=4,
                     label=model_name, color=colors.get(model_name))
    ax.axhline(0.5, color="grey", ls="--", lw=1)
    ax.axvline(0, color="grey", ls=":", lw=1)
    ax.set_xticks(A1_K_RANGE)
    ax.set_xlabel("k (years relative to the positive's own change year Y)")
    ax.set_ylabel("Stratified AUC vs. culture_change-at-(Y+k) (two-stage 95% CI)")
    ax.set_title("A1 event-time profile: positive-control sensitivity")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    log(f"  Saved {out_path}")


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    header(f"13_controls_ci.py run started {dt.datetime.now().isoformat(timespec='seconds')}")
    t_start = time.time()

    step0_decision_rules()
    dates_full = part0_lpis_dates()

    step1_unit_checks()

    meta, meta_orch = load_aef()
    auc_rows_aef, contrast_rows_aef, verdict_rows_aef, part1_res_2024, noise_rows = part1_aef(meta_orch)

    s2, score_names, score_meta = load_s2()
    auc_rows_s2, contrast_rows_s2, verdict_rows_s2 = part1_s2(s2, score_names, score_meta, meta)

    write_main_tables(auc_rows_aef + auc_rows_s2, contrast_rows_aef + contrast_rows_s2,
                       verdict_rows_aef + verdict_rows_s2)
    pd.DataFrame(noise_rows).to_csv(OUT / "MAIN_label_noise_bound.csv", index=False)   # v2-F10d
    log(f"  Saved MAIN_label_noise_bound.csv ({len(noise_rows)} rows)")

    a2_rows, ref_primary, ref_z = part2_a2_aef(meta, dates_full)
    check_a2_reproduces_part1(ref_primary, ref_z, part1_res_2024)
    write_a2_table(a2_rows)

    a1_rows, profile_rows = part3_a1_aef(meta, dates_full)
    profile_df = write_a1_tables(a1_rows, profile_rows)
    make_a1_profile_figure({"AEF": profile_df[profile_df["model"] == "AEF"]},
                            FIG / "A1_profile.png")

    header("DONE")
    log(f"Runtime: {time.time() - t_start:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
