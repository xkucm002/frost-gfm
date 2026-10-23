#!/usr/bin/env python3
"""Blind recomputation (Phase 3a, task 4), written from the definitions in
docs/audit/claims_from_draft.md only, before reading the pipeline's evaluation code.

(a) Within-district stratified AUC (C18): orchards only; a district (OKRES_KOD) is
    eligible if it has >= 20 claimed (label == 1) and >= 20 unclaimed (label == 0)
    orchards with a finite score; per-district AUC = Mann-Whitney probability
    P(score_claimed > score_unclaimed) + 0.5 P(tie); pooled with weights n1 * n0.
    Computed from the rerun parcel score tables for AEF d_raw 2024, TESSERA
    d_raw 2024 and the pseudo-year 2021 (and every other pseudo-year as a bonus).
    An independent seeded bootstrap (seed 42, districts resampled) is run twice to
    demonstrate seed reproducibility of this implementation.

(b) d_raw for 5 random orchards (numpy default_rng(42), drawn from the sorted
    orchard ID_DPB list) directly from the extracted embeddings: cosine distance of
    the 2024 vector to the 2019-2023 centroid, (i) centroid = plain mean, (ii) the same
    centroid renormalised to unit length, (iii) per-year vectors L2-normalised before
    averaging (an alternative definition, reported for information).

No module from src/ is imported. NaN handling: rows with a non-finite score are
dropped per score and the number dropped is printed.

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/blind_recompute.py --run runs/R1_20261023
"""
from __future__ import annotations

import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

REPO = Path(__file__).resolve().parents[2]
ORCHARD = "ovocný sad"
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
MIN_PER_CLASS = 20
SEED = 42


def mw_auc(score: np.ndarray, label: np.ndarray) -> float:
    """Mann-Whitney AUC with ties counted 0.5 (rank formula, average ranks)."""
    r = rankdata(score, method="average")
    n1 = int((label == 1).sum())
    n0 = int((label == 0).sum())
    return float((r[label == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def stratified_auc(df: pd.DataFrame, score: str, district: str = "OKRES_KOD") -> dict:
    """Weighted (n1*n0) mean of per-district AUCs over eligible districts."""
    d = df[[district, "label", score]].copy()
    n_before = len(d)
    d = d[np.isfinite(d[score].to_numpy(dtype=float))]
    rows = []
    for k, g in d.groupby(district):
        n1 = int((g["label"] == 1).sum())
        n0 = int((g["label"] == 0).sum())
        if n1 >= MIN_PER_CLASS and n0 >= MIN_PER_CLASS:
            rows.append((k, n1, n0, mw_auc(g[score].to_numpy(float), g["label"].to_numpy(int))))
    t = pd.DataFrame(rows, columns=[district, "n1", "n0", "auc"])
    w = t.n1 * t.n0
    return {
        "score": score,
        "n_rows": n_before,
        "n_dropped_nonfinite": n_before - len(d),
        "n_districts_total": int(d[district].nunique()),
        "n_eligible": len(t),
        "share_orchards_covered": float((t.n1 + t.n0).sum() / len(d)),
        "auc": float((t.auc * w).sum() / w.sum()),
        "table": t,
    }


def boot_ci(t: pd.DataFrame, n_boot: int = 2000, seed: int = SEED) -> tuple[float, float]:
    """Percentile CI from resampling eligible districts (per-district AUC fixed)."""
    rng = np.random.default_rng(seed)
    a = t.auc.to_numpy()
    w = (t.n1 * t.n0).to_numpy(float)
    k = len(a)
    reps = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, k, k)
        reps[b] = (a[idx] * w[idx]).sum() / w[idx].sum()
    return float(np.percentile(reps, 2.5)), float(np.percentile(reps, 97.5))


def cosdist(a: np.ndarray, b: np.ndarray) -> float:
    """1 - cos(a, b)."""
    return float(1.0 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def load_aef(year: int, ids: list[int]) -> pd.DataFrame:
    """Read AEF parcel means for given IDs from data/raw/gee_exports/aef_national_<year>_chunk*.csv."""
    bands = [f"A{i:02d}" for i in range(64)]
    parts = []
    for f in sorted(glob.glob(str(REPO / f"data/raw/gee_exports/aef_national_{year}_chunk*.csv"))):
        x = pd.read_csv(f, usecols=["ID_DPB"] + bands, float_precision="round_trip")
        parts.append(x[x.ID_DPB.isin(ids)])
    out = pd.concat(parts).set_index("ID_DPB")
    assert not out.index.duplicated().any(), f"duplicate IDs in AEF {year}"
    return out[bands]


def load_tessera(run: Path, year: int, ids: list[int]) -> pd.DataFrame:
    """Read TESSERA parcel means from the merged rerun parquet."""
    cols = ["ID_DPB"] + [f"T{i:03d}" for i in range(128)]
    x = pd.read_parquet(run / f"data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet", columns=cols)
    return x[x.ID_DPB.isin(ids)].set_index("ID_DPB")[cols[1:]]


def d_raw_variants(vec: dict[int, np.ndarray]) -> tuple[float, float, float]:
    """d_raw with plain centroid, renormalised centroid, and per-year-normalised centroid."""
    base = np.stack([vec[y] for y in YEARS[:-1]])
    c = base.mean(axis=0)
    c_norm = c / np.linalg.norm(c)
    base_n = base / np.linalg.norm(base, axis=1, keepdims=True)
    c_yn = base_n.mean(axis=0)
    c_yn = c_yn / np.linalg.norm(c_yn)
    e = vec[2024]
    return cosdist(e, c), cosdist(e, c_norm), cosdist(e, c_yn)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    ap.add_argument("--out", default=None, help="optional CSV for the (a) results")
    args = ap.parse_args()
    run = REPO / args.run

    ps = pd.read_csv(run / "results/04_validate_szif/parcel_scores.csv", float_precision="round_trip")
    ts = pd.read_csv(run / "results/tessera/t02_validate/tessera_parcel_scores.csv", float_precision="round_trip")
    aef_o = ps[ps.KULTURANAZ == ORCHARD]
    tes_o = ts[ts.KULTURANAZ == ORCHARD]
    print(f"AEF orchards {len(aef_o)} (claimed {int(aef_o.label.sum())}); "
          f"TESSERA orchards {len(tes_o)} (claimed {int(tes_o.label.sum())})")

    res = []
    for model, df, scores in [
        ("AEF", aef_o, ["d_raw"] + [f"loo_d_{y}" for y in YEARS[:-1]] + ["z_parcel", "d_excess", "d_mahal"]),
        ("TESSERA", tes_o, ["d_raw_cosine"] + [f"loo_d_{y}_cosine" for y in YEARS[:-1]] + ["z_parcel_cosine"]),
    ]:
        for s in scores:
            r = stratified_auc(df, s)
            res.append({"model": model, **{k: v for k, v in r.items() if k != "table"}})
            if s in ("d_raw", "d_raw_cosine"):
                lo1, hi1 = boot_ci(r["table"])
                lo2, hi2 = boot_ci(r["table"])
                print(f"{model} {s}: own district-bootstrap CI (seed 42) run1 [{lo1!r}, {hi1!r}] "
                      f"run2 [{lo2!r}, {hi2!r}] identical={lo1 == lo2 and hi1 == hi2}")
                print(r["table"].to_string(index=False))
    out = pd.DataFrame(res)
    for _, row in out.iterrows():
        print("  " + "; ".join(f"{k}={v!r}" if not isinstance(v, float) else f"{k}={float(v)!r}"
                               for k, v in row.items()))
    if args.out:
        out.to_csv(args.out, index=False)

    # (b) five random orchards
    orchard_ids = sorted(aef_o.ID_DPB.tolist())
    rng = np.random.default_rng(SEED)
    pick = sorted(int(i) for i in rng.choice(orchard_ids, size=5, replace=False))
    print(f"\n(b) orchards drawn with default_rng(42).choice(sorted orchard IDs, 5): {pick}")
    aef = {y: load_aef(y, pick) for y in YEARS}
    tes = {y: load_tessera(run, y, pick) for y in YEARS}
    tvalid = set(tes_o.ID_DPB)
    rows = []
    for i in pick:
        va = {y: aef[y].loc[i].to_numpy(float) for y in YEARS}
        a1, a2, a3 = d_raw_variants(va)
        row = {"ID_DPB": i, "aef_plain": a1, "aef_renorm": a2, "aef_peryear_norm": a3,
               "aef_pipeline_d_raw": float(ps.loc[ps.ID_DPB == i, "d_raw"].iloc[0]),
               "aef_norm_2024": float(np.linalg.norm(va[2024]))}
        vt = {y: tes[y].loc[i].to_numpy(float) for y in YEARS}
        if all(np.isfinite(v).all() for v in vt.values()):
            t1, t2, t3 = d_raw_variants(vt)
        else:
            t1 = t2 = t3 = float("nan")
        row.update(tes_plain=t1, tes_renorm=t2, tes_peryear_norm=t3,
                   tes_pipeline_d_raw=float(ts.loc[ts.ID_DPB == i, "d_raw_cosine"].iloc[0]) if i in tvalid else float("nan"),
                   tes_norm_2024=float(np.linalg.norm(vt[2024])))
        rows.append(row)
    b = pd.DataFrame(rows)
    b["aef_absdiff_plain_vs_pipeline"] = (b.aef_plain - b.aef_pipeline_d_raw).abs()
    b["tes_absdiff_plain_vs_pipeline"] = (b.tes_plain - b.tes_pipeline_d_raw).abs()
    for _, row in b.iterrows():
        print("  " + "; ".join(f"{k}={int(v) if k == 'ID_DPB' else repr(float(v))}" for k, v in row.items()))


if __name__ == "__main__":
    main()
