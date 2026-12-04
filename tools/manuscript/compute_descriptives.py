# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""Descriptive statistics for the results digest (computed for digest).

Reads only final derived tables of run R2b_20261027 (``runs/R2b_20261027``) and
writes CSV files to ``reports/results_digest/descriptives/`` plus a log
(``reports/results_digest/descriptives/compute_descriptives.log``).

Addendum M (follow-up prompt): the 2024 PRE-window level anomaly is not held by
any derived table, so it is computed from ``data/raw/s2_exports`` (read-only,
sha256 checked against the R2b input hashes) with the step-10 masking rules.

Scope (docs/prompts/results_digest_prompt.md, Constraints): counts, medians,
percentiles, shares, and min/max of already reported coefficients. No AUC,
bootstrap, contrast or model fit is computed. Nothing is stochastic (seed 42 is
kept as a constant for the record only). Every NaN drop is counted and logged.
Every table that overlaps an existing run output is gated against it.

Run from the repo root:
    PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B \
        reports/results_digest/compute_descriptives.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

SEED = 42  # nothing stochastic below; kept for the record (project standard)
REPO = Path(__file__).resolve().parents[2]
RUN = REPO / "runs" / "R2b_20261027"
RES = RUN / "results"
PROC = RUN / "data" / "processed"
OUT = Path(__file__).resolve().parent / "out" / "descriptives"  # [release] was .../descriptives
ORCH, VIN, HOP = "ovocný sad", "vinice", "chmelnice"
BASE_YEARS = [2019, 2020, 2021, 2022, 2023]
EVENT_YEAR = 2024
STABLE_CUTOFF = pd.Timestamp("2019-01-01")  # src/common/controls.py derive_stability_groups
MIN_PX = 5           # src/common/agg_eval.py:97
EDGE_DIST_MIN_M = 10.0  # src/common/agg_eval.py:98
TOL = 1e-12

_LOG: list[str] = []
_GATE_FAIL: list[str] = []


def log(msg: str) -> None:
    """Print a line and keep it for the log file."""
    print(msg)
    _LOG.append(msg)


def gate(name: str, ours: float, ref: float, tol: float = TOL) -> None:
    """Compare a computed value with a value read from a run output."""
    ok = (np.isnan(ours) and np.isnan(ref)) or abs(ours - ref) <= tol
    log(f"  GATE {'PASS' if ok else 'FAIL'} {name}: computed={ours!r} reference={ref!r}")
    if not ok:
        _GATE_FAIL.append(name)


def finite(x: pd.Series, what: str) -> np.ndarray:
    """Finite values of `x` as float array; log how many were dropped."""
    a = pd.to_numeric(x, errors="coerce").to_numpy(dtype=np.float64)
    keep = np.isfinite(a)
    n_drop = int((~keep).sum())
    if n_drop:
        log(f"  NaN/non-finite dropped for {what}: {n_drop} of {a.size}")
    return a[keep]


def summary(x: pd.Series, what: str) -> dict[str, float]:
    """n, n_nan_dropped, median, q25, q75, iqr, p10, p90 (numpy linear quantiles)."""
    a = finite(x, what)
    out: dict[str, float] = {"n": int(a.size), "n_nan_dropped": int(len(x) - a.size)}
    for k, p in {"median": 0.5, "q25": 0.25, "q75": 0.75, "p10": 0.10, "p90": 0.90}.items():
        out[k] = float(np.quantile(a, p)) if a.size else np.nan
    out["iqr"] = out["q75"] - out["q25"]
    return out


def common_population() -> pd.DataFrame:
    """Common population (in_common True) with class, district and label."""
    cp = pd.read_csv(PROC / "common_population.csv")
    cp = cp[cp["in_common"]].copy()
    log(f"common_population.csv: {len(cp)} parcels in common; by class "
        f"{cp['KULTURANAZ'].value_counts().to_dict()}; claimed orchards "
        f"{int(((cp['KULTURANAZ'] == ORCH) & (cp['label'] == 1)).sum())}")
    return cp


# ---------------------------------------------------------------------------
# A: positive-control positives by change year x class, negatives by class
# ---------------------------------------------------------------------------
def a_positive_control(cp: pd.DataFrame) -> None:
    """Counts of A1 positives (culture_change by change year) and negatives (stable_full)."""
    log("\n== A: positive-control counts (common population)")
    d = pd.read_csv(PROC / "lpis_dates.csv")
    for c in ("PLATNYOD", "KULTURAOD"):
        d[c] = pd.to_datetime(d[c], errors="coerce")
        log(f"  {c} NaT: {int(d[c].isna().sum())} of {len(d)}")
    d = d.merge(cp[["ID_DPB", "KULTURANAZ", "OKRES_KOD"]], on="ID_DPB", how="inner")
    log(f"  lpis_dates rows in common population: {len(d)}")
    d["culture_change"] = d["KULTURAOD"] > STABLE_CUTOFF
    d["stable_full"] = (d["KULTURAOD"] <= STABLE_CUTOFF) & (d["PLATNYOD"] <= STABLE_CUTOFF)
    d["change_year"] = d["KULTURAOD"].dt.year.where(d["culture_change"])
    pos = d[d["culture_change"] & d["change_year"].between(2019, 2024)]
    tab = pd.crosstab(pos["change_year"].astype(int), pos["KULTURANAZ"])
    tab = tab.reindex(columns=[VIN, ORCH, HOP], fill_value=0)
    tab["all classes"] = tab.sum(axis=1)
    tab.loc["2019-2024"] = tab.sum()
    tab.loc["2020-2024 (primary)"] = tab.loc[[2020, 2021, 2022, 2023, 2024]].sum()
    neg = d[d["stable_full"]]["KULTURANAZ"].value_counts().reindex([VIN, ORCH, HOP]).fillna(0)
    tab.loc["negatives (stable_full)"] = [*neg.astype(int).tolist(), int(neg.sum())]
    tab.index.name = "change_year"
    tab.to_csv(OUT / "a_positive_control_counts.csv")
    log(tab.to_string())
    # gates: 13 run_log.txt PART 3 (A1) counts
    ref_year = {2019: 713, 2020: 736, 2021: 712, 2022: 784, 2023: 861, 2024: 616}
    for y, v in ref_year.items():
        gate(f"positives {y} (13 run_log)", float(tab.loc[y, "all classes"]), float(v), 0)
    for cls, v in {HOP: 458, ORCH: 1384, VIN: 2580}.items():
        gate(f"positives 2019-2024 {cls} (13 run_log)", float(tab.loc["2019-2024", cls]), float(v), 0)
    for cls, v in {HOP: 740, ORCH: 957, VIN: 4493}.items():
        gate(f"negatives {cls} (13 run_log)", float(neg[cls]), float(v), 0)
    gate("positives 2020-2024 (13 run_log)", float(tab.loc["2020-2024 (primary)", "all classes"]), 3709.0, 0)


# ---------------------------------------------------------------------------
# B: event-window exposure (2024-04-17..27)
# ---------------------------------------------------------------------------
def b_exposure(cp: pd.DataFrame) -> None:
    """Event-window minima and doses by class and by claim status (orchards)."""
    log("\n== B: event-window exposure 2024 (common population)")
    fd = pd.read_csv(PROC / "frost_dose_parcels.csv")
    fd = fd[fd["year"] == EVENT_YEAR].merge(cp[["ID_DPB", "KULTURANAZ", "label"]], on="ID_DPB")
    log(f"  frost_dose_parcels 2024 rows in common: {len(fd)}")
    groups = {
        (VIN, "all"): fd["KULTURANAZ"] == VIN,
        (ORCH, "all"): fd["KULTURANAZ"] == ORCH,
        (HOP, "all"): fd["KULTURANAZ"] == HOP,
        ("all classes", "all"): pd.Series(True, index=fd.index),
        (ORCH, "claimed"): (fd["KULTURANAZ"] == ORCH) & (fd["label"] == 1),
        (ORCH, "unclaimed"): (fd["KULTURANAZ"] == ORCH) & (fd["label"] == 0),
    }
    rows = []
    for (cls, claim), m in groups.items():
        for var in ("tmi_min_ev", "tpm_min_ev", "tmi_fdd_ev", "tpm_fdd_ev"):
            s = summary(fd.loc[m, var], f"{var} {cls} {claim}")
            a = finite(fd.loc[m, var], f"{var} {cls} {claim} (shares)")
            row = dict(KULTURANAZ=cls, claim_status=claim, variable=var, **s)
            if var.endswith("_min_ev"):
                row["share_lt_m2"] = float((a < -2.0).mean()) if a.size else np.nan
                row["share_lt_m3"] = float((a < -3.0).mean()) if a.size else np.nan
            rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "b_event_window_exposure.csv", index=False)
    # gate against 17/event_by_class_claim.csv
    ref = pd.read_csv(RES / "17_methods_facts" / "event_by_class_claim.csv")
    for _, r in ref.iterrows():
        key = (out["KULTURANAZ"] == r["KULTURANAZ"]) & (out["claim_status"] == r["claim_status"])
        tmi = out[key & (out["variable"] == "tmi_min_ev")].iloc[0]
        tpm = out[key & (out["variable"] == "tpm_min_ev")].iloc[0]
        tag = f"{r['KULTURANAZ']}/{r['claim_status']}"
        for col, ours in [("tmi_min_ev_median", tmi["median"]), ("tmi_min_ev_p10", tmi["p10"]),
                          ("tmi_min_ev_p90", tmi["p90"]), ("share_tmi_min_ev_lt_m2", tmi["share_lt_m2"]),
                          ("share_tmi_min_ev_lt_m3", tmi["share_lt_m3"]), ("tpm_min_ev_median", tpm["median"]),
                          ("tpm_min_ev_p10", tpm["p10"]), ("tpm_min_ev_p90", tpm["p90"])]:
            gate(f"17 {tag} {col}", float(ours), float(r[col]))
        for var in ("tmi_fdd_ev", "tpm_fdd_ev"):
            ours = out[key & (out["variable"] == var)].iloc[0]["median"]
            gate(f"17 {tag} {var}_median", float(ours), float(r[f"{var}_median"]))


# ---------------------------------------------------------------------------
# C and I: score distributions
# ---------------------------------------------------------------------------
def _score_tables(cp: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """AEF and TESSERA parcel score tables restricted to the common population."""
    aef = pd.read_csv(RES / "04_validate_szif" / "parcel_scores.csv")
    aef = aef[aef["in_common"]].copy()
    tes = pd.read_csv(RES / "tessera" / "t02_validate" / "tessera_parcel_scores.csv")
    tes = tes[tes["ID_DPB"].isin(cp["ID_DPB"])].copy()
    log(f"  AEF parcel_scores in_common: {len(aef)}; TESSERA tessera_parcel_scores in common: {len(tes)}")
    return {"AEF": aef, "TESSERA": tes}


def _score_cols(product: str) -> list[tuple[str, str, str]]:
    """(column, estimand code, year) for p_Y, m_Y, d_event_m, d_raw."""
    suf = "_cosine" if product == "TESSERA" else ""
    cols = [(f"loo_d_{y}{suf}", "p_Y", str(y)) for y in BASE_YEARS]
    cols += [(f"m_d_{y}{suf}", "m_Y", str(y)) for y in BASE_YEARS]
    cols += [(f"d_event_m{suf}", "d_event_m", "2024"), (f"d_raw{suf}", "d_raw", "2024")]
    return cols


def c_orchard_distributions(tables: dict[str, pd.DataFrame]) -> None:
    """Median (IQR) of p_Y, m_Y, d_event_m and d_raw, claimed vs unclaimed common orchards."""
    log("\n== C: score distributions, common orchards, claimed vs unclaimed (cosine)")
    rows = []
    for product, df in tables.items():
        o = df[df["KULTURANAZ"] == ORCH]
        for claim, m in (("claimed", o["label"] == 1), ("unclaimed", o["label"] == 0)):
            for col, code, year in _score_cols(product):
                s = summary(o.loc[m, col], f"{product} {col} {claim}")
                rows.append(dict(product=product, score=col, estimand=code, year=year,
                                 claim_status=claim, **s))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "c_orchard_score_distributions.csv", index=False)
    log(f"  rows: {len(out)}")


def i_class_distributions(tables: dict[str, pd.DataFrame]) -> None:
    """Median (IQR) of p_Y, d_raw and d_event_m per class (common population)."""
    log("\n== I: score distributions per class (cosine)")
    rows = []
    for product, df in tables.items():
        for cls in (VIN, ORCH, HOP):
            c = df[df["KULTURANAZ"] == cls]
            for col, code, year in _score_cols(product):
                if code == "m_Y":
                    continue
                s = summary(c[col], f"{product} {col} {cls}")
                rows.append(dict(product=product, KULTURANAZ=cls, score=col, estimand=code,
                                 year=year, **s))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "i_class_score_distributions.csv", index=False)
    # gates: 04 descriptive_by_class.csv (AEF) and t02 T_year_level.csv (TESSERA)
    ref = pd.read_csv(RES / "04_validate_szif" / "descriptive_by_class.csv")
    for _, r in ref.iterrows():
        o = out[(out["product"] == "AEF") & (out["KULTURANAZ"] == r["KULTURANAZ"]) & (out["score"] == r["variable"])]
        for k in ("median", "q25", "q75"):
            gate(f"04 descriptive {r['KULTURANAZ']} {r['variable']} {k}", float(o.iloc[0][k]), float(r[k]))
    ref = pd.read_csv(RES / "tessera" / "t02_validate" / "T_year_level.csv")
    for _, r in ref.iterrows():
        col = "d_raw_cosine" if r["variable"] == "d_raw" else f"loo_d_{r['year']}_cosine"
        o = out[(out["product"] == "TESSERA") & (out["KULTURANAZ"] == r["KULTURANAZ"]) & (out["score"] == col)]
        for k in ("median", "q25", "q75"):
            gate(f"t02 T_year_level {r['KULTURANAZ']} {col} {k}", float(o.iloc[0][k]), float(r[k]))


# ---------------------------------------------------------------------------
# E: Sentinel-2 2024 anomalies
# ---------------------------------------------------------------------------
def e_s2_anomalies() -> None:
    """Median raw 2024 lvl/did anomalies (not sign-flipped) per window and group, common population."""
    log("\n== E: Sentinel-2 2024 anomalies (raw score, more negative = lower index than reference)")
    s2 = pd.read_csv(RES / "10_s2" / "s2_parcel_scores.csv")
    s2 = s2[s2["in_common"]].copy()
    log(f"  s2_parcel_scores in_common: {len(s2)}")
    groups = {
        "claimed orchards": (s2["KULTURANAZ"] == ORCH) & (s2["label"] == 1),
        "unclaimed orchards": (s2["KULTURANAZ"] == ORCH) & (s2["label"] == 0),
        "vineyards": s2["KULTURANAZ"] == VIN,
        "hop gardens": s2["KULTURANAZ"] == HOP,
    }
    rows = []
    for kind in ("lvl", "did"):
        for idx in ("NDVI", "CIre"):
            for win in ("POST1", "POST2", "SUMMER"):
                col = f"{kind}_{idx}_{win}"
                for g, m in groups.items():
                    s = summary(s2.loc[m, col], f"{col} {g}")
                    rows.append(dict(score=col, kind=kind, index=idx, window=win, group=g,
                                     n_group=int(m.sum()), **s))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "e_s2_anomalies_2024.csv", index=False)
    log(f"  rows: {len(out)}")


# ---------------------------------------------------------------------------
# M (addendum): Sentinel-2 2024 level anomaly of the PRE window
# ---------------------------------------------------------------------------
S2_RAW = REPO / "data" / "raw" / "s2_exports"   # read-only; same inputs as R2b step 10 (src/10_s2_validate.py:86)
S2_WINDOWS = ["PRE", "POST1", "POST2", "SUMMER"]
S2_INDICES = ["NDVI", "CIre"]
S2_MIN_NOBS = 2           # src/10_s2_validate.py CONFIG min_nobs
S2_MIN_VALID_BASE = 3     # src/10_s2_validate.py CONFIG min_valid_baseline


def _sha256(path: Path) -> str:
    """sha256 of a file, read in 1 MiB blocks."""
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load_s2_masked() -> tuple[np.ndarray, np.ndarray, dict[tuple[str, str, int], np.ndarray]]:
    """Read the 60 S2 chunk files as src/10_s2_validate.py load_s2/build_exclusion_and_arrays do.

    Returns sorted IDs, classes and X[(index, window, year)] with NaN where
    NOBS_w < 2 or NDVI_w or CIre_w is missing (src/10_s2_validate.py:344-357).
    """
    ref = pd.read_csv(RUN / "F2_input_hashes.csv").set_index("path")
    raw: dict[int, pd.DataFrame] = {}
    for y in [*BASE_YEARS, EVENT_YEAR]:
        files = sorted(S2_RAW.glob(f"s2_{y}_chunk*.csv"))
        if len(files) != 10:
            raise RuntimeError(f"{y}: {len(files)} chunk files, expected 10")
        for f in files:
            rel = str(f.relative_to(REPO))
            gate(f"sha256 {rel} = R2b F2_input_hashes.csv", 1.0 if _sha256(f) == ref.loc[rel, "sha256"] else 0.0, 1.0, 0)
        cols = ["ID_DPB", "KULTURANAZ"] + [f"{i}_{w}" for i in (*S2_INDICES, "NOBS") for w in S2_WINDOWS]
        d = pd.concat([pd.read_csv(f, usecols=cols) for f in files], ignore_index=True)
        if not d["ID_DPB"].is_unique or len(d) != 18718:
            raise RuntimeError(f"{y}: {len(d)} rows, unique={d['ID_DPB'].is_unique}")
        raw[y] = d.set_index("ID_DPB")
    ids = np.array(sorted(raw[2019].index))
    classes = raw[2019].loc[ids, "KULTURANAZ"].to_numpy()
    X: dict[tuple[str, str, int], np.ndarray] = {}
    for y, d in raw.items():
        d = d.loc[ids]
        for w in S2_WINDOWS:
            nobs = d[f"NOBS_{w}"].to_numpy(dtype=np.float64)
            ndvi = d[f"NDVI_{w}"].to_numpy(dtype=np.float64)
            cire = d[f"CIre_{w}"].to_numpy(dtype=np.float64)
            bad = (nobs < S2_MIN_NOBS) | np.isnan(ndvi) | np.isnan(cire)
            X[("NDVI", w, y)] = np.where(bad, np.nan, ndvi)
            X[("CIre", w, y)] = np.where(bad, np.nan, cire)
            log(f"  S2 {y} {w}: {int(bad.sum())} of {len(bad)} parcels masked (NOBS < 2 or missing index)")
    return ids, classes, X


def _lvl(X: dict, idx: str, win: str) -> np.ndarray:
    """2024 value minus mean of valid 2019-2023 values; NaN if < 3 valid reference years or 2024 invalid."""
    ev = X[(idx, win, EVENT_YEAR)]
    base = np.column_stack([X[(idx, win, y)] for y in BASE_YEARS])
    n_valid = np.sum(~np.isnan(base), axis=1)
    with np.errstate(invalid="ignore"):
        mean_b = np.where(n_valid > 0, np.nansum(base, axis=1) / np.maximum(n_valid, 1), np.nan)
    out = ev - mean_b
    out[(n_valid < S2_MIN_VALID_BASE) | np.isnan(ev)] = np.nan
    return out


def _did(X: dict, idx: str, win: str) -> np.ndarray:
    """did score as in src/10_s2_validate.py:399-410 (used only for the gate)."""
    diff_ev = X[(idx, win, EVENT_YEAR)] - X[(idx, "PRE", EVENT_YEAR)]
    diff_b = np.column_stack([X[(idx, win, y)] - X[(idx, "PRE", y)] for y in BASE_YEARS])
    n_valid = np.sum(~np.isnan(diff_b), axis=1)
    mean_b = np.where(n_valid > 0, np.nansum(diff_b, axis=1) / np.maximum(n_valid, 1), np.nan)
    out = diff_ev - mean_b
    out[(n_valid < S2_MIN_VALID_BASE) | np.isnan(diff_ev)] = np.nan
    return out


def m_s2_pre_anomalies(cp: pd.DataFrame) -> None:
    """Median 2024 PRE-window level anomaly (lvl_NDVI_PRE, lvl_CIre_PRE) by group, common population."""
    log("\n== M: Sentinel-2 2024 PRE-window level anomaly (read-only data/raw/s2_exports)")
    ids, classes, X = _load_s2_masked()
    # gate: the same loader reproduces the 12 pipeline scores of s2_parcel_scores.csv
    s2 = pd.read_csv(RES / "10_s2" / "s2_parcel_scores.csv").set_index("ID_DPB").loc[ids]
    for kind, fn in (("lvl", _lvl), ("did", _did)):
        for idx in S2_INDICES:
            for win in ("POST1", "POST2", "SUMMER"):
                ours, ref = fn(X, idx, win), s2[f"{kind}_{idx}_{win}"].to_numpy(dtype=np.float64)
                same_nan = bool((np.isnan(ours) == np.isnan(ref)).all())
                both = ~np.isnan(ours) & ~np.isnan(ref)
                gate(f"{kind}_{idx}_{win} NaN pattern = s2_parcel_scores.csv", float(same_nan), 1.0, 0)
                gate(f"{kind}_{idx}_{win} max|diff| vs s2_parcel_scores.csv",
                     float(np.max(np.abs(ours[both] - ref[both]))), 0.0, TOL)
    meta = pd.DataFrame({"ID_DPB": ids, "KULTURANAZ_s2": classes})
    for idx in S2_INDICES:
        meta[f"lvl_{idx}_PRE"] = _lvl(X, idx, "PRE")
    meta = meta.merge(cp[["ID_DPB", "KULTURANAZ", "label"]], on="ID_DPB", how="inner")
    gate("S2 class = common_population class (rows equal)", float((meta["KULTURANAZ_s2"] == meta["KULTURANAZ"]).all()), 1.0, 0)
    log(f"  common-population parcels with S2 rows: {len(meta)}")
    groups = {
        "claimed orchards": (meta["KULTURANAZ"] == ORCH) & (meta["label"] == 1),
        "unclaimed orchards": (meta["KULTURANAZ"] == ORCH) & (meta["label"] == 0),
        "vineyards": meta["KULTURANAZ"] == VIN,
        "hop gardens": meta["KULTURANAZ"] == HOP,
    }
    rows = []
    for idx in S2_INDICES:
        col = f"lvl_{idx}_PRE"
        for g, m in groups.items():
            s = summary(meta.loc[m, col], f"{col} {g}")
            rows.append(dict(score=col, group=g, n_group=int(m.sum()), **s))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "m_s2_pre_anomaly_2024.csv", index=False)
    log(out[["score", "group", "n_group", "n", "n_nan_dropped", "median"]].to_string(index=False))


# ---------------------------------------------------------------------------
# F: 2024 dose coefficient vs baseline-year range
# ---------------------------------------------------------------------------
def _range_rows(df: pd.DataFrame, response: str, dose_col: str | None, dose_terms: dict[str, str]) -> list[dict]:
    """2024 coefficient and min/max over 2019-2023 for each class x dose variant x term."""
    rows = []
    m1 = df[df["model"] == "M1"]
    doses = sorted(m1[dose_col].unique()) if dose_col else ["tmi_fdd"]
    for cls in sorted(m1["KULTURANAZ"].unique()):
        for dose in doses:
            sub = m1[(m1["KULTURANAZ"] == cls) & ((m1[dose_col] == dose) if dose_col else True)]
            for label, term in dose_terms.items():
                t = sub[sub["term"] == term].copy()
                t["year"] = t["year"].astype(int)
                ev = t[t["year"] == EVENT_YEAR]
                base = t[t["year"].isin(BASE_YEARS)]
                if ev.empty:
                    continue
                r = dict(response=response, KULTURANAZ=cls, dose_var=dose, term=label,
                         coef_2024=float(ev["coef"].iloc[0]), se_2024=float(ev["se"].iloc[0]),
                         converged_2024=str(ev["converged"].iloc[0]),
                         n_baseline_years=int(len(base)))
                if len(base):
                    r.update(baseline_min=float(base["coef"].min()),
                             baseline_min_year=int(base.loc[base["coef"].idxmin(), "year"]),
                             baseline_max=float(base["coef"].max()),
                             baseline_max_year=int(base.loc[base["coef"].idxmax(), "year"]),
                             n_baseline_not_converged=int((base["converged"].astype(str) != "True").sum()))
                    c = r["coef_2024"]
                    r["position_2024"] = ("below baseline min" if c < r["baseline_min"]
                                          else "above baseline max" if c > r["baseline_max"]
                                          else "within baseline range")
                else:
                    r.update(baseline_min=np.nan, baseline_min_year=np.nan, baseline_max=np.nan,
                             baseline_max_year=np.nan, n_baseline_not_converged=np.nan,
                             position_2024="no baseline years (dose defined for 2024 only)")
                rows.append(r)
    return rows


def f_dose_ranges() -> None:
    """Summary of the 2024 M1 dose terms against the 2019-2023 coefficient range."""
    log("\n== F: 2024 M1 dose coefficients vs baseline-year range")
    rows: list[dict] = []
    d1 = pd.read_csv(RES / "07_dose_response" / "D1_coefficients.csv")
    rows += _range_rows(d1, "AEF log(dist) (07)", "dose_var", {"dose": "dose_z", "dose x GDD": "gdd_z:dose_z"})
    tdr = pd.read_csv(RES / "tessera" / "t02_validate" / "T_dose_response.csv")
    rows += _range_rows(tdr, "TESSERA (t02 Analysis D)", None,
                        {"dose": "tmi_fdd_z", "dose x GDD": "gdd_z:tmi_fdd_z"})
    s2 = pd.read_csv(RES / "10_s2" / "S2_dose_response.csv")
    for sc in sorted(s2["score"].unique()):
        rows += _range_rows(s2[s2["score"] == sc], f"S2 {sc} (10 Step 4)", None,
                            {"dose": "tmi_fdd_z", "dose x GDD": "gdd_z:tmi_fdd_z"})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "f_dose_coef_2024_vs_baseline.csv", index=False)
    log(f"  rows: {len(out)}")


# ---------------------------------------------------------------------------
# G: parcel-years set missing (< 5 pixels)
# ---------------------------------------------------------------------------
def _npx_counts(px: pd.DataFrame, product: str, n_orchards: int) -> list[dict]:
    """Per variant x year: orchards with rows, parcel-years with 1-4 valid pixels (set NaN), valid."""
    rows = []
    for variant in ("V0", "V1"):
        p = px if variant == "V0" else px[px["edge_dist_m"] >= EDGE_DIST_MIN_M]
        n_with_rows = int(p["ID_DPB"].nunique())
        for y in [*BASE_YEARS, EVENT_YEAR]:
            npx = p.groupby("ID_DPB")[f"d{y}"].count()
            rows.append(dict(product=product, variant=variant, year=y, n_orchards_population=n_orchards,
                             n_orchards_with_pixel_rows=n_with_rows,
                             n_orchards_without_pixel_rows=n_orchards - n_with_rows,
                             n_parcel_years_set_missing_npx_lt5=int((npx < MIN_PX).sum()),
                             n_parcel_years_valid=int((npx >= MIN_PX).sum()),
                             median_n_px_all_rows=float(npx.median())))
    return rows


def g_pixel_missing(cp: pd.DataFrame) -> None:
    """Count orchard parcel-years with n_px < 5 as in agg_eval.aggregate (12 and t04 populations)."""
    log("\n== G: pixel parcel-years set missing (n_px < 5), orchards")
    orch_ids = set(cp.loc[cp["KULTURANAZ"] == ORCH, "ID_DPB"])
    dcols = [f"d{y}" for y in [*BASE_YEARS, EVENT_YEAR]]
    aef = pq.read_table(PROC / "agg" / "aef_pixel_distances.parquet",
                        columns=["ID_DPB", *dcols, "edge_dist_m"]).to_pandas()
    aef = aef[aef["ID_DPB"].isin(orch_ids)]
    log(f"  AEF pixel rows of common orchards: {len(aef)} ({aef['ID_DPB'].nunique()} orchards)")
    tes = pq.read_table(PROC / "tessera" / "tessera_pixel_distances.parquet",
                        columns=["ID_DPB", *dcols, "edge_dist_m", "excluded_t02"]).to_pandas()
    n_excl = int(tes["excluded_t02"].sum())
    tes = tes[~tes["excluded_t02"].astype(bool) & tes["ID_DPB"].isin(orch_ids)]
    log(f"  TESSERA pixel rows flagged excluded_t02 (all classes, dropped): {n_excl}; "
        f"rows of common orchards kept: {len(tes)} ({tes['ID_DPB'].nunique()} orchards)")
    gate("AEF orchard pixel rows (12 run_log:46)", float(len(aef)), 1215068.0, 0)
    gate("TESSERA orchard pixel rows (t04 run_log)", float(len(tes)), 1211960.0, 0)
    rows = _npx_counts(aef, "AEF", len(orch_ids)) + _npx_counts(tes, "TESSERA", len(orch_ids))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "g_pixel_parcel_years_missing.csv", index=False)
    log(out.to_string(index=False))

    def get(prod: str, var: str, col: str) -> float:
        return float(out[(out["product"] == prod) & (out["variant"] == var) & (out["year"] == EVENT_YEAR)][col].iloc[0])
    gate("AEF V0 2024 NaN (12 run_log:70)", get("AEF", "V0", "n_parcel_years_set_missing_npx_lt5"), 0.0, 0)
    gate("AEF V1 2024 NaN (12 run_log:87)", get("AEF", "V1", "n_parcel_years_set_missing_npx_lt5"), 329.0, 0)
    gate("AEF V1 parcels with rows (12 run_log:79)", get("AEF", "V1", "n_orchards_with_pixel_rows"), 4220.0, 0)
    gate("TESSERA V0 2024 NaN (t04 run_log:222)", get("TESSERA", "V0", "n_parcel_years_set_missing_npx_lt5"), 1.0, 0)
    gate("TESSERA V1 2024 NaN (t04 run_log:239)", get("TESSERA", "V1", "n_parcel_years_set_missing_npx_lt5"), 330.0, 0)
    gate("TESSERA V1 parcels with rows (t04 run_log:231)", get("TESSERA", "V1", "n_orchards_with_pixel_rows"), 4222.0, 0)


def main() -> None:
    """Compute every digest descriptive and write the log."""
    OUT.mkdir(parents=True, exist_ok=True)
    log(f"compute_descriptives.py (computed for digest); run dir {RUN}")
    cp = common_population()
    a_positive_control(cp)
    b_exposure(cp)
    tables = _score_tables(cp)
    c_orchard_distributions(tables)
    i_class_distributions(tables)
    e_s2_anomalies()
    f_dose_ranges()
    g_pixel_missing(cp)
    m_s2_pre_anomalies(cp)
    log(f"\nGATES TOTAL: {sum(1 for x in _LOG if x.startswith('  GATE '))}")
    log(f"GATES FAILED: {len(_GATE_FAIL)} {_GATE_FAIL}")
    (OUT / "compute_descriptives.log").write_text("\n".join(_LOG) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
