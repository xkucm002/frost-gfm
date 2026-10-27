#!/usr/bin/env python3
"""Why is results/12_aggregation_test/figures/parcel_mean_vs_pmean_V0_scatter.png byte-identical
in R2 (4,800 orchards) and R2b (4,792 common orchards, D16)?

Re-renders the scatter from the data with the figure settings of src/12_aggregation_test.py
(step8_figures: figsize 6x6, scatter alpha 0.5, s 12, red/blue by label, DPI 300, tight_layout,
same labels/title; x = parcel_scores.csv d_raw, y = pmean_V0 2024 = mean of d2024 over the parcel's
pixel rows, NaN if < 5 pixels; points in parcel_scores.csv row order) for both populations, then
  - compares each render's sha256 with the pipeline PNG of the corresponding run,
  - compares the two renders pixel by pixel (decoded RGBA arrays).
Writes nothing outside --scratch.

Usage:
  PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache MPLBACKEND=Agg .venv/bin/python -B tools/verify/scatter_png_check.py \
      --a runs/R2_20261023 --b runs/R2b_20261027 --scratch <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ORCHARD = "ovocný sad"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def render(ps: pd.DataFrame, pm: pd.Series, out: Path) -> int:
    """Draw the scatter; return number of points drawn."""
    label_s = ps.set_index("ID_DPB")["label"]
    pm_2024 = ps.set_index("ID_DPB")["d_raw"].reindex(label_s.index)
    px_2024 = pm.reindex(label_s.index)
    ok = pm_2024.notna() & px_2024.notna()
    fig, ax = plt.subplots(figsize=(6, 6))
    colors = np.where(label_s[ok].to_numpy() == 1, "tab:red", "tab:blue")
    ax.scatter(pm_2024[ok], px_2024[ok], c=colors, alpha=0.5, s=12)
    ax.set_xlabel("parcel_mean d_raw (2024)")
    ax.set_ylabel("pmean_V0 (2024)")
    ax.set_title("AEF orchards: parcel_mean vs. pmean_V0 (2024)\nred = damaged, blue = undamaged")
    fig.tight_layout()
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return int(ok.sum())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", type=Path, required=True)
    ap.add_argument("--b", type=Path, required=True)
    ap.add_argument("--scratch", type=Path, required=True)
    x = ap.parse_args()
    x.scratch.mkdir(parents=True, exist_ok=True)
    ps = pd.read_csv(x.b / "results/04_validate_szif/parcel_scores.csv", usecols=["ID_DPB", "KULTURANAZ", "label", "in_common", "d_raw"])
    px = pd.read_parquet(x.b / "data/processed/agg/aef_pixel_distances.parquet", columns=["ID_DPB", "d2024"])
    g = px.groupby("ID_DPB")["d2024"].agg(["mean", "count"])
    pm = g["mean"].where(g["count"] >= 5)
    renders = {}
    for name, run, sel in (("all_4800", x.a, ps["KULTURANAZ"] == ORCHARD),
                           ("common_4792", x.b, (ps["KULTURANAZ"] == ORCHARD) & ps["in_common"])):
        sub = ps[sel & ps["ID_DPB"].isin(g.index)].reset_index(drop=True)
        out = x.scratch / f"scatter_{name}.png"
        n = render(sub, pm, out)
        ref = run / "results/12_aggregation_test/figures/parcel_mean_vs_pmean_V0_scatter.png"
        print(f"{name}: orchards {len(sub)}, points drawn {n}; render sha256 {sha(out)[:16]}; "
              f"{run.name} pipeline PNG sha256 {sha(ref)[:16]}; equal {sha(out) == sha(ref)}")
        renders[name] = plt.imread(out)
    allo = ps[(ps["KULTURANAZ"] == ORCHARD) & ps["ID_DPB"].isin(g.index)]
    # controls: (1) drop the 8 orchards with the largest d_raw (axis limits change);
    # (2) five draws (numpy default_rng(42)) of 8 random orchards from the interior (d_raw and
    #     pmean_V0 2024 both within their 5-95 % range; axis limits unchanged)
    xr_all, yr_all = allo["d_raw"], pm.reindex(allo["ID_DPB"]).set_axis(allo.index)
    inner = allo.index[(xr_all.between(xr_all.quantile(0.05), xr_all.quantile(0.95)))
                       & (yr_all.between(yr_all.quantile(0.05), yr_all.quantile(0.95)))]
    rng = np.random.default_rng(42)
    ctrls = [("8 largest d_raw", allo["d_raw"].nlargest(8).index)] + [
        (f"8 random interior, draw {k + 1}", rng.choice(inner, 8, replace=False)) for k in range(5)]
    for lab, drop in ctrls:
        out = x.scratch / "scatter_control.png"
        render(allo.drop(drop).reset_index(drop=True), pm, out)
        dc = np.abs(renders["all_4800"].astype(float) - plt.imread(out).astype(float))
        print(f"control 4,800 minus {lab} vs all_4800: differing pixels {int((dc.max(axis=-1) > 0).sum())}")
    # where are the 8 non-common orchards? number of other orchards within 0.0005 in both coordinates
    pm_ = pm.reindex(allo["ID_DPB"]).to_numpy()
    xr, yr = allo["d_raw"].to_numpy(), pm_
    for i in np.flatnonzero(~allo["in_common"].to_numpy()):
        near = int(((np.abs(xr - xr[i]) < 0.0005) & (np.abs(yr - yr[i]) < 0.0005)).sum()) - 1
        print(f"  non-common orchard {allo['ID_DPB'].iloc[i]} (label {allo['label'].iloc[i]}): d_raw {float(xr[i])!r}, pmean_V0 2024 {float(yr[i])!r}, other orchards within 0.0005: {near}")
    a, b = renders["all_4800"], renders["common_4792"]
    d = np.abs(a.astype(float) - b.astype(float))
    print(f"render all_4800 vs common_4792: shape {a.shape} / {b.shape}; differing pixels {int((d.max(axis=-1) > 0).sum())}; "
          f"max |diff| {float(d.max())!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
