#!/usr/bin/env python
"""
15_district_influence.py

POST HOC district-influence diagnostics (user decision D22, 2026-10-27).
NOT part of docs/audit/v2_analysis_plan.md: these numbers never replace a
planned estimate and are reported separately. Every output row carries
post_hoc = "post hoc"; every log line starts with "[post hoc]".

For AEF and TESSERA (cosine), on the planned populations:
  a) district weight shares w_k / sum w (w_k = n1_k * n0_k) for E1 (the same
     weights as E2 and Contrast_fd: one population, one eligible-district set)
     and for the A1 primary analysis (stratum weights n1_s * n0_s summed per
     OKRES_KOD);
  b) leave-one-district-out (LODO) point estimates of E1, E2, Contrast_fd and
     the A1 primary AUC: min, max, and the district whose removal moves each
     estimate most;
  c) E1, E2, Contrast_fd and A1 with equal district weights (point estimates).
Numerics: src/common/district_influence.py. No bootstrap.

Reads only run outputs (no EE, no network):
  results/04_validate_szif/parcel_scores.csv, data/processed/common_population.csv,
  data/processed/common_eligible_districts.csv, data/processed/lpis_dates.csv,
  data/processed/lpis_filtered_national.gpkg (class / district for lpis_dates),
  results/tessera/t02_validate/tessera_parcel_scores.csv,
  results/13_controls_ci/{MAIN_auc_two_stage,MAIN_contrast,A1_positive_control}.csv,
  results/tessera/t05_controls_ci/{same}.csv (reproduction gate of the full estimates).
Writes results/15_district_influence/: district_weights.csv, lodo.csv,
lodo_summary.csv, equal_weights.csv, run_log.txt.

District names: no district-name attribute exists in the gpkg or the LPIS
shapefile (fields OKRES_KOD only), so district_name is empty and the code is used.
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
from common import controls  # noqa: E402
from common import district_influence as di  # noqa: E402
from common import population  # noqa: E402

# =============================================================================
# CONFIG (values as in 13_controls_ci.py / t05_controls_ci.py; not imported,
# because pipeline scripts are never imported)
# =============================================================================
YEARS = list(ALL_YEARS)
BASELINE_YEARS = YEARS[:-1]           # [2019..2023]
EVENT_YEAR = YEARS[-1]                # 2024
FD_YEARS = list(range(2020, 2025))    # F10a: fd_2020..fd_2024
MIN_PER_CLASS = 20                    # 13_controls_ci.py MIN_PER_CLASS
A1_MIN_PER_STRATUM = 10               # 13_controls_ci.py:110
A1_MIN_ELIGIBLE_STRATA = 5            # 13_controls_ci.py:111
A1_LEVELS_FULL = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]   # 13:112
A1_PRIMARY_NAME = "2020-2024 (primary, D6)"
A1_PRIMARY_YEARS = (2020, 2024)       # 13_controls_ci.py:119 (D6)
GATE_TOL = 1e-12

ID_COL = "ID_DPB"
CLASS_COL = "KULTURANAZ"
DISTRICT_COL = "OKRES_KOD"
ORCHARD = "ovocný sad"
POST_HOC = di.POST_HOC

PARCEL_SCORES_CSV = RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv"
TESSERA_SCORES_CSV = RESULTS_DIR / "tessera" / "t02_validate" / "tessera_parcel_scores.csv"
COMMON_POPULATION_CSV = PROCESSED_DIR / "common_population.csv"
COMMON_DISTRICTS_CSV = PROCESSED_DIR / "common_eligible_districts.csv"
LPIS_DATES_CSV = PROCESSED_DIR / "lpis_dates.csv"
LPIS_GPKG = PROCESSED_DIR / "lpis_filtered_national.gpkg"
REF_DIRS = {"AEF": RESULTS_DIR / "13_controls_ci", "TESSERA": RESULTS_DIR / "tessera" / "t05_controls_ci"}

# column names per model: (E1 score, m_Y fmt, p_Y fmt, fd fmt, A1 loo fmt, A1 event col,
# MAIN_auc score, MAIN_contrast fd score)
COLS = {
    "AEF": dict(e1="d_event_m", m="m_d_{y}", p="loo_d_{y}", fd="fd_{y}",
                a1_loo="loo_d_{y}", a1_event="d_raw", ref_e1="d_event_m", ref_fd="fd_2024"),
    "TESSERA": dict(e1="d_event_m_cosine", m="m_d_{y}_cosine", p="loo_d_{y}_cosine", fd="fd_{y}_cosine",
                    a1_loo="loo_d_{y}_cosine", a1_event="d_raw_cosine", ref_e1="d_event_m",
                    ref_fd="fd_2024_cosine"),
}

OUT = RESULTS_DIR / "15_district_influence"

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


# =============================================================================
# Loading
# =============================================================================
def load_scores(model: str) -> pd.DataFrame:
    """Common population, all classes, of the model's score table (as 13 / t05)."""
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


def reference_values(model: str) -> dict:
    """Planned point estimates written by 13 / t05 (for the reproduction gate)."""
    d = REF_DIRS[model]
    c = COLS[model]
    auc = pd.read_csv(d / "MAIN_auc_two_stage.csv", float_precision="round_trip")
    con = pd.read_csv(d / "MAIN_contrast.csv", float_precision="round_trip")
    a1 = pd.read_csv(d / "A1_positive_control.csv", float_precision="round_trip")
    e1 = auc[(auc["model"] == model) & (auc["score"] == c["ref_e1"]) & (auc["metric"] == "cosine")
             & (auc["kind"] == "event") & (auc["year"] == EVENT_YEAR)]
    e2 = con[(con["model"] == model) & (con["score"] == "d_event_m") & (con["metric"] == "cosine")
             & (con["contrast_type"] == "matched (v2-F1, E2)")]
    fd = con[(con["model"] == model) & (con["score"] == c["ref_fd"]) & (con["contrast_type"] == "fd (F10a)")]
    a = a1[(a1["model"] == model) & (a1["score_source"] == "parcel_mean_cosine")
           & (a1["split_type"] == "overall") & (a1["change_years"] == A1_PRIMARY_NAME)]
    for name, t in (("E1", e1), ("E2", e2), ("Contrast_fd", fd), ("A1", a)):
        if len(t) != 1:
            fail(f"{model} {name}: expected 1 reference row, found {len(t)}.")
    return {"E1": float(e1["auc"].iloc[0]), "E2": float(e2["contrast"].iloc[0]),
            "Contrast_fd": float(fd["contrast"].iloc[0]), "A1": float(a["auc"].iloc[0]),
            "A1_level": a["level_used"].iloc[0], "A1_n_strata": int(a["n_eligible_strata"].iloc[0])}


# =============================================================================
# Per-model tables
# =============================================================================
def frost_tables(model: str, meta: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """District term tables for E1, E2 and Contrast_fd on the common orchards."""
    c = COLS[model]
    orch = meta[meta[CLASS_COL] == ORCHARD].reset_index(drop=True)
    label = orch["label"].to_numpy()
    district = orch[DISTRICT_COL].to_numpy()
    common_codes = pd.read_csv(COMMON_DISTRICTS_CSV)["OKRES_KOD"].to_numpy()
    population.assert_same_districts(population.eligible_districts(label, district, MIN_PER_CLASS),
                                     common_codes, f"{model} common orchards (15)")
    log(f"  {model}: common orchards n={len(orch):,} ({int(label.sum())} claimed); "
        f"eligible districts = {COMMON_DISTRICTS_CSV.name} ({len(common_codes)}): True")
    col = lambda f, y: orch[f.format(y=y)].to_numpy()  # noqa: E731
    tabs = {
        "E1": di.district_terms(label, district, [orch[c["e1"]].to_numpy()], None, MIN_PER_CLASS),
        "E2": di.district_terms(label, district, [col(c["m"], y) for y in BASELINE_YEARS],
                                [col(c["p"], y) for y in BASELINE_YEARS], MIN_PER_CLASS),
        "Contrast_fd": di.district_terms(label, district, [col(c["fd"], EVENT_YEAR)],
                                         [col(c["fd"], y) for y in FD_YEARS[:-1]], MIN_PER_CLASS),
    }
    for k, t in tabs.items():
        population.assert_same_districts(t["district"].to_numpy(), common_codes, f"{model} {k} (15)")
    return tabs


def a1_table(model: str, meta: pd.DataFrame, dates_full: pd.DataFrame) -> tuple[pd.DataFrame, str, int]:
    """A1 primary (change years 2020-2024): stratum table aggregated to districts.
    Positives / negatives / pool / level exactly as 13:663-693 (controls helpers)."""
    c = COLS[model]
    dates = dates_full[dates_full[ID_COL].isin(set(meta[ID_COL]))].reset_index(drop=True)
    positives = dates.loc[dates["culture_change"] & dates["change_year"].notna(),
                          [ID_COL, DISTRICT_COL, CLASS_COL, "change_year"]].copy()
    positives["change_year"] = positives["change_year"].astype(int)
    positives = positives[positives["change_year"].between(*A1_PRIMARY_YEARS)].reset_index(drop=True)
    negatives = dates.loc[dates["stable_full"], [ID_COL, DISTRICT_COL, CLASS_COL]].copy()
    score_fn = controls.a1_score_fn_parcel_mean(meta.set_index(ID_COL), c["a1_loo"], c["a1_event"], EVENT_YEAR)
    pool = controls.build_a1_pool(positives, negatives, "change_year", score_fn)
    n0 = len(pool)
    pool = pool.dropna(subset=["score"]).reset_index(drop=True)
    sel = controls.select_stratification_level(pool, "label", A1_LEVELS_FULL, A1_MIN_PER_STRATUM,
                                               A1_MIN_ELIGIBLE_STRATA, 0, 0, log=lambda *a: None)
    log(f"  {model} A1 primary: positives {len(positives):,}, negatives {len(negatives):,}, pool rows "
        f"{n0:,} -> {len(pool):,} after NaN drop; level {sel['level_name']}, {sel['n_eligible']} eligible strata")
    if DISTRICT_COL not in sel["level_cols"]:
        fail(f"{model} A1: level {sel['level_name']} is not nested in districts; LODO by district undefined.")
    st = di.strata_terms(pool, sel["stratum_codes"], DISTRICT_COL, A1_MIN_PER_STRATUM)
    if len(st) != sel["n_eligible"]:
        fail(f"{model} A1: {len(st)} strata != {sel['n_eligible']} from select_stratification_level.")
    tab = di.strata_to_districts(st)
    # LODO keeps the level only while >= A1_MIN_ELIGIBLE_STRATA strata remain
    min_left = int(len(st) - tab["n_strata"].max())
    log(f"  {model} A1: {len(tab)} districts carry eligible strata; fewest strata left after one "
        f"removal = {min_left} (level unchanged if >= {A1_MIN_ELIGIBLE_STRATA}: {min_left >= A1_MIN_ELIGIBLE_STRATA})")
    if min_left < A1_MIN_ELIGIBLE_STRATA:
        fail(f"{model} A1: a LODO removal would change the stratification level.")
    return tab, sel["level_name"], int(sel["n_eligible"])


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    global _LOG
    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "a", encoding="utf-8")
    t0 = time.time()
    log("=" * 78)
    log(f"15_district_influence.py run started {dt.datetime.now().isoformat(timespec='seconds')}")
    log("POST HOC (D22): not part of the v2 analysis plan; reported separately, never replaces "
        "a planned estimate. Point estimates only.")
    log("District names: no name attribute in the gpkg / LPIS shapefile; OKRES_KOD is used.")
    log("=" * 78)

    dates_full = controls.load_lpis_dates_csv(LPIS_DATES_CSV, LPIS_GPKG, log=lambda *a: None)
    log(f"  Loaded {LPIS_DATES_CSV.name} with stability groups: {len(dates_full):,} parcels")

    w_rows, lodo_rows, sum_rows, eq_rows = [], [], [], []
    for model in ("AEF", "TESSERA"):
        log(f"\n--- {model} ---")
        meta = load_scores(model)
        ref = reference_values(model)
        tabs = frost_tables(model, meta)
        a1, level, n_strata = a1_table(model, meta, dates_full)
        if level != ref["A1_level"] or n_strata != ref["A1_n_strata"]:
            fail(f"{model} A1: level/strata {level}/{n_strata} != reference {ref['A1_level']}/{ref['A1_n_strata']}.")
        tabs["A1"] = a1

        for est, tab in tabs.items():
            full = di.weighted(tab)
            delta = abs(full - ref[est])
            log(f"  gate {model} {est}: recomputed {full!r} vs pipeline {ref[est]!r} (|diff| {delta:.3e})")
            if delta > GATE_TOL:
                fail(f"{model} {est}: recomputed full estimate differs from the pipeline by {delta}.")
            share = tab["w"] / tab["w"].sum()
            for (_, r), s in zip(tab.iterrows(), share):
                w_rows.append(dict(post_hoc=POST_HOC, model=model, estimand=est, OKRES_KOD=r["district"],
                                   district_name="", n1=int(r["n1"]), n0=int(r["n0"]),
                                   n_strata=int(r["n_strata"]) if "n_strata" in tab.columns else np.nan,
                                   weight=float(r["w"]), weight_share=float(s), district_term=float(r["term"])))
            lo = di.lodo(tab)
            for _, r in lo.iterrows():
                lodo_rows.append(dict(post_hoc=POST_HOC, model=model, estimand=est,
                                      district_dropped=r["district_dropped"], full_estimate=full,
                                      estimate_without=r["estimate_without"], delta=r["delta"]))
            sm = di.lodo_summary(lo)
            i_top = int(share.to_numpy().argmax())
            sum_rows.append(dict(post_hoc=POST_HOC, model=model, estimand=est, n_districts=len(tab),
                                 full_estimate=full, pipeline_value=ref[est],
                                 largest_share_district=tab["district"].iloc[i_top],
                                 largest_share=float(share.iloc[i_top]), **sm))
            eq = di.equal_weight(tab)
            eq_rows.append(dict(post_hoc=POST_HOC, model=model, estimand=est, n_districts=len(tab),
                                planned_weighted_estimate=full, equal_weight_estimate=eq,
                                difference=eq - full))
            log(f"  {model} {est}: largest share {tab['district'].iloc[i_top]} {float(share.iloc[i_top])!r}; "
                f"LODO [{sm['lodo_min']!r}, {sm['lodo_max']!r}], most influential "
                f"{sm['most_influential_district']} (delta {sm['most_influential_delta']!r}); equal weights {eq!r}")

    pd.DataFrame(w_rows).to_csv(OUT / "district_weights.csv", index=False)
    pd.DataFrame(lodo_rows).to_csv(OUT / "lodo.csv", index=False)
    pd.DataFrame(sum_rows).to_csv(OUT / "lodo_summary.csv", index=False)
    pd.DataFrame(eq_rows).to_csv(OUT / "equal_weights.csv", index=False)
    log(f"\nSaved district_weights.csv ({len(w_rows)} rows), lodo.csv ({len(lodo_rows)}), "
        f"lodo_summary.csv ({len(sum_rows)}), equal_weights.csv ({len(eq_rows)}) to {OUT}")
    log(f"Runtime: {time.time() - t0:.1f} s")
    _LOG.close()


if __name__ == "__main__":
    main()
