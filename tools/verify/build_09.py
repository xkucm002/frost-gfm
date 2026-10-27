#!/usr/bin/env python3
"""Generate the generated blocks of docs/audit/09_primary_results.md from a run's output files.

Blocks (text between marker comments; everything outside the markers is hand-written and kept):
  <!-- DIFFNOTE BELOW --> ... <!-- DIFFNOTE END -->   diff note vs the previous run (--prev)
  <!-- GENERATED BELOW --> ... <!-- GENERATED END --> sections 1.3-9
  <!-- POSTHOC BELOW --> ... <!-- POSTHOC END -->     section 11, post-hoc district influence (D22)
Every number is copied as the string stored in the source CSV (read with dtype=str); the
table caption names the file and each row names its key columns, each column is the stored
column. No rounding, no interpretation. Section 10 (deviations) is hand-written.

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/build_09.py \
           [--run runs/R2b_20261027] [--prev runs/R2_20261023]
(phase 3b generated the R2 version with RUN = runs/R2_20261023 and no diff note / post-hoc block.)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs/audit/09_primary_results.md"
RUN = PREV = RES = A13 = T05 = Path()


def set_run(run: Path, prev: Path) -> None:
    """Set the module-level run paths used by the builders."""
    global RUN, PREV, RES, A13, T05
    RUN, PREV = run.resolve(), prev.resolve()
    RES = RUN / "results"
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
    s.append("Computed against R2 (`runs/R2_20261023`); the R2b files it compares with (13 and t05 `MAIN_*.csv`, both score "
             "tables) are byte-identical to R2 (`docs/audit/11_evidence/r2_vs_r2b_files.csv`), so every row holds for R2b.\n")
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


def build_diffnote() -> str:
    """Diff note: what changed between PREV (R2) and RUN (R2b); values copied from both runs' files."""
    s: list[str] = []
    s.append(f"## Diff note vs R2 (`{rel(PREV)}` -> `{rel(RUN)}`)\n")
    s.append("File-level evidence: `docs/audit/11_r2_vs_r2b.md` (own `filecmp` byte comparison + sha256, "
             "`docs/audit/11_evidence/r2_vs_r2b_files.csv`: 90 identical, 32 different, 5 only in R2b). Numbers that changed:\n")
    s.append("1. **Section 8, AEF pixel level (12 and 12 `--exclude-east-of-18`)** now runs on the v2-F3 common orchards "
             "(D16, ad466d3). TESSERA pixel level (t04) is byte-identical to R2. Primary rows (`is_primary` = pmean_V0) and the "
             "parcel_mean reference row, R2 next to R2b:\n")
    rows = []
    for sub in ("", "sens_excl_east18/"):
        for run in (PREV, RUN):
            d = run / f"results/12_aggregation_test/{sub}"
            c = t(d / "AGG_contrast.csv").set_index("score")
            a = t(d / "AGG_auc.csv")
            a = a[(a["year"] == "2024") & (a["kind"] == "raw")].set_index("score")
            tau = (d / "tau.txt").read_text().split()[2]
            for sc in ("parcel_mean", "pmean_V0"):
                rows.append(dict(analysis=("12 main" if not sub else "12 east-of-18"), run=run.name, score=sc,
                                 n=c.loc[sc, "n"], n_damaged=c.loc[sc, "n_damaged"], n_eligible_districts=c.loc[sc, "n_eligible_districts"],
                                 auc_2024=a.loc[sc, "auc"], auc_ci_two_stage=f"[{a.loc[sc, 'ci_low_two_stage']}, {a.loc[sc, 'ci_high_two_stage']}]",
                                 contrast=c.loc[sc, "contrast"], contrast_ci_two_stage=f"[{c.loc[sc, 'ci_low_two_stage']}, {c.loc[sc, 'ci_high_two_stage']}]",
                                 tau=tau, source=f"{rel(d / 'AGG_contrast.csv')}; AGG_auc.csv year 2024 kind raw; tau.txt"))
    s.append(md(pd.DataFrame(rows), ["analysis", "run", "score", "n", "n_damaged", "n_eligible_districts", "auc_2024", "auc_ci_two_stage",
                                     "contrast", "contrast_ci_two_stage", "tau", "source"]))
    # parcel_mean = 13 d_raw now?
    m13 = t(A13 / "MAIN_auc_two_stage.csv")
    d13 = m13[(m13["model"] == "AEF") & (m13["score"] == "d_raw") & (m13["kind"] == "event")].iloc[0]
    cols = ["n", "n_damaged", "auc", "ci_low_fixed", "ci_high_fixed", "ci_low_two_stage", "ci_high_two_stage"]
    eq = {}
    for run in (PREV, RUN):
        a = t(run / "results/12_aggregation_test/AGG_auc.csv")
        r = a[(a["score"] == "parcel_mean") & (a["year"] == "2024")].iloc[0]
        eq[run.name] = all(r[c] == d13[c] for c in cols)
    s.append(f"\n   AGG `parcel_mean` 2024 row string-equal to 13 `MAIN_auc_two_stage.csv` AEF d_raw event (cols {', '.join(cols)}): "
             f"R2 {eq[PREV.name]}, R2b {eq[RUN.name]} (13 d_raw auc {d13['auc']}). All seven parcel_mean/parcel_mean_z rows and the "
             "parcel_mean contrast row equal the 13 rows in R2b (`docs/audit/11_evidence/r2_vs_r2b_details.log`, section 4).\n")
    flips = []
    for sub in ("", "sens_excl_east18/"):
        va = t(PREV / f"results/12_aggregation_test/{sub}AGG_verdict.csv")
        vb = t(RUN / f"results/12_aggregation_test/{sub}AGG_verdict.csv")
        bc = [x for x in va.columns if x.startswith(("cond", "all_"))]
        flips += [f"{'12 main' if not sub else '12 east-of-18'} {va.loc[i, 'score']} `{c}` {va.loc[i, c]} -> {vb.loc[i, c]}"
                  for i in va.index for c in bc if va.loc[i, c] != vb.loc[i, c]]
    s.append("   Decision-rule booleans of `AGG_verdict.csv` that changed: " + "; ".join(flips) + ". "
             "t04 `COMPARE_aggregation.csv` AEF rows follow these files; its TESSERA rows are identical.\n")
    s.append("2. **A2 labels (D18, 2f4fd8d):** in both `A2_stability.csv` only column `score` of the 15 `kind = pseudo` rows changed "
             "(`d_event_m` -> `loo_d_<year>`, TESSERA `d_event_m_cosine` -> `loo_d_<year>_cosine`); every number is string-equal.\n")
    s.append("3. **Logs:** 13/t05 A1 rule text (D18), start times, run times, run-directory name; 12 logs (D16 content).\n")
    rows = []
    for est, f, kw, col in (("E1", "MAIN_auc_two_stage.csv", dict(score="d_event_m", metric="cosine", kind="event"), "auc"),
                            ("E2", "MAIN_contrast.csv", dict(score="d_event_m", metric="cosine", contrast_type="matched (v2-F1, E2)"), "contrast")):
        for model, sub in (("AEF", "13_controls_ci"), ("TESSERA", "tessera/t05_controls_ci")):
            vals = {}
            for run in (PREV, RUN):
                m = sel(t(run / "results" / sub / f), model=model, **kw).iloc[0]
                vals[run.name] = f"{m[col]} [{m['ci_low_two_stage']}, {m['ci_high_two_stage']}]"
            rows.append(dict(estimand=est, model=model, R2=vals[PREV.name], R2b=vals[RUN.name], equal=vals[PREV.name] == vals[RUN.name]))
    s.append("4. **Everything else is identical**, including the primary estimands (strings from both runs):\n")
    s.append(md(pd.DataFrame(rows), ["estimand", "model", "R2", "R2b", "equal"]))
    s.append("\nNew in R2b: `results/15_district_influence/*` (post hoc, D22), section 11.\n")
    return "\n".join(s)


def build_posthoc() -> str:
    """Section 11: post-hoc district-influence diagnostics from results/15_district_influence (D22)."""
    d = RES / "15_district_influence"
    s: list[str] = []
    s.append("## 11. Post-hoc district-influence diagnostics (D22; not in the analysis plan)\n")
    s.append("**POST HOC.** Added after the R2 results were seen (`docs/prompts/05_cleanup_R2b.md` task 2, decision D22). Not part of "
             "`docs/audit/v2_analysis_plan.md`; point estimates only; no number here replaces a planned estimate (sections 2-9). "
             f"Source `{rel(d)}/` (script `src/15_district_influence.py`, 744dc41); every row has `post_hoc = post hoc`. "
             "District names: none in the data, `OKRES_KOD` is used (`run_log.txt` line 4). Weights w_k = n1_k x n0_k of the 19 eligible "
             "districts for E1, E2 and Contrast_fd (identical weights, same population); A1 primary: stratum weights summed per OKRES_KOD (12 districts).\n")
    ls = t(d / "lodo_summary.csv")
    s.append(f"\n### 11.1 Largest weight share and leave-one-district-out (`{rel(d / 'lodo_summary.csv')}`)\n\n"
             "`delta` = estimate without the district minus the full estimate; most influential = largest |delta|.\n\n")
    s.append(md(ls, ["model", "estimand", "n_districts", "full_estimate", "pipeline_value", "largest_share_district", "largest_share",
                     "lodo_min", "lodo_min_district", "lodo_max", "lodo_max_district", "most_influential_district", "most_influential_delta"]))
    ew = t(d / "equal_weights.csv")
    s.append(f"\n### 11.2 Equal district weights next to the planned n1 x n0 weights (`{rel(d / 'equal_weights.csv')}`)\n\n")
    s.append(md(ew, ["model", "estimand", "n_districts", "planned_weighted_estimate", "equal_weight_estimate", "difference"]))
    dw = t(d / "district_weights.csv")
    for est in ("E1", "A1"):
        a = dw[(dw["model"] == "AEF") & (dw["estimand"] == est)].set_index("OKRES_KOD")
        b = dw[(dw["model"] == "TESSERA") & (dw["estimand"] == est)].set_index("OKRES_KOD")
        assert list(a.index) == list(b.index) and (a["weight"] == b["weight"]).all()
        tab = pd.DataFrame(dict(OKRES_KOD=a.index, n1=a["n1"], n0=a["n0"], n_strata=a["n_strata"], weight=a["weight"], weight_share=a["weight_share"],
                                AEF_district_term=a["district_term"], TESSERA_district_term=b["district_term"])).reset_index(drop=True)
        lab = "E1 (= E2 and Contrast_fd weights)" if est == "E1" else "A1 primary (change years 2020-2024)"
        s.append(f"\n### 11.{3 if est == 'E1' else 4} District weights, {lab} (`{rel(d / 'district_weights.csv')}`, estimand {est}; "
                 "weights equal for AEF and TESSERA, checked)\n\n")
        cols = ["OKRES_KOD", "n1", "n0"] + (["n_strata"] if est == "A1" else []) + ["weight", "weight_share", "AEF_district_term", "TESSERA_district_term"]
        s.append(md(tab, cols))
    s.append("\n`district_term` = the district's AUC (E1, A1) or contrast (E2, Contrast_fd: rows in the same file).\n")
    s.append("\n### 11.5 Checks\n\n"
             "- Step 15 was rerun into R2b on 2026-10-27 after 0f6011b (src/15_district_influence.py:143-145 read the reference "
             "CSVs with `float_precision='round_trip'`; before, `pipeline_value` of E2 and Contrast_fd lost the last digit, e.g. AEF E2 "
             "0.0175820446943624 vs 0.01758204469436242). After the rerun `pipeline_value` equals the `MAIN_contrast.csv` strings; "
             "district_weights.csv, lodo.csv and equal_weights.csv are byte-identical to the first R2b run, and in lodo_summary.csv "
             "only the 4 `pipeline_value` cells changed (`runs/R2b_20261027/RUN_REPORT.md`, Addendum (post hoc)).\n"
             "- Gate lines (`run_log.txt`, second run block): recomputed full estimates equal the planned pipeline values, max |diff| "
             "1.353e-16 (AEF E2; first run 1.145e-16 against the truncated value).\n"
             "- Independent check (`tools/verify/lodo_check.py`, written from the definitions; the 15 output files had been read, "
             "src/15_district_influence.py and src/common/district_influence.py had not; log `docs/audit/11_evidence/lodo_check.log`): E1 full, largest share, equal-weight "
             "estimate and all 19 LODO values per model equal `lodo.csv`, max |diff| 0.0 (AEF and TESSERA). AEF most influential "
             "district 3705: E1 without 3705 = 0.5413618397797748 (delta 0.021866630769804996), same strings as the pipeline.\n"
             "- A1 weight share of 3704 (0.8270268134079581) agrees with the phase-3b independent value 0.827027 (section 1.2).\n")
    return "\n".join(s)


def replace_block(text: str, start: str, end: str, body: str) -> str:
    """Replace the text between two marker comments (markers kept)."""
    assert text.count(start) == 1 and text.count(end) == 1, (start, end)
    a, rest = text.split(start)
    _, b = rest.split(end)
    return a + start + "\n\n" + body + "\n" + end + b


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=REPO / "runs/R2b_20261027")
    ap.add_argument("--prev", type=Path, default=REPO / "runs/R2_20261023")
    a = ap.parse_args()
    set_run(a.run, a.prev)
    text = OUT.read_text()
    text = replace_block(text, "<!-- DIFFNOTE BELOW -->", "<!-- DIFFNOTE END -->", build_diffnote())
    text = replace_block(text, "<!-- GENERATED BELOW -->", "<!-- GENERATED END -->", build())
    text = replace_block(text, "<!-- POSTHOC BELOW -->", "<!-- POSTHOC END -->", build_posthoc())
    OUT.write_text(text)
    print(f"wrote {OUT} from {rel(RUN)} (prev {rel(PREV)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
