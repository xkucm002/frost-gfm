# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""Appendix D: per-year frost-dose model statistics for the 17 combinations (response, class, dose) from R2b.

Reads only final-run outputs (runs/R2b_20261027/results/...):
  07_dose_response/D1_model_comparison.csv  (AEF LR statistics, columns lrt_stat, lrt_df)
  07_dose_response/D1_coefficients.csv      (AEF M1 terms dose_z, gdd_z:dose_z; columns coef, se)
  tessera/t02_validate/T_dose_response.csv  (TESSERA M1 terms tmi_fdd_z, gdd_z:tmi_fdd_z; lrt_stat)
  10_s2/S2_dose_response.csv                (Sentinel-2 M1 terms tmi_fdd_z, gdd_z:tmi_fdd_z; lrt_stat)
Writes calc/out/appD_long.csv (one row per combination x year) and calc/out/appD_checks.txt
(checks of the manuscript statements in Section 4.5). No model is refitted.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

R = Path(__file__).resolve().parents[2] / "runs/R2b_20261027/results"  # [release] was absolute
OUT = Path(__file__).resolve().parent / "out"
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
BASE = YEARS[:-1]
CLS = {"ovocný sad": "Orchards", "vinice": "Vineyards", "chmelnice": "Hop gardens"}


def aef() -> pd.DataFrame:
    mc = pd.read_csv(R / "07_dose_response/D1_model_comparison.csv")
    co = pd.read_csv(R / "07_dose_response/D1_coefficients.csv")
    rows = []
    for (cls, dose, yr), g in mc[mc.dose_var.isin(["tmi_fdd", "tpm_fdd"])].groupby(["KULTURANAZ", "dose_var", "year"]):
        c = co[(co.KULTURANAZ == cls) & (co.dose_var == dose) & (co.year == yr) & (co.model == "M1")].set_index("term")
        assert len(g) == 1
        rows.append(dict(product="AEF", response="AEF change score", cls=cls, dose=dose, year=yr,
                         lr=g.lrt_stat.iloc[0], lr_df=g.lrt_df.iloc[0], n_obs=g.n_obs.iloc[0],
                         n_districts=g.n_districts.iloc[0],
                         conv_m0=bool(g.converged_m0.iloc[0]), conv_m1=bool(g.converged_m1.iloc[0]),
                         b=c.loc["dose_z", "coef"], b_se=c.loc["dose_z", "se"],
                         i=c.loc["gdd_z:dose_z", "coef"], i_se=c.loc["gdd_z:dose_z", "se"]))
    return pd.DataFrame(rows)


def m1_table(df: pd.DataFrame, product: str, response_col: str | None) -> pd.DataFrame:
    rows = []
    keys = ["KULTURANAZ", "year"] + ([response_col] if response_col else [])
    for k, g_all in df.groupby(keys):
        g = g_all[g_all.model == "M1"]
        g0 = g_all[g_all.model == "M0"]
        cls, yr = k[0], k[1]
        resp = k[2] if response_col else "TESSERA change score"
        c = g.set_index("term")
        lr = g_all.lrt_stat.dropna().unique()
        assert len(lr) == 1, (product, k, lr)
        rows.append(dict(product=product, response=resp, cls=cls, dose="tmi_fdd", year=yr, lr=lr[0],
                         lr_df=g_all.lrt_df.dropna().unique()[0], n_obs=g.n_obs.iloc[0],
                         n_districts=g.n_districts.iloc[0], conv_m0=bool(g0.converged.all()),
                         conv_m1=bool(g.converged.all()),
                         b=c.loc["tmi_fdd_z", "coef"], b_se=c.loc["tmi_fdd_z", "se"],
                         i=c.loc["gdd_z:tmi_fdd_z", "coef"], i_se=c.loc["gdd_z:tmi_fdd_z", "se"]))
    return pd.DataFrame(rows)


def main() -> None:
    t = pd.read_csv(R / "tessera/t02_validate/T_dose_response.csv")
    s = pd.read_csv(R / "10_s2/S2_dose_response.csv")
    long = pd.concat([aef(), m1_table(t, "TESSERA", None), m1_table(s, "Sentinel-2", "score")], ignore_index=True)
    long["class_en"] = long.cls.map(CLS)
    long.to_csv(OUT / "appD_long.csv", index=False)
    combos = long.groupby(["product", "response", "cls", "dose"])
    lines = [f"combinations: {combos.ngroups}; rows: {len(long)}; years per combination: "
             f"{sorted(set(combos.year.count()))}"]
    nc = long[~(long.conv_m0 & long.conv_m1)]
    lines.append(f"LR df: {sorted(long.lr_df.unique())}; fits not converged (statsmodels flag): "
                 + "; ".join(f"{r.product} {r.response} {r.cls} {r.year} M0={r.conv_m0} M1={r.conv_m1}"
                             for r in nc.itertuples()))
    n_lr_below, n_b_in, n_i_out = 0, 0, 0
    for k, g in combos:
        g = g.set_index("year")
        lr24, lrb = g.loc[2024, "lr"], g.loc[BASE, "lr"]
        b24, bb = g.loc[2024, "b"], g.loc[BASE, "b"]
        i24, ib = g.loc[2024, "i"], g.loc[BASE, "i"]
        lr_below = lr24 < lrb.max()
        b_in = bb.min() <= b24 <= bb.max()
        i_out = not (ib.min() <= i24 <= ib.max())
        n_lr_below += lr_below
        n_b_in += b_in
        n_i_out += i_out
        lines.append(f"{k}: LR2024={lr24:.4f} base[{lrb.min():.4f},{lrb.max():.4f}] below_max={lr_below}; "
                     f"b2024={b24:.6f}±{g.loc[2024,'b_se']:.6f} base[{bb.min():.6f},{bb.max():.6f}] in={b_in}"
                     f"{'' if b_in else (' ABOVE' if b24 > bb.max() else ' BELOW')}; "
                     f"i2024={i24:.6f}±{g.loc[2024,'i_se']:.6f} base[{ib.min():.6f},{ib.max():.6f}] out={i_out}"
                     f"{'' if not i_out else (' ABOVE' if i24 > ib.max() else ' BELOW')}")
    lines.append(f"LR2024 below baseline max: {n_lr_below} of {combos.ngroups}")
    lines.append(f"b2024 within baseline range: {n_b_in} of {combos.ngroups}")
    lines.append(f"interaction 2024 outside baseline range: {n_i_out} of {combos.ngroups}")
    (OUT / "appD_checks.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
