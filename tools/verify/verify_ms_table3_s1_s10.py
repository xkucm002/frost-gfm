#!/usr/bin/env python3
"""Check the label-noise and district-influence numbers of manuscript v8 against the published tables.

Verification only (release audit 2026-12-04, item A2). Three R2b files were changed after the run's
manifest.csv was written (data/derived/MANIFEST_ADDENDUM.md): both MAIN_label_noise_bound.csv (text of
the `assumption` column) and 15_district_influence/lodo_summary.csv (`pipeline_value`). This script
compares every number of the abstract and Section 4.3 that comes from these files, every cell of
Table 3, the worked example of Supplementary S1 and every cell of Table S10.1 with the current files.

The expected strings are copied from manuscript v8 (Article_261204_MK_v8.docx and its Supplementary,
read with pandoc on 2026-12-04): they are what is tested. A file value is rounded half-up on its stored
digits to the printed decimals; percentage points are the AUC-unit values times 100.

Input: data/derived/R2b_20261027/results/ (public; ``--root`` for another copy, e.g. runs/R2b_20261027/results).
Usage: python -B tools/verify/verify_ms_table3_s1_s10.py
Exit code 0 = all checks pass. No stochastic step. NaN cells are never selected (counted if met).
"""
from __future__ import annotations

import argparse
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = REPO / "data/derived/R2b_20261027/results"
MINUS = "−"


def fmt(x: float | str, nd: int, scale: int = 1) -> str:
    """Half-up rounding of the stored digits to nd decimals, with the manuscript minus sign."""
    d = Decimal(str(x)) * scale
    s = f"{d.quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP):.{nd}f}"
    if s.startswith("-"):
        s = MINUS + s[1:] if Decimal(s) != 0 else s[1:]
    return s


class Checker:
    """Reads the tables once, records PASS / FAIL per printed value."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.cache: dict[str, pd.DataFrame] = {}
        self.n_pass = 0
        self.fails: list[str] = []

    def t(self, rel: str) -> pd.DataFrame:
        """Table at root/rel, cells as text (stored digits kept)."""
        if rel not in self.cache:
            self.cache[rel] = pd.read_csv(self.root / rel, dtype=str, keep_default_na=False)
        return self.cache[rel]

    def row(self, rel: str, **sel: str) -> pd.Series:
        """The single row of rel whose columns equal sel."""
        d = self.t(rel)
        m = pd.Series(True, index=d.index)
        for c, v in sel.items():
            m &= d[c] == v
        if m.sum() != 1:
            raise SystemExit(f"{rel} {sel}: {int(m.sum())} rows (expected 1)")
        return d[m].iloc[0]

    def check(self, label: str, printed: str, got: str, src: str) -> None:
        """Compare one printed string with the formatted file value."""
        if printed == got:
            self.n_pass += 1
            print(f"PASS  {label}: {printed}  [{src}]")
        else:
            self.fails.append(label)
            print(f"FAIL  {label}: manuscript {printed} != file {got}  [{src}]")


def est_ci(r: pd.Series, e: str, lo: str, hi: str, nd: int = 3) -> str:
    """'est [lo, hi]' as printed in Table 3 and Table S10.1."""
    return f"{fmt(r[e], nd)} [{fmt(r[lo], nd)}, {fmt(r[hi], nd)}]"


def main() -> int:
    """Run all checks; print one line per printed value."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    c = Checker(Path(ap.parse_args().root))
    M = {"AEF": "13_controls_ci", "TESSERA": "tessera/t05_controls_ci"}
    S = {"AEF": "", "TESSERA": "_cosine"}          # TESSERA score suffix (not on d_event_m in MAIN_*)

    # ---------------------------------------------------------------- Table 3
    t3 = {
        "E1": ("0.519 [0.469, 0.577]", "0.581 [0.525, 0.625]"),
        "pY range": ("0.488–0.506", "0.527–0.577"),
        "E2": ("0.018 [−0.026, 0.053]", "0.021 [−0.037, 0.076]"),
        "Contrast_fd": ("0.000 [−0.054, 0.054]", "−0.020 [−0.081, 0.038]"),
        "Contrast_placebo": ("−0.021 [−0.055, 0.016]", "−0.041 [−0.074, −0.004]"),
        "D_placebo": ("0.038 [−0.020, 0.090]", "0.063 [−0.001, 0.123]"),
        "U(E2) a=b=0.1/0.3": ("0.066 / 0.133", "0.095 / 0.191"),
        "U(Contrast_fd) a=b=0.1/0.3": ("0.068 / 0.136", "0.048 / 0.096"),
        "excl 2021 E1": ("0.520 [0.469, 0.577]", "0.585 [0.533, 0.627]"),
        "excl 2021 E2": ("0.019 [−0.017, 0.055]", "0.026 [−0.034, 0.081]"),
        "no land-use change E1": ("0.553 [0.488, 0.610]", "0.601 [0.536, 0.660]"),
        "no land-use change E2": ("0.037 [−0.015, 0.087]", "0.024 [−0.037, 0.091]"),
        "pooled AUC 2024": ("0.479 [0.438, 0.520]", "0.473 [0.421, 0.536]"),
    }
    ctype = {"E2": "matched (v2-F1, E2)", "Contrast_fd": "fd (F10a)", "Contrast_placebo": "placebo_2023 (F10b)",
             "D_placebo": "D_placebo (F10b)", "excl 2021 E2": "excl_2021 (F10c)"}
    for j, mod in enumerate(("AEF", "TESSERA")):
        d, s = M[mod], S[mod]
        auc, con, nb = f"{d}/MAIN_auc_two_stage.csv", f"{d}/MAIN_contrast.csv", f"{d}/MAIN_label_noise_bound.csv"
        r = c.row(auc, score="d_event_m", metric="cosine", kind="event", year="2024")
        c.check(f"Table 3 {mod} E1", t3["E1"][j], est_ci(r, "auc", "ci_low_two_stage", "ci_high_two_stage"), auc)
        a = c.t(auc)
        py = a[(a["kind"] == "pseudo") & (a["metric"] == "cosine") & a["score"].str.match(rf"^loo_d_20\d\d{s}$")]
        if len(py) != 5:
            raise SystemExit(f"{auc}: {len(py)} pseudo rows (expected 5)")
        v = py["auc"].map(Decimal)
        c.check(f"Table 3 {mod} AUC of p_Y range", t3["pY range"][j], f"{fmt(v.min(), 3)}–{fmt(v.max(), 3)}", auc)
        for k in ("E2", "Contrast_fd", "Contrast_placebo", "D_placebo", "excl 2021 E2"):
            r = c.row(con, metric="cosine", contrast_type=ctype[k])
            c.check(f"Table 3 {mod} {k}", t3[k][j], est_ci(r, "contrast", "ci_low_two_stage", "ci_high_two_stage"),
                    con)
        r = c.row(auc, metric="cosine", kind="excl_2021_event (F10c)", year="2024")
        c.check(f"Table 3 {mod} excl 2021 E1", t3["excl 2021 E1"][j],
                est_ci(r, "auc", "ci_low_two_stage", "ci_high_two_stage"), auc)
        for k, q in (("U(E2) a=b=0.1/0.3", "E2 Contrast_m"), ("U(Contrast_fd) a=b=0.1/0.3", "Contrast_fd")):
            u = [c.row(nb, quantity=q, a=x, b=x)["U_adjusted"] for x in ("0.1", "0.3")]
            c.check(f"Table 3 {mod} {k}", t3[k][j], f"{fmt(u[0], 3)} / {fmt(u[1], 3)}", nb)
        st = f"{d}/A2_stability.csv"
        r = c.row(st, parcel_set="excl_culture_change", score=f"d_event_m{s}", metric="cosine", kind="event")
        c.check(f"Table 3 {mod} no land-use change E1", t3["no land-use change E1"][j],
                est_ci(r, "auc", "ci_low_two_stage", "ci_high_two_stage"), st)
        r = c.row(st, parcel_set="excl_culture_change", score=f"d_event_m{s}", metric="cosine", kind="summary")
        c.check(f"Table 3 {mod} no land-use change E2", t3["no land-use change E2"][j],
                est_ci(r, "contrast", "contrast_ci_low_two_stage", "contrast_ci_high_two_stage"), st)
        if mod == "AEF":
            p = "04_validate_szif/A_auc.csv"
            r = c.row(p, subset="all", score="d_event_m")
            got = est_ci(r, "auc", "ci_low", "ci_high")
        else:
            p = "tessera/t02_validate/T_auc.csv"
            r = c.row(p, score="d_event_m", metric="cosine")
            got = est_ci(r, "auc_pooled", "ci_low_pooled", "ci_high_pooled")
        c.check(f"Table 3 {mod} pooled AUC of m̄ 2024", t3["pooled AUC 2024"][j], got, p)

    # ------------------------------------------- abstract, Section 4.3 and 5.2, Supplementary S1
    pts = {"AEF": ("5.3", "6.6", "13", "+1.8", "−2.6", "+5.3"), "TESSERA": ("7.6", "9.5", "19", "+2.1", "−3.7", "+7.6")}
    for mod in ("AEF", "TESSERA"):
        d = M[mod]
        nb, con = f"{d}/MAIN_label_noise_bound.csv", f"{d}/MAIN_contrast.csv"
        e2 = c.row(con, metric="cosine", contrast_type=ctype["E2"])
        u0 = c.row(nb, quantity="E2 Contrast_m", a="0.0", b="0.0")["U_ci_high_two_stage"]
        u1 = c.row(nb, quantity="E2 Contrast_m", a="0.1", b="0.1")["U_adjusted"]
        u3 = c.row(nb, quantity="E2 Contrast_m", a="0.3", b="0.3")["U_adjusted"]
        p = pts[mod]
        c.check(f"abstract {mod} upper bound of E2, points", p[0], fmt(u0, 1, 100), nb)
        c.check(f"abstract {mod} upper bound E2 at a=b=0.3, points", p[2], fmt(u3, 0, 100), nb)
        c.check(f"Sec. 4.3 {mod} upper bound E2 at a=b=0.1, points", p[1], fmt(u1, 1, 100), nb)
        c.check(f"Sec. 4.3/5.2 {mod} upper bound E2 at a=b=0.3, points", p[2], fmt(u3, 0, 100), nb)
        plus = lambda x: ("+" if Decimal(str(x)) > 0 else "") + fmt(x, 1, 100)  # noqa: E731
        c.check(f"Sec. 4.3 {mod} E2 and CI, points", f"{p[3]} ({p[4]} to {p[5]})",
                f"{plus(e2['contrast'])} ({plus(e2['ci_low_two_stage'])} to {plus(e2['ci_high_two_stage'])})", con)
        c.check(f"Sec. 4.3 {mod} E2 CI = U(a=b=0) of the bound table", fmt(e2["ci_high_two_stage"], 6),
                fmt(u0, 6), f"{con} vs {nb}")
        s1 = {"AEF": ("0.053", "0.133"), "TESSERA": ("0.076", "0.191")}[mod]
        c.check(f"S1 {mod} U of E2 -> U/(1-a-b), a=b=0.3", f"{s1[0]} -> {s1[1]}", f"{fmt(u0, 3)} -> {fmt(u3, 3)}", nb)

    # ---------------------------------------------------------------- Table S10.1
    s10 = {
        ("overall", "all", "parcel_mean"): ("0.691 [0.655, 0.833]", "0.666 [0.633, 0.844]"),
        ("by_class", "chmelnice", "parcel_mean"): ("0.849 [0.741, 0.878]", "0.869 [0.766, 0.905]"),
        ("by_class", "vinice", "parcel_mean"): ("0.687 [0.646, 0.815]", "0.661 [0.619, 0.794]"),
        ("by_class", "ovocný sad", "parcel_mean"): ("0.643 [0.536, 0.750]", "0.674 [0.566, 0.783]"),
        ("overall", "all", "pmean_V0"): ("0.701 [0.663, 0.847]", "0.682 [0.650, 0.854]"),
    }
    incl2019 = ("0.699 [0.669, 0.837]", "0.674 [0.647, 0.846]")
    for j, mod in enumerate(("AEF", "TESSERA")):
        d = M[mod]
        pc = f"{d}/A1_positive_control.csv"
        a = c.t(pc)
        for (split, val, src), exp in s10.items():
            sub = a[(a["split_type"] == split) & (a["split_value"] == val) & a["score_source"].str.startswith(src)]
            # the 52-stratum rows (recorded year of change); the 2019-inclusive rows have more strata
            sub = sub.sort_values("n_eligible_strata", key=lambda x: x.astype(int)).iloc[:1]
            c.check(f"S10.1 {mod} positive control {split}/{val}/{src}", exp[j],
                    est_ci(sub.iloc[0], "auc", "ci_low_two_stage", "ci_high_two_stage"), pc)
        sub = a[(a["split_type"] == "overall") & a["score_source"].str.startswith("parcel_mean")]
        r = sub.loc[sub["n_eligible_strata"].astype(int).idxmax()]
        c.check(f"S10.1 {mod} positive control incl. 2019 ({r['n_eligible_strata']} strata)", incl2019[j],
                est_ci(r, "auc", "ci_low_two_stage", "ci_high_two_stage"), pc)
        et = f"{d}/A1_event_time_profile.csv"
        for k, exp in (("-1", ("0.654 [0.634, 0.768]", "0.650 [0.610, 0.781]")),
                       ("1", ("0.633 [0.601, 0.710]", "0.594 [0.557, 0.744]"))):
            c.check(f"S10.1 {mod} event time k={k}", exp[j],
                    est_ci(c.row(et, k=k), "auc", "ci_low_two_stage", "ci_high_two_stage"), et)
    v = [Decimal(c.row(f"{M[m]}/A1_event_time_profile.csv", k=k)["auc"]) for m in M for k in ("-2", "2")]
    c.check("S10.1 event time k=±2 range, both products", "0.580–0.649", f"{fmt(min(v), 3)}–{fmt(max(v), 3)}",
            "A1_event_time_profile.csv (13, t05)")

    lo, ew = "15_district_influence/lodo_summary.csv", "15_district_influence/equal_weights.csv"
    lodo = {("AEF", "E1"): "0.508–0.541", ("TESSERA", "E1"): "0.566–0.591", ("AEF", "E2"): "0.007–0.026",
            ("TESSERA", "E2"): "−0.005–0.036", ("AEF", "A1"): "0.687–0.697", ("TESSERA", "A1"): "0.661–0.677"}
    for (mod, est), exp in lodo.items():
        r = c.row(lo, model=mod, estimand=est)
        c.check(f"S10.1 {mod} {est} leave-one-district-out range", exp,
                f"{fmt(r['lodo_min'], 3)}–{fmt(r['lodo_max'], 3)}", lo)
    eq = {("AEF", "E1"): "0.545", ("TESSERA", "E1"): "0.552", ("AEF", "E2"): "0.021", ("TESSERA", "E2"): "−0.001",
          ("AEF", "A1"): "0.751", ("TESSERA", "A1"): "0.763"}
    for (mod, est), exp in eq.items():
        c.check(f"S10.1 {mod} {est} equal district weights", exp,
                fmt(c.row(ew, model=mod, estimand=est)["equal_weight_estimate"], 3), ew)

    inc = "16_posthoc_calibration/P1_increment.csv"
    incr = {("overall", "all"): ("0.058 [0.031, 0.110]", "0.048 [0.033, 0.095]"),
            ("by_class", "chmelnice"): ("0.102 [0.078, 0.167]", "0.104 [0.075, 0.134]"),
            ("by_class", "vinice"): ("0.057 [0.026, 0.122]", "0.046 [0.026, 0.076]"),
            ("by_class", "ovocný sad"): ("0.020 [−0.027, 0.059]", "0.029 [−0.025, 0.074]")}
    for (split, val), exp in incr.items():
        for j, mod in enumerate(("AEF", "TESSERA")):
            c.check(f"S10.1 {mod} increment {split}/{val}", exp[j],
                    est_ci(c.row(inc, model=mod, split_type=split, split_value=val), "inc", "ci_low", "ci_high"), inc)
    tr = "16_posthoc_calibration/P2_trend.csv"
    r = c.row(tr, model="TESSERA", series="pseudo (b)")
    c.check("S10.1 TESSERA decline of the pseudo-event AUC per year (= -b)", "0.013 [0.001, 0.022]",
            f"{fmt(-Decimal(r['b']), 3)} [{fmt(-Decimal(r['b_ci_high']), 3)}, {fmt(-Decimal(r['b_ci_low']), 3)}]", tr)
    for series, exp in (("pseudo (b)", ("0.028 [−0.021, 0.073]", "0.062 [−0.010, 0.119]")),
                        ("fd (a)", ("0.014 [−0.035, 0.065]", "0.033 [−0.028, 0.079]"))):
        for j, mod in enumerate(("AEF", "TESSERA")):
            c.check(f"S10.1 {mod} deviation of 2024 from the trend, {series}", exp[j],
                    est_ci(c.row(tr, model=mod, series=series), "dev", "dev_ci_low", "dev_ci_high"), tr)

    print(f"# {c.n_pass} PASS, {len(c.fails)} FAIL")
    return 1 if c.fails else 0


if __name__ == "__main__":
    sys.exit(main())
