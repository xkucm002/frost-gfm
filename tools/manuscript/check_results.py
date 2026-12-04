# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""Full-precision checks of the hand-rounded or derived values in the Results draft.

Read-only. Reads final-run outputs under runs/R2b_20261027 and writes
reports/results_digest/results_checks.md and reports/results_digest/table2_exposure.csv.
Prompt: docs/prompts/results_checks_prompt.md.

Rounding: round half away from zero (decimal.ROUND_HALF_UP) from the full-precision
value. Values taken from a CSV are kept as the decimal string written in the file;
differences and ratios of such values are computed in Decimal arithmetic (precision 50).
Values computed here (medians, quantiles) are floats and enter Decimal via repr().
No AUC, bootstrap, contrast or model fit is computed; nothing is stochastic.

Run from the repo root:
    PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -I reports/results_digest/check_results.py
"""
from __future__ import annotations

import platform
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, getcontext
from pathlib import Path

import numpy as np
import pandas as pd

getcontext().prec = 50

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs" / "R2b_20261027"
OUT_DIR = ROOT / "tools" / "manuscript" / "out"  # [release] was ROOT / "reports" / "results_digest"
OUT_MD = OUT_DIR / "results_checks.md"
OUT_T2 = OUT_DIR / "table2_exposure.csv"

FD_CSV = RUN / "data/processed/frost_dose_parcels.csv"
POP_CSV = RUN / "data/processed/common_population.csv"
DIGEST_B = OUT_DIR / "descriptives/b_event_window_exposure.csv"
AGG_AUC = {
    "AEF": RUN / "results/12_aggregation_test/AGG_auc.csv",
    "TESSERA": RUN / "results/tessera/t04_aggregation_test/AGG_auc.csv",
}
T_CONTRAST = RUN / "results/tessera/t05_controls_ci/MAIN_contrast.csv"
AEF_MAIN = RUN / "results/13_controls_ci/MAIN_auc_two_stage.csv"
TES_MAIN = RUN / "results/tessera/t05_controls_ci/MAIN_auc_two_stage.csv"
AEF_POOLED = RUN / "results/04_validate_szif/A_auc.csv"
AEF_POOLED_PY = RUN / "results/04_validate_szif/A_control_pseudo_years.csv"
TES_POOLED = RUN / "results/tessera/t02_validate/T_auc.csv"
D1_COEF = RUN / "results/07_dose_response/D1_coefficients.csv"
D1_COMP = RUN / "results/07_dose_response/D1_model_comparison.csv"
T_DOSE = RUN / "results/tessera/t02_validate/T_dose_response.csv"
S2_DOSE = RUN / "results/10_s2/S2_dose_response.csv"
S12_DIRS = [
    RUN / "results/12_aggregation_test",
    RUN / "results/12_aggregation_test/sens_excl_east18",
]
S12_CODE = [ROOT / "src/12_aggregation_test.py", ROOT / "src/common/agg_eval.py"]

BASE_YEARS = [2019, 2020, 2021, 2022, 2023]
YEARS = BASE_YEARS + [2024]

CHECKS: list[dict] = []


# ---------------------------------------------------------------- helpers
def rel(p: Path) -> str:
    """Repo-relative POSIX path."""
    return p.relative_to(ROOT).as_posix()


def dec(x: object) -> Decimal:
    """Exact Decimal of a CSV string, an int, or repr() of a float."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, str):
        return Decimal(x.strip())
    if isinstance(x, (int, np.integer)):
        return Decimal(int(x))
    return Decimal(repr(float(x)))


def rhu(x: object, nd: int) -> Decimal:
    """Round half away from zero to nd decimals (negative zero normalised)."""
    r = dec(x).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP)
    return abs(r) if r == 0 else r


def fp(x: object) -> str:
    """Full-precision display."""
    return str(dec(x))


def check(section: str, item: str, computed: object, draft: object, ok: bool) -> str:
    """Record one draft comparison and return its status."""
    status = "MATCH" if ok else "MISMATCH"
    CHECKS.append(dict(section=section, item=item, computed=str(computed),
                       draft=str(draft), status=status))
    return status


def progress(section: str) -> None:
    """Print the progress line required by the prompt (all sub-items of a section)."""
    rows = [c for c in CHECKS if c["section"].startswith(section)]
    bad = sum(c["status"] == "MISMATCH" for c in rows)
    print(f"✅ {section} – {len(rows)} checked, {bad} MISMATCH")


def read_str(p: Path) -> pd.DataFrame:
    """Read a CSV keeping every cell as the string written in the file."""
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def one(df: pd.DataFrame, **eq: str) -> pd.Series:
    """The single row of df whose columns equal the given strings."""
    m = np.ones(len(df), dtype=bool)
    for k, v in eq.items():
        m &= (df[k] == v).to_numpy()
    sub = df[m]
    if len(sub) != 1:
        raise ValueError(f"expected 1 row for {eq}, found {len(sub)}")
    return sub.iloc[0]


# ---------------------------------------------------------------- section 1
T2_GROUPS = [  # label, KULTURANAZ, claim label (None = all)
    ("vineyards", "vinice", None),
    ("orchards", "ovocný sad", None),
    ("claimed orchards", "ovocný sad", 1),
    ("unclaimed orchards", "ovocný sad", 0),
    ("hop gardens", "chmelnice", None),
]
T2_DRAFT = {  # n, TMI median, P10, P90, <-2 %, <-3 %, TPM median, air dose, ground dose
    "vineyards": ("11428", "-1.8", "-2.1", "-1.5", "17", "3", "-5.4", "5.0", "24.0"),
    "orchards": ("4792", "-2.8", "-4.5", "-1.6", "69", "43", "-5.8", "6.7", "24.4"),
    "claimed orchards": ("2219", "-3.2", "-4.6", "-1.6", "78", "57", "-6.3", "7.4", "27.1"),
    "unclaimed orchards": ("2573", "-2.4", "-4.3", "-1.5", "62", "31", "-5.5", "5.7", "20.5"),
    "hop gardens": ("2413", "-5.3", "-5.9", "-2.0", "91", "89", "-8.5", "9.4", "24.6"),
}
T2_QTY = [  # key, variable, statistic, decimals, csv column
    ("n", None, "n", 0, "n"),
    ("tmi_med", "tmi_min_ev", "median", 1, "tmi_min_ev_median_degC"),
    ("tmi_p10", "tmi_min_ev", "P10", 1, "tmi_min_ev_p10_degC"),
    ("tmi_p90", "tmi_min_ev", "P90", 1, "tmi_min_ev_p90_degC"),
    ("lt2", "tmi_min_ev", "share < -2 °C (%)", 0, "tmi_min_ev_below_minus2_pct"),
    ("lt3", "tmi_min_ev", "share < -3 °C (%)", 0, "tmi_min_ev_below_minus3_pct"),
    ("tpm_med", "tpm_min_ev", "median", 1, "tpm_min_ev_median_degC"),
    ("air", "tmi_fdd_ev", "median", 1, "tmi_fdd_ev_median_degCd"),
    ("ground", "tpm_fdd_ev", "median", 1, "tpm_fdd_ev_median_degCd"),
]


def section1(md: list[str]) -> None:
    """Table 2: event-window exposure, 2024, common population."""
    fd = pd.read_csv(FD_CSV, float_precision="round_trip")
    pop = pd.read_csv(POP_CSV)
    pop = pop[pop["in_common"].astype(str) == "True"]
    fd24 = fd[fd["year"] == 2024]
    if fd24["ID_DPB"].duplicated().any():
        raise ValueError("duplicate ID_DPB in 2024 rows")
    m = pop.merge(fd24, on="ID_DPB", how="left", validate="one_to_one", indicator=True)
    n_unmatched = int((m["_merge"] != "both").sum())
    variables = ["tmi_min_ev", "tpm_min_ev", "tmi_fdd_ev", "tpm_fdd_ev"]
    nan_counts = {v: int(m[v].isna().sum()) for v in variables}

    res: dict[str, dict] = {}
    for label, cls, claim in T2_GROUPS:
        g = m[m["KULTURANAZ"] == cls]
        if claim is not None:
            g = g[g["label"] == claim]
        r: dict = {"n": (int(len(g)), None)}
        a = g["tmi_min_ev"].dropna().to_numpy(dtype=float)
        r["tmi_med"] = (float(np.median(a)), None)
        r["tmi_p10"] = (float(np.quantile(a, 0.10)), None)
        r["tmi_p90"] = (float(np.quantile(a, 0.90)), None)
        for key, thr in (("lt2", -2.0), ("lt3", -3.0)):
            k = int((a < thr).sum())
            r[key] = (Decimal(k) * 100 / Decimal(a.size), f"{k}/{a.size}")
        for key, var in (("tpm_med", "tpm_min_ev"), ("air", "tmi_fdd_ev"),
                         ("ground", "tpm_fdd_ev")):
            r[key] = (float(np.median(g[var].dropna().to_numpy(dtype=float))), None)
        res[label] = r

    # Gate against the digest's descriptive table (same population, same quantile rule).
    dg = pd.read_csv(DIGEST_B, float_precision="round_trip")
    gate_max = 0.0
    gate_n = 0
    for label, cls, claim in T2_GROUPS:
        cs = {None: "all", 1: "claimed", 0: "unclaimed"}[claim]
        g = m[m["KULTURANAZ"] == cls]
        if claim is not None:
            g = g[g["label"] == claim]
        for var in variables:
            row = dg[(dg["KULTURANAZ"] == cls) & (dg["claim_status"] == cs)
                     & (dg["variable"] == var)].iloc[0]
            a = g[var].dropna().to_numpy(dtype=float)
            mine = [np.median(a), np.quantile(a, 0.10), np.quantile(a, 0.90)]
            theirs = [row["median"], row["p10"], row["p90"]]
            if var.endswith("_min_ev"):
                mine += [(a < -2).mean(), (a < -3).mean()]
                theirs += [row["share_lt_m2"], row["share_lt_m3"]]
            if int(row["n"]) != a.size:
                raise ValueError(f"gate n mismatch {label} {var}")
            gate_max = max(gate_max, float(np.max(np.abs(np.subtract(mine, theirs)))))
            gate_n += len(mine) + 1

    md += [
        "## 1. Table 2 — event-window exposure (17–27 April 2024, common population)",
        "",
        f"*Source:* `{rel(FD_CSV)}` (rows `year` = 2024; columns `tmi_min_ev`, `tpm_min_ev`, "
        f"`tmi_fdd_ev`, `tpm_fdd_ev`) joined on `ID_DPB` to `{rel(POP_CSV)}` (`in_common` = True; "
        "class = `KULTURANAZ`; claimed = `label` 1, unclaimed = `label` 0).",
        f"Common parcels: {len(m):,}; without a 2024 row: {n_unmatched}; NaN per variable: "
        + ", ".join(f"`{k}` {v}" for k, v in nan_counts.items()) + ".",
        "Median: `numpy.median`; P10/P90: `numpy.quantile` (linear interpolation); shares: "
        "strict `<`, exact k/n × 100.",
        "Gate: n, medians, P10, P90 of the four variables and the shares < −2 / < −3 °C of "
        f"`tmi_min_ev` and `tpm_min_ev` equal `{rel(DIGEST_B)}` "
        f"({gate_n} values incl. n; max |diff| {gate_max!r}).",
        "",
        "| Group | Quantity | Full precision | Rounded | Draft | Status |",
        "|---|---|---|---|---|---|",
    ]
    t2_rows = []
    for label, cls, claim in T2_GROUPS:
        csv_row = {"group": label, "KULTURANAZ": cls,
                   "claim": {None: "all", 1: "claimed", 0: "unclaimed"}[claim]}
        for qi, (key, var, stat, nd, col) in enumerate(T2_QTY):
            val, extra = res[label][key]
            rounded = rhu(val, nd)
            draft = T2_DRAFT[label][qi]
            st = check("1", f"{label}: {key}", rounded, draft, rounded == Decimal(draft))
            qname = "n" if var is None else f"`{var}` {stat}"
            full = fp(val) + (f" ({extra})" if extra else "")
            md.append(f"| {label} | {qname} | {full} | {rounded} | {draft} | {st} |")
            csv_row[col] = str(rounded)
        t2_rows.append(csv_row)
    pd.DataFrame(t2_rows).to_csv(OUT_T2, index=False, lineterminator="\n")
    md += ["", f"Finished table (rounded values): `{rel(OUT_T2)}`.", ""]
    progress("1")


# ---------------------------------------------------------------- section 2
S2_DRAFT = {"AEF": ("0.017", "0.025"), "TESSERA": ("0.015", "0.034")}


def section2(md: list[str]) -> None:
    """Per-pixel uplift AUC(pmean_V0) - AUC(parcel_mean), within-district points."""
    md += [
        "## 2. Per-pixel uplift: AUC(`pmean_V0`) − AUC(`parcel_mean`), within-district point estimates",
        "",
        "Rows `kind` = raw, column `auc`; difference in Decimal arithmetic of the CSV strings; "
        "rounded to 3 decimals.",
        "",
    ]
    for prod, path in AGG_AUC.items():
        df = read_str(path)
        md += [f"**{prod}** — *Source:* `{rel(path)}`", "",
               "| Year | AUC `pmean_V0` (n) | AUC `parcel_mean` (n) | Difference (full precision) | Rounded |",
               "|---|---|---|---|---|"]
        diffs = []
        for y in YEARS:
            a = one(df, score="pmean_V0", kind="raw", year=str(y))
            b = one(df, score="parcel_mean", kind="raw", year=str(y))
            d = dec(a["auc"]) - dec(b["auc"])
            diffs.append((y, d))
            md.append(f"| {y} | {a['auc']} ({a['n']}) | {b['auc']} ({b['n']}) | {d} | {rhu(d, 3)} |")
        lo = min(diffs, key=lambda t: t[1])
        hi = max(diffs, key=lambda t: t[1])
        dlo, dhi = S2_DRAFT[prod]
        s_lo = check("2", f"{prod} uplift minimum", rhu(lo[1], 3), dlo, rhu(lo[1], 3) == Decimal(dlo))
        s_hi = check("2", f"{prod} uplift maximum", rhu(hi[1], 3), dhi, rhu(hi[1], 3) == Decimal(dhi))
        md += ["",
               "| Range end | Year | Full precision | Rounded | Draft | Status |",
               "|---|---|---|---|---|---|",
               f"| minimum | {lo[0]} | {lo[1]} | {rhu(lo[1], 3)} | {dlo} | {s_lo} |",
               f"| maximum | {hi[0]} | {hi[1]} | {rhu(hi[1], 3)} | {dhi} | {s_hi} |",
               ""]
    progress("2")


# ---------------------------------------------------------------- section 3
def section3(md: list[str]) -> None:
    """(a) TESSERA placebo ratios; (b) largest |pooled - within-district| AUC."""
    mc = read_str(T_CONTRAST)
    e2 = one(mc, contrast_type="matched (v2-F1, E2)", score="d_event_m", metric="cosine")
    plc = one(mc, contrast_type="placebo_2023 (F10b)")
    dpl = one(mc, contrast_type="D_placebo (F10b)")
    ce2, cpl, cd = dec(e2["contrast"]), dec(plc["contrast"]), dec(dpl["contrast"])
    r1 = -cpl / cd
    r2 = ce2 / cd
    md += [
        "## 3. Arithmetic in the text",
        "",
        f"### 3(a) TESSERA ratios — *Source:* `{rel(T_CONTRAST)}`, column `contrast`",
        "",
        "| Row (`contrast_type`, `score`) | Full precision |",
        "|---|---|",
        f"| E2: `{e2['contrast_type']}`, `{e2['score']}` cosine | {e2['contrast']} |",
        f"| Contrast_placebo: `{plc['contrast_type']}`, `{plc['score']}` | {plc['contrast']} |",
        f"| D_placebo: `{dpl['contrast_type']}`, `{dpl['score']}` | {dpl['contrast']} |",
        f"| E2 − Contrast_placebo − D_placebo (Decimal) | {ce2 - cpl - cd} |",
        "",
        "Criterion for \"about two thirds\" / \"one third\": the nearest multiple of 1/3 "
        "(round half up of 3 × ratio) is 2/3 resp. 1/3.",
        "",
        "| Quantity | Full precision | Rounded (2 dec.) | 3 × ratio rounded | Ratio − fraction | Draft | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, r, k, draft in (("−Contrast_placebo / D_placebo", r1, 2, "about two thirds"),
                              ("E2 / D_placebo", r2, 1, "one third")):
        n3 = rhu(3 * r, 0)
        st = check("3a", name, f"{r} (nearest third {n3}/3)", draft, n3 == k)
        md.append(f"| {name} | {r} | {rhu(r, 2)} | {n3} | {r - Decimal(k) / 3} | {draft} | {st} |")
    md.append("")

    # 3(b)
    am, tm = read_str(AEF_MAIN), read_str(TES_MAIN)
    ap, app, tp = read_str(AEF_POOLED), read_str(AEF_POOLED_PY), read_str(TES_POOLED)
    pairs = []  # product, score, metric, year, within, pooled, within source, pooled source
    for _, row in ap[ap["subset"] == "all"].iterrows():
        w = one(am, model="AEF", score=row["score"], year="2024", kind="event")
        pairs.append(("AEF", row["score"], w["metric"], 2024, w["auc"], row["auc"],
                      rel(AEF_MAIN), f"{rel(AEF_POOLED)} (subset all)"))
    for y in BASE_YEARS:
        s = f"loo_d_{y}"
        w = one(am, model="AEF", score=s, year=str(y), kind="pseudo")
        p = one(app, year=str(y))
        if p["score_used"] != s:
            raise ValueError(f"A_control_pseudo_years {y}: {p['score_used']}")
        pairs.append(("AEF", s, w["metric"], y, w["auc"], p["auc"],
                      rel(AEF_MAIN), rel(AEF_POOLED_PY)))
    for _, row in tp.iterrows():
        w = one(tm, model="TESSERA", score=row["score"], metric=row["metric"],
                year="2024", kind="event")
        pairs.append(("TESSERA", row["score"], row["metric"], 2024, w["auc"], row["auc_pooled"],
                      rel(TES_MAIN), f"{rel(TES_POOLED)} (`auc_pooled`)"))
    tab = []
    for prod, s, met, y, w, p, ws, ps in pairs:
        d = dec(p) - dec(w)
        tab.append((abs(d), prod, s, met, y, w, p, d, ws, ps))
    tab.sort(key=lambda t: t[0], reverse=True)

    md += [
        "### 3(b) Largest absolute difference pooled − within-district AUC",
        "",
        f"Pairs: every score–year with both values in digest section C: AEF 2024 scores "
        f"(within `{rel(AEF_MAIN)}` `kind` event; pooled `{rel(AEF_POOLED)}` subset all), "
        f"AEF p_Y 2019–2023 (within `{rel(AEF_MAIN)}` `kind` pseudo; pooled `{rel(AEF_POOLED_PY)}`), "
        f"TESSERA 2024 scores (within `{rel(TES_MAIN)}` `kind` event; pooled `{rel(TES_POOLED)}` "
        "`auc_pooled`). Within = column `auc`; pooled = all common orchards. "
        f"{len(tab)} pairs, sorted by |difference|.",
        "",
        "| Rank | Product | Score | Metric | Year | Within-district AUC | Pooled AUC | Pooled − within (full precision) | Abs. diff. rounded (2 dec.) | Abs. diff. rounded (3 dec.) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, (ad, prod, s, met, y, w, p, d, _, _) in enumerate(tab, 1):
        md.append(f"| {i} | {prod} | `{s}` | {met} | {y} | {w} | {p} | {d} | {rhu(ad, 2)} | {rhu(ad, 3)} |")
    top, second = tab[0], tab[1]
    st_v = check("3b", "largest abs. difference (2 dec.)", rhu(top[0], 2), "0.17", rhu(top[0], 2) == Decimal("0.17"))
    st_1 = check("3b", "largest pair", f"{top[1]} {top[2]} {top[4]}", "AEF d_mahal (2024)",
                 (top[1], top[2], top[4]) == ("AEF", "d_mahal", 2024))
    st_2 = check("3b", "second-largest pair", f"{second[1]} {second[2]} {second[4]}", "AEF p_2021",
                 (second[1], second[2], second[4]) == ("AEF", "loo_d_2021", 2021))
    md += [
        "",
        "| Item | Full precision | Rounded | Draft | Status |",
        "|---|---|---|---|---|",
        f"| Largest abs. difference | {top[0]} | {rhu(top[0], 2)} | 0.17 | {st_v} |",
        f"| Largest pair | {top[1]} `{top[2]}` {top[4]} | – | AEF `d_mahal` (2024) | {st_1} |",
        f"| Second-largest pair | {second[1]} `{second[2]}` {second[4]} (abs. diff. {second[0]}) | "
        f"{rhu(second[0], 2)} | AEF p_2021 | {st_2} |",
        "",
    ]
    progress("3")


# ---------------------------------------------------------------- section 4
def dose_rows() -> pd.DataFrame:
    """Long table: one row per response x class x dose x year with M1 terms and LRT."""
    rows = []
    coef, comp = read_str(D1_COEF), read_str(D1_COMP)
    m1 = coef[coef["model"] == "M1"]
    for _, c in comp.iterrows():
        if c["dose_var"] not in ("tmi_fdd", "tpm_fdd"):
            continue
        key = dict(KULTURANAZ=c["KULTURANAZ"], year=c["year"], dose_var=c["dose_var"])
        b = one(m1, term="dose_z", **key)
        bi = one(m1, term="gdd_z:dose_z", **key)
        rows.append(dict(product="AEF", response="AEF log(dist) (07)", cls=c["KULTURANAZ"],
                         dose=c["dose_var"], year=int(c["year"]), beta=b["coef"],
                         beta_int=bi["coef"], lrt=c["lrt_stat"], conv_m1=c["converged_m1"],
                         src=f"{rel(D1_COEF)} + {rel(D1_COMP)}"))
    td = read_str(T_DOSE)
    tm1 = td[td["model"] == "M1"]
    for (cls, yr), g in tm1.groupby(["KULTURANAZ", "year"]):
        b = one(g, term="tmi_fdd_z")
        bi = one(g, term="gdd_z:tmi_fdd_z")
        lrts = set(td[(td["KULTURANAZ"] == cls) & (td["year"] == yr)]["lrt_stat"])
        if len(lrts) != 1:
            raise ValueError(f"T_dose_response LRT not unique {cls} {yr}")
        rows.append(dict(product="TESSERA", response="TESSERA log(dist) (t02)", cls=cls,
                         dose="tmi_fdd", year=int(yr), beta=b["coef"], beta_int=bi["coef"],
                         lrt=b["lrt_stat"], conv_m1=b["converged"], src=rel(T_DOSE)))
    sd = read_str(S2_DOSE)
    sm1 = sd[sd["model"] == "M1"]
    for (sc, cls, yr), g in sm1.groupby(["score", "KULTURANAZ", "year"]):
        b = one(g, term="tmi_fdd_z")
        bi = one(g, term="gdd_z:tmi_fdd_z")
        if len(set(g["lrt_stat"])) != 1:
            raise ValueError(f"S2 LRT not unique {sc} {cls} {yr}")
        rows.append(dict(product="S2", response=f"S2 {sc} (10)", cls=cls, dose="tmi_fdd",
                         year=int(yr), beta=b["coef"], beta_int=bi["coef"], lrt=b["lrt_stat"],
                         conv_m1=b["converged"], src=rel(S2_DOSE)))
    return pd.DataFrame(rows)


def section4(md: list[str]) -> None:
    """2024 dose coefficients, interactions and LRT vs the 2019-2023 range."""
    df = dose_rows()
    combos = []
    for (resp, cls, dose), g in df.groupby(["response", "cls", "dose"], sort=True):
        yrs = set(g["year"])
        if dose.endswith("_ev") or not set(BASE_YEARS) <= yrs or 2024 not in yrs:
            continue
        gb = g[g["year"].isin(BASE_YEARS)].sort_values("year")
        g24 = g[g["year"] == 2024].iloc[0]
        rec = dict(response=resp, cls=cls, dose=dose, src=g24["src"], conv24=g24["conv_m1"],
                   n_base_nonconv=int((gb["conv_m1"] != "True").sum()))
        for term in ("beta", "beta_int", "lrt"):
            vals = [(int(y), dec(v)) for y, v in zip(gb["year"], gb[term])]
            mn = min(vals, key=lambda t: t[1])
            mx = max(vals, key=lambda t: t[1])
            v24 = dec(g24[term])
            pos = "below" if v24 < mn[1] else "above" if v24 > mx[1] else "inside"
            rec[term] = dict(v24=v24, s24=g24[term], mn=mn, mx=mx, pos=pos)
        combos.append(rec)
    n = len(combos)

    md += [
        "## 4. Dose–response counts (2024 vs 2019–2023)",
        "",
        "Sources: AEF `" + rel(D1_COEF) + "` (`model` M1, `term` `dose_z` / `gdd_z:dose_z`) + `"
        + rel(D1_COMP) + "` (`lrt_stat`); TESSERA `" + rel(T_DOSE) + "` (`model` M1, `term` "
        "`tmi_fdd_z` / `gdd_z:tmi_fdd_z`, `lrt_stat`); S2 `" + rel(S2_DOSE) + "` (same terms, "
        "`lrt_stat` of the M1 rows). Combinations with all of 2019–2023 and 2024 fitted, `*_ev` doses "
        f"excluded: {n}. Inside = baseline min ≤ 2024 value ≤ baseline max (Decimal comparison of the "
        "CSV strings). Baseline values include all fits (convergence flags listed).",
        "",
        "### 4(a) Dose coefficient (`dose_z` / `tmi_fdd_z`)",
        "",
        "| Response | Class | Dose | 2024 β | 2019–2023 min (year) | 2019–2023 max (year) | Position | 2024 M1 converged | Baseline M1 not converged |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c in combos:
        t = c["beta"]
        md.append(f"| {c['response']} | {c['cls']} | `{c['dose']}` | {t['s24']} | {t['mn'][1]} ({t['mn'][0]}) | "
                  f"{t['mx'][1]} ({t['mx'][0]}) | {t['pos']} | {c['conv24']} | {c['n_base_nonconv']} |")
    inside_a = sum(c["beta"]["pos"] == "inside" for c in combos)
    outside_a = [(c["response"], c["cls"], c["dose"], c["beta"]["pos"]) for c in combos
                 if c["beta"]["pos"] != "inside"]
    named = [
        ("AEF hop gardens `tpm_fdd` (above)", ("AEF log(dist) (07)", "chmelnice", "tpm_fdd", "above")),
        ("S2 `did_NDVI_POST1` orchards (below)", ("S2 did_NDVI_POST1 (10)", "ovocný sad", "tmi_fdd", "below")),
    ]
    st_cnt = check("4a", "dose coefficients inside", f"{inside_a} of {n}", "15 of 17",
                   (inside_a, n) == (15, 17))
    md += ["", "| Item | Computed | Draft | Status |", "|---|---|---|---|",
           f"| Inside the 2019–2023 min–max | {inside_a} of {n} | 15 of 17 | {st_cnt} |"]
    found = {o[:3]: o[3] for o in outside_a}
    for label, key in named:
        pos = found.get(key[:3], "inside")
        st = check("4a", f"outside: {label}", pos, key[3], pos == key[3])
        md.append(f"| Outside: {label} | {pos} | outside, {key[3]} | {st} |")
    md.append("| All outside (computed) | " + "; ".join(f"{o[0]} {o[1]} `{o[2]}` ({o[3]})" for o in outside_a)
              + " | – | – |")

    md += ["", "### 4(b) Dose × GDD interaction (`gdd_z:dose_z` / `gdd_z:tmi_fdd_z`)", "",
           "| Response | Class | Dose | 2024 β | 2019–2023 min (year) | 2019–2023 max (year) | Position |",
           "|---|---|---|---|---|---|---|"]
    for c in combos:
        t = c["beta_int"]
        md.append(f"| {c['response']} | {c['cls']} | `{c['dose']}` | {t['s24']} | {t['mn'][1]} ({t['mn'][0]}) | "
                  f"{t['mx'][1]} ({t['mx'][0]}) | {t['pos']} |")
    outside_b = [c for c in combos if c["beta_int"]["pos"] != "inside"]
    st_b = check("4b", "interaction coefficients outside", f"{len(outside_b)} of {n}", "6 of 17",
                 (len(outside_b), n) == (6, 17))
    md += ["", "| Item | Computed | Draft | Status |", "|---|---|---|---|",
           f"| Outside the 2019–2023 min–max | {len(outside_b)} of {n} | 6 of 17 | {st_b} |",
           "| Outside (computed) | " + "; ".join(f"{c['response']} {c['cls']} `{c['dose']}` ({c['beta_int']['pos']})"
                                         for c in outside_b) + " | – | – |"]

    md += ["", "### 4(c) 2024 LRT χ² (M1 vs M0) smaller than the largest 2019–2023 LRT χ²", "",
           "| Response | Class | Dose | 2024 LRT χ² | Largest 2019–2023 LRT χ² (year) | 2024 < largest | Draft | Status |",
           "|---|---|---|---|---|---|---|---|"]
    for c in combos:
        t = c["lrt"]
        smaller = t["v24"] < t["mx"][1]
        st = check("4c", f"{c['response']} {c['cls']} {c['dose']}", "yes" if smaller else "no", "yes", smaller)
        md.append(f"| {c['response']} | {c['cls']} | `{c['dose']}` | {t['s24']} | {t['mx'][1]} ({t['mx'][0]}) | "
                  f"{'yes' if smaller else 'no'} | yes | {st} |")
    md.append("")
    progress("4")


# ---------------------------------------------------------------- section 5
REPL_NAME = re.compile(r"replic|boot|draw|resampl|\.npy$|\.npz$|\.pkl$|\.pickle$|\.parquet$|\.feather$", re.I)
WRITE_CALL = re.compile(r"\.to_csv\(|\.to_parquet\(|\.to_pickle\(|np\.save|savez|pickle\.dump|json\.dump|"
                        r"\.write_text\(|open\([^)]*['\"][wa]b?['\"]")


def section5(md: list[str]) -> None:
    """Per-replicate bootstrap values of step 12 main and east-of-18, if stored."""
    def own_files(d: Path) -> list[Path]:
        """Files under d, excluding those of another step 12 folder nested in d."""
        nested = [o for o in S12_DIRS if d in o.parents]
        return sorted(p for p in d.rglob("*") if p.is_file()
                      and not any(o in p.parents for o in nested))

    files = {d: own_files(d) for d in S12_DIRS}
    cand = [p for d in S12_DIRS for p in files[d] if REPL_NAME.search(p.name)]
    run_repl = sorted(p for p in RUN.rglob("*") if p.is_file() and "replic" in p.name.lower())
    writes = []
    for code in S12_CODE:
        for i, line in enumerate(code.read_text(encoding="utf-8").splitlines(), 1):
            if WRITE_CALL.search(line):
                writes.append(f"`{rel(code)}:{i}` `{line.strip()}`")
    available = bool(cand)
    md += ["## 5. East-of-18 bootstrap bounds (digest L.3 item 6)", ""]
    md.append("**NOT AVAILABLE**" if not available else "**Replicate files found — see list**")
    md += [
        "",
        "Files in the step 12 output folders (main / east-of-18):",
        "",
    ]
    for d in S12_DIRS:
        names = [p.relative_to(d).as_posix() for p in files[d]]
        md.append(f"- `{rel(d)}/`: " + ", ".join(f"`{x}`" for x in names))
    md += [
        f"- Files matching replicate/bootstrap/array patterns in these folders: "
        + (", ".join(f"`{rel(p)}`" for p in cand) if cand else "none"),
        "- Write calls in the step 12 code: " + ("; ".join(writes) if writes else "none"),
        "- Files with \"replic\" in the name anywhere under the run directory: "
        + (", ".join(f"`{rel(p)}`" for p in run_repl) if run_repl else "none"),
        "",
        "Nothing was rerun.",
        "",
    ]
    progress("5")


# ---------------------------------------------------------------- main
def main() -> None:
    """Run all sections and write the report."""
    md: list[str] = []
    body: list[str] = []
    section1(body)
    section2(body)
    section3(body)
    section4(body)
    section5(body)

    bad = [c for c in CHECKS if c["status"] == "MISMATCH"]
    body += ["## 6. Summary", "",
             f"Checked: {len(CHECKS)}; MATCH: {len(CHECKS) - len(bad)}; MISMATCH: {len(bad)}.", ""]
    if bad:
        body += ["| Section | Item | Computed (rounded) | Draft |", "|---|---|---|---|"]
        body += [f"| {c['section']} | {c['item']} | {c['computed']} | {c['draft']} |" for c in bad]
    else:
        body.append("MISMATCH items: none.")
    body.append("")
    progress_summary = f"✅ 6 – {len(CHECKS)} checked, {len(bad)} MISMATCH"
    print(progress_summary)

    md += [
        "# Results draft — full-precision checks (final run R2b_20261027)",
        "",
        f"Generated {date.today().isoformat()} by `{rel(Path(__file__).resolve())}` "
        "(prompt `docs/prompts/results_checks_prompt.md`). Read-only; final-run outputs under "
        f"`{rel(RUN)}` (code commit 65461fe; step mapping in `reports/results_digest/results_digest_final.md`).",
        "Rounding: round half away from zero (`decimal.ROUND_HALF_UP`) from the full-precision value; "
        "CSV values are used as the decimal strings written in the file, computed floats via `repr()`. "
        "No AUC, bootstrap, contrast or model fit was computed.",
        f"Software: python {platform.python_version()}, numpy {np.__version__}, pandas {pd.__version__}.",
        "",
    ]
    OUT_MD.write_text("\n".join(md + body), encoding="utf-8")


if __name__ == "__main__":
    main()
