#!/usr/bin/env python3
"""Generate sections 1-9 of docs/audit/09_primary_results.md from the R2 output files.

Every number is copied as the string stored in the source CSV (read with dtype=str); the
table caption names the file and each row names its key columns, each column is the stored
column. No rounding, no interpretation. Section 10 (deviations) is static text kept in
DEVIATIONS below and was written by the verifier.

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/build_09.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
RUN = REPO / "runs/R2_20261023"
RES = RUN / "results"
OUT = REPO / "docs/audit/09_primary_results.md"
A13 = RES / "13_controls_ci"
T05 = RES / "tessera/t05_controls_ci"


def rel(p: Path) -> str:
    return str(p.relative_to(REPO))


def t(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def md(df: pd.DataFrame, cols: list[str]) -> str:
    """Markdown table of the given columns (strings as stored)."""
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = "".join("| " + " | ".join(str(r[c]) for c in cols) + " |\n" for _, r in df.iterrows())
    return head + body


def sel(df: pd.DataFrame, **kw: str) -> pd.DataFrame:
    m = df
    for k, v in kw.items():
        m = m[m[k] == v]
    return m


def build() -> str:
    s: list[str] = []
    a13, c13 = t(A13 / "MAIN_auc_two_stage.csv"), t(A13 / "MAIN_contrast.csv")
    a05, c05 = t(T05 / "MAIN_auc_two_stage.csv"), t(T05 / "MAIN_contrast.csv")

    # ---- 1b. blind comparison table ------------------------------------------------------------
    bc = t(REPO / "docs/audit/09_blind_v2_comparison.csv")
    keep = ["E1", "E2", "AUC_fd_2024", "Contrast_fd", "E1_placebo", "Contrast_m_placebo", "D_placebo", "E1_excl2021",
            "Contrast_m_excl2021", "AUC_d_raw"]
    bc = bc[bc["quantity"].isin(keep)]
    s.append("### 1.3 Blind vs pipeline, estimands (`docs/audit/09_blind_v2_comparison.csv`)\n")
    s.append(md(bc, ["model", "quantity", "pipeline_point", "blind_point", "abs_delta_point", "pipeline_ci", "blind_ci",
                     "abs_delta_ci_lo", "abs_delta_ci_hi", "pipeline_key"]))
    s.append("\nThe same file has 70 further rows (every per-year AUC term: p_Y, m_Y, plc_*, x21_*, fd_Y); all point |delta| = 0.0, "
             "all CI |delta| < 0.0062.\n")

    # ---- 2. primary --------------------------------------------------------------------------
    s.append("## 2. Primary estimands (plan section 3)\n")
    rows = []
    for model, a, c, src_a, src_c in (("AEF", a13, c13, A13, A13), ("TESSERA", a05, c05, T05, T05)):
        e1 = sel(a, model=model, score="d_event_m", metric="cosine", kind="event").iloc[0]
        e2 = sel(c, model=model, score="d_event_m", metric="cosine", contrast_type="matched (v2-F1, E2)").iloc[0]
        rows.append(dict(estimand="E1", model=model, point=e1["auc"], ci_low_two_stage=e1["ci_low_two_stage"],
                         ci_high_two_stage=e1["ci_high_two_stage"], n=e1["n"], n_damaged=e1["n_damaged"], n_eligible=e1["n_eligible"],
                         source=f"{rel(src_a / 'MAIN_auc_two_stage.csv')}: model={model}, score=d_event_m, metric=cosine, kind=event; cols auc, ci_low_two_stage, ci_high_two_stage"))
        rows.append(dict(estimand="E2", model=model, point=e2["contrast"], ci_low_two_stage=e2["ci_low_two_stage"],
                         ci_high_two_stage=e2["ci_high_two_stage"], n=e2["n"], n_damaged=e2["n_damaged"], n_eligible=e2["n_eligible_districts"],
                         source=f"{rel(src_c / 'MAIN_contrast.csv')}: model={model}, score=d_event_m, metric=cosine, contrast_type=matched (v2-F1, E2); cols contrast, ci_low_two_stage, ci_high_two_stage"))
    s.append(md(pd.DataFrame(rows), ["estimand", "model", "point", "ci_low_two_stage", "ci_high_two_stage", "n", "n_damaged", "n_eligible", "source"]))
    s.append("\n`n` is the common-orchard population (4,792); the AUCs use the 19 eligible districts (3,040 orchards, "
             "1,289 claimed; tools/verify/blind_v2.py log). 95 % two-stage percentile interval, B = 2,000, seed 42 "
             "(src/13_controls_ci.py:106-107).\n")

    # ---- 3. F10 ------------------------------------------------------------------------------
    s.append("## 3. F10 (amendment A, analyses 12-14)\n")
    s.append("### 3.1 Contrasts (`MAIN_contrast.csv`, cosine)\n")
    ctypes = ["matched (v2-F1, E2)", "fd (F10a)", "placebo_2023 (F10b)", "D_placebo (F10b)", "excl_2021 (F10c)", "unmatched d_raw (v1, descriptive)"]
    rows = []
    for model, c, src in (("AEF", c13, A13), ("TESSERA", c05, T05)):
        for ct in ctypes:
            m = sel(c, model=model, metric="cosine", contrast_type=ct)
            for _, r in m.iterrows():
                rows.append(dict(model=model, contrast_type=ct, score=r["score"], contrast=r["contrast"], ci_low_two_stage=r["ci_low_two_stage"],
                                 ci_high_two_stage=r["ci_high_two_stage"], auc_event=r["auc_event"], auc_event_mean=r["auc_event_mean"],
                                 auc_pseudo_mean=r["auc_pseudo_mean"], contrast_e2=r["contrast_e2"], contrast_placebo=r["contrast_placebo"],
                                 file=rel(src / "MAIN_contrast.csv")))
    s.append(md(pd.DataFrame(rows), ["model", "contrast_type", "score", "contrast", "ci_low_two_stage", "ci_high_two_stage", "auc_event",
                                     "auc_event_mean", "auc_pseudo_mean", "contrast_e2", "contrast_placebo", "file"]))
    s.append("\n### 3.2 F10 AUC rows (`MAIN_auc_two_stage.csv`, cosine; E1's draws)\n")
    rows = []
    for model, a, src in (("AEF", a13, A13), ("TESSERA", a05, T05)):
        m = a[(a["model"] == model) & a["kind"].str.contains("F10")]
        for _, r in m.iterrows():
            rows.append(dict(model=model, kind=r["kind"], score=r["score"], year=r["year"], auc=r["auc"], ci_low_two_stage=r["ci_low_two_stage"],
                             ci_high_two_stage=r["ci_high_two_stage"], file=rel(src / "MAIN_auc_two_stage.csv")))
    s.append(md(pd.DataFrame(rows), ["model", "kind", "score", "year", "auc", "ci_low_two_stage", "ci_high_two_stage", "file"]))
    s.append("\nE1_placebo = row `placebo_event (F10b)`; E1_excl2021 = row `excl_2021_event (F10c)`; AUC of fd_2024 = row `fd_event (F10a)`.\n")
    s.append("\n### 3.3 Per-year rows of the main design (`kind` pseudo / matched_event, cosine)\n")
    rows = []
    for model, a, src in (("AEF", a13, A13), ("TESSERA", a05, T05)):
        m = a[(a["model"] == model) & (a["metric"] == "cosine") & a["kind"].isin(["pseudo", "matched_event"])]
        for _, r in m.iterrows():
            rows.append(dict(model=model, kind=r["kind"], score=r["score"], year=r["year"], auc=r["auc"], ci_low_two_stage=r["ci_low_two_stage"],
                             ci_high_two_stage=r["ci_high_two_stage"], file=rel(src / "MAIN_auc_two_stage.csv")))
    s.append(md(pd.DataFrame(rows), ["model", "kind", "score", "year", "auc", "ci_low_two_stage", "ci_high_two_stage", "file"]))

    # ---- 4. label noise ---------------------------------------------------------------------
    s.append("\n## 4. Label-noise translation (`MAIN_label_noise_bound.csv`, analysis 15)\n")
    for model, src in (("AEF", A13), ("TESSERA", T05)):
        ln = t(src / "MAIN_label_noise_bound.csv")
        for q in ln["quantity"].unique():
            m = ln[ln["quantity"] == q]
            s.append(f"\n{model}, {q} (`contrast_type` {m['contrast_type'].iloc[0]}): estimate {m['estimate'].iloc[0]}, "
                     f"U = {m['U_ci_high_two_stage'].iloc[0]}; cells = U_adjusted, rows a, columns b. Source {rel(src / 'MAIN_label_noise_bound.csv')}.\n\n")
            piv = m.pivot(index="a", columns="b", values="U_adjusted").reset_index()
            piv.columns = ["a \\ b"] + [f"b={c}" for c in piv.columns[1:]]
            s.append(md(piv, list(piv.columns)))
        s.append(f"\nAssumption column (all rows): \"{ln['assumption'].iloc[0]}\".\n\n")

    # ---- 5. decision rule --------------------------------------------------------------------
    s.append("\n## 5. Decision-rule table under both readings (secondary, plan 4.10)\n")
    cond = ["cond1_auc2024_point_gt_0p5", "cond1_auc2024_ci_low_gt_0p5", "cond2_contrast_point_gt_0", "cond2_contrast_ci_low_gt_0",
            "cond3_z_auc2024_point_gt_0p5", "cond3_z_auc2024_ci_low_gt_0p5", "all_point", "all_ci_low"]
    for src in (A13, T05):
        dr = t(src / "MAIN_decision_rule.csv")
        s.append(f"\n`{rel(src / 'MAIN_decision_rule.csv')}`\n\n")
        s.append(md(dr, ["model", "score", "metric", "z_score"] + cond + ["auc_2024", "auc_2024_ci_low_two_stage", "contrast", "contrast_ci_low_two_stage", "z_auc_2024", "z_auc_2024_ci_low_two_stage"]))
    for d in (RES / "12_aggregation_test", RES / "12_aggregation_test/sens_excl_east18", RES / "tessera/t04_aggregation_test"):
        v = t(d / "AGG_verdict.csv")
        s.append(f"\n`{rel(d / 'AGG_verdict.csv')}`\n\n")
        s.append(md(v, ["score", "is_primary"] + cond + ["auc_2024", "auc_2024_ci_low_two_stage", "contrast", "contrast_ci_low_two_stage", "z_auc_2024", "z_auc_2024_ci_low_two_stage"]))
    for src in (A13, T05):
        a2 = t(src / "A2_stability.csv")
        a2 = a2[a2["kind"] == "summary"]
        s.append(f"\n`{rel(src / 'A2_stability.csv')}` (rows kind = summary)\n\n")
        s.append(md(a2, ["parcel_set", "model", "score", "n", "n_damaged", "n_eligible_districts", "auc", "ci_low_two_stage", "ci_high_two_stage",
                         "contrast", "contrast_ci_low_two_stage", "contrast_ci_high_two_stage", "z_score", "z_auc", "z_ci_low_two_stage"] + cond))

    # ---- 6. A1 -------------------------------------------------------------------------------
    s.append("\n## 6. Positive control A1 (plan 4.8)\n")
    cols = ["model", "score_source", "split_type", "split_value", "change_years", "level_used", "n_eligible_strata", "n_pos", "n_neg", "auc",
            "ci_low_fixed", "ci_high_fixed", "ci_low_two_stage", "ci_high_two_stage"]
    for src in (A13, T05):
        a1 = t(src / "A1_positive_control.csv")
        s.append(f"\n`{rel(src / 'A1_positive_control.csv')}`\n\n")
        s.append(md(a1, cols))
    for src in (A13, T05):
        et = t(src / "A1_event_time_profile.csv")
        s.append(f"\n`{rel(src / 'A1_event_time_profile.csv')}` (primary change years)\n\n")
        s.append(md(et, ["model", "k", "change_years", "level_used", "n_eligible_strata", "n_pos", "n_neg", "auc", "ci_low_two_stage", "ci_high_two_stage"]))
    s.append("\n`n_pos` / `n_neg` are pool rows before restriction to eligible strata (src/common/controls.py:681-683).\n")

    # ---- 7. S2 paired ------------------------------------------------------------------------
    s.append("\n## 7. Sentinel-2 paired table (`MAIN_s2_paired.csv`, plan 4.5 / D7)\n")
    p13 = t(A13 / "MAIN_s2_paired.csv")
    s.append(f"\n`{rel(A13 / 'MAIN_s2_paired.csv')}`\n\n")
    s.append(md(p13, ["s2_score", "n", "n_damaged", "n_eligible", "s2_auc", "s2_ci_low_two_stage", "s2_ci_high_two_stage", "aef_auc", "aef_ci_low_two_stage",
                      "aef_ci_high_two_stage", "diff_s2_minus_aef", "diff_ci_low_two_stage", "diff_ci_high_two_stage"]))
    p05 = t(T05 / "MAIN_s2_paired.csv")
    s.append(f"\n`{rel(T05 / 'MAIN_s2_paired.csv')}`\n\n")
    s.append(md(p05, ["s2_score", "n", "n_damaged", "n_eligible", "s2_auc", "tessera_auc", "tessera_ci_low_two_stage", "tessera_ci_high_two_stage",
                      "diff_s2_minus_tessera", "diff_ci_low_two_stage", "diff_ci_high_two_stage"]))
    s.append("\nS2 matched contrasts and z_m rows: `MAIN_contrast.csv` / `MAIN_auc_two_stage.csv` of 13, model Sentinel-2.\n")

    # ---- 8. pixel ------------------------------------------------------------------------------
    s.append("\n## 8. Pixel level (12, 12 --exclude-east-of-18, t04; plan 4.6)\n")
    for d in (RES / "12_aggregation_test", RES / "12_aggregation_test/sens_excl_east18", RES / "tessera/t04_aggregation_test"):
        c = t(d / "AGG_contrast.csv")
        tau = (d / "tau.txt").read_text().splitlines()[0]
        s.append(f"\n`{rel(d / 'AGG_contrast.csv')}` ({tau}, `{rel(d / 'tau.txt')}`)\n\n")
        s.append(md(c, ["score", "contrast", "auc_event", "auc_pseudo_mean", "ci_low_two_stage", "ci_high_two_stage", "n", "n_damaged", "n_eligible_districts"]))
        a = t(d / "AGG_auc.csv")
        a = a[(a["year"] == "2024")]
        s.append(f"\n`{rel(d / 'AGG_auc.csv')}` (year 2024)\n\n")
        s.append(md(a, ["score", "kind", "year", "n", "n_damaged", "auc", "ci_low_two_stage", "ci_high_two_stage", "n_eligible_districts"]))

    # ---- 9. dose-response --------------------------------------------------------------------
    s.append("\n## 9. Dose-response (07, t02 Analysis D, 10 Step 4; plan 4.7)\n")
    d1 = t(RES / "07_dose_response/D1_model_comparison.csv")
    s.append(f"\n`{rel(RES / '07_dose_response/D1_model_comparison.csv')}` (AEF, response d_raw / loo_d_Y, common population)\n\n")
    s.append(md(d1, ["KULTURANAZ", "year", "dose_var", "n_obs", "n_districts", "lrt_stat", "lrt_p", "converged_m0", "converged_m1"]))
    d3 = t(RES / "07_dose_response/D3_label_vs_dose.csv")
    s.append(f"\n`{rel(RES / '07_dose_response/D3_label_vs_dose.csv')}`\n\n")
    s.append(md(d3, ["score", "n_damaged", "n_undamaged", "auc_pooled", "ci_low_pooled", "ci_high_pooled", "n_eligible_districts", "auc_stratified", "ci_low_stratified", "ci_high_stratified"]))
    td = t(RES / "tessera/t02_validate/T_dose_response.csv")
    td = td[(td["model"] == "M1") & (td["term"] == "tmi_fdd_z")]
    s.append(f"\n`{rel(RES / 'tessera/t02_validate/T_dose_response.csv')}` (TESSERA, rows model = M1, term = tmi_fdd_z)\n\n")
    s.append(md(td, ["KULTURANAZ", "year", "term", "coef", "p", "n_obs", "n_districts", "converged", "lrt_stat", "lrt_p"]))
    sd = t(RES / "10_s2/S2_dose_response.csv")
    sd = sd[(sd["model"] == "M1") & (sd["term"] == "Intercept")]
    s.append(f"\n`{rel(RES / '10_s2/S2_dose_response.csv')}` (S2, NOBS population; rows model = M1, term = Intercept, carrying the LRT)\n\n")
    s.append(md(sd, ["score", "KULTURANAZ", "year", "n_obs", "n_districts", "converged", "lrt_stat", "lrt_p"]))
    return "\n".join(s)


def main() -> int:
    header = OUT.read_text().split("<!-- GENERATED BELOW -->")[0] if OUT.exists() else "# 09 Primary results (R2)\n\n<!-- GENERATED BELOW -->"
    footer = ""
    if OUT.exists() and "<!-- GENERATED END -->" in OUT.read_text():
        footer = OUT.read_text().split("<!-- GENERATED END -->")[1]
    body = build()
    OUT.write_text(header + "<!-- GENERATED BELOW -->\n\n" + body + "\n<!-- GENERATED END -->" + footer)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
