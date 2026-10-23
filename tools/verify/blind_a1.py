#!/usr/bin/env python3
"""Independent check of the A1 positive control (v2 plan section 4.8) and of its CI shape.

Written from docs/audit/v2_analysis_plan.md section 4.8 after the R2 A1 table showed strongly
right-skewed CIs (e.g. AEF primary 0.69 with two-stage CI upper bound 0.83). Uses
tools/verify/blind_v2.py for loading and scores (no src/ import).

Pool: common population, all classes. Positives = culture_change (KULTURAOD > 2019-01-01) with
change year = KULTURAOD year in the chosen set; negatives = stable_full (PLATNYOD <= 2019-01-01
and KULTURAOD <= 2019-01-01). Each positive is scored in its change year Y (p_Y for Y <= 2023,
d_raw for 2024); each negative appears once per Y with the same score. Strata
(Y, OKRES_KOD, KULTURANAZ) with >= 10 positives and >= 10 negatives; AUC = sum_s n1 n0 AUC_s /
sum_s n1 n0. Bootstrap: stage 1 districts with replacement; (a) "fixed" = no stage 2;
(b) two-stage = parcels resampled within each drawn district copy, positives and negatives
separately, a parcel's count multiplying all its rows. B = 2000, seed 42.

Prints the point estimate, both CIs, and per-district contributions (weight share, AUC).

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/blind_a1.py \
       --run runs/R2_20261023 --model AEF --years 2020-2024
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_v2 as bv  # noqa: E402

CUT = pd.Timestamp("2019-01-01")


def build_pool(run: Path, model: str, years: list[int]) -> pd.DataFrame:
    """One row per (parcel, Y) occurrence with label, district, class, score."""
    pop = pd.read_csv(run / "data/processed/common_population.csv")
    pop = pop[pop["in_common"].astype(bool)].set_index("ID_DPB")
    dates = pd.read_csv(run / "data/processed/lpis_dates.csv", parse_dates=["PLATNYOD", "KULTURAOD"]).set_index("ID_DPB")
    dates = dates.loc[dates.index.intersection(pop.index)]
    print(f"[dates] rows in common population {len(dates)}; NaT PLATNYOD {dates['PLATNYOD'].isna().sum()}, "
          f"KULTURAOD {dates['KULTURAOD'].isna().sum()}")
    if model == "AEF":
        ids, E, _ = bv.load_aef(bv.REPO / "data/raw/gee_exports")
    else:
        ids, E, _ = bv.load_tessera(run / "data/raw/tessera/v1.1_dclimate")
    sc = bv.all_scores(E)
    sc.index = ids
    pos = dates[dates["KULTURAOD"] > CUT].copy()
    pos["Y"] = pos["KULTURAOD"].dt.year
    pos = pos[pos["Y"].isin(years)]
    neg = dates[(dates["PLATNYOD"] <= CUT) & (dates["KULTURAOD"] <= CUT)]
    print(f"[pool] positives {len(pos)} by year {pos['Y'].value_counts().sort_index().to_dict()}; negatives {len(neg)}")
    frames = []
    for Y in years:
        col = "d_raw" if Y == 2024 else f"p_{Y}"
        p = pos[pos["Y"] == Y].index
        frames.append(pd.DataFrame({"ID": p, "Y": Y, "label": 1, "score": sc.loc[p, col].to_numpy()}))
        frames.append(pd.DataFrame({"ID": neg.index, "Y": Y, "label": 0, "score": sc.loc[neg.index, col].to_numpy()}))
    pool = pd.concat(frames, ignore_index=True)
    pool["OKRES_KOD"] = pop.loc[pool["ID"], "OKRES_KOD"].to_numpy()
    pool["KULTURANAZ"] = pop.loc[pool["ID"], "KULTURANAZ"].to_numpy()
    print(f"[pool] rows {len(pool)}; NaN scores {int(pool['score'].isna().sum())}")
    return pool.dropna(subset=["score"])


def analyse(pool: pd.DataFrame, B: int, seed: int, label: str) -> None:
    """Point AUC, fixed and two-stage cluster CIs, per-district contributions."""
    g = pool.groupby(["Y", "OKRES_KOD", "KULTURANAZ"])["label"].agg(["sum", "count"])
    elig = g[(g["sum"] >= 10) & (g["count"] - g["sum"] >= 10)].index
    pool = pool.set_index(["Y", "OKRES_KOD", "KULTURANAZ"]).loc[elig].reset_index()
    strata = []
    for key, s in pool.groupby(["Y", "OKRES_KOD", "KULTURANAZ"]):
        s1, s0 = s[s["label"] == 1], s[s["label"] == 0]
        M = (s1["score"].to_numpy()[:, None] > s0["score"].to_numpy()[None, :]) + \
            0.5 * (s1["score"].to_numpy()[:, None] == s0["score"].to_numpy()[None, :])
        strata.append(dict(d=key[1], id1=s1["ID"].to_numpy(), id0=s0["ID"].to_numpy(), M=M.astype(float)))
    num = sum(x["M"].sum() for x in strata)
    den = sum(x["M"].size for x in strata)
    print(f"[{label}] eligible strata {len(elig)}; n_pos rows {int((pool['label'] == 1).sum())}, "
          f"n_neg rows {int((pool['label'] == 0).sum())}; AUC {num / den!r}")
    dists = sorted({x["d"] for x in strata})
    dn = {d: sum(x["M"].sum() for x in strata if x["d"] == d) for d in dists}
    dd = {d: sum(x["M"].size for x in strata if x["d"] == d) for d in dists}
    tab = pd.DataFrame({"weight_share": {d: dd[d] / den for d in dists}, "auc_d": {d: dn[d] / dd[d] for d in dists}})
    print(tab.sort_values("weight_share", ascending=False).head(8).to_string())
    rng = np.random.default_rng(seed)
    D = len(dists)
    # parcel id lists per district and class
    units = {(d, c): np.unique(np.concatenate([x["id1" if c else "id0"] for x in strata if x["d"] == d])) for d in dists for c in (0, 1)}
    fixed, two = [], []
    for _ in range(B):
        cnt = rng.multinomial(D, np.full(D, 1.0 / D))
        nf = df_ = nt = dt = 0.0
        for d, c in zip(dists, cnt):
            if c == 0:
                continue
            nf += c * dn[d]
            df_ += c * dd[d]
            for _j in range(c):
                w = {}
                for cl in (0, 1):
                    u = units[(d, cl)]
                    w[cl] = pd.Series(rng.multinomial(len(u), np.full(len(u), 1.0 / len(u))), index=u)
                for x in strata:
                    if x["d"] != d:
                        continue
                    P = w[1].loc[x["id1"]].to_numpy()
                    N = w[0].loc[x["id0"]].to_numpy()
                    nt += P @ x["M"] @ N
                    dt += P.sum() * N.sum()
        fixed.append(nf / df_)
        two.append(nt / dt)
    print(f"[{label}] fixed CI [{np.percentile(fixed, 2.5)!r}, {np.percentile(fixed, 97.5)!r}]; "
          f"two-stage CI [{np.percentile(two, 2.5)!r}, {np.percentile(two, 97.5)!r}]; "
          f"median fixed {np.median(fixed)!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R2_20261023")
    ap.add_argument("--model", default="AEF", choices=["AEF", "TESSERA"])
    ap.add_argument("--years", default="2020-2024")
    ap.add_argument("--B", type=int, default=2000)
    a = ap.parse_args()
    y0, y1 = (int(v) for v in a.years.split("-"))
    pool = build_pool(bv.REPO / a.run, a.model, list(range(y0, y1 + 1)))
    analyse(pool, a.B, bv.SEED, f"{a.model} {a.years}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
