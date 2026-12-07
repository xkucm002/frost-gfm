"""Assemble the plotted quantities from the archived R2b outputs.

Shared by phase0_check.py and the figure scripts, so the values that pass
Phase 0 are exactly the values written to figures/figNN_data.csv.

Nothing here recomputes an AUC, a bootstrap interval, a score or a model.
The only computations are descriptive medians / quartiles of existing
parcel-level scores (Fig. 6), a re-derivation of existing descriptive
medians that is used as a gate (Fig. 3) and counts of common orchards per
district (Fig. 1b).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from inputs import CLASSES, ORCHARD, P, YEAR_EVENT, YEARS_BASE, load_common, load_eligible, read_csv

PRODUCTS = ("AEF", "TESSERA")


# --------------------------------------------------------------------------- Fig. 1b
# Disclosure rule for district rows (2026-12-07): claimed and unclaimed counts and the share of
# claimed orchards are published only where a district has >= 5 claimed AND >= 5 unclaimed common
# orchards (0 included in "fewer"); n_orchards (public LPIS) is always published.
DISTRICT_MIN = 5


def orchards_by_district() -> pd.DataFrame:
    """Common orchards per district (OKRES_KOD), before suppression.

    One row per district with at least one common orchard: OKRES_KOD, n_orchards,
    n_claimed (orchards with label 1), n_unclaimed (label 0) and eligible (in
    common_eligible_districts.csv). Phase 0 checks the totals; fig01_study_area.py
    suppresses the cells of districts that fail district_published() before writing.
    """
    com = load_common()
    orch = com[com["KULTURANAZ"] == ORCHARD]
    if not orch["label"].isin([0, 1]).all():
        raise ValueError("common orchards: label is not 0/1")
    out = (orch.groupby("OKRES_KOD")
               .agg(n_orchards=("label", "size"), n_claimed=("label", "sum"))
               .reset_index())
    out["OKRES_KOD"] = out["OKRES_KOD"].astype(int)
    out["n_orchards"] = out["n_orchards"].astype(int)
    out["n_claimed"] = out["n_claimed"].astype(int)
    out["n_unclaimed"] = out["n_orchards"] - out["n_claimed"]
    out["eligible"] = out["OKRES_KOD"].isin(load_eligible())
    return out.sort_values("OKRES_KOD").reset_index(drop=True)


def district_published(n_claimed: pd.Series, n_unclaimed: pd.Series) -> pd.Series:
    """True where a district's claim counts and share may be published (>= 5 claimed and >= 5 unclaimed)."""
    return (n_claimed >= DISTRICT_MIN) & (n_unclaimed >= DISTRICT_MIN)


# --------------------------------------------------------------------------- Fig. 3 (file fig02_gdd_frost_dose)
SEASON_VARS = {"gdd": "GDD 1 Jan-16 Apr", "tmi_fdd": "air-frost dose (TMI) 1 Apr-15 May",
               "tpm_fdd": "ground-frost dose (TPM) 1 Apr-15 May"}


def season_orchards() -> pd.DataFrame:
    """Median and quartiles of GDD and frost doses per year, common-population orchards.

    Computed directly from the parcel-level table data/processed/frost_dose_parcels.csv
    (06 output, sha256 in the R2b manifest): one row per (ID_DPB, year); orchards of the
    common population; NaN values are dropped and counted; quartiles by linear
    interpolation (pandas default). Returns one row per (variable, year) with
    n, n_nan_dropped, median, p25, p75.
    """
    com = load_common()
    ids = set(com.loc[com["KULTURANAZ"] == ORCHARD, "ID_DPB"])
    fd = read_csv(P["frost_dose"], usecols=["ID_DPB", "year", *SEASON_VARS])
    if fd.duplicated(["ID_DPB", "year"]).any():
        raise ValueError("frost_dose_parcels.csv: duplicated (ID_DPB, year)")
    fd = fd[fd["ID_DPB"].isin(ids)]
    rows = []
    for (year, var), g in fd.melt(id_vars=["ID_DPB", "year"], value_vars=list(SEASON_VARS)) \
            .groupby(["year", "variable"]):
        v = g["value"].dropna()
        rows.append({"year": int(year), "variable": var, "definition": SEASON_VARS[var], "unit": "degC*d",
                     "n": len(v), "n_nan_dropped": int(g["value"].isna().sum()),
                     "median": v.median(), "p25": v.quantile(0.25), "p75": v.quantile(0.75)})
    return pd.DataFrame(rows).sort_values(["variable", "year"]).reset_index(drop=True)


def season_orchards_step17() -> pd.DataFrame:
    """The same medians / quartiles as written by step 17 (season_by_year_class.csv); gate only."""
    s = read_csv(P["season"])
    s = s[(s["population"] == "common") & (s["KULTURANAZ"] == ORCHARD) & s["variable"].isin(SEASON_VARS)]
    return s[["year", "variable", "n", "n_nan_dropped", "median", "p25", "p75"]].reset_index(drop=True)


# --------------------------------------------------------------------------- Fig. 4
def _main_rows(product: str) -> pd.DataFrame:
    df = read_csv(P["aef_main" if product == "AEF" else "tes_main"])
    return df[df["metric"] == "cosine"]


def auc_by_year() -> pd.DataFrame:
    """Within-district AUC per year, parcel-mean series (p_Y, m-bar) and V0 pixel-mean series.

    Parcel series: 13 / t05 MAIN_auc_two_stage.csv, cosine; p_Y = loo_d_Y (2019-2023),
    m-bar = d_event_m (2024). V0 series: 12 / t04 AGG_auc.csv, score pmean_V0, kind raw
    (2019-2023 pseudo-event, 2024 = five-year centroid). CIs: two-stage percentile.
    """
    rows = []
    for prod in PRODUCTS:
        main = _main_rows(prod)
        suf = "" if prod == "AEF" else "_cosine"
        for y in YEARS_BASE + [YEAR_EVENT]:
            score = f"loo_d_{y}{suf}" if y < YEAR_EVENT else "d_event_m"
            r = main[(main["score"] == score) & (main["year"] == y)]
            if len(r) != 1:
                raise ValueError(f"{prod} {score} {y}: {len(r)} rows in MAIN_auc_two_stage.csv")
            r = r.iloc[0]
            rows.append({"product": prod, "series": "parcel mean", "year": y, "score": score,
                         "estimand": "p_Y" if y < YEAR_EVENT else "m_bar", "n": r["n"],
                         "n_claimed": r["n_damaged"], "n_districts": r["n_eligible"], "auc": r["auc"],
                         "ci_low": r["ci_low_two_stage"], "ci_high": r["ci_high_two_stage"],
                         "source": "aef_main" if prod == "AEF" else "tes_main"})
        agg = read_csv(P["aef_agg" if prod == "AEF" else "tes_agg"])
        agg = agg[(agg["score"] == "pmean_V0") & (agg["kind"] == "raw")]
        for y in YEARS_BASE + [YEAR_EVENT]:
            r = agg[agg["year"] == y]
            if len(r) != 1:
                raise ValueError(f"{prod} pmean_V0 {y}: {len(r)} rows in AGG_auc.csv")
            r = r.iloc[0]
            rows.append({"product": prod, "series": "V0 pixel mean", "year": y, "score": "pmean_V0",
                         "estimand": "p_Y" if y < YEAR_EVENT else "five-year centroid", "n": r["n"],
                         "n_claimed": r["n_damaged"], "n_districts": r["n_eligible_districts"],
                         "auc": r["auc"], "ci_low": r["ci_low_two_stage"], "ci_high": r["ci_high_two_stage"],
                         "source": "aef_agg" if prod == "AEF" else "tes_agg"})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- Fig. 5
WINDOWS = ["POST1", "POST2", "SUMMER"]
INDICES = ["NDVI", "CIre"]
ANOMALIES = ["lvl", "did"]
ANOMALY_LABEL = {"lvl": "level", "did": "DiD"}


def s2_rows() -> pd.DataFrame:
    """Sentinel-2 vs embedding m-bar on the same parcels, districts and bootstrap replicates.

    Source: 13 MAIN_s2_paired.csv (S2 vs AEF) and t05 MAIN_s2_paired.csv (S2 vs TESSERA).
    Rows ordered by window -> index -> anomaly.
    """
    a = read_csv(P["aef_s2"])
    t = read_csv(P["tes_s2"])
    m = a.merge(t, on="s2_score", suffixes=("", "_t"), validate="one_to_one")
    parts = m["s2_score"].str.extract(r"^(lvl|did)_(NDVI|CIre)_(POST1|POST2|SUMMER)_eventm$")
    m["anomaly"], m["index"], m["window"] = parts[0], parts[1], parts[2]
    if m[["anomaly", "index", "window"]].isna().any().any():
        raise ValueError("unparsed s2_score in MAIN_s2_paired.csv")
    order = {(w, i, an): k for k, (w, i, an) in
             enumerate((w, i, an) for w in WINDOWS for i in INDICES for an in ANOMALIES)}
    m["row"] = [order[(w, i, an)] + 1 for w, i, an in zip(m["window"], m["index"], m["anomaly"])]
    out = pd.DataFrame({
        "row": m["row"], "s2_score": m["s2_score"], "window": m["window"], "index": m["index"],
        "anomaly": m["anomaly"].map(ANOMALY_LABEL),
        "n_orchards": m["n"], "n_claimed": m["n_damaged"], "n_districts": m["n_eligible"],
        "s2_auc": m["s2_auc"], "s2_ci_low": m["s2_ci_low_two_stage"], "s2_ci_high": m["s2_ci_high_two_stage"],
        "aef_auc": m["aef_auc"], "aef_ci_low": m["aef_ci_low_two_stage"], "aef_ci_high": m["aef_ci_high_two_stage"],
        "tes_auc": m["tessera_auc"], "tes_ci_low": m["tessera_ci_low_two_stage"],
        "tes_ci_high": m["tessera_ci_high_two_stage"],
        "diff_s2_aef": m["diff_s2_minus_aef"], "diff_s2_aef_low": m["diff_ci_low_two_stage"],
        "diff_s2_aef_high": m["diff_ci_high_two_stage"],
        "diff_s2_tes": m["diff_s2_minus_tessera"], "diff_s2_tes_low": m["diff_ci_low_two_stage_t"],
        "diff_s2_tes_high": m["diff_ci_high_two_stage_t"],
        # gate columns: the S2 side must be identical in both files
        "_s2_auc_t": m["s2_auc_t"], "_s2_lo_t": m["s2_ci_low_two_stage_t"], "_s2_hi_t": m["s2_ci_high_two_stage_t"],
        "_n_t": m["n_t"], "_nelig_t": m["n_eligible_t"], "_distr": m["eligible_districts"],
        "_distr_t": m["eligible_districts_t"],
    })
    return out.sort_values("row").reset_index(drop=True)


# --------------------------------------------------------------------------- Fig. 6
def class_medians() -> pd.DataFrame:
    """Median and IQR of the cosine change score per class and year, common population.

    p_Y (loo_d_Y) for 2019-2023, m-bar (d_event_m) for 2024. AEF: 04 parcel_scores.csv;
    TESSERA: t02 tessera_parcel_scores.csv (``*_cosine``). NaNs are dropped and counted.
    """
    com = load_common()[["ID_DPB", "KULTURANAZ"]]
    rows = []
    for prod in PRODUCTS:
        suf = "" if prod == "AEF" else "_cosine"
        cols = {y: f"loo_d_{y}{suf}" for y in YEARS_BASE} | {YEAR_EVENT: f"d_event_m{suf}"}
        sc = read_csv(P["aef_scores" if prod == "AEF" else "tes_scores"], usecols=["ID_DPB", *cols.values()])
        if sc["ID_DPB"].duplicated().any():
            raise ValueError(f"{prod}: duplicated ID_DPB in parcel scores")
        d = com.merge(sc, on="ID_DPB", how="left", validate="one_to_one")
        for cls in CLASSES:
            g = d[d["KULTURANAZ"] == cls]
            for y, c in cols.items():
                v = g[c].dropna()
                rows.append({"product": prod, "class": cls, "year": y, "score": c,
                             "estimand": "p_Y" if y < YEAR_EVENT else "m_bar", "n": len(v),
                             "n_nan_dropped": int(g[c].isna().sum()), "median": v.median(),
                             "q25": v.quantile(0.25), "q75": v.quantile(0.75)})
    return pd.DataFrame(rows)


def class_medians_reference() -> pd.DataFrame:
    """p_Y medians / quartiles already written by 04 and t02 (gate for class_medians)."""
    a = read_csv(P["aef_desc"])
    a = a[a["variable"].str.startswith("loo_d_")].copy()
    a["year"] = a["variable"].str[-4:].astype(int)
    a["product"] = "AEF"
    t = read_csv(P["tes_desc"])
    t = t[t["variable"] == "loo_d"].copy()
    t["product"] = "TESSERA"
    keep = ["product", "KULTURANAZ", "year", "n", "median", "q25", "q75"]
    return pd.concat([a[keep], t[keep]]).rename(columns={"KULTURANAZ": "class"})


# --------------------------------------------------------------------------- Fig. 7
def a1_profile() -> pd.DataFrame:
    """Event-time profile of the positive control (all classes), both products.

    Source: 13 / t05 A1_event_time_profile.csv (change years 2020-2024, primary; two-stage
    cluster-bootstrap CI).
    """
    out = []
    for prod in PRODUCTS:
        df = read_csv(P["aef_a1_profile" if prod == "AEF" else "tes_a1_profile"])
        df = df[df["model"] == prod]
        out.append(pd.DataFrame({"product": prod, "k": df["k"], "level_used": df["level_used"],
                                 "n_strata": df["n_eligible_strata"], "n_pos": df["n_pos"],
                                 "n_neg": df["n_neg"], "auc": df["auc"], "ci_low": df["ci_low_two_stage"],
                                 "ci_high": df["ci_high_two_stage"], "change_years": df["change_years"]}))
    return pd.concat(out).sort_values(["product", "k"]).reset_index(drop=True)


def a1_n_districts(product: str) -> int:
    """Districts carrying eligible A1 strata (15 district_weights.csv, estimand A1, post hoc file)."""
    w = read_csv(P["district_weights"])
    return int(w[(w["model"] == product) & (w["estimand"] == "A1")]["OKRES_KOD"].nunique())


def max_abs_diff(a: pd.Series, b: pd.Series) -> float:
    """Max |a - b| over aligned values (NaN-safe; NaN on one side only counts as inf)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    both_nan = np.isnan(a) & np.isnan(b)
    d = np.abs(a - b)
    d[both_nan] = 0.0
    d[np.isnan(d)] = np.inf
    return float(d.max()) if len(d) else 0.0
