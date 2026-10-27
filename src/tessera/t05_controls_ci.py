#!/usr/bin/env python
"""
t05_controls_ci.py

TESSERA counterpart of src/13_controls_ci.py: positive control (A1),
stability split (A2), and two-stage CIs for the main tables (B15).

Does NOT modify any existing script or any file in data/ or results/
outside results/tessera/t05_controls_ci/. Never deletes anything (no
rm/unlink). RNG seed 42 everywhere, n_boot=2000. The run log is opened
INSIDE main() only.

Reuses src/common/agg_eval.py and src/common/embed_eval.py (neither
modified) and src/common/controls.py (shared helpers; 13 writes
data/processed/lpis_dates.csv, this script only reads it).

Part 0
------
Reads data/processed/lpis_dates.csv (must already exist -- 13 writes it),
re-parses PLATNYOD/KULTURAOD with the same pd.to_datetime(errors="coerce")
call 01 uses, joins onto the 18,718-parcel national set, derives the three
stability groups, logs class x group and class x change_year counts.

Part 1 (B15)
------------
TESSERA scores from results/tessera/t02_validate/tessera_parcel_scores.csv,
t02-valid orchards. Cosine and euclidean d_raw / z_parcel / d_excess, plus
d_mahal. Pseudo-years and contrast for d_raw (both metrics). Reproduction
gate: point estimates must equal COMPARE_models.csv (all TESSERA rows) and
T_pseudo_years.csv (cosine loo_d_Y / d_raw).

v2-F3: tessera_parcel_scores.csv holds exactly the common AEF/TESSERA
population (checked against data/processed/common_population.csv); the
eligible districts must equal data/processed/common_eligible_districts.csv;
the A1 pool is restricted to the common population.

Part 2 (A2) and Part 3 (A1) use the same rules as 13 (v2-F4: decision rule
labelled agg_eval.DECISION_RULE_LABEL, both readings; A1 fallback (Y, OKRES_KOD),
then (Y))
(decision rule copied verbatim from the 12/t04 logs; A1 rule copied
verbatim from the spec). A1 figure: if 13's A1_event_time_profile.csv
exists, AEF and TESSERA are drawn in one panel; otherwise TESSERA alone.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tessera.config_tessera import frost_config  # noqa: E402  (config.py paths)
from tessera.config_tessera import (  # noqa: E402
    ROOT, RESULTS_DIR, PROCESSED_DIR, LPIS_GPKG,
    ID_COL, CLASS_COL, DISTRICT_COL, ORCHARD_LABEL, YEARS,
)
from common import agg_eval, controls, population  # noqa: E402
from common.embed_eval import stratified_auc  # noqa: E402

# =============================================================================
# CONFIG
# =============================================================================
BASELINE_YEARS = YEARS[:-1]
EVENT_YEAR = YEARS[-1]

MIN_PER_CLASS = 20
N_BOOT = 2000
SEED = 42
DPI = 300

A1_MIN_PER_STRATUM = 10
A1_MIN_ELIGIBLE_STRATA = 5
A1_LEVELS_FULL = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]   # v2-F4: as the written rule
A1_LEVELS_BY_CLASS = [("Y", "OKRES_KOD"), ("Y",)]
A1_K_RANGE = [-2, -1, 0, 1, 2]
# v2-F7 (D6): primary positive control = change years 2020-2024; 2019-2024 is a
# sensitivity analysis. Negatives stay stable_full (PLATNYOD and KULTURAOD
# <= 2019-01-01). Not merged with 04's `stable` (stability_flag), see
# controls.derive_stability_groups.
A1_CHANGE_YEARS = {"2020-2024 (primary, D6)": (2020, 2024), "2019-2024 (sensitivity)": (2019, 2024)}

LPIS_DATES_CSV = frost_config.PROCESSED_DIR / "lpis_dates.csv"
COMMON_POPULATION_CSV = frost_config.PROCESSED_DIR / "common_population.csv"         # v2-F3 (04)
COMMON_DISTRICTS_CSV = frost_config.PROCESSED_DIR / "common_eligible_districts.csv"  # v2-F3 (04)

T02_DIR = RESULTS_DIR / "t02_validate"
TESSERA_PARCEL_SCORES_CSV = T02_DIR / "tessera_parcel_scores.csv"
COMPARE_MODELS_CSV = T02_DIR / "COMPARE_models.csv"
T_PSEUDO_YEARS_CSV = T02_DIR / "T_pseudo_years.csv"
TESSERA_PIXEL_PARQUET = PROCESSED_DIR / "tessera_pixel_distances.parquet"

AEF_13_DIR = frost_config.RESULTS_DIR / "13_controls_ci"
S2_PARCEL_SCORES_CSV = frost_config.RESULTS_DIR / "10_s2" / "s2_parcel_scores.csv"   # D7
S2_AUC_CSV = frost_config.RESULTS_DIR / "10_s2" / "S2_auc.csv"                       # D7

OUT = RESULTS_DIR / "t05_controls_ci"
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# Copied VERBATIM from src/12_aggregation_test.py / t04_aggregation_test.py.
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

# (score_name_in_COMPARE, metric, column in tessera_parcel_scores.csv)
# v2-F1: d_event_m (primary, E1), z_m, d_excess_m; the unmatched d_raw /
# z_parcel / d_excess are kept as descriptive rows.
TESSERA_SCORES_2024 = [
    ("d_event_m", "cosine", "d_event_m_cosine"),
    ("z_m", "cosine", "z_m_cosine"),
    ("d_excess_m", "cosine", "d_excess_m_cosine"),
    ("d_event_m", "euclidean", "d_event_m_euclidean"),
    ("z_m", "euclidean", "z_m_euclidean"),
    ("d_excess_m", "euclidean", "d_excess_m_euclidean"),
    ("d_raw", "cosine", "d_raw_cosine"),
    ("z_parcel", "cosine", "z_parcel_cosine"),
    ("d_excess", "cosine", "d_excess_cosine"),
    ("d_raw", "euclidean", "d_raw_euclidean"),
    ("z_parcel", "euclidean", "z_parcel_euclidean"),
    ("d_excess", "euclidean", "d_excess_euclidean"),
    ("d_mahal", "mahalanobis", "d_mahal"),
]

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


def fail(msg: str) -> None:
    log("\n*** HARD CHECK FAILED - ABORTING ***")
    log(msg)
    if _LOG is not None:
        _LOG.close()
    sys.exit(1)


def log_df(df: pd.DataFrame) -> None:
    log(df.to_string(index=False))


auc_row = controls.auc_row


# =============================================================================
# STEP 0 - decision rule + A1 rule (verbatim; logged before any result is computed)
# =============================================================================
def step0_decision_rules() -> None:
    header(f"STEP 0 - {agg_eval.DECISION_RULE_LABEL}; verbatim text, logged before any "
           "result in this script is computed")
    log("\n[B15 decision rule -- copied verbatim from src/12_aggregation_test.py "
        "/ src/tessera/t04_aggregation_test.py's DECISION_RULE, which is also "
        "the string written to those scripts' run logs]")
    log(DECISION_RULE_VERBATIM)
    log("\nApplication in THIS script (v2-F1/F4; not part of the historical string): "
        "conditions (i)-(iii) are reported under BOTH readings (D8) -- point estimate "
        "and two-stage CI lower bound -- in MAIN_decision_rule.csv, a secondary table; "
        "no binary verdict is a primary result. Scores: d_event_m_cosine and "
        "d_event_m_euclidean; (i) = 2024 AUC of d_event_m, (ii) = Contrast_m (matched "
        "reference years), (iii) = 2024 AUC of z_m. z_source='existing'.")

    header("STEP 0 (cont.) - A1 positive-control rule (verbatim)")
    log(A1_RULE_VERBATIM)
    log("v2-F4: fallback (Y, OKRES_KOD), then (Y), as in 13's rule text (the v1 copy of "
        "this text and the v1 code said (Y, KULTURANAZ)).")


# =============================================================================
# STEP 0b - Part 0: read the CSV 13 already wrote
# =============================================================================
def part0_lpis_dates() -> pd.DataFrame:
    header("PART 0 - LPIS dates (read-only from data/processed/lpis_dates.csv)")
    try:
        return controls.load_lpis_dates_csv(LPIS_DATES_CSV, LPIS_GPKG, log=log)
    except FileNotFoundError as e:
        fail(str(e))
        raise  # unreachable; fail() sys.exits


# =============================================================================
# STEP 1 - unit checks
# =============================================================================
def step1_unit_checks() -> None:
    header("STEP 1 - Unit checks (agg_eval.run_unit_checks)")
    agg_eval.run_unit_checks(seed=SEED, n_boot=N_BOOT, log=log)
    log("  All three unit checks (a)/(b)/(c) PASSED.")


# =============================================================================
# TESSERA: load + reproduction gate
# =============================================================================
def load_tessera():
    header("PART 1 (B15) - TESSERA: load + reproduction gate")
    meta = pd.read_csv(TESSERA_PARCEL_SCORES_CSV)
    need = [ID_COL, CLASS_COL, DISTRICT_COL, "label", "d_mahal",
            *[f"m_d_{y}_{m}" for y in BASELINE_YEARS for m in ("cosine", "euclidean")],
            *[f"{s}_{m}" for s in ("d_event_m", "z_m", "d_excess_m") for m in ("cosine", "euclidean")],
            *[f"loo_d_{y}_cosine" for y in BASELINE_YEARS],
            *[f"loo_d_{y}_euclidean" for y in BASELINE_YEARS],
            "d_raw_cosine", "z_parcel_cosine", "d_excess_cosine",
            "d_raw_euclidean", "z_parcel_euclidean", "d_excess_euclidean"]
    missing = [c for c in need if c not in meta.columns]
    if missing:
        fail(f"{TESSERA_PARCEL_SCORES_CSV}: missing columns {missing}.")
    if not meta[ID_COL].is_unique:
        fail(f"{TESSERA_PARCEL_SCORES_CSV}: {ID_COL} not unique.")
    log(f"  Loaded {TESSERA_PARCEL_SCORES_CSV.name}: {len(meta):,} rows "
        f"(t02-valid parcels, all classes).")

    cp = pd.read_csv(COMMON_POPULATION_CSV)
    if set(cp.loc[cp["in_common"], ID_COL]) != set(meta[ID_COL]):
        fail(f"v2-F3: {TESSERA_PARCEL_SCORES_CSV.name} ID set != in_common set of "
             f"{COMMON_POPULATION_CSV}.")
    log(f"  v2-F3: {TESSERA_PARCEL_SCORES_CSV.name} ID set = common population "
        f"({COMMON_POPULATION_CSV.name}): True")

    meta_orch = meta[meta[CLASS_COL] == ORCHARD_LABEL].reset_index(drop=True)
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()
    log(f"  common orchards: n={len(meta_orch):,} ({int(label.sum())} damaged / "
        f"{len(meta_orch) - int(label.sum())} undamaged).")
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    population.assert_same_districts(
        population.eligible_districts(label, district, MIN_PER_CLASS), common_codes,
        "TESSERA common orchards")
    log(f"  Eligible districts on the common orchards = {COMMON_DISTRICTS_CSV.name} "
        f"({len(common_codes)}): True")

    header("Reproduction gate - TESSERA (tolerance 1e-6)")
    cm = pd.read_csv(COMPARE_MODELS_CSV)
    cm_t = cm[cm["model"] == "TESSERA"].reset_index(drop=True)
    if len(cm_t) == 0:
        fail(f"No TESSERA rows in {COMPARE_MODELS_CSV}.")
    for _, row in cm_t.iterrows():
        score, metric = row["score"], row["metric"]
        col = "d_mahal" if score == "d_mahal" else f"{score}_{metric}"
        if col not in meta_orch.columns:
            fail(f"{col!r} (from COMPARE_models.csv {score}/{metric}) not in "
                 f"{TESSERA_PARCEL_SCORES_CSV}.")
        ref_auc = float(row["auc_stratified"])
        computed, _lo, _hi, nelig, _share = stratified_auc(
            meta_orch[col].to_numpy(), label, district, MIN_PER_CLASS, N_BOOT, SEED)
        log(f"  {col}: computed={computed:.6f}  "
            f"reference(COMPARE_models.csv)={ref_auc:.6f}  n_eligible={nelig}")
        assert abs(computed - ref_auc) < 1e-6, (
            f"TESSERA REPRODUCTION GATE FAILED: {col} stratified AUC {computed} "
            f"!= COMPARE_models.csv {ref_auc}")
        assert nelig == int(row["n_eligible_districts"]), (
            f"TESSERA REPRODUCTION GATE FAILED: {col} n_eligible {nelig} != "
            f"COMPARE_models.csv {int(row['n_eligible_districts'])}")
    log(f"  COMPARE_models.csv: PASSED for all {len(cm_t)} TESSERA rows.")

    tpy = pd.read_csv(T_PSEUDO_YEARS_CSV)
    for _, row in tpy.iterrows():
        y = int(row["year"])
        used = row["score_used"]
        col = "d_raw_cosine" if used == "d_raw" else f"{used}_cosine"
        if col not in meta_orch.columns:
            fail(f"{col!r} (from T_pseudo_years.csv year={y} score_used={used}) "
                 f"not in {TESSERA_PARCEL_SCORES_CSV}.")
        ref_auc = float(row["auc_stratified"])
        computed, _lo, _hi, nelig, _share = stratified_auc(
            meta_orch[col].to_numpy(), label, district, MIN_PER_CLASS, N_BOOT, SEED)
        log(f"  {col} (year {y}): computed={computed:.6f}  "
            f"reference(T_pseudo_years.csv)={ref_auc:.6f}  n_eligible={nelig}")
        assert abs(computed - ref_auc) < 1e-6, (
            f"TESSERA REPRODUCTION GATE FAILED: {col} stratified AUC {computed} "
            f"!= T_pseudo_years.csv {ref_auc}")
        assert nelig == int(row["n_eligible_districts"]), (
            f"TESSERA REPRODUCTION GATE FAILED: {col} n_eligible {nelig} != "
            f"T_pseudo_years.csv {int(row['n_eligible_districts'])}")
    log(f"  T_pseudo_years.csv: PASSED for all {len(tpy)} rows "
        f"(cosine loo_d_Y / d_raw; no euclidean analogue exists in that file).")
    log("\n  TESSERA REPRODUCTION GATE: PASSED.")
    return meta, meta_orch


# =============================================================================
# TESSERA: Part 1 (B15) MAIN rows
# =============================================================================
def part1_tessera(meta_orch: pd.DataFrame):
    header("PART 1 (B15) - TESSERA: MAIN tables")
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    label = meta_orch["label"].to_numpy()
    district = meta_orch[DISTRICT_COL].to_numpy()
    n, n_damaged = len(meta_orch), int(label.sum())

    auc_rows, contrast_rows, verdict_rows = [], [], []
    res_2024 = {}
    for score, metric, col in TESSERA_SCORES_2024:
        arr = meta_orch[col].to_numpy()
        res = agg_eval.stratified_auc_two_stage(arr, label, district, MIN_PER_CLASS, N_BOOT, SEED)
        population.assert_same_districts(res["draws"].elig_codes, common_codes, f"TESSERA {col}")
        res_2024[col] = res
        auc_rows.append(auc_row("TESSERA", score, metric, EVENT_YEAR, "event", n, n_damaged, res))
        log(f"  {col} 2024: auc={res['auc']:.4f}  "
            f"CI_fixed=[{res['ci_low_fixed']:.4f},{res['ci_high_fixed']:.4f}]  "
            f"CI_two_stage=[{res['ci_low_two_stage']:.4f},{res['ci_high_two_stage']:.4f}]")

    for metric in ("cosine", "euclidean"):
        loo_fmt, m_fmt = f"loo_d_{{y}}_{metric}", f"m_d_{{y}}_{metric}"
        for y in BASELINE_YEARS:
            for kind, fmt in (("pseudo", loo_fmt), ("matched_event", m_fmt)):
                arr = meta_orch[fmt.format(y=y)].to_numpy()
                res = agg_eval.stratified_auc_two_stage(arr, label, district, MIN_PER_CLASS, N_BOOT, SEED)
                auc_rows.append(auc_row("TESSERA", fmt.format(y=y), metric, y, kind, n, n_damaged, res))

        # E2 (v2-F1): matched contrast
        cm = agg_eval.contrast_matched(
            {y: meta_orch[m_fmt.format(y=y)].to_numpy() for y in BASELINE_YEARS},
            {y: meta_orch[loo_fmt.format(y=y)].to_numpy() for y in BASELINE_YEARS},
            label, district, BASELINE_YEARS, MIN_PER_CLASS, N_BOOT, SEED, return_reps=True)
        population.assert_same_districts(cm.pop("elig_codes"), common_codes, f"TESSERA contrast_m {metric}")
        e2_reps = {k: cm.pop(k) for k in ("reps_fixed", "reps_two_stage")}
        contrast_rows.append(dict(model="TESSERA", score="d_event_m", metric=metric,
                                  contrast_type="matched (v2-F1, E2)", **cm))
        log(f"  d_event_m_{metric} Contrast_m: {cm['contrast']:.4f}  "
            f"CI_two_stage=[{cm['ci_low_two_stage']:.4f},{cm['ci_high_two_stage']:.4f}]")

        # unmatched v1 contrast (d_raw vs loo_d_Y), descriptive only
        scores_by_year = {y: meta_orch[loo_fmt.format(y=y)].to_numpy() for y in BASELINE_YEARS}
        scores_by_year[EVENT_YEAR] = meta_orch[f"d_raw_{metric}"].to_numpy()
        cres = agg_eval.contrast_vs_pseudo(scores_by_year, label, district, BASELINE_YEARS, EVENT_YEAR,
                                            MIN_PER_CLASS, N_BOOT, SEED)
        contrast_rows.append(dict(model="TESSERA", score="d_raw", metric=metric,
                                  contrast_type="unmatched d_raw (v1, descriptive)", **cres))
        log(f"  d_raw_{metric} contrast (unmatched, descriptive): {cres['contrast']:.4f}  "
            f"CI_two_stage=[{cres['ci_low_two_stage']:.4f},{cres['ci_high_two_stage']:.4f}]")

        verdict_rows.append(decision_rule_row(
            "TESSERA", "d_event_m", metric, f"z_m_{metric}", "existing",
            res_2024[f"d_event_m_{metric}"], cm, res_2024[f"z_m_{metric}"]))

        if metric == "cosine":
            # v2-F10 (amendment A): fd, placebo 2023, D_placebo, excl 2021, label-noise bound
            header("PART 1 (B15) - TESSERA: v2-F10 gap-matched, placebo and baseline-sensitivity contrasts")
            f10_auc, f10_con, noise_rows = controls.f10_evaluate(
                "TESSERA", meta_orch, lambda k: f"{k}_cosine", label, district, common_codes,
                {**cm, **e2_reps}, res_2024["d_event_m_cosine"]["draws"], "cosine",
                MIN_PER_CLASS, N_BOOT, SEED, log=log)

    return auc_rows + f10_auc, contrast_rows + f10_con, verdict_rows, res_2024, noise_rows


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
# D7: TESSERA on exactly the parcels / districts of every Sentinel-2 score
# =============================================================================
def part1_s2_paired(meta: pd.DataFrame) -> None:
    header("PART 1 (B15) - D7: TESSERA d_event_m_cosine on each Sentinel-2 score's population")
    s2 = pd.read_csv(S2_PARCEL_SCORES_CSV)
    names = pd.read_csv(S2_AUC_CSV)["score"].tolist()
    is_orch = ((s2[CLASS_COL] == ORCHARD_LABEL) & s2["in_common"]).to_numpy()
    label_all, okres_all = s2["label"].to_numpy(), s2[DISTRICT_COL].to_numpy()
    tes = meta.set_index(ID_COL)["d_event_m_cosine"].reindex(s2[ID_COL]).to_numpy()
    rows = []
    for name in names:
        evm = s2[f"{name}_eventm"].to_numpy()
        m = is_orch & np.isfinite(evm)
        if not np.isfinite(tes[m]).all():
            fail(f"TESSERA d_event_m_cosine missing on the {name}_eventm population.")
        lab, dist = label_all[m], okres_all[m]
        r_s2 = agg_eval.stratified_auc_two_stage(-evm[m], lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
        r_t = agg_eval.stratified_auc_two_stage(tes[m], lab, dist, MIN_PER_CLASS, N_BOOT, SEED,
                                                draws=r_s2["draws"])
        d = agg_eval.stratified_diff(-evm[m], tes[m], lab, dist, MIN_PER_CLASS, N_BOOT, SEED)
        rows.append(dict(
            s2_score=f"{name}_eventm", n=int(m.sum()), n_damaged=int(lab.sum()),
            n_eligible=r_s2["n_eligible"],
            eligible_districts=";".join(str(c) for c in r_s2["draws"].elig_codes),
            s2_auc=r_s2["auc"], s2_ci_low_two_stage=r_s2["ci_low_two_stage"],
            s2_ci_high_two_stage=r_s2["ci_high_two_stage"],
            tessera_score="d_event_m_cosine", tessera_auc=r_t["auc"],
            tessera_ci_low_two_stage=r_t["ci_low_two_stage"],
            tessera_ci_high_two_stage=r_t["ci_high_two_stage"],
            diff_s2_minus_tessera=d["diff"], diff_ci_low_two_stage=d["ci_low_two_stage"],
            diff_ci_high_two_stage=d["ci_high_two_stage"]))
    P = pd.DataFrame(rows)
    P.to_csv(OUT / "MAIN_s2_paired.csv", index=False)
    log(f"  Saved MAIN_s2_paired.csv ({len(P)} rows)")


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
    log_df(V[["model", "score", "metric", "z_source", "cond1_auc2024_point_gt_0p5",
               "cond1_auc2024_ci_low_gt_0p5", "cond2_contrast_point_gt_0", "cond2_contrast_ci_low_gt_0",
               "cond3_z_auc2024_point_gt_0p5", "cond3_z_auc2024_ci_low_gt_0p5",
               "all_point", "all_ci_low"]])

    width_fixed = A["ci_high_fixed"] - A["ci_low_fixed"]
    width_two_stage = A["ci_high_two_stage"] - A["ci_low_two_stage"]
    ok = (width_fixed > 0) & np.isfinite(width_fixed) & np.isfinite(width_two_stage)
    ratio = width_two_stage[ok] / width_fixed[ok]
    log(f"\n  CI width ratio (two_stage / fixed) over all {int(ok.sum())} TESSERA "
        f"MAIN_auc_two_stage.csv rows with a finite, positive CI_fixed width: "
        f"median={ratio.median():.4f}  mean={ratio.mean():.4f}  "
        f"min={ratio.min():.4f}  max={ratio.max():.4f}")


# =============================================================================
# PART 2 (A2) - frost test by stability group (TESSERA, cosine primary)
# =============================================================================
def part2_a2_tessera(meta: pd.DataFrame, dates_full: pd.DataFrame):
    header("PART 2 (A2) - TESSERA: frost test by stability group "
           "(t02-valid orchards; primary = d_raw_cosine / z_parcel_cosine)")
    orch_groups = dates_full.loc[dates_full[CLASS_COL] == ORCHARD_LABEL,
                                  [ID_COL, "culture_change", "stable_full"]]
    orch = meta[meta[CLASS_COL] == ORCHARD_LABEL].merge(orch_groups, on=ID_COL, how="left")
    if orch["culture_change"].isna().any():
        fail("Some t02-valid orchards have no Part 0 group assignment "
             "(ID_DPB missing from lpis_dates.csv / national gpkg).")
    log(f"  t02-valid orchards: n={len(orch):,}; "
        f"culture_change={int(orch['culture_change'].sum())}; "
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
            set_name, "TESSERA", df, "d_event_m_cosine", "z_m_cosine", "loo_d_{y}_cosine",
            BASELINE_YEARS, EVENT_YEAR, MIN_PER_CLASS, N_BOOT, SEED,
            label_col="label", district_col=DISTRICT_COL, metric="cosine", log=log,
            matched_col_fmt="m_d_{y}_cosine")   # v2-F1
        all_rows.extend(rows)
        if set_name == "all":
            ref_primary, ref_z = res_primary, res_z
    return all_rows, ref_primary, ref_z


def check_a2_reproduces_part1(ref_primary, ref_z, part1_res_2024) -> None:
    header("PART 2 (A2) - consistency check: subset 'all' must reproduce Part 1")
    assert abs(ref_primary["auc"] - part1_res_2024["d_event_m_cosine"]["auc"]) < 1e-9, (
        "A2 'all' d_event_m_cosine AUC does not reproduce Part 1.")
    assert abs(ref_z["auc"] - part1_res_2024["z_m_cosine"]["auc"]) < 1e-9, (
        "A2 'all' z_m_cosine AUC does not reproduce Part 1.")
    log("  CONFIRMED: A2 subset 'all' reproduces Part 1's TESSERA "
        "d_event_m_cosine / z_m_cosine point estimates exactly.")


def write_a2_table(rows: list[dict]) -> None:
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "A2_stability.csv", index=False)
    log(f"\n  Saved A2_stability.csv ({len(df)} rows)")
    log_df(df[df["kind"] == "summary"][
        ["parcel_set", "model", "score", "n", "n_damaged", "auc", "ci_low_two_stage",
         "ci_high_two_stage", "contrast", "all_point", "all_ci_low"]])


# =============================================================================
# PART 3 (A1) - positive control (TESSERA, all classes, cosine)
# =============================================================================
def part3_a1_tessera(meta: pd.DataFrame, dates_full: pd.DataFrame):
    header("PART 3 (A1) - TESSERA: positive control on known land-use change")
    log("Caveat (logged before computing anything in this Part, per spec): KULTURAOD "
        "may also change through purely administrative recoding (e.g. a parcel's crop "
        "code is corrected in the registry without any physical change on the ground). "
        "Positives are therefore a NOISY proxy for physical land-use change, which "
        "biases the AUC toward 0.5 (an imperfect positive label set can only weaken, "
        "never artificially inflate, an otherwise-real discrimination signal).")
    log("  TESSERA scores exist only for t02-valid parcels "
        f"(n={len(meta):,}); national parcels excluded by t02 get NaN scores "
        "and are dropped from the A1 pool (logged per split below).")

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
    score_fn_parcel = controls.a1_score_fn_parcel_mean(
        meta_idx, "loo_d_{y}_cosine", "d_raw_cosine", EVENT_YEAR)

    rows_primary = []
    for name, pos in pos_sets.items():
        header(f"PART 3 (A1) item 1 - parcel-mean cosine distance, change years {name}")
        rows = controls.a1_overall_and_by_class(
            "TESSERA", "parcel_mean_cosine", pos, negatives, score_fn_parcel,
            A1_LEVELS_FULL, A1_LEVELS_BY_CLASS, A1_MIN_PER_STRATUM, A1_MIN_ELIGIBLE_STRATA,
            N_BOOT, SEED, class_col=CLASS_COL, log=log)
        rows_primary += [dict(r, change_years=name) for r in rows]

    header(f"PART 3 (A1) item 2 - event-time profile (secondary; {primary_name})")
    rows_profile = controls.a1_event_time_profile(
        "TESSERA", pos_sets[primary_name], negatives, score_fn_parcel, A1_K_RANGE,
        A1_LEVELS_FULL, A1_MIN_PER_STRATUM, A1_MIN_ELIGIBLE_STRATA, N_BOOT, SEED, log=log)
    rows_profile = [dict(r, change_years=primary_name) for r in rows_profile]

    header(f"PART 3 (A1) item 3 - pixel-level secondary (pmean_V0; {primary_name})")
    pmean_wide = controls.build_pmean_v0_wide(
        TESSERA_PIXEL_PARQUET, YEARS, id_col=ID_COL,
        exclude_ids_mask_col="excluded_t02", log=log)
    score_fn_pixel = controls.a1_score_fn_pixel(pmean_wide)
    rows_pixel = controls.a1_overall_and_by_class(
        "TESSERA", "pmean_V0", pos_sets[primary_name], negatives, score_fn_pixel,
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


def load_aef_profile_if_present() -> pd.DataFrame | None:
    p = AEF_13_DIR / "A1_event_time_profile.csv"
    if not p.exists():
        log(f"  {p} not found -- writing TESSERA-only A1_profile.png "
            "(re-run t05 after 13 to combine both models in one panel).")
        return None
    df = pd.read_csv(p)
    aef = df[df["model"] == "AEF"].copy()
    log(f"  Loaded {p.name}: {len(aef)} AEF event-time-profile row(s) "
        "(combined AEF+TESSERA panel).")
    return aef if len(aef) else None


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    header(f"t05_controls_ci.py run started {dt.datetime.now().isoformat(timespec='seconds')}")
    t_start = time.time()

    step0_decision_rules()
    dates_full = part0_lpis_dates()

    step1_unit_checks()

    meta, meta_orch = load_tessera()
    auc_rows, contrast_rows, verdict_rows, part1_res_2024, noise_rows = part1_tessera(meta_orch)
    write_main_tables(auc_rows, contrast_rows, verdict_rows)
    pd.DataFrame(noise_rows).to_csv(OUT / "MAIN_label_noise_bound.csv", index=False)   # v2-F10d
    log(f"  Saved MAIN_label_noise_bound.csv ({len(noise_rows)} rows)")
    part1_s2_paired(meta)

    a2_rows, ref_primary, ref_z = part2_a2_tessera(meta, dates_full)
    check_a2_reproduces_part1(ref_primary, ref_z, part1_res_2024)
    write_a2_table(a2_rows)

    a1_rows, profile_rows = part3_a1_tessera(meta, dates_full)
    profile_df = write_a1_tables(a1_rows, profile_rows)

    header("PART 3 (A1) - event-time profile figure")
    profile_by_model = {"TESSERA": profile_df[profile_df["model"] == "TESSERA"]}
    aef_prof = load_aef_profile_if_present()
    if aef_prof is not None:
        profile_by_model = {"AEF": aef_prof, **profile_by_model}
    make_a1_profile_figure(profile_by_model, FIG / "A1_profile.png")

    header("DONE")
    log(f"Runtime: {time.time() - t_start:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
