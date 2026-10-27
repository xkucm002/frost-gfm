#!/usr/bin/env python
"""
16_posthoc_calibration.py

POST HOC calibration of the per-year tables (user review, 2026-10-27;
docs/prompts/05b_posthoc_calibration.md). NOT part of
docs/audit/v2_analysis_plan.md: these numbers never replace a planned
estimate and are reported separately. Every output row carries
post_hoc = "post hoc"; every log line starts with "[post hoc]".

For AEF and TESSERA (parcel-mean cosine), on the planned populations:
  P1  positive-control event-time increment (A1, primary change years
      2020-2024, overall and by class):
        Inc = AUC(k = 0) - mean_{k in {-2, -1, +1, +2}} AUC(k),
      all five AUCs on ONE shared set of two-stage cluster-bootstrap draws
      (union of the five pools' eligible rows; B = 2,000, seed 42); 95 %
      percentile CI. Pools, stratification levels and eligible strata as
      13 / t05 (controls.a1_event_time_profile; by class with
      A1_LEVELS_BY_CLASS as controls.a1_overall_and_by_class).
  P2  temporal trend of the label-change association (common orchards,
      common eligible districts, E1's two-stage draws):
        a) OLS line over AUC(fd_Y), Y = 2020..2023; Dev_fd = AUC(fd_2024) - (a + b*2024);
        b) OLS line over AUC(p_Y), Y = 2019..2023;  Dev_p = AUC(d_event_m) - (a + b*2024);
      point estimates fit on the point AUCs; slope b and Dev with 95 %
      percentile CIs over the replicates.
Numerics: src/common/posthoc_calibration.py.

Gates (stop on failure):
  P1  overall point AUCs, level, strata and n_pos / n_neg per k = 13 / t05
      A1_event_time_profile.csv; by-class k = 0 = A1_positive_control.csv
      (by_class, primary); the k = 0 overall pool alone reproduces the
      A1_positive_control.csv two-stage CI (validates the shared-draw code).
  P2  E1's draws give eligible districts = common_eligible_districts.csv; every
      per-year point AUC and two-stage CI = MAIN_auc_two_stage.csv.

Reads only run outputs (no EE, no network):
  results/04_validate_szif/parcel_scores.csv, data/processed/common_population.csv,
  data/processed/common_eligible_districts.csv, data/processed/lpis_dates.csv,
  data/processed/lpis_filtered_national.gpkg (class / district for lpis_dates),
  results/tessera/t02_validate/tessera_parcel_scores.csv,
  results/13_controls_ci/{MAIN_auc_two_stage,A1_event_time_profile,A1_positive_control}.csv,
  results/tessera/t05_controls_ci/{same}.csv.
Writes results/16_posthoc_calibration/: P1_event_time_aucs.csv,
P1_increment.csv, P1_replicates.csv, P2_year_aucs.csv, P2_trend.csv,
P2_replicates.csv, run_log.txt.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, str(Path(__file__).resolve().parent))  # src/ for common.*

from config import ALL_YEARS, PROCESSED_DIR, RESULTS_DIR  # noqa: E402
from common import agg_eval  # noqa: E402
from common import controls  # noqa: E402
from common import population  # noqa: E402
from common import posthoc_calibration as pc  # noqa: E402

# =============================================================================
# CONFIG (values as in 13_controls_ci.py / t05_controls_ci.py; not imported,
# because pipeline scripts are never imported)
# =============================================================================
YEARS = list(ALL_YEARS)
BASELINE_YEARS = YEARS[:-1]           # [2019..2023]
EVENT_YEAR = YEARS[-1]                # 2024
FD_YEARS = list(range(2020, 2025))    # F10a: fd_2020..fd_2024
N_BOOT = 2000                         # 13_controls_ci.py:106
SEED = 42                             # 13_controls_ci.py:107
MIN_PER_CLASS = 20                    # 13_controls_ci.py MIN_PER_CLASS
A1_MIN_PER_STRATUM = 10               # 13_controls_ci.py:110
A1_MIN_ELIGIBLE_STRATA = 5            # 13_controls_ci.py:111
A1_LEVELS_FULL = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]   # 13:112
A1_LEVELS_BY_CLASS = [("Y", "OKRES_KOD"), ("Y",)]                                  # 13:113
A1_K_RANGE = [-2, -1, 0, 1, 2]        # 13_controls_ci.py:114
A1_PRIMARY_NAME = "2020-2024 (primary, D6)"
A1_PRIMARY_YEARS = (2020, 2024)       # 13_controls_ci.py:119 (D6)
GATE_TOL = 1e-12

ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
DISTRICT_COL = "OKRES_KOD"
ORCHARD = "ovocný sad"
POST_HOC = pc.POST_HOC

PARCEL_SCORES_CSV = RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
TESSERA_SCORES_CSV = RESULTS_DIR / "tessera" / "t02_validate" / "tessera_parcel_scores.csv"
COMMON_POPULATION_CSV = PROCESSED_DIR / "common_population.csv"
COMMON_DISTRICTS_CSV = PROCESSED_DIR / "common_eligible_districts.csv"
LPIS_DATES_CSV = PROCESSED_DIR / "lpis_dates.csv"
LPIS_GPKG = PROCESSED_DIR / "lpis_filtered_national.gpkg"
REF_DIRS = {"AEF": RESULTS_DIR / "13_controls_ci", "TESSERA": RESULTS_DIR / "tessera" / "t05_controls_ci"}

# column names per model (score tables) and the score names in MAIN_auc_two_stage.csv
COLS = {
    "AEF": dict(e1="d_event_m", p="loo_d_{y}", fd="fd_{y}", a1_loo="loo_d_{y}", a1_event="d_raw",
                ref_e1="d_event_m"),
    "TESSERA": dict(e1="d_event_m_cosine", p="loo_d_{y}_cosine", fd="fd_{y}_cosine",
                    a1_loo="loo_d_{y}_cosine", a1_event="d_raw_cosine", ref_e1="d_event_m"),
}

OUT = RESULTS_DIR / "16_posthoc_calibration"

# =============================================================================
# Logging -- opened inside main() ONLY.
# =============================================================================
_LOG = None


def log(*args) -> None:
    msg = " ".join(str(a) for a in args)
    lines = [f"[{POST_HOC}] {ln}" for ln in msg.split("\n")]
    out = "\n".join(lines)
    print(out, flush=True)
    if _LOG is not None:
        _LOG.write(out + "\n")
        _LOG.flush()


def fail(msg: str) -> None:
    log(f"FATAL: {msg}")
    raise SystemExit(1)


def read_ref(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, float_precision="round_trip")


def gate(what: str, got: float, want: float) -> None:
    delta = abs(got - want)
    log(f"  gate {what}: recomputed {got!r} vs pipeline {want!r} (|diff| {delta:.3e})")
    if not delta <= GATE_TOL:
        fail(f"{what}: |diff| {delta} > {GATE_TOL}.")


# =============================================================================
# Loading (as 15_district_influence.py / 13 / t05)
# =============================================================================
def load_scores(model: str) -> pd.DataFrame:
    """Common population, all classes, of the model's score table, in 13 / t05 row order."""
    cp = pd.read_csv(COMMON_POPULATION_CSV)
    common_ids = set(cp.loc[cp["in_common"], ID_COL])
    if model == "AEF":
        meta = pd.read_csv(PARCEL_SCORES_CSV)
        if set(meta.loc[meta["in_common"], ID_COL]) != common_ids:
            fail(f"{PARCEL_SCORES_CSV.name} in_common set != {COMMON_POPULATION_CSV.name}.")
        meta = meta[meta["in_common"]].reset_index(drop=True)
    else:
        meta = pd.read_csv(TESSERA_SCORES_CSV)
        if set(meta[ID_COL]) != common_ids:
            fail(f"{TESSERA_SCORES_CSV.name} ID set != {COMMON_POPULATION_CSV.name} in_common set.")
    if not meta[ID_COL].is_unique:
        fail(f"{model}: {ID_COL} not unique.")
    log(f"  {model}: common population {len(meta):,} parcels")
    return meta


# =============================================================================
# P1 - event-time increment
# =============================================================================
def build_k_pool(positives: pd.DataFrame, negatives: pd.DataFrame, k: int, score_fn, levels) -> tuple:
    """One A1 event-time pool exactly as controls.a1_event_time_profile (k shift,
    pool, NaN drop, stratification level). Returns (pool, sel) or (None, None)."""
    pk = positives.copy()
    pk["year_k"] = pk["change_year"] + k
    pk = pk[pk["year_k"].between(2019, 2024)].reset_index(drop=True)
    if len(pk) == 0 or len(negatives) == 0:
        return None, None
    pool = controls.build_a1_pool(pk, negatives, "year_k", score_fn)
    pool = pool.dropna(subset=["score"]).reset_index(drop=True)
    sel = controls.select_stratification_level(pool, "label", levels, A1_MIN_PER_STRATUM,
                                               A1_MIN_ELIGIBLE_STRATA, N_BOOT, SEED, log=lambda *a: None)
    return pool, sel


def as_pool(pool: pd.DataFrame, sel: dict) -> dict:
    return dict(score=pool["score"].to_numpy(), label=pool["label"].to_numpy(), stratum=sel["stratum_codes"],
                district=pool[DISTRICT_COL].to_numpy(), parcel=pool[ID_COL].to_numpy(),
                strata_within_district=DISTRICT_COL in sel["level_cols"])


def p1_model(model: str, meta: pd.DataFrame, dates_full: pd.DataFrame) -> tuple[list, list, list]:
    c = COLS[model]
    d = REF_DIRS[model]
    prof = read_ref(d / "A1_event_time_profile.csv")
    prof = prof[(prof["model"] == model) & (prof["change_years"] == A1_PRIMARY_NAME)].set_index("k")
    a1 = read_ref(d / "A1_positive_control.csv")
    a1 = a1[(a1["model"] == model) & (a1["score_source"] == "parcel_mean_cosine")
            & (a1["change_years"] == A1_PRIMARY_NAME)]

    dates = dates_full[dates_full[ID_COL].isin(set(meta[ID_COL]))].reset_index(drop=True)
    positives = dates.loc[dates["culture_change"] & dates["change_year"].notna(),
                          [ID_COL, DISTRICT_COL, CLASS_COL, "change_year"]].copy()
    positives["change_year"] = positives["change_year"].astype(int)
    positives = positives[positives["change_year"].between(*A1_PRIMARY_YEARS)].reset_index(drop=True)
    negatives = dates.loc[dates["stable_full"], [ID_COL, DISTRICT_COL, CLASS_COL]].copy()
    score_fn = controls.a1_score_fn_parcel_mean(meta.set_index(ID_COL), c["a1_loo"], c["a1_event"], EVENT_YEAR)
    log(f"  {model} A1 primary: positives {len(positives):,}, negatives {len(negatives):,}")

    classes = sorted(set(positives[CLASS_COL].unique()) | set(negatives[CLASS_COL].unique()))
    splits = [("overall", "all", positives, negatives, A1_LEVELS_FULL)]
    splits += [("by_class", cls, positives[positives[CLASS_COL] == cls], negatives[negatives[CLASS_COL] == cls],
                A1_LEVELS_BY_CLASS) for cls in classes]

    auc_rows, inc_rows, rep_rows = [], [], []
    for split_type, split_value, pos, neg, levels in splits:
        tag = f"{model} {split_type}={split_value}"
        pools, sels = {}, {}
        for k in A1_K_RANGE:
            pool, sel = build_k_pool(pos, neg, k, score_fn, levels)
            if pool is None:
                fail(f"{tag} k={k}: empty pool (Inc undefined).")
            if sel["n_eligible"] < A1_MIN_ELIGIBLE_STRATA:
                log(f"  WARNING {tag} k={k}: coarsest level {sel['level_name']} has only "
                    f"{sel['n_eligible']} eligible strata (as 13 / t05: used anyway).")
            pools[k], sels[k] = pool, sel

        if split_type == "overall":
            # validation of the shared-draw code on real data: the k = 0 pool alone
            # must reproduce the pipeline's A1 primary two-stage CI exactly
            ref = a1[a1["split_type"] == "overall"]
            (alone,), _u = pc.shared_cluster_reps([as_pool(pools[0], sels[0])], A1_MIN_PER_STRATUM, N_BOOT, SEED)
            lo, hi, _n = pc.ci(alone["reps_two_stage"])
            gate(f"{tag} k=0 alone CI_two_stage low", lo, float(ref["ci_low_two_stage"].iloc[0]))
            gate(f"{tag} k=0 alone CI_two_stage high", hi, float(ref["ci_high_two_stage"].iloc[0]))

        res, universe = pc.shared_cluster_reps([as_pool(pools[k], sels[k]) for k in A1_K_RANGE],
                                               A1_MIN_PER_STRATUM, N_BOOT, SEED)
        log(f"  {tag}: shared draws on the union of eligible rows: {universe}")
        by_k = dict(zip(A1_K_RANGE, res))
        for k in A1_K_RANGE:
            r, sel, pool = by_k[k], sels[k], pools[k]
            n_pos, n_neg = int((pool["label"] == 1).sum()), int((pool["label"] == 0).sum())
            if split_type == "overall":
                ref_auc, ref_src = float(prof.loc[k, "auc"]), "A1_event_time_profile.csv"
                if (prof.loc[k, "level_used"], int(prof.loc[k, "n_eligible_strata"]), int(prof.loc[k, "n_pos"]),
                        int(prof.loc[k, "n_neg"])) != (sel["level_name"], sel["n_eligible"], n_pos, n_neg):
                    fail(f"{tag} k={k}: level/strata/n_pos/n_neg differ from A1_event_time_profile.csv.")
            elif k == 0:
                ref_row = a1[(a1["split_type"] == "by_class") & (a1["split_value"] == split_value)]
                if len(ref_row) != 1:
                    fail(f"{tag}: expected 1 A1_positive_control.csv row, found {len(ref_row)}.")
                ref_auc, ref_src = float(ref_row["auc"].iloc[0]), "A1_positive_control.csv"
                if (ref_row["level_used"].iloc[0], int(ref_row["n_eligible_strata"].iloc[0])) != \
                        (sel["level_name"], sel["n_eligible"]):
                    fail(f"{tag} k=0: level/strata differ from A1_positive_control.csv.")
            else:
                ref_auc, ref_src = np.nan, "none (not computed by the pipeline)"
            if np.isfinite(ref_auc):
                gate(f"{tag} k={k} AUC", r["auc"], ref_auc)
            lo, hi, n_ok = pc.ci(r["reps_two_stage"])
            auc_rows.append(dict(post_hoc=POST_HOC, model=model, split_type=split_type, split_value=split_value,
                                 k=k, level_used=sel["level_name"], n_eligible_strata=sel["n_eligible"],
                                 n_pos=n_pos, n_neg=n_neg, auc=r["auc"], ci_low_shared=lo, ci_high_shared=hi,
                                 n_valid_reps=n_ok, pipeline_auc=ref_auc, pipeline_source=ref_src))
        point = pc.increment({k: by_k[k]["auc"] for k in A1_K_RANGE})
        reps = pc.increment({k: by_k[k]["reps_two_stage"] for k in A1_K_RANGE})
        n_nan = int((~np.isfinite(reps)).sum())
        lo, hi, n_ok = pc.ci(reps)
        inc_rows.append(dict(post_hoc=POST_HOC, model=model, split_type=split_type, split_value=split_value,
                             inc=point, ci_low=lo, ci_high=hi, n_valid_reps=n_ok, n_nan_reps=n_nan,
                             auc_k0=by_k[0]["auc"],
                             mean_auc_k_other=float(np.mean([by_k[k]["auc"] for k in A1_K_RANGE if k != 0])),
                             n_districts_union=universe["n_districts"], n_boot=N_BOOT, seed=SEED))
        log(f"  {tag}: Inc {point!r} CI [{lo!r}, {hi!r}] ({n_ok} finite replicates, {n_nan} NaN)")
        for k in A1_K_RANGE:
            rep_rows.append(pd.DataFrame(dict(model=model, split_type=split_type, split_value=split_value,
                                              k=str(k), rep=np.arange(N_BOOT), auc=by_k[k]["reps_two_stage"])))
        rep_rows.append(pd.DataFrame(dict(model=model, split_type=split_type, split_value=split_value,
                                          k="Inc", rep=np.arange(N_BOOT), auc=reps)))
    return auc_rows, inc_rows, rep_rows


# =============================================================================
# P2 - temporal trend of the label-change association
# =============================================================================
def p2_model(model: str, meta: pd.DataFrame) -> tuple[list, list, list]:
    c = COLS[model]
    orch = meta[meta[CLASS_COL] == ORCHARD].reset_index(drop=True)
    label = orch["label"].to_numpy()
    district = orch[DISTRICT_COL].to_numpy()
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    draws = agg_eval.make_two_stage_draws(label, district, MIN_PER_CLASS, N_BOOT, SEED)
    population.assert_same_districts(draws.elig_codes, common_codes, f"{model} P2 draws")
    log(f"  {model}: common orchards n={len(orch):,} ({int(label.sum())} claimed); E1 draws on "
        f"{len(draws.elig_codes)} eligible districts = {COMMON_DISTRICTS_CSV.name}")

    main = read_ref(REF_DIRS[model] / "MAIN_auc_two_stage.csv")
    main = main[(main["model"] == model) & (main["metric"] == "cosine")]

    def one(col: str, ref_score: str, year: int, kind: str) -> tuple[float, np.ndarray, dict]:
        arr = orch[col].to_numpy()
        if not np.isfinite(arr).all():
            fail(f"{model}: non-finite {col} among common orchards.")
        point, reps = pc.year_reps(arr, draws)
        ref = main[(main["score"] == ref_score) & (main["year"] == year) & (main["kind"] == kind)]
        if len(ref) != 1:
            fail(f"{model} {ref_score} {year} {kind}: expected 1 MAIN row, found {len(ref)}.")
        lo, hi, _n = pc.ci(reps)
        gate(f"{model} {ref_score} ({year}) AUC", point, float(ref["auc"].iloc[0]))
        gate(f"{model} {ref_score} ({year}) CI_two_stage low", lo, float(ref["ci_low_two_stage"].iloc[0]))
        gate(f"{model} {ref_score} ({year}) CI_two_stage high", hi, float(ref["ci_high_two_stage"].iloc[0]))
        row = dict(post_hoc=POST_HOC, model=model, score=col, year=year, kind=kind, auc=point,
                   ci_low_two_stage=lo, ci_high_two_stage=hi, pipeline_auc=float(ref["auc"].iloc[0]))
        return point, reps, row

    series = {
        "fd (a)": dict(fit=[(c["fd"].format(y=y), y, "fd_pseudo (F10a)") for y in FD_YEARS[:-1]],
                       event=(c["fd"].format(y=EVENT_YEAR), EVENT_YEAR, "fd_event (F10a)")),
        "pseudo (b)": dict(fit=[(c["p"].format(y=y), y, "pseudo") for y in BASELINE_YEARS],
                           event=(c["e1"], EVENT_YEAR, "event")),
    }
    year_rows, trend_rows, rep_rows = [], [], []
    for name, s in series.items():
        pts, reps = [], []
        for col, y, kind in s["fit"]:
            pt, rp, row = one(col, col, y, kind)
            pts.append(pt)
            reps.append(rp)
            year_rows.append(dict(row, series=name, role="fit"))
        ecol, ey, ekind = s["event"]
        ept, erp, row = one(ecol, c["ref_e1"] if ekind == "event" else ecol, ey, ekind)
        year_rows.append(dict(row, series=name, role="event"))
        years = [y for _c, y, _k in s["fit"]]
        tp = pc.trend_deviation(years, np.array(pts), ept, EVENT_YEAR)
        tr = pc.trend_deviation(years, np.column_stack(reps), erp, EVENT_YEAR)
        b_lo, b_hi, _n = pc.ci(tr["b"])
        d_lo, d_hi, n_ok = pc.ci(tr["dev"])
        trend_rows.append(dict(post_hoc=POST_HOC, model=model, series=name, fit_years=f"{years[0]}-{years[-1]}",
                               event_score=ecol, a=float(tp["a"]), b=float(tp["b"]), b_ci_low=b_lo, b_ci_high=b_hi,
                               pred_2024=float(tp["pred"]), auc_event=ept, dev=float(tp["dev"]),
                               dev_ci_low=d_lo, dev_ci_high=d_hi, n_valid_reps=n_ok, n_boot=N_BOOT, seed=SEED))
        log(f"  {model} {name}: b {float(tp['b'])!r} CI [{b_lo!r}, {b_hi!r}]; Dev {float(tp['dev'])!r} "
            f"CI [{d_lo!r}, {d_hi!r}]")
        rep_rows.append(pd.DataFrame(dict(model=model, series=name, rep=np.arange(N_BOOT), b=tr["b"],
                                          pred_2024=tr["pred"], auc_event=erp, dev=tr["dev"])))
    return year_rows, trend_rows, rep_rows


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG
    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")
    t0 = time.time()
    log("=" * 78)
    log(f"16_posthoc_calibration.py run started {dt.datetime.now().isoformat(timespec='seconds')}")
    log("POST HOC: not part of the v2 analysis plan; reported separately, never replaces a planned "
        f"estimate. B = {N_BOOT}, seed {SEED}.")
    log("=" * 78)

    dates_full = controls.load_lpis_dates_csv(LPIS_DATES_CSV, LPIS_GPKG, log=lambda *a: None)
    log(f"  Loaded {LPIS_DATES_CSV.name} with stability groups: {len(dates_full):,} parcels")

    p1_auc, p1_inc, p1_rep, p2_year, p2_trend, p2_rep = [], [], [], [], [], []
    for model in ("AEF", "TESSERA"):
        log(f"\n--- {model}: P1 event-time increment ---")
        meta = load_scores(model)
        a, i, r = p1_model(model, meta, dates_full)
        p1_auc += a
        p1_inc += i
        p1_rep += r
        log(f"\n--- {model}: P2 temporal trend ---")
        y, t, r = p2_model(model, meta)
        p2_year += y
        p2_trend += t
        p2_rep += r

    pd.DataFrame(p1_auc).to_csv(OUT / "P1_event_time_aucs.csv", index=False)
    pd.DataFrame(p1_inc).to_csv(OUT / "P1_increment.csv", index=False)
    pd.concat(p1_rep).assign(post_hoc=POST_HOC).to_csv(OUT / "P1_replicates.csv", index=False)
    pd.DataFrame(p2_year).to_csv(OUT / "P2_year_aucs.csv", index=False)
    pd.DataFrame(p2_trend).to_csv(OUT / "P2_trend.csv", index=False)
    pd.concat(p2_rep).assign(post_hoc=POST_HOC).to_csv(OUT / "P2_replicates.csv", index=False)
    log(f"\nSaved P1_event_time_aucs.csv ({len(p1_auc)} rows), P1_increment.csv ({len(p1_inc)}), "
        f"P1_replicates.csv, P2_year_aucs.csv ({len(p2_year)}), P2_trend.csv ({len(p2_trend)}), "
        f"P2_replicates.csv to {OUT}")
    log(f"Runtime: {time.time() - t0:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
