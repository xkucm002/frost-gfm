#!/usr/bin/env python3
"""Build docs/audit/08_r1_vs_r2.csv: one row per claim ID of docs/audit/04_claims_ledger.csv
(the sub-IDs C01a..C45c that cover every claim C01-C45 of docs/audit/claims_from_draft.md).

r1_value: copied from the ledger (rerun_value; where the ledger says "same as original
(byte-identical file)" the original_value, which R1 reproduced byte-identically).
r2b_value (column name from --label; default r2b): read from the run directory --run
(default runs/R2b_20261027; phase 3b used runs/R2_20261023 with label r2) by the functions
below; numbers are copied as the
strings stored in the CSV files (read with dtype=str), never re-formatted, except where a
row says "verifier-computed" (ranges, counts, differences of two stored values; computed
in float64 and printed with repr()).
fix_responsible / expected_effect_held refer to docs/audit/07_v2_changes.md.

changed_vs_<compare label>: with --compare-to (default runs/R2_20261023), the same rows are
also built from that run; "yes" if value, quantity or delta string differs after replacing the
run-directory name (the note then carries the earlier value), else "no".

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/r1_vs_r2.py \
           [--run runs/R2b_20261027] [--label r2b] [--compare-to runs/R2_20261023] [--compare-label r2] [--out <csv>]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "docs/audit/04_claims_ledger.csv"
OUT = REPO / "docs/audit/08_r1_vs_r2.csv"


def rel(p: Path) -> str:
    """Repo-relative path string."""
    return str(p.relative_to(REPO))


def t(path: Path) -> pd.DataFrame:
    """Read a CSV as strings (exact copy of the stored numbers)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def one(df: pd.DataFrame, col: str, **kw: str) -> str:
    """The single cell `col` of the row matching every kw (string equality)."""
    m = df
    for k, v in kw.items():
        m = m[m[k] == v]
    assert len(m) == 1, (kw, len(m))
    return m.iloc[0][col]


def rng(df: pd.DataFrame, col: str, label_col: str | None = None) -> str:
    """'min (label) - max (label)' of a numeric string column (values copied as stored)."""
    v = df[col].astype(float)
    i, j = v.idxmin(), v.idxmax()
    lab = (lambda k: f" ({df.loc[k, label_col]})") if label_col else (lambda k: "")
    return f"{df.loc[i, col]}{lab(i)} - {df.loc[j, col]}{lab(j)}"


def ci(df: pd.DataFrame, pt: str, lo: str, hi: str, **kw: str) -> str:
    """'point [lo, hi]' of one row."""
    return f"{one(df, pt, **kw)} [{one(df, lo, **kw)}, {one(df, hi, **kw)}]"


def log_line(path: Path, pattern: str) -> str:
    """First line of a run log matching `pattern`, with its line number."""
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if re.search(pattern, line):
            return f"{line.strip()} ({rel(path)}:{n})"
    return "NOT_FOUND"


def build(R2: Path) -> list[dict]:
    """All rows of run `R2` (the later run); R1 side is merged from the ledger in main()."""
    RES = R2 / "results"
    ps = t(RES / "04_validate_szif/parcel_scores.csv")
    pop = t(R2 / "data/processed/common_population.csv")
    m13a = t(RES / "13_controls_ci/MAIN_auc_two_stage.csv")
    m13c = t(RES / "13_controls_ci/MAIN_contrast.csv")
    m5a = t(RES / "tessera/t05_controls_ci/MAIN_auc_two_stage.csv")
    m5c = t(RES / "tessera/t05_controls_ci/MAIN_contrast.csv")
    dr13 = t(RES / "13_controls_ci/MAIN_decision_rule.csv")
    dr5 = t(RES / "tessera/t05_controls_ci/MAIN_decision_rule.csv")
    a2_13 = t(RES / "13_controls_ci/A2_stability.csv")
    a2_5 = t(RES / "tessera/t05_controls_ci/A2_stability.csv")
    a1_13 = t(RES / "13_controls_ci/A1_positive_control.csv")
    a1_5 = t(RES / "tessera/t05_controls_ci/A1_positive_control.csv")
    et13 = t(RES / "13_controls_ci/A1_event_time_profile.csv")
    et5 = t(RES / "tessera/t05_controls_ci/A1_event_time_profile.csv")
    cv = t(RES / "06_chmi/interp_cv.csv")
    log06 = RES / "06_chmi/run_log.txt"
    log04 = RES / "04_validate_szif/run_log.txt"
    rows: list[dict] = []

    def add(cid: str, quantity: str, r2: str, src: str, r2q: str = "", delta: str = "", fix: str = "",
            held: str = "n.a.", note: str = "") -> None:
        rows.append(dict(claim_id=cid, quantity=quantity, r2_value=r2, r2_quantity=r2q, delta=delta,
                         fix_responsible=fix, expected_effect_held=held, source_r2=src, note=note))

    def d(a: str, b: str) -> str:
        return repr(float(b) - float(a))

    # ---- 2.2 -----------------------------------------------------------------------------
    add("C01a", "LPIS source", "gpkg staged, sha256 4fcb15eb...a934 = original (staged_inputs.csv row 1)",
        rel(R2 / "staged_inputs.csv"), note="01 not rerun (REUSE).")
    add("C01b", "classes", str(sorted(ps["KULTURANAZ"].unique())), rel(RES / "04_validate_szif/parcel_scores.csv") + " col KULTURANAZ")
    add("C01c", "min geom_area_m2", min(ps["geom_area_m2"], key=float), rel(RES / "04_validate_szif/parcel_scores.csv") + " col geom_area_m2")
    cc = ps["KULTURANAZ"].value_counts().to_dict()
    pc = pop[pop["in_common"] == "True"]["KULTURANAZ"].value_counts().to_dict()
    add("C02", "n parcels by class", f"18718 total: {cc}", rel(RES / "04_validate_szif/parcel_scores.csv"),
        r2q=f"common population (v2-F3): {int(sum(pc.values()))}: {pc}", fix="F3", held="yes",
        note="All 18,718 kept in parcel_scores.csv; analyses use the common population (common_population.csv col in_common). Expected: orchards 4,800 -> 4,792.")
    add("C03", "one 2024 geometry for all years", "unchanged (01 not rerun; gpkg staged)", rel(R2 / "staged_inputs.csv"))
    # ---- 2.3 -----------------------------------------------------------------------------
    szif = t(R2 / "data/processed/szif_ground_truth_by_dpb.csv")
    add("C04a", "SZIF parcels linked", str(len(szif)), rel(R2 / "data/processed/szif_ground_truth_by_dpb.csv") + " rows",
        delta="1", fix="F6", held="yes", note="[redacted: parcel ID] now present (row 1428). 07: one orchard moves to claimed.")
    lab = ps[ps["label"] == "1"]
    add("C04b", "claimed in sample (all orchards)", f"{len(lab)} ({lab['KULTURANAZ'].value_counts().to_dict()})",
        rel(RES / "04_validate_szif/parcel_scores.csv") + " col label; " + log_line(log04, r"Labelled parcels"),
        r2q="claimed common orchards: 2219 (F4 of RUN_REPORT; 04 run_log 'Common orchards: 4,792 (2219 damaged')",
        delta="1", fix="F6; F3", held="yes")
    add("C04c", "share of sample orchards", f"{len(lab)}/{cc['ovocný sad']} = {len(lab) / cc['ovocný sad']!r} (verifier-computed)",
        rel(RES / "04_validate_szif/parcel_scores.csv"), r2q=f"common: 2219/4792 = {2219 / 4792!r}", fix="F6; F3", held="yes")
    c05 = t(RES / "14_descriptives/C05_declared_area_ratio.csv")
    add("C05", "declared/parcel area median", f"all {one(c05, 'median', population='all')} (n=2222); common {one(c05, 'median', population='common')} (n=2219)",
        rel(RES / "14_descriptives/C05_declared_area_ratio.csv") + " col median", fix="F9c; F6", held="yes",
        note="Now computed by code (expected: COMPUTED_BY_CODE). R1 value was ad hoc on 2221 claimed.")
    add("C06a", "AEF 64 bands, scale 10, 2019-2024", "unchanged inputs (F.2: 0 hash mismatches)", rel(R2 / "F2_input_hashes.csv"))
    av = t(RES / "00c/aef_versions.csv")
    add("C06b", "AEF dataset / model version", "; ".join(f"{r.year}: {r.DATASET_VERSION}/{r.MODEL_VERSION}" for r in av.itertuples()),
        rel(RES / "00c/aef_versions.csv"), fix="F9d/e", held="yes", note="Now saved by 00c (R1: NOT_FOUND, stdout only).")
    add("C06c", "AEF parcel-mean L2 norms", "min 0.898019 (2020) - max 0.999395 (2022); per year min/median/max in run_log",
        log_line(log04, r"2020: 0\.898019"), note="Same inputs; 6-decimal log values. Not unit length for parcel means (ledger AMBIGUOUS).")
    add("C07", "TESSERA v1.1 dclimate, 128 dims", "parquets staged, sha256 = R1 and original (staged_inputs.csv rows 2-7)", rel(R2 / "staged_inputs.csv"))
    add("C08", "S2 SR Harmonized, CS+ 0.6, windows", "unchanged (09 not rerun; s2_exports inputs unchanged per F.2)", rel(R2 / "F2_input_hashes.csv"))
    # ---- 2.6 / 2.7 -----------------------------------------------------------------------
    add("C09a", "TMI 2 m / TPM 5 cm", log_line(log06, r"HEIGHT: median=2\.000"), rel(log06))
    tmi = cv[(cv["field"] == "tmi")]
    tpm = cv[(cv["field"] == "tpm")]
    add("C09b", "stations >= 90 % complete", f"TMI {', '.join(tmi['n_qualifying_stations'])} (2019-2024); TPM {min(tpm['n_qualifying_stations'], key=int)}-{max(tpm['n_qualifying_stations'], key=int)}",
        rel(RES / "06_chmi/interp_cv.csv") + " col n_qualifying_stations", note="Unchanged.")
    add("C09c", "parcel-to-nearest-station distance", log_line(log06, r"n_parcels=18718\s+median="), rel(log06), note="Unchanged.")
    add("C10a", "regression on elevation + IDW of residuals", "unchanged method for parcel fields; CV now strict LOSO (06:745-773)", "src/06_chmi_frost_dose.py:745-802", fix="F9a")
    tmi_r = tmi["rmse"]
    add("C10b", "LOSO RMSE TMI; event window", f"tmi {min(tmi_r, key=float)}-{max(tmi_r, key=float)}; tmi_ev {one(cv, 'rmse', field='tmi_ev')}",
        rel(RES / "06_chmi/interp_cv.csv") + " col rmse", delta=f"min {d('1.3869325745986623', min(tmi_r, key=float))}; max {d('2.079562270282659', max(tmi_r, key=float))}; ev {d('1.2664434015340607', one(cv, 'rmse', field='tmi_ev'))}",
        fix="F9a", held="no",
        note="07 expected 'equal or larger (honest CV)'. Every RMSE row of interp_cv.csv (tmi, tpm, ev, gdd; 20 rows) is SMALLER in R2 than in R1 (verifier diff of runs/R1_20261023 and R2 interp_cv.csv). See 09 section 10.3.")
    add("C10c", "leave-one-station-out CV", "strict LOSO: regression refitted without the station; residuals of others from that refit", "src/06_chmi_frost_dose.py:745-773 (07 F9a)",
        fix="F9a", held="yes", note="Method now as the draft wording; RMSE direction see C10b.")
    gdd = t(RES / "06_chmi/gdd_by_year.csv")
    add("C11", "GDD 1 Jan-16 Apr; doses 1 Apr-15 May", f"gdd_by_year n_days_in_gdd_window {', '.join(gdd['n_days_in_gdd_window'])} (2019-2024)",
        rel(RES / "06_chmi/gdd_by_year.csv"), fix="F9b", held="yes",
        note="Step-3 diagnostic now ends 16 Apr (R1: 105/106 days, now 106/107; medians increase, e.g. 2019 102.9 -> 104.8). frost_dose_parcels.csv unchanged (F.3).")
    add("C12", "GDD parcel median 2024 vs 2019-2023", log_line(log06, r"^\s*2024\s+gdd\s"), rel(log06),
        note="Same as R1: 2024 346.884802; 2019-2023 156.515241 / 154.734166 / 78.311383 / 116.553386 / 137.035153 (log lines 504-519).")
    add("C13a", "air-frost dose medians", log_line(log06, r"^\s*2024\s+tmi_fdd\s"), rel(log06), note="Same as R1 (2019 3.599751 ... 2023 14.171023).")
    add("C13b", "ground dose medians", log_line(log06, r"^\s*2024\s+tpm_fdd\s"), rel(log06), note="Same as R1.")
    c14 = t(RES / "14_descriptives/C14_event_window_share.csv")
    add("C14", "share of window dose in 17-27 Apr",
        "TMI all: orchards " + one(c14, "share_whole_dose_in_event_window", element="tmi_fdd", population="all", KULTURANAZ="ovocný sad")
        + ", vineyards " + one(c14, "share_whole_dose_in_event_window", element="tmi_fdd", population="all", KULTURANAZ="vinice")
        + ", hops " + one(c14, "share_whole_dose_in_event_window", element="tmi_fdd", population="all", KULTURANAZ="chmelnice")
        + "; common orchards " + one(c14, "share_whole_dose_in_event_window", element="tmi_fdd", population="common", KULTURANAZ="ovocný sad")
        + "; TPM all classes " + one(c14, "share_whole_dose_in_event_window", element="tpm_fdd", population="all", KULTURANAZ="all classes"),
        rel(RES / "14_descriptives/C14_event_window_share.csv"), fix="F9c", held="yes", note="Now computed by code.")
    # ---- 3.1 -----------------------------------------------------------------------------
    add("C15a", "AEF reduceRegions mean", "unchanged (EE not rerun)", "src/01_lpis_national_to_ee.py:493")
    add("C15b", "TESSERA exactextract mean", "unchanged (parquets staged)", rel(R2 / "staged_inputs.csv"))
    ex = t(RES / "tessera/t02_validate/excluded_parcels.csv")
    add("C15c", "validity filter excluded", f"{len(ex)} ({ex['KULTURANAZ'].value_counts().to_dict()})", rel(RES / "tessera/t02_validate/excluded_parcels.csv"),
        fix="F3", held="yes", note="Now applied to AEF too (common population); ID set equal to R1 (RUN_REPORT F.5).")
    add("C16", "d_raw definition", "d_raw unchanged (blind max |delta| 1.2628786905111156e-15 AEF, 1.7486012637846216e-15 TESSERA); primary score now d_event_m = mean_Y cos(e_2024, c_-Y)",
        "tools/verify/blind_v2_scores_check.py output (09 section 1)", r2q="d_event_m", fix="F1", held="yes",
        note="07 F1 expected d_event_m AUC close to d_raw AUC: AEF 0.5194952090099698 vs 0.5194063373567954; TESSERA 0.5813418003781085 vs 0.5800006463392958 (MAIN_auc_two_stage.csv).")
    zp = pd.to_numeric(ps.loc[(ps["KULTURANAZ"] == "ovocný sad") & (ps["in_common"] == "True"), "z_parcel"])
    zm = pd.to_numeric(ps.loc[(ps["KULTURANAZ"] == "ovocný sad") & (ps["in_common"] == "True"), "z_m"])
    add("C17a", "z_parcel, d_excess", f"z_m, d_excess_m added; common-orchard mean z_parcel {float(zp.mean())!r}, mean z_m {float(zm.mean())!r}; median z_parcel {float(zp.median())!r}, median z_m {float(zm.median())!r} (verifier-computed)",
        rel(RES / "04_validate_szif/parcel_scores.csv") + " cols z_parcel, z_m", r2q="z_m, d_excess_m", fix="F1",
        held="yes" if abs(zm.mean()) < abs(zp.mean()) else "no", note="07 F1 expected: z_m removes the systematic negative shift of z_parcel.")
    add("C17b", "d_mahal (Ledoit-Wolf)", f"AEF d_mahal AUC {one(m13a, 'auc', model='AEF', score='d_mahal')}; TESSERA {one(m5a, 'auc', model='TESSERA', score='d_mahal')}",
        rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv") + "; " + rel(RES / "tessera/t05_controls_ci/MAIN_auc_two_stage.csv"),
        delta=f"AEF {d('0.5075568268558619', one(m13a, 'auc', model='AEF', score='d_mahal'))}; TESSERA {d('0.5059927844453951', one(m5a, 'auc', model='TESSERA', score='d_mahal'))}",
        fix="F8; F3", held="yes", note="L2-normalised change vectors. 07 expected AEF changes slightly, direction not predictable. R1 values: runs/R1_20261023 13/t05 MAIN_auc_two_stage.csv d_mahal (AEF 0.5075568268558619, TESSERA 0.5059927844453951); TESSERA change is not small (delta column).")
    # ---- 3.2 -----------------------------------------------------------------------------
    add("C18", "eligible districts rule and weights", "19 eligible, same file for AEF and TESSERA; blind recomputation equal (09 section 1)",
        rel(R2 / "data/processed/common_eligible_districts.csv"), fix="F3", held="yes", note="07 F3: may stay at 19 (UNVERIFIED until R2) -> 19.")
    a04 = t(RES / "04_validate_szif/A_auc.csv")
    add("C19", "pooled AUC district block bootstrap", f"unchanged method; e.g. d_raw {ci(a04, 'auc', 'ci_low', 'ci_high', subset='all', score='d_raw')}",
        rel(RES / "04_validate_szif/A_auc.csv"))
    add("C20", "two-stage bootstrap", f"independent stage-2 resamples per district copy; AEF d_raw {ci(m13a, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', model='AEF', score='d_raw', kind='event')}; TESSERA d_raw {ci(m5a, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', model='TESSERA', score='d_raw', metric='cosine')}",
        rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv"), fix="F2a", held="yes",
        note="07 F2 expected narrower main CIs with lower bounds up. AEF d_raw width 0.12143869719282724 -> 0.10622611077126959, lower 0.46128915248331076 -> 0.46968575983703814; TESSERA width 0.11365458743876089 -> 0.1012184020596425, lower 0.5189035244765486 -> 0.5233738485019357 (widths verifier-computed from R1/R2 rows). Confounded with F3/F6 population change.")
    for cid, cond in (("C21a", "cond1_auc2024"), ("C21b", "cond2_contrast"), ("C21c", "cond3_z_auc2024")):
        thr = "0p5" if cid != "C21b" else "0"
        add(cid, f"decision rule {cond}",
            f"AEF d_event_m point {one(dr13, f'{cond}_point_gt_{thr}', model='AEF')} / ci_low {one(dr13, f'{cond}_ci_low_gt_{thr}', model='AEF')}; TESSERA cosine point {one(dr5, f'{cond}_point_gt_{thr}', metric='cosine')} / ci_low {one(dr5, f'{cond}_ci_low_gt_{thr}', metric='cosine')}",
            rel(RES / "13_controls_ci/MAIN_decision_rule.csv") + "; " + rel(RES / "tessera/t05_controls_ci/MAIN_decision_rule.csv"),
            r2q="both readings (point, CI lower bound) for d_event_m", fix="F4; F1", held="yes",
            note="07 F4: reporting only, no number changes; label 'formulated 2026-10-07/12, after preliminary results'.")
    add("C22", "S2 lvl/did, NOBS >= 2, >= 3 baseline years", "unchanged rules; AUC populations = common orchards with finite score (v2-F3/D7)", rel(RES / "10_s2/S2_auc.csv"), fix="F3")
    d1 = t(RES / "07_dose_response/D1_model_comparison.csv")
    add("C23", "mixed models M0/M1", f"unchanged model; n_obs vinice 2019 {one(d1, 'n_obs', KULTURANAZ='vinice', year='2019', dose_var='tmi_fdd')} (common population)",
        rel(RES / "07_dose_response/D1_model_comparison.csv"), fix="F3")
    add("C24a", "pixel aggregates", "unchanged (pmean, pmed, p90, exc x V0/V1)", rel(RES / "12_aggregation_test/AGG_auc.csv"))
    tau12 = (RES / "12_aggregation_test/tau.txt").read_text().split()[2]
    tau4 = (RES / "tessera/t04_aggregation_test/tau.txt").read_text().split()[2]
    _same = tau12 == "0.09812399744987488" and tau4 == "0.22246361076831817"  # R1 tau.txt values (runs/R1_20261023)
    add("C24b", "tau", f"AEF {tau12}; TESSERA {tau4}", rel(RES / "12_aggregation_test/tau.txt") + "; " + rel(RES / "tessera/t04_aggregation_test/tau.txt"),
        fix="" if _same else "D16 (AEF)",
        note="Same as R1." if _same else "TESSERA same as R1 (0.22246361076831817); AEF tau now from the common orchards (D16), R1 0.09812399744987488 (all 4,800 orchards).")
    add("C24c", "interior pixels >= 10 m", "unchanged", "src/common/agg_eval.py:78, 116-123")
    pr = dict(change_years="2020-2024 (primary, D6)")
    se = dict(change_years="2019-2024 (sensitivity)")
    add("C25a", "positive-control change years",
        f"primary 2020-2024: n_pos {one(a1_13, 'n_pos', score_source='parcel_mean_cosine', split_type='overall', **pr)}; sensitivity 2019-2024: n_pos {one(a1_13, 'n_pos', score_source='parcel_mean_cosine', split_type='overall', **se)}",
        rel(RES / "13_controls_ci/A1_positive_control.csv") + " col n_pos", fix="F7", held="yes",
        note="07 F7: primary loses the 713 change-year-2019 positives (4422 - 3709 = 713) and CI wider: primary two-stage width 0.17866255620582272 vs sensitivity 0.16851888957776062 (verifier-computed).")
    add("C25b", "strata Y x district x class; stable negatives",
        f"level {one(a1_13, 'level_used', score_source='parcel_mean_cosine', split_type='overall', **pr)}, {one(a1_13, 'n_eligible_strata', score_source='parcel_mean_cosine', split_type='overall', **pr)} strata (primary); n_neg {one(a1_13, 'n_neg', score_source='parcel_mean_cosine', split_type='overall', **pr)} = 5 x 6190",
        rel(RES / "13_controls_ci/A1_positive_control.csv"), fix="F4; F7; F3", held="yes", note="Fallback not triggered for 'overall'; by-class rows use '(Y, OKRES_KOD)' (levels_by_class).")
    add("C26", "event-window frost descriptors", "frost_dose_parcels.csv unchanged (F.3 max|diff| 0) -> ad hoc values as R1", rel(R2 / "data/processed/frost_dose_parcels.csv"), note="Not recomputed on the common population.")
    # ---- 4.2 -----------------------------------------------------------------------------
    a04all = a04[a04["subset"] == "all"]
    add("C27", "pooled AUC of AEF 2024 scores", rng(a04all, "auc", "score"), rel(RES / "04_validate_szif/A_auc.csv") + " subset all",
        fix="F3; F6; F1; F8", held="yes", note="07 F3: AEF AUC changes small. d_raw 0.476250266456167 -> 0.4762835960568787.")
    apy = t(RES / "04_validate_szif/A_control_pseudo_years.csv")
    add("C28a", "pseudo-year 2021 pooled AUC", one(apy, "auc", year="2021"), rel(RES / "04_validate_szif/A_control_pseudo_years.csv") + " year 2021",
        delta=d("0.6552302486802017", one(apy, "auc", year="2021")), fix="F3; F6", held="yes")
    r2s = t(RES / "05_robustness/R2_stratified_auc.csv")
    add("C28b", "pseudo-year 2021 within districts", one(r2s, "stratified_auc", year="2021"), rel(RES / "05_robustness/R2_stratified_auc.csv") + " year 2021",
        delta=d("0.5079425022296857", one(r2s, "stratified_auc", year="2021")), fix="F3; F6", held="yes")
    add("C29", "eligible districts / share orchards / total districts",
        f"{one(r2s, 'n_eligible_districts', year='2024')}; {one(r2s, 'share_orchards_covered', year='2024')}; 75 ({log_line(log04, r'districts: 75')})",
        rel(RES / "05_robustness/R2_stratified_auc.csv"), delta=d("0.6345833333333334", one(r2s, "share_orchards_covered", year="2024")) + " (share)", fix="F3", held="yes")
    # ---- 4.3 -----------------------------------------------------------------------------
    e1a = ci(m13a, "auc", "ci_low_two_stage", "ci_high_two_stage", model="AEF", score="d_event_m", kind="event")
    add("C30", "AEF d_raw 2024 within-district AUC [two-stage CI]", ci(m13a, "auc", "ci_low_two_stage", "ci_high_two_stage", model="AEF", score="d_raw", kind="event"),
        rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv") + " AEF d_raw 2024 event", r2q=f"E1 d_event_m {e1a}",
        delta=d("0.519745775649421", one(m13a, "auc", model="AEF", score="d_raw", kind="event")) + " (d_raw); " + d("0.519745775649421", one(m13a, "auc", model="AEF", score="d_event_m", kind="event")) + " (E1 vs R1 d_raw)",
        fix="F1; F2a; F3; F6", held="yes", note="Small AUC change (F3/F6), narrower CI (F2a).")
    e1t = ci(m5a, "auc", "ci_low_two_stage", "ci_high_two_stage", model="TESSERA", score="d_event_m", metric="cosine", kind="event")
    add("C31a", "TESSERA d_raw 2024 [two-stage CI]", ci(m5a, "auc", "ci_low_two_stage", "ci_high_two_stage", model="TESSERA", score="d_raw", metric="cosine"),
        rel(RES / "tessera/t05_controls_ci/MAIN_auc_two_stage.csv") + " TESSERA d_raw cosine", r2q=f"E1 d_event_m cosine {e1t}",
        delta=d("0.5801499608552128", one(m5a, "auc", model="TESSERA", score="d_raw", metric="cosine")) + " (d_raw); " + d("0.5801499608552128", one(m5a, "auc", model="TESSERA", score="d_event_m", metric="cosine", kind="event")) + " (E1 vs R1 d_raw)",
        fix="F1; F2a; F6", held="yes")
    tpy = t(RES / "tessera/t02_validate/T_pseudo_years.csv")
    tpy = tpy[tpy["year"] != "2024"]
    add("C31b", "TESSERA pseudo-year AUCs", rng(tpy, "auc_stratified", "year"), rel(RES / "tessera/t02_validate/T_pseudo_years.csv"), fix="F6", held="yes",
        note="R1 0.5267839127030888-0.5769699513313263; only the label of [redacted: parcel ID] changed for TESSERA.")
    add("C31c", "TESSERA z-version AUC (lower bound)", f"z_parcel {one(m5a, 'auc', model='TESSERA', score='z_parcel', metric='cosine')} ({one(m5a, 'ci_low_two_stage', model='TESSERA', score='z_parcel', metric='cosine')})",
        rel(RES / "tessera/t05_controls_ci/MAIN_auc_two_stage.csv"),
        r2q=f"z_m cosine {one(dr5, 'z_auc_2024', metric='cosine')} ({one(dr5, 'z_auc_2024_ci_low_two_stage', metric='cosine')}) [MAIN_decision_rule.csv]",
        fix="F1; F2a; F6", held="n.a.", note="07 F1 predicts the z score shift (see C17a), not the AUC.")
    s2 = m13a[(m13a["model"] == "Sentinel-2")]
    ev = s2[s2["kind"] == "event"]
    ev_m = ev[ev["score"].str.endswith("_eventm")]
    ev_z = ev[ev["score"].str.endswith("_z_m")]
    eu = s2[s2["kind"] == "event_unmatched"]
    add("C32a", "S2 2024 AUC range (12 scores)", f"unmatched (descriptive) {rng(eu, 'auc', 'score')}",
        rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv") + " Sentinel-2 kind event_unmatched", r2q=f"{{score}}_eventm (kind event): {rng(ev_m, 'auc', 'score')}",
        fix="F1; F3; F6", held="n.a.", note="R1 0.46101948225246864-0.47810579107936596 (raw 2024 score, NOBS populations).")
    add("C32b", "S2 two-stage lower bounds", f"unmatched {rng(eu, 'ci_low_two_stage', 'score')}", rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv"),
        r2q=f"_eventm: {rng(ev_m, 'ci_low_two_stage', 'score')}", fix="F1; F2a; F3", held="n.a.")
    add("C32c", "S2 z-versions", f"constructed z_m: {rng(ev_z, 'auc', 'score')}", rel(RES / "13_controls_ci/MAIN_auc_two_stage.csv") + " *_z_m",
        r2q="{score}_z_m (from {score}_eventm)", fix="F1; F3", held="n.a.")
    add("C33a", "AEF excl. land-use change", ci(a2_13, "auc", "ci_low_two_stage", "ci_high_two_stage", parcel_set="excl_culture_change", score="d_event_m", kind="event"),
        rel(RES / "13_controls_ci/A2_stability.csv") + " excl_culture_change d_event_m event", r2q="d_event_m (R1: d_raw)",
        delta=d("0.5523720287996844", one(a2_13, "auc", parcel_set="excl_culture_change", score="d_event_m", kind="event")), fix="F1; F2a; F3; F6", held="yes",
        note=f"n {one(a2_13, 'n', parcel_set='excl_culture_change', score='d_event_m', kind='event')}, {one(a2_13, 'n_eligible_districts', parcel_set='excl_culture_change', score='d_event_m', kind='event')} eligible districts.")
    add("C33b", "TESSERA excl. land-use change", ci(a2_5, "auc", "ci_low_two_stage", "ci_high_two_stage", parcel_set="excl_culture_change", score="d_event_m_cosine", kind="event"),
        rel(RES / "tessera/t05_controls_ci/A2_stability.csv") + " excl_culture_change d_event_m_cosine event", r2q="d_event_m_cosine (R1: d_raw)",
        delta=d("0.5990424597849676", one(a2_5, "auc", parcel_set="excl_culture_change", score="d_event_m_cosine", kind="event")), fix="F1; F2a; F6", held="yes")
    a2p = a2_5[(a2_5["parcel_set"] == "excl_culture_change") & (a2_5["kind"] == "pseudo")]
    add("C33c", "TESSERA pseudo-years excl. change", rng(a2p, "auc", "year"), rel(RES / "tessera/t05_controls_ci/A2_stability.csv") + " excl_culture_change kind pseudo",
        fix="F6", held="n.a.", note="Pseudo rows carry score label 'd_event_m_cosine' with kind 'pseudo' (p_Y AUCs).")
    # ---- 4.4 -----------------------------------------------------------------------------
    add("C34a", "TESSERA parcel pseudo-years", rng(tpy, "auc_stratified", "year"), rel(RES / "tessera/t02_validate/T_pseudo_years.csv"), fix="F6", held="yes")
    t4p = t(RES / "tessera/t04_aggregation_test/AGG_pseudo_years.csv")
    t4p = t4p[(t4p["score"] == "pmean_V0")]
    add("C34b", "TESSERA pixel pseudo-years pmean_V0", rng(t4p, "auc", "year"), rel(RES / "tessera/t04_aggregation_test/AGG_pseudo_years.csv") + " pmean_V0", fix="F6", held="n.a.")
    r2p = r2s[r2s["year"] != "2024"]
    add("C34c", "AEF parcel pseudo-years", rng(r2p, "stratified_auc", "year"), rel(RES / "05_robustness/R2_stratified_auc.csv"), fix="F3; F6", held="yes")
    a12p = t(RES / "12_aggregation_test/AGG_pseudo_years.csv")
    a12p = a12p[a12p["score"] == "pmean_V0"]
    _n12 = t(RES / "12_aggregation_test/AGG_contrast.csv").set_index("score").loc["pmean_V0"]
    _pop12 = ("all 4,800 orchards (not the common population)" if _n12["n"] == "4800" else "the common orchards (D16)")
    add("C34d", "AEF pixel pseudo-years pmean_V0", rng(a12p, "auc", "year"), rel(RES / "12_aggregation_test/AGG_pseudo_years.csv") + " pmean_V0",
        fix="F6" + ("; D16" if _n12["n"] != "4800" else ""), held="n.a.",
        note=f"Pixel level on {_pop12}: n {_n12['n']}, n_damaged {_n12['n_damaged']} (AGG_contrast.csv pmean_V0).")
    nd = t(RES / "10_s2/S2_ndvi_timecourse.csv")

    def ndd(w: str, lab_: str) -> str:
        return repr(float(one(nd, "median_ndvi", window=w, label=lab_, period="2024")) - float(one(nd, "median_ndvi", window=w, label=lab_, period="baseline mean (2019-2023)")))
    add("C35", "S2 NDVI 2024 - baseline (claimed / unclaimed)", f"PRE {ndd('PRE', 'damaged')} / {ndd('PRE', 'undamaged')}; POST2 {ndd('POST2', 'damaged')} / {ndd('POST2', 'undamaged')} (verifier differences of stored rows)",
        rel(RES / "10_s2/S2_ndvi_timecourse.csv"), fix="F6 and/or F3", held="n.a.", note="R2 values differ from R1 (PRE claimed 2024 median: differs in the 4th decimal; values removed in the release audit); which population 10 uses for the timecourse was not checked (UNVERIFIED).")
    # ---- 4.5 -----------------------------------------------------------------------------
    for cid, base, lab_ in (("C36a", RES / "12_aggregation_test", "AEF"), ("C36b", RES / "tessera/t04_aggregation_test", "TESSERA")):
        auc_ = t(base / "AGG_auc.csv")
        auc_ = auc_[auc_["kind"] == "raw"]
        parts = []
        for y in ["2019", "2020", "2021", "2022", "2023", "2024"]:
            a_ = float(one(auc_, "auc", score="pmean_V0", year=y))
            b_ = float(one(auc_, "auc", score="parcel_mean", year=y))
            parts.append(f"{y} {a_ - b_!r}")
        add(cid, f"{lab_} pixel pmean_V0 minus parcel_mean AUC per year", "; ".join(parts) + " (verifier differences of stored AGG_auc.csv rows)",
            rel(base / "AGG_auc.csv") + " kind raw", fix="F6" + ("; F3" if lab_ == "TESSERA" else ("; D16" if _n12["n"] != "4800" else "")), held="n.a.")
    c12 = t(RES / "12_aggregation_test/AGG_contrast.csv")
    add("C37a", "AEF pixel contrast pmean_V0 [two-stage]", ci(c12, "contrast", "ci_low_two_stage", "ci_high_two_stage", score="pmean_V0"),
        rel(RES / "12_aggregation_test/AGG_contrast.csv") + " pmean_V0", r2q=f"parcel-level E2 {ci(m13c, 'contrast', 'ci_low_two_stage', 'ci_high_two_stage', model='AEF', contrast_type='matched (v2-F1, E2)')}",
        delta=d("0.016564757305736033", one(c12, "contrast", score="pmean_V0")), fix="F2a; F6" + ("; D16" if _n12["n"] != "4800" else ""), held="yes",
        note=f"Pixel level unchanged method (unmatched), population {_pop12} (n {_n12['n']}); CI narrower (F2a): R1 [-0.03199093468815218, 0.0611821083269981].")
    c4 = t(RES / "tessera/t04_aggregation_test/AGG_contrast.csv")
    add("C37b", "TESSERA pixel contrast pmean_V0 [two-stage]", ci(c4, "contrast", "ci_low_two_stage", "ci_high_two_stage", score="pmean_V0"),
        rel(RES / "tessera/t04_aggregation_test/AGG_contrast.csv") + " pmean_V0", r2q=f"parcel-level E2 {ci(m5c, 'contrast', 'ci_low_two_stage', 'ci_high_two_stage', model='TESSERA', metric='cosine', contrast_type='matched (v2-F1, E2)')}",
        delta=d("0.012960556582377603", one(c4, "contrast", score="pmean_V0")), fix="F2a; F6", held="yes", note="R1 [-0.047494862132417805, 0.0739234377005791].")
    v12 = t(RES / "12_aggregation_test/AGG_verdict.csv")
    v4 = t(RES / "tessera/t04_aggregation_test/AGG_verdict.csv")
    v1s = [s for s in v12["score"] if s.endswith("_V1")]
    add("C38", "interior-pixel (V1) result",
        "all_ci_low: AEF " + ", ".join(f"{s} {one(v12, 'all_ci_low', score=s)}" for s in v1s) + "; TESSERA " + ", ".join(f"{s} {one(v4, 'all_ci_low', score=s)}" for s in v1s)
        + " | all_point: AEF " + ", ".join(f"{s} {one(v12, 'all_point', score=s)}" for s in v1s) + "; TESSERA " + ", ".join(f"{s} {one(v4, 'all_point', score=s)}" for s in v1s),
        rel(RES / "12_aggregation_test/AGG_verdict.csv") + "; " + rel(RES / "tessera/t04_aggregation_test/AGG_verdict.csv"), fix="F4", held="yes",
        note="Under the CI reading as R1 (all False); under the point reading pmean/pmed/p90_V1 are True for both models.")
    # ---- 4.6 -----------------------------------------------------------------------------
    d3 = t(RES / "07_dose_response/D3_label_vs_dose.csv")
    dose = d3[d3["score"].isin(["tmi_fdd", "tpm_fdd", "tmi_fdd_ev", "tpm_fdd_ev"])]
    add("C39a", "dose vs claim pooled AUC", rng(dose, "auc_pooled", "score"), rel(RES / "07_dose_response/D3_label_vs_dose.csv") + " col auc_pooled", fix="F3; F6", held="n.a.")
    add("C39b", "dose vs claim within districts", rng(dose, "auc_stratified", "score"), rel(RES / "07_dose_response/D3_label_vs_dose.csv") + " col auc_stratified", fix="F3; F6", held="n.a.")
    add("C40", "GDD within-district AUC", one(d3, "auc_stratified", score="gdd"), rel(RES / "07_dose_response/D3_label_vs_dose.csv") + " gdd",
        delta=d("0.5752589247691974", one(d3, "auc_stratified", score="gdd")), fix="F3; F6", held="n.a.")
    ne = d1[(d1["year"] != "2024") & d1["dose_var"].isin(["tmi_fdd", "tpm_fdd"])]
    nsig = int((ne["lrt_p"].astype(float) < 0.05).sum())
    exc = ne[ne["lrt_p"].astype(float) >= 0.05]
    tdr = t(RES / "tessera/t02_validate/T_dose_response.csv")
    tm1 = tdr[(tdr["model"] == "M1") & (tdr["term"] == "Intercept")]
    tne = tm1[tm1["year"] != "2024"]
    tsig = int((tne["lrt_p"].astype(float) < 0.05).sum())
    t24o = one(tm1, "lrt_p", KULTURANAZ="ovocný sad", year="2024")
    add("C41", "dose terms significant in non-event years",
        f"AEF: {nsig} of {len(ne)} non-event cells p<0.05 (exceptions: " + "; ".join(f"{r.KULTURANAZ} {r.year} {r.dose_var} {r.lrt_p}" for r in exc.itertuples()) + f"); TESSERA: {tsig} of {len(tne)}; TESSERA orchards 2024 lrt_p {t24o}",
        rel(RES / "07_dose_response/D1_model_comparison.csv") + " col lrt_p; " + rel(RES / "tessera/t02_validate/T_dose_response.csv") + " M1 col lrt_p",
        fix="F3; F6", held="n.a.", note="Verifier counts. Response d_raw (D12).")
    # ---- 4.7 -----------------------------------------------------------------------------
    d2 = t(RES / "07_dose_response/D2_year_level.csv")
    add("C42", "AEF vineyard median change 2024 / 2021", f"2024 {one(d2, 'median_dist', KULTURANAZ='vinice', year='2024')}; 2021 {one(d2, 'median_dist', KULTURANAZ='vinice', year='2021')}; max year {d2[d2.KULTURANAZ == 'vinice'].set_index('year')['median_dist'].astype(float).idxmax()}",
        rel(RES / "07_dose_response/D2_year_level.csv") + " vinice", fix="F3", held="n.a.", note="Common population (11,428 vineyards).")
    ch = d2[d2["KULTURANAZ"] == "chmelnice"].set_index("year")["median_dist"]
    tyl = t(RES / "tessera/t02_validate/T_year_level.csv")
    tch = tyl[tyl["KULTURANAZ"] == "chmelnice"].set_index("year")["median"]
    add("C43", "hop gardens 2021 anomaly", f"AEF 2021 {ch['2021']}, other years {min(ch.drop('2021'), key=float)}-{max(ch.drop('2021'), key=float)}; TESSERA 2021 {tch['2021']} vs {min(tch.drop('2021'), key=float)}-{max(tch.drop('2021'), key=float)}",
        rel(RES / "07_dose_response/D2_year_level.csv") + "; " + rel(RES / "tessera/t02_validate/T_year_level.csv"), fix="F3", held="n.a.")
    tv = tyl[tyl["KULTURANAZ"] == "vinice"].set_index("year")["median"].astype(float)
    to = tyl[tyl["KULTURANAZ"] == "ovocný sad"].set_index("year")["median"].astype(float)
    add("C44", "TESSERA peak year vineyards / orchards", f"vinice max {tv.idxmax()} {tyl[(tyl.KULTURANAZ == 'vinice') & (tyl.year == tv.idxmax())]['median'].iloc[0]}; ovocný sad max {to.idxmax()} {tyl[(tyl.KULTURANAZ == 'ovocný sad') & (tyl.year == to.idxmax())]['median'].iloc[0]}",
        rel(RES / "tessera/t02_validate/T_year_level.csv"), held="n.a.", note="Same as R1.")
    # ---- 4.8 -----------------------------------------------------------------------------
    o = dict(score_source="parcel_mean_cosine", split_type="overall")
    add("C45a", "positive control overall AEF / TESSERA [two-stage]",
        f"primary 2020-2024: AEF {ci(a1_13, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', **o, **pr)}; TESSERA {ci(a1_5, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', **o, **pr)}",
        rel(RES / "13_controls_ci/A1_positive_control.csv") + "; " + rel(RES / "tessera/t05_controls_ci/A1_positive_control.csv"),
        r2q=f"sensitivity 2019-2024: AEF {ci(a1_13, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', **o, **se)}; TESSERA {ci(a1_5, 'auc', 'ci_low_two_stage', 'ci_high_two_stage', **o, **se)}",
        fix="F7; F2b; F3", held="no",
        note="07 F2b expected wider CI with LOWER lower bounds. Wider: yes (AEF width 0.09395208627883855 -> 0.17866255620582272, verifier-computed). Lower bound: AEF 0.6483403795334087 -> 0.654545036966226 (up), TESSERA 0.6250198255810723 -> 0.6327726733670103 (up); the widening is in the upper bound (0.742 -> 0.833). Same for the sensitivity set. Cause checked in 09 sections 1.2 and 10.3 (one district holds 82.7 % of the weight).")
    bc = []
    for cl in ("chmelnice", "ovocný sad", "vinice"):
        bc.append(f"{cl} AEF {one(a1_13, 'auc', score_source='parcel_mean_cosine', split_type='by_class', split_value=cl, **pr)} / TESSERA {one(a1_5, 'auc', score_source='parcel_mean_cosine', split_type='by_class', split_value=cl, **pr)}")
    bcs = []
    for cl in ("chmelnice", "ovocný sad", "vinice"):
        bcs.append(f"{cl} AEF {one(a1_13, 'auc', score_source='parcel_mean_cosine', split_type='by_class', split_value=cl, **se)} / TESSERA {one(a1_5, 'auc', score_source='parcel_mean_cosine', split_type='by_class', split_value=cl, **se)}")
    add("C45b", "positive control by class", "primary: " + "; ".join(bc), rel(RES / "13_controls_ci/A1_positive_control.csv") + " by_class",
        r2q="sensitivity: " + "; ".join(bcs), fix="F7; F3", held="n.a.", note="R1 by-class used level (Y, OKRES_KOD) too.")
    def prof(df: pd.DataFrame) -> str:
        return ", ".join(f"k={r.k} {r.auc}" for r in df.itertuples())
    add("C45c", "event-time profile", f"AEF {prof(et13)}; TESSERA {prof(et5)}",
        rel(RES / "13_controls_ci/A1_event_time_profile.csv") + "; " + rel(RES / "tessera/t05_controls_ci/A1_event_time_profile.csv"),
        fix="F7; F2b; F3", held="n.a.", note="Primary change years only. k=0 is the maximum for both models.")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=REPO / "runs/R2b_20261027")
    ap.add_argument("--label", default="r2b")
    ap.add_argument("--compare-to", type=Path, default=REPO / "runs/R2_20261023")
    ap.add_argument("--compare-label", default="r2")
    ap.add_argument("--no-compare", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    run = a.run.resolve()
    L_ = a.label
    led = pd.read_csv(LEDGER, dtype=str, keep_default_na=False)
    r2rows = {r["claim_id"]: r for r in build(run)}
    prev = None
    if not a.no_compare:
        prun = a.compare_to.resolve()
        prev = {r["claim_id"]: r for r in build(prun)}

        def norm(x: str, rd: Path) -> str:
            return x.replace(rd.name, "RUNID")
    out = []
    for _, L in led.iterrows():
        cid = L["claim_id"]
        same = L["rerun_value"].startswith("same as original")
        r1 = L["original_value"] if same else L["rerun_value"]
        r = r2rows.get(cid)
        if r is None:
            print(f"missing R2 row for {cid}")
            return 1
        row = {"claim_id": cid, "quantity": r["quantity"], "r1_value": r1, f"{L_}_value": r["r2_value"],
               f"{L_}_quantity": r["r2_quantity"], "delta": r["delta"], "fix_responsible": r["fix_responsible"],
               "expected_effect_held": r["expected_effect_held"],
               "source_r1": (f"runs/R1_20261023/{L['source_file']}" if L['source_file'].startswith(("results/", "data/")) else L['source_file'])
               + f" (via docs/audit/04_claims_ledger.csv {cid} {'original_value' if same else 'rerun_value'})",
               f"source_{L_}": r["source_r2"], "note": r["note"]}
        if prev is not None:
            p_ = prev[cid]
            changed = [k for k in ("r2_value", "r2_quantity", "delta") if norm(r[k], run) != norm(p_[k], prun)]
            row[f"changed_vs_{a.compare_label}"] = "yes" if changed else "no"
            if changed:
                lab = {"r2_value": "value", "r2_quantity": "quantity", "delta": "delta"}
                row["note"] = (row["note"] + " " if row["note"] else "") + f"[{L_} vs {a.compare_label}: changed " + "; ".join(
                    f"{lab[k]}; {a.compare_label} {lab[k]} was: {p_[k]}" for k in changed) + "]"
        out.append(row)
    extra = set(r2rows) - set(led["claim_id"])
    assert not extra, extra
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    held = pd.Series([o["expected_effect_held"] for o in out]).value_counts().to_dict()
    msg = ""
    if prev is not None:
        ch = [o["claim_id"] for o in out if o[f"changed_vs_{a.compare_label}"] == "yes"]
        msg = f"; changed vs {a.compare_label}: {len(ch)} {ch}"
    print(f"wrote {a.out} ({len(out)} rows); expected_effect_held: {held}{msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
