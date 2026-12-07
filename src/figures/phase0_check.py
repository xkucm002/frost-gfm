"""Phase 0 for the manuscript figures: locate inputs, verify checksums, check expected values.

Read-only with respect to the repository; writes only
  figures/phase0_inputs.csv   figure | quantity | file | columns | n rows | sha256 status
  figures/phase0_checks.csv   figure | quantity | expected | found | tolerance | PASS/FAIL
Exit code 0 if every check passes and every input exists, 1 otherwise.

The expected values are the manuscript numbers given in the figure task; they
are never edited to make a check pass. Tolerances: +-0.0005 for AUCs, contrasts
and cosine medians; +-0.5 degC*d for GDD and doses; exact for counts.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass

sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyogrio  # noqa: E402

import data as D  # noqa: E402
from inputs import (BOUNDARIES, CLASSES, FIG_DIR, ORCHARD, P, PRAGUE_VUSC_KOD, REPO, RUIAN_ENCODING,  # noqa: E402
                    YEAR_EVENT, YEARS_BASE,
                    load_common, load_eligible, qualifying_tmi_stations, read_csv, recorded_sha256, rel,
                    sha256, station_positions)

TOL_AUC = 0.0005
TOL_DOSE = 0.5


@dataclass
class Check:
    figure: str
    quantity: str
    expected: str
    found: str
    tolerance: str
    status: str


CHECKS: list[Check] = []
INPUTS: list[dict] = []


def _fmt(x: float) -> str:
    return repr(float(x)) if not float(x).is_integer() else str(int(x))


def check_value(fig: str, qty: str, expected: float, found: float, tol: float) -> None:
    """One scalar vs its expected value."""
    ok = bool(np.isfinite(found) and abs(found - expected) <= tol + 1e-12)
    CHECKS.append(Check(fig, qty, f"{expected:g}", _fmt(found), f"±{tol:g}" if tol else "exact",
                        "PASS" if ok else "FAIL"))


def check_ci(fig: str, qty: str, expected: tuple[float, float, float], found: tuple[float, float, float],
             tol: float = TOL_AUC) -> None:
    """Point and 95 % interval vs expected (all three within tol)."""
    ok = all(np.isfinite(f) and abs(f - e) <= tol + 1e-12 for e, f in zip(expected, found))
    CHECKS.append(Check(fig, qty, f"{expected[0]:g} [{expected[1]:g}, {expected[2]:g}]",
                        f"{_fmt(found[0])} [{_fmt(found[1])}, {_fmt(found[2])}]", f"±{tol:g}",
                        "PASS" if ok else "FAIL"))


def check_range(fig: str, qty: str, expected: tuple[float, float], values: pd.Series, tol: float) -> None:
    """min and max of ``values`` vs an expected range."""
    lo, hi = float(np.min(values)), float(np.max(values))
    ok = abs(lo - expected[0]) <= tol + 1e-12 and abs(hi - expected[1]) <= tol + 1e-12
    CHECKS.append(Check(fig, qty, f"{expected[0]:g} to {expected[1]:g}", f"{_fmt(lo)} to {_fmt(hi)}",
                        f"±{tol:g}" if tol else "exact", "PASS" if ok else "FAIL"))


def check_gate(fig: str, qty: str, ok: bool, found: str) -> None:
    """Internal consistency gate between two archived files (not a manuscript number)."""
    CHECKS.append(Check(fig, qty, "consistent", found, "gate", "PASS" if ok else "FAIL"))


def add_input(fig: str, qty: str, path, cols: str, n_rows) -> None:
    INPUTS.append({"figure": fig, "quantity": qty, "file": rel(path) if path else "MISSING",
                   "columns": cols, "n_rows": n_rows})


def ci(r: pd.Series) -> tuple[float, float, float]:
    return float(r["auc"]), float(r["ci_low"]), float(r["ci_high"])


# --------------------------------------------------------------------------- counts / Fig. 1
def phase_counts_fig1() -> None:
    com = load_common()
    elig = load_eligible()
    orch = com[com["KULTURANAZ"] == ORCHARD]
    add_input("Fig1,all", "common population: class, district, claim label", P["common_population"],
              "ID_DPB, KULTURANAZ, OKRES_KOD, label, in_common", len(com))
    add_input("Fig1,all", "eligible districts", P["eligible_districts"], "OKRES_KOD", len(elig))
    check_value("counts", "common population (parcels)", 18633, len(com), 0)
    for cls, exp in (("vinice", 11428), (ORCHARD, 4792), ("chmelnice", 2413)):
        check_value("counts", f"{CLASSES[cls].lower()} (parcels)", exp, int((com["KULTURANAZ"] == cls).sum()), 0)
    check_value("counts", "claimed orchards", 2219, int(orch["label"].eq(1).sum()), 0)
    check_value("counts", "eligible districts", 19, len(elig), 0)
    check_value("counts", "orchards in eligible districts", 3040, int(orch["OKRES_KOD"].isin(elig).sum()), 0)

    # Fig. 1b district table (data.orchards_by_district). The data file shows n_claimed and
    # n_unclaimed only where both are >= 5 (data.district_published); the sums add the published
    # and the suppressed districts, the suppressed counts are computed here and not written out.
    dist = D.orchards_by_district()
    pub = D.district_published(dist["n_claimed"], dist["n_unclaimed"])
    check_value("Fig1", "claimed orchards summed over districts (published + suppressed)", 2219,
                int(dist.loc[pub, "n_claimed"].sum()) + int(dist.loc[~pub, "n_claimed"].sum()), 0)
    check_value("Fig1", "orchards summed over districts (published + suppressed)", 4792,
                int(dist.loc[pub, "n_orchards"].sum()) + int(dist.loc[~pub, "n_orchards"].sum()), 0)
    check_value("Fig1", "eligible districts in the district table", 19, int(dist["eligible"].sum()), 0)
    check_value("Fig1", "orchards in eligible districts (district table)", 3040,
                int(dist.loc[dist["eligible"], "n_orchards"].sum()), 0)
    n_el_pub = int((dist["eligible"] & pub).sum())
    check_gate("Fig1", "eligible districts all published (>= 5 claimed and >= 5 unclaimed orchards)",
               n_el_pub == len(elig), f"{n_el_pub} of {len(elig)} published")

    # LPIS parcels (geometry for centroids)
    info = pyogrio.read_info(P["lpis_gpkg"])
    ids = pyogrio.read_dataframe(P["lpis_gpkg"], columns=["ID_DPB"], read_geometry=False)["ID_DPB"]
    n_found = int(com["ID_DPB"].isin(ids).sum())
    add_input("Fig1", "parcel polygons (centroids)", P["lpis_gpkg"], f"ID_DPB, geometry ({info['crs']})", n_found)
    check_gate("Fig1", "common-population ID_DPB found in LPIS gpkg; CRS EPSG:5514",
               n_found == len(com) and info["crs"] == "EPSG:5514",
               f"{n_found} of {len(com)}; {info['crs']}; {info['features']} features")

    # CHMI stations qualifying for daily TMI in 2024 (1 Apr-15 May, >= 90 % of days)
    q, n_days = qualifying_tmi_stations()
    cv = read_csv(P["interp_cv"])
    n_cv = int(cv[(cv["field"] == "tmi") & (cv["window"] == "primary") & (cv["year"] == YEAR_EVENT)]
               ["n_qualifying_stations"].iloc[0])
    pos = station_positions(q)
    n_pos = int(pos[["lat", "lon"]].notna().all(axis=1).sum())
    add_input("Fig1", f"qualifying TMI stations 2024 ({n_days} days, >= 90 %)", P["chmi_daily"],
              "WSI, date, element == TMI", len(q))
    add_input("Fig1", "station positions", P["chmi_meta1"], "WSI, GEOGR1 (lon), GEOGR2 (lat), BEGIN/END_DATE", n_pos)
    add_input("Fig1", "n qualifying stations (gate)", P["interp_cv"],
              "n_qualifying_stations (tmi, primary, 2024)", 1)
    check_gate("Fig1", "qualifying TMI stations 2024 = interp_cv.csv; all with position",
               len(q) == n_cv and n_pos == len(q), f"{len(q)} recomputed, {n_cv} in interp_cv.csv, {n_pos} with position")

    # Boundaries (RÚIAN): files, checksums, CRS, and the attribute join OKRES_KOD = KOD
    for key, label in (("districts", "okres boundaries (OKRESY_P)"), ("regions", "kraj boundaries (VUSC_P)"),
                       ("country", "Czechia outline (STATY_P)")):
        path = BOUNDARIES.get(key)
        ok = path is not None and path.exists()
        if not ok:
            add_input("Fig1", label, None, "geometry", 0)
            CHECKS.append(Check("Fig1", f"input file: {label}", "file in repository", "NOT FOUND", "exists", "FAIL"))
            continue
        bi = pyogrio.read_info(path, encoding=RUIAN_ENCODING)
        add_input("Fig1", label, path, f"KOD, NAZEV, geometry ({bi['crs']}, cp1250)", int(bi["features"]))
        CHECKS.append(Check("Fig1", f"input file: {label}", "file in repository, EPSG:5514",
                            f"{rel(path)}; {bi['crs']}", "exists", "PASS" if bi["crs"] == "EPSG:5514" else "FAIL"))
        add_input("Fig1", f"{label}: attribute table", path.with_suffix(".dbf"), "KOD, NAZEV", int(bi["features"]))
    if all(BOUNDARIES.get(k) is not None and BOUNDARIES[k].exists() for k in ("districts", "regions", "country")):
        okr = pyogrio.read_dataframe(BOUNDARIES["districts"], encoding=RUIAN_ENCODING, read_geometry=False)
        okr["KOD"] = okr["KOD"].astype(int)
        vusc = pyogrio.read_dataframe(BOUNDARIES["regions"], encoding=RUIAN_ENCODING, read_geometry=False)
        staty = pyogrio.read_dataframe(BOUNDARIES["country"], encoding=RUIAN_ENCODING, read_geometry=False)
        check_gate("Fig1", "state layer has 1 feature; kraj layer has Prague (KOD 19)",
                   len(staty) == 1 and (vusc["KOD"].astype(int) == PRAGUE_VUSC_KOD).sum() == 1,
                   f"{len(staty)} state feature ({staty['NAZEV'].iloc[0]}); "
                   f"VUSC KOD 19 = {vusc.loc[vusc['KOD'].astype(int) == 19, 'NAZEV'].tolist()}")
        codes = set(okr["KOD"])
        per = com.groupby("OKRES_KOD").agg(n_parcels=("ID_DPB", "size"),
                                           n_orchards=("KULTURANAZ", lambda s: int((s == ORCHARD).sum())))
        per.index = per.index.astype(int)
        per["matched"] = per.index.isin(codes)
        per["eligible"] = per.index.isin(elig)
        per = per.join(okr.set_index("KOD")["NAZEV"]).reset_index().rename(columns={"index": "OKRES_KOD"})
        per.to_csv(FIG_DIR / "fig01_district_codes.csv", index=False)
        unmatched = per[~per["matched"]]
        check_value("Fig1", "distinct OKRES_KOD in common population", 75, len(per), 0)
        CHECKS.append(Check("Fig1", "OKRES_KOD matched to RÚIAN OKRESY_P.KOD (all districts)", "75 of 75",
                            f"{int(per['matched'].sum())} of {len(per)}; unmatched: "
                            + (", ".join(f"{int(r.OKRES_KOD)} ({int(r.n_parcels)} parcels)"
                                         for r in unmatched.itertuples()) or "none"),
                            "exact", "PASS" if unmatched.empty and len(per) == 75 else "FAIL"))
        n_el = len(set(elig) & codes)
        check_value("Fig1", "eligible districts matched to RÚIAN KOD", 19, n_el, 0)
        orch_d = per[per["n_orchards"] > 0]
        check_value("Fig1", "districts with orchards matched to RÚIAN KOD", 75, int(orch_d["matched"].sum()), 0)
        check_value("Fig1", "districts with orchards (common population)", 75, len(orch_d), 0)


# --------------------------------------------------------------------------- Fig. 3 (file fig02_gdd_frost_dose)
def phase_fig2() -> None:
    s = D.season_orchards()   # computed from frost_dose_parcels.csv (the Fig. 3 source)
    add_input("Fig3", "median and IQR of GDD, TMI and TPM dose per year (common orchards)", P["frost_dose"],
              "ID_DPB, year, gdd, tmi_fdd, tpm_fdd (rows of the 4,792 common orchards)", int(s["n"].sum()))
    r = D.season_orchards_step17()
    add_input("Fig3", "gate: same medians written by step 17", P["season"],
              "median, p25, p75 (population=common, KULTURANAZ=ovocný sad, variable=gdd|tmi_fdd|tpm_fdd)", len(r))
    m = s.merge(r, on=["year", "variable"], suffixes=("", "_17"))
    diff = max(D.max_abs_diff(m[c], m[f"{c}_17"]) for c in ("median", "p25", "p75"))
    check_gate("Fig3", "medians/quartiles from frost_dose_parcels.csv = step 17 season_by_year_class.csv",
               len(m) == 18 and diff <= 1e-9 and (m["n"] == m["n_17"]).all(), f"18 rows, max |diff| {diff:.3g}")
    check_gate("Fig3", "every common orchard has a value in every year (n = 4,792, 0 NaN)",
               bool((s["n"] == 4792).all() and (s["n_nan_dropped"] == 0).all()),
               f"n per (year, variable) {int(s['n'].min())}-{int(s['n'].max())}; NaN {int(s['n_nan_dropped'].sum())}")

    def med(var: str, years) -> pd.Series:
        return s[(s["variable"] == var) & s["year"].isin(years)].set_index("year")["median"]

    check_value("Fig3", "GDD 2024 (median)", 300, med("gdd", [2024]).iloc[0], TOL_DOSE)
    check_range("Fig3", "GDD 2019-2023 (medians)", (67, 135), med("gdd", YEARS_BASE), TOL_DOSE)
    check_value("Fig3", "air-frost dose 2024", 6.7, med("tmi_fdd", [2024]).iloc[0], TOL_DOSE)
    check_value("Fig3", "air-frost dose 2019", 4.0, med("tmi_fdd", [2019]).iloc[0], TOL_DOSE)
    check_range("Fig3", "air-frost dose 2020-2023", (15, 23), med("tmi_fdd", [2020, 2021, 2022, 2023]), TOL_DOSE)
    check_value("Fig3", "ground-level dose 2024", 25, med("tpm_fdd", [2024]).iloc[0], TOL_DOSE)
    check_range("Fig3", "ground-level dose 2019-2023", (35, 97), med("tpm_fdd", YEARS_BASE), TOL_DOSE)


# --------------------------------------------------------------------------- Fig. 4
def phase_fig4() -> None:
    a = D.auc_by_year()
    for src in ("aef_main", "tes_main", "aef_agg", "tes_agg"):
        sub = a[a["source"] == src]
        cols = "score, year, auc, ci_low_two_stage, ci_high_two_stage, n, n_damaged, " + \
            ("n_eligible (metric=cosine)" if "main" in src else "n_eligible_districts (score=pmean_V0, kind=raw)")
        add_input("Fig4", f"{sub['product'].iloc[0]} {sub['series'].iloc[0]} AUC by year", P[src], cols, len(sub))

    def row(prod: str, series: str, year: int) -> pd.Series:
        return a[(a["product"] == prod) & (a["series"] == series) & (a["year"] == year)].iloc[0]

    check_ci("Fig4", "AEF m̄ 2024", (0.519, 0.469, 0.577), ci(row("AEF", "parcel mean", 2024)))
    check_ci("Fig4", "TESSERA m̄ 2024", (0.581, 0.525, 0.625), ci(row("TESSERA", "parcel mean", 2024)))
    check_ci("Fig4", "TESSERA p_2019", (0.577, 0.526, 0.616), ci(row("TESSERA", "parcel mean", 2019)))
    check_ci("Fig4", "TESSERA p_2023", (0.527, 0.486, 0.575), ci(row("TESSERA", "parcel mean", 2023)))
    pa = a[(a["product"] == "AEF") & (a["series"] == "parcel mean") & (a["year"] < YEAR_EVENT)]["auc"]
    check_range("Fig4", "AEF p_Y 2019-2023 (range)", (0.488, 0.506), pa, TOL_AUC)
    check_ci("Fig4", "AEF V0 pixel mean 2024", (0.540, 0.491, 0.595), ci(row("AEF", "V0 pixel mean", 2024)))
    check_ci("Fig4", "TESSERA V0 pixel mean 2024", (0.595, 0.539, 0.637), ci(row("TESSERA", "V0 pixel mean", 2024)))
    v0 = a[a["series"] == "V0 pixel mean"]
    check_gate("Fig4", "V0 pixel-mean AUC and two-stage CI present for every year 2019-2024, both products",
               len(v0) == 12 and v0[["auc", "ci_low", "ci_high"]].notna().all().all(),
               f"{len(v0)} rows, {int(v0[['auc', 'ci_low', 'ci_high']].notna().all(axis=1).sum())} complete")


# --------------------------------------------------------------------------- Fig. 5
def phase_fig5() -> None:
    s = D.s2_rows()
    add_input("Fig5", "S2 vs AEF m̄ on S2 parcels (AUCs, paired difference)", P["aef_s2"],
              "s2_score, n, n_eligible, s2_auc, s2_ci_*, aef_auc, aef_ci_*, diff_s2_minus_aef, diff_ci_*", len(s))
    add_input("Fig5", "S2 vs TESSERA m̄ on S2 parcels (AUCs, paired difference)", P["tes_s2"],
              "s2_score, n, n_eligible, s2_auc, s2_ci_*, tessera_auc, tessera_ci_*, diff_s2_minus_tessera, diff_ci_*",
              len(s))
    same = (len(s) == 12 and D.max_abs_diff(s["s2_auc"], s["_s2_auc_t"]) == 0
            and D.max_abs_diff(s["s2_ci_low"], s["_s2_lo_t"]) == 0 and D.max_abs_diff(s["s2_ci_high"], s["_s2_hi_t"]) == 0
            and (s["n_orchards"] == s["_n_t"]).all() and (s["n_districts"] == s["_nelig_t"]).all()
            and (s["_distr"] == s["_distr_t"]).all())
    check_gate("Fig5", "S2 side (AUC, CI, n, districts) identical in the AEF and TESSERA paired files", same,
               f"{len(s)} rows")
    check_range("Fig5", "S2 AUC (12 scores)", (0.459, 0.478), s["s2_auc"], TOL_AUC)
    check_range("Fig5", "S2 CI lower bounds", (0.407, 0.437), s["s2_ci_low"], TOL_AUC)
    check_range("Fig5", "S2 CI upper bounds", (0.510, 0.551), s["s2_ci_high"], TOL_AUC)
    check_range("Fig5", "paired AEF m̄ AUC", (0.520, 0.528), s["aef_auc"], TOL_AUC)
    check_range("Fig5", "paired TESSERA m̄ AUC", (0.548, 0.582), s["tes_auc"], TOL_AUC)
    check_range("FigS8", "S2 − AEF", (-0.069, -0.041), s["diff_s2_aef"], TOL_AUC)
    check_range("FigS8", "S2 − TESSERA", (-0.112, -0.074), s["diff_s2_tes"], TOL_AUC)
    n_excl = int(((s["diff_s2_tes_high"] < 0) | (s["diff_s2_tes_low"] > 0)).sum())
    check_value("FigS8", "S2 − TESSERA intervals excluding 0 (of 12)", 9, n_excl, 0)
    check_range("Fig5", "districts per score", (17, 19), s["n_districts"], 0)


# --------------------------------------------------------------------------- Fig. 6
def phase_fig6() -> None:
    c = D.class_medians()
    add_input("Fig6", "AEF parcel cosine scores (common population)", P["aef_scores"],
              "ID_DPB, loo_d_2019..2023, d_event_m", int(c[(c["product"] == "AEF") & (c["year"] == 2024)]["n"].sum()))
    add_input("Fig6", "TESSERA parcel cosine scores (common population)", P["tes_scores"],
              "ID_DPB, loo_d_2019..2023_cosine, d_event_m_cosine",
              int(c[(c["product"] == "TESSERA") & (c["year"] == 2024)]["n"].sum()))
    ref = D.class_medians_reference()
    add_input("Fig6", "gate: p_Y medians written by 04", P["aef_desc"], "KULTURANAZ, variable=loo_d_Y, median, q25, q75",
              int((ref["product"] == "AEF").sum()))
    add_input("Fig6", "gate: p_Y medians written by t02", P["tes_desc"], "KULTURANAZ, year, variable=loo_d, median, q25, q75",
              int((ref["product"] == "TESSERA").sum()))
    m = c.merge(ref, on=["product", "class", "year"], suffixes=("", "_ref"))
    diff = max(D.max_abs_diff(m[k], m[f"{k}_ref"]) for k in ("median", "q25", "q75"))
    check_gate("Fig6", "p_Y medians/quartiles = 04 descriptive_by_class.csv and t02 T_year_level.csv",
               len(m) == 30 and diff <= 1e-12 and (m["n"] == m["n_ref"]).all(), f"{len(m)} rows, max |diff| {diff:.3g}")
    nan_total = int(c["n_nan_dropped"].sum())
    check_gate("Fig6", "NaN scores in the common population (dropped and counted)", True, f"{nan_total} NaN")

    def med(prod: str, cls: str, years) -> pd.Series:
        return c[(c["product"] == prod) & (c["class"] == cls) & c["year"].isin(years)]["median"]

    other = [2019, 2020, 2022, 2023]
    check_value("Fig6", "AEF vineyards m̄ 2024", 0.035, med("AEF", "vinice", [2024]).iloc[0], TOL_AUC)
    check_value("Fig6", "AEF vineyards p_2021", 0.037, med("AEF", "vinice", [2021]).iloc[0], TOL_AUC)
    check_range("Fig6", "AEF vineyards other baseline years", (0.023, 0.031), med("AEF", "vinice", other), TOL_AUC)
    check_value("Fig6", "AEF hop gardens p_2021", 0.067, med("AEF", "chmelnice", [2021]).iloc[0], TOL_AUC)
    check_range("Fig6", "AEF hop gardens other baseline years", (0.021, 0.026), med("AEF", "chmelnice", other), TOL_AUC)
    check_value("Fig6", "AEF hop gardens m̄ 2024", 0.023, med("AEF", "chmelnice", [2024]).iloc[0], TOL_AUC)
    check_value("Fig6", "TESSERA hop gardens p_2021", 0.145, med("TESSERA", "chmelnice", [2021]).iloc[0], TOL_AUC)
    check_range("Fig6", "TESSERA hop gardens other baseline years", (0.070, 0.093),
                med("TESSERA", "chmelnice", other), TOL_AUC)
    check_value("Fig6", "TESSERA hop gardens m̄ 2024", 0.079, med("TESSERA", "chmelnice", [2024]).iloc[0], TOL_AUC)
    check_value("Fig6", "TESSERA vineyards p_2022", 0.114, med("TESSERA", "vinice", [2022]).iloc[0], TOL_AUC)
    check_value("Fig6", "TESSERA orchards p_2022", 0.077, med("TESSERA", ORCHARD, [2022]).iloc[0], TOL_AUC)
    check_value("Fig6", "AEF orchards m̄ 2024", 0.025, med("AEF", ORCHARD, [2024]).iloc[0], TOL_AUC)
    check_range("Fig6", "AEF orchards baseline years", (0.020, 0.040), med("AEF", ORCHARD, YEARS_BASE), TOL_AUC)
    check_value("Fig6", "TESSERA orchards m̄ 2024", 0.066, med("TESSERA", ORCHARD, [2024]).iloc[0], TOL_AUC)
    check_range("Fig6", "TESSERA orchards baseline years", (0.057, 0.077), med("TESSERA", ORCHARD, YEARS_BASE),
                TOL_AUC)


# --------------------------------------------------------------------------- Fig. 7
def phase_fig7() -> None:
    a = D.a1_profile()
    for prod, key in (("AEF", "aef_a1_profile"), ("TESSERA", "tes_a1_profile")):
        add_input("Fig7", f"{prod} positive-control event-time profile", P[key],
                  "k, n_eligible_strata, n_pos, n_neg, auc, ci_low_two_stage, ci_high_two_stage",
                  int((a["product"] == prod).sum()))
    add_input("Fig7", "districts carrying eligible A1 strata (post hoc file, count only)", P["district_weights"],
              "model, estimand == A1, OKRES_KOD", 24)

    def row(prod: str, k: int) -> pd.Series:
        return a[(a["product"] == prod) & (a["k"] == k)].iloc[0]

    # gate: k = 0 of the profile is the primary A1 estimate
    ok, txt = True, []
    for prod, key in (("AEF", "aef_a1"), ("TESSERA", "tes_a1")):
        pc = read_csv(P[key])
        pc = pc[(pc["score_source"] == "parcel_mean_cosine") & (pc["split_type"] == "overall")
                & (pc["change_years"].str.contains("primary"))]
        r0 = row(prod, 0)
        d = abs(float(pc["auc"].iloc[0]) - r0["auc"]) if len(pc) == 1 else np.inf
        ok &= d == 0
        txt.append(f"{prod} |diff| {d:.3g}")
    check_gate("Fig7", "profile k = 0 = A1_positive_control.csv primary overall AUC", ok, "; ".join(txt))

    for prod in D.PRODUCTS:
        check_value("counts", f"{prod} positive control k = 0: strata", 52, int(row(prod, 0)["n_strata"]), 0)
        check_value("counts", f"{prod} positive control k = 0: districts", 12, D.a1_n_districts(prod), 0)
    check_ci("Fig7", "AEF k = 0", (0.691, 0.655, 0.833), ci(row("AEF", 0)))
    check_ci("Fig7", "TESSERA k = 0", (0.666, 0.633, 0.844), ci(row("TESSERA", 0)))
    check_ci("Fig7", "AEF k = −1", (0.654, 0.634, 0.768), ci(row("AEF", -1)))
    check_ci("Fig7", "TESSERA k = −1", (0.650, 0.610, 0.781), ci(row("TESSERA", -1)))
    check_ci("Fig7", "AEF k = +1", (0.633, 0.601, 0.710), ci(row("AEF", 1)))
    check_ci("Fig7", "TESSERA k = +1", (0.594, 0.557, 0.744), ci(row("TESSERA", 1)))
    check_range("Fig7", "k = ±2 points (both products)", (0.580, 0.649), a[a["k"].abs() == 2]["auc"], TOL_AUC)


# --------------------------------------------------------------------------- main
def checksum_table(inp: pd.DataFrame) -> pd.DataFrame:
    """sha256 of every input file vs the archived record (manifest.csv / staged_inputs.csv / freeze manifest)."""
    out = {}
    for f in inp["file"].unique():
        if f == "MISSING":
            out[f] = "missing"
            continue
        path = REPO / f
        rec, src = recorded_sha256(path)
        if rec is None:
            out[f] = "no archived checksum"
        else:
            out[f] = f"OK ({src})" if sha256(path) == rec else f"MISMATCH ({src})"
    return inp.assign(sha256=inp["file"].map(out))


def main() -> int:
    FIG_DIR.mkdir(exist_ok=True)
    phase_counts_fig1()
    phase_fig2()
    INPUTS.append({"figure": "Fig2", "quantity": "schematic (no data)", "file": "-", "columns": "-", "n_rows": 0})
    phase_fig4()
    phase_fig5()
    phase_fig6()
    phase_fig7()

    inp = pd.DataFrame(INPUTS)
    inp = checksum_table(inp[inp["file"] != "-"]).pipe(lambda d: pd.concat([d, inp[inp["file"] == "-"].assign(sha256="-")]))
    chk = pd.DataFrame([c.__dict__ for c in CHECKS])
    inp.to_csv(FIG_DIR / "phase0_inputs.csv", index=False)
    chk.to_csv(FIG_DIR / "phase0_checks.csv", index=False)

    with pd.option_context("display.max_rows", None, "display.max_colwidth", 70, "display.width", 250):
        print("== Inputs (figure | quantity | file | columns | n rows | sha256)")
        print(inp.to_string(index=False))
        print("\n== Checks (quantity | expected | found | PASS/FAIL)")
        print(chk.to_string(index=False))
    n_fail = int((chk["status"] != "PASS").sum())
    bad_sha = int(inp["sha256"].str.startswith(("MISMATCH", "missing")).sum())
    print(f"\n{len(chk) - n_fail}/{len(chk)} checks PASS; {n_fail} FAIL; checksum mismatches/missing files: {bad_sha}")
    return 0 if n_fail == 0 and bad_sha == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
