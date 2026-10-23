#!/usr/bin/env python3
"""Ad-hoc values for draft claims that no pipeline script computes (C05, C14, C26)
and helper values for C36 (per-year pixel-minus-parcel AUC differences).

Reads rerun tables only; no src/ import. All values printed with repr().

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/claims_adhoc.py --run runs/R1_20261023
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
ORCH = "ovocný sad"


def rc(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, float_precision="round_trip", low_memory=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    run = REPO / ap.parse_args().run
    ps = rc(run / "results/04_validate_szif/parcel_scores.csv")
    fd = rc(run / "data/processed/frost_dose_parcels.csv")

    # C05: declared area / parcel area (claimed orchards in the sample)
    c = ps[ps.label == 1].copy()
    r = c.szif_vymera_ha_total * 1e4 / c.geom_area_m2
    print(f"C05 declared/geom area, n={len(r)} NaN={int(r.isna().sum())}: median={float(r.median())!r} "
          f"q25={float(r.quantile(0.25))!r} q75={float(r.quantile(0.75))!r} share>1.05={float((r > 1.05).mean())!r}")

    # C14: share of parcels whose whole 2024 window dose falls in the event window 17-27 Apr
    f = fd[fd.year == 2024].merge(ps[["ID_DPB", "KULTURANAZ", "label"]], on="ID_DPB")
    for col_all, col_ev in [("tmi_fdd", "tmi_fdd_ev"), ("tpm_fdd", "tpm_fdd_ev")]:
        eq = np.isclose(f[col_all], f[col_ev], rtol=0, atol=1e-9)
        share = f.assign(eq=eq).groupby("KULTURANAZ").eq.mean().to_dict()
        frac = (f[col_ev] / f[col_all]).where(f[col_all] > 0)
        print(f"C14 {col_all}: share(dose_ev == dose, atol 1e-9) all={float(eq.mean())!r} by class={share}; "
              f"exact equality all={float((f[col_all] == f[col_ev]).mean())!r}; min ev/all ratio={float(frac.min())!r}; "
              f"parcels with zero window dose={int((f[col_all] == 0).sum())}")

    # C26: event-window minima 2024 per class
    def desc(x: pd.Series) -> str:
        return (f"median={float(x.median())!r} P10={float(x.quantile(0.1))!r} P90={float(x.quantile(0.9))!r} "
                f"share<-2={float((x < -2).mean())!r} share<-3={float((x < -3).mean())!r} n={len(x)}")

    for cls in [ORCH, "vinice", "chmelnice"]:
        g = f[f.KULTURANAZ == cls]
        print(f"C26 {cls} TMI_ev: {desc(g.tmi_min_ev)}")
        print(f"C26 {cls} TPM_ev: {desc(g.tpm_min_ev)}")
    o = f[f.KULTURANAZ == ORCH]
    print(f"C26 orchards TMI_ev median claimed={float(o[o.label == 1].tmi_min_ev.median())!r} "
          f"unclaimed={float(o[o.label == 0].tmi_min_ev.median())!r}")

    # C36: per-year pmean_V0 minus parcel_mean stratified AUC
    for m in ["12_aggregation_test", "tessera/t04_aggregation_test"]:
        a = rc(run / f"results/{m}/AGG_auc.csv")
        a = a[a.kind == "raw"].pivot(index="score", columns="year", values="auc")
        d = (a.loc["pmean_V0"] - a.loc["parcel_mean"])
        print(f"C36 {m}: pmean_V0 - parcel_mean per year: { {int(k): float(v) for k, v in d.items()} }; "
              f"mean pseudo={float(d.loc[2019:2023].mean())!r}")


if __name__ == "__main__":
    main()
