#!/usr/bin/env python3
"""Independent check of the post-hoc leave-one-district-out (LODO) E1 values (phase 3c, D22).

Written from the definitions only (plan section 3 / claims_from_draft.md), without reading
src/15_district_influence.py or src/common/district_influence.py:

  E1 = sum_k w_k AUC_k / sum_k w_k over the eligible districts k
       (common_eligible_districts.csv), w_k = n1_k * n0_k,
  AUC_k = Mann-Whitney AUC of the 2024 score d_event_m (claimed vs unclaimed common
          orchards in district k; ties count 0.5),
  LODO_j = the same sum without district j (no re-check of eligibility: the remaining
           districts are unchanged),
  equal weights = mean_k AUC_k.

Population: common orchards (common_population.csv in_common == True, KULTURANAZ ==
'ovocný sad'); label from common_population.csv. AEF score from
results/04_validate_szif/parcel_scores.csv col d_event_m, TESSERA from
results/tessera/t02_validate/tessera_parcel_scores.csv col d_event_m_cosine.

Usage:
  PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/lodo_check.py \
      --run runs/R2b_20261027 [--out <csv>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ORCHARD = "ovocný sad"


def mw_auc(pos: np.ndarray, neg: np.ndarray) -> float:
    """Mann-Whitney AUC P(pos > neg) + 0.5 P(pos == neg), by brute-force pair counting."""
    diff = pos[:, None] - neg[None, :]
    return float(((diff > 0).sum() + 0.5 * (diff == 0).sum()) / diff.size)


def district_terms(df: pd.DataFrame, score: str, districts: list[int]) -> pd.DataFrame:
    """Per eligible district: n1, n0, AUC_k, w_k = n1*n0."""
    rows = []
    for k in districts:
        d = df[df["OKRES_KOD"] == k]
        pos = d.loc[d["label"] == 1, score].to_numpy(float)
        neg = d.loc[d["label"] == 0, score].to_numpy(float)
        rows.append(dict(OKRES_KOD=k, n1=len(pos), n0=len(neg), auc_k=mw_auc(pos, neg), w=float(len(pos) * len(neg))))
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    pop = pd.read_csv(a.run / "data/processed/common_population.csv")
    elig = sorted(pd.read_csv(a.run / "data/processed/common_eligible_districts.csv")["OKRES_KOD"].astype(int))
    orch = pop[(pop["in_common"]) & (pop["KULTURANAZ"] == ORCHARD)][["ID_DPB", "OKRES_KOD", "label"]]
    print(f"common orchards {len(orch)} (claimed {int(orch.label.sum())}); eligible districts {len(elig)}")
    out = []
    for model, path, col in (("AEF", "results/04_validate_szif/parcel_scores.csv", "d_event_m"),
                             ("TESSERA", "results/tessera/t02_validate/tessera_parcel_scores.csv", "d_event_m_cosine")):
        sc = pd.read_csv(a.run / path, usecols=["ID_DPB", col])
        df = orch.merge(sc, on="ID_DPB", how="left", validate="one_to_one")
        n_nan = int(df[col].isna().sum())
        print(f"{model}: {col} NaN among common orchards = {n_nan}")
        df = df.dropna(subset=[col])
        dt = district_terms(df, col, elig)
        # eligibility re-check (>= 20 claimed and >= 20 unclaimed)
        assert ((dt.n1 >= 20) & (dt.n0 >= 20)).all()
        full = float((dt.w * dt.auc_k).sum() / dt.w.sum())
        share = dt.w / dt.w.sum()
        imax = int(share.idxmax())
        eq = float(dt.auc_k.mean())
        print(f"{model} E1 full {full!r}; largest share {dt.OKRES_KOD[imax]} {float(share[imax])!r}; equal weights {eq!r}")
        for j in range(len(dt)):
            m = dt.index != j
            lodo = float((dt.w[m] * dt.auc_k[m]).sum() / dt.w[m].sum())
            out.append(dict(model=model, estimand="E1", district_dropped=int(dt.OKRES_KOD[j]), n1=int(dt.n1[j]), n0=int(dt.n0[j]),
                            auc_k=dt.auc_k[j], weight_share=float(share[j]), full=full, estimate_without=lodo, delta=lodo - full,
                            equal_weight=eq))
        o = pd.DataFrame([r for r in out if r["model"] == model])
        i = o["delta"].abs().idxmax()
        print(f"{model} LODO min {float(o.estimate_without.min())!r} ({o.loc[o.estimate_without.idxmin(), 'district_dropped']}), "
              f"max {float(o.estimate_without.max())!r} ({o.loc[o.estimate_without.idxmax(), 'district_dropped']}); most influential "
              f"{o.loc[i, 'district_dropped']} estimate_without {float(o.loc[i, "estimate_without"])!r} delta {float(o.loc[i, "delta"])!r}")
    res = pd.DataFrame(out)
    # comparison with the pipeline's post-hoc lodo.csv
    pl = pd.read_csv(a.run / "results/15_district_influence/lodo.csv")
    pl = pl[pl["estimand"] == "E1"].copy()
    pl["district_dropped"] = pl["district_dropped"].astype(float).astype(int)
    cmpf = res.merge(pl[["model", "district_dropped", "estimate_without", "full_estimate"]], on=["model", "district_dropped"],
                     suffixes=("", "_pipeline"), how="outer", indicator=True)
    assert (cmpf["_merge"] == "both").all(), cmpf[cmpf["_merge"] != "both"]
    cmpf["absdiff"] = (cmpf["estimate_without"] - cmpf["estimate_without_pipeline"]).abs()
    for model, g in cmpf.groupby("model"):
        print(f"{model}: {len(g)} LODO rows vs pipeline lodo.csv, max |diff| {float(g.absdiff.max())!r}; "
              f"full vs pipeline |diff| {float(abs(g.full.iloc[0] - g.full_estimate.iloc[0]))!r}")
    if a.out:
        cmpf.drop(columns="_merge").to_csv(a.out, index=False)
        print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
