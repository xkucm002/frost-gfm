#!/usr/bin/env python3
"""Blind recomputation of the v2 primary estimands and the F10 contrasts (Phase 3b, task 3b.1a).

Written from docs/audit/v2_analysis_plan.md sections 1-3 and amendment A (section 7) only,
BEFORE reading results/13_controls_ci/*, results/tessera/t05_controls_ci/*,
src/common/agg_eval.py, src/common/controls.py or any F10 code. The only pipeline code read
beforehand was the file-format part of the loaders (src/04_validate_szif.py:114-203 and
:296-312; src/tessera/t02_validate.py:197-305) to learn column names, dtype and how the AEF
chunks are concatenated. No module of src/ is imported.

Definitions implemented (plan section 2, 3, 7.1):
    e_t      parcel-mean embedding in year t (AEF: EE export columns A00..A63, chunks of a year
             concatenated; TESSERA: parquet columns T000..T127), float64, NOT renormalised.
    c_-Y     plain mean of e_b over (baseline set) minus {Y} (not renormalised).
    p_Y      cos_dist(e_Y, c_-Y);  m_Y = cos_dist(e_E, c_-Y);  d_event_m = mean_Y m_Y.
    cos_dist 1 - a.b / (|a| |b|).
    AUC_k    Mann-Whitney within district k, ties 0.5 (average-rank formula); higher score =
             claimed (no sign flipped).
    wAUC     sum_k w_k AUC_k / sum_k w_k over eligible districts, w_k = n1_k * n0_k.
    E1       wAUC(d_event_m), E = 2024, B = 2019..2023.
    E2       sum_k w_k mean_Y [AUC_k(m_Y) - AUC_k(p_Y)] / sum_k w_k, Y in B.
    F10a     fd_Y = cos_dist(e_Y, e_{Y-1}), Y = 2020..2024;
             Contrast_fd = sum_k w_k [AUC_k(fd_2024) - mean_{Y=2020..2023} AUC_k(fd_Y)] / sum_k w_k.
    F10b     E = 2023, B_p = 2019..2022: E1_placebo = wAUC(mean_Y m_Y), Contrast_m_placebo as E2;
             D_placebo = E2 - Contrast_m_placebo.
    F10c     E = 2024, B' = {2019, 2020, 2022, 2023}: E1_excl2021, Contrast_m_excl2021.

Population (plan section 1): orchards (KULTURANAZ == "ovocný sad") with in_common == True in
runs/<RUN>/data/processed/common_population.csv; eligible districts from
common_eligible_districts.csv (also recomputed here: >= 20 claimed and >= 20 unclaimed common
orchards; the two sets are compared). Labels: ID_DPB present in szif_ground_truth_by_dpb.csv
(compared with the `label` column of common_population.csv). The common-population rule is
recomputed independently from the embeddings and compared with `in_common`.

Two-stage bootstrap (independent implementation): per replicate, stage 1 draws K districts
with replacement from the K eligible districts; stage 2 draws, for EVERY drawn district copy
independently, n1 claimed and n0 unclaimed parcels with replacement within that district.
Each copy contributes w = n1 * n0 and its AUC. All scores use the same draws (paired).
B = 2000, numpy default_rng(42), 95 % percentile interval (numpy linear interpolation).

Usage (repo root):
    PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/blind_v2.py \
        --run runs/R2_20261023 --out <csv path> [--B 2000]
"""
from __future__ import annotations

import argparse
import glob
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

REPO = Path(__file__).resolve().parents[2]
ORCHARD = "ovocný sad"
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
BASE = [2019, 2020, 2021, 2022, 2023]
EVENT = 2024
PLC_EVENT = 2023
PLC_BASE = [2019, 2020, 2021, 2022]
X21_BASE = [2019, 2020, 2022, 2023]
FD_YEARS = [2020, 2021, 2022, 2023, 2024]
MIN_PER_CLASS = 20
SEED = 42


# ----------------------------------------------------------------------------- loading
def load_aef(csv_dir: Path) -> tuple[np.ndarray, dict[int, np.ndarray], pd.DataFrame]:
    """Read data/raw/gee_exports/aef_national_{year}_chunk*.csv.

    Returns sorted IDs, {year: float64 array aligned to IDs}, and the 2024 meta columns
    (ID_DPB, KULTURANAZ, OKRES_KOD) aligned to IDs.
    """
    rx = re.compile(r"^A\d{2}$")
    per_year: dict[int, pd.DataFrame] = {}
    for y in YEARS:
        files = sorted(glob.glob(str(csv_dir / f"aef_national_{y}_chunk*.csv")))
        assert len(files) == 10, (y, len(files))
        parts = []
        for f in files:
            cols = list(pd.read_csv(f, nrows=0).columns)
            ecols = sorted(c for c in cols if rx.match(c))
            assert len(ecols) == 64, (f, len(ecols))
            parts.append(pd.read_csv(f, usecols=ecols + ["ID_DPB", "KULTURANAZ", "OKRES_KOD"]))
        df = pd.concat(parts, ignore_index=True)
        assert df["ID_DPB"].is_unique, f"AEF {y}: duplicate ID_DPB"
        per_year[y] = df.set_index("ID_DPB")
        print(f"[AEF] {y}: {len(files)} chunks, {len(df)} rows, 64 dims")
    ids = np.array(sorted(per_year[YEARS[0]].index))
    for y in YEARS:
        assert set(per_year[y].index) == set(ids), f"AEF {y}: ID set differs"
    ecols = [f"A{i:02d}" for i in range(64)]
    E = {y: per_year[y].loc[ids, ecols].to_numpy(dtype=np.float64) for y in YEARS}
    meta = per_year[2024].loc[ids, ["KULTURANAZ", "OKRES_KOD"]].reset_index()
    return ids, E, meta


def load_tessera(tdir: Path) -> tuple[np.ndarray, dict[int, np.ndarray], dict[int, np.ndarray]]:
    """Read tessera_{year}.parquet; returns sorted IDs, {year: float64 emb}, {year: n_pixels_weighted}."""
    tcols = [f"T{i:03d}" for i in range(128)]
    E, N, idset = {}, {}, None
    frames = {}
    for y in YEARS:
        df = pd.read_parquet(tdir / f"tessera_{y}.parquet")
        assert df["ID_DPB"].is_unique
        assert all(c in df.columns for c in tcols)
        frames[y] = df.set_index("ID_DPB")
        s = set(df["ID_DPB"])
        idset = s if idset is None else idset
        assert s == idset, f"TESSERA {y}: ID set differs"
        print(f"[TESSERA] {y}: {len(df)} rows, dtype {df[tcols[0]].dtype}")
    ids = np.array(sorted(idset))
    for y in YEARS:
        E[y] = frames[y].loc[ids, tcols].to_numpy(dtype=np.float64)
        N[y] = frames[y].loc[ids, "n_pixels_weighted"].to_numpy(dtype=np.float64)
    return ids, E, N


# ----------------------------------------------------------------------------- scores
def cos_dist(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Row-wise cosine distance 1 - a.b/(|a||b|)."""
    num = (a * b).sum(axis=1)
    den = np.sqrt((a * a).sum(axis=1)) * np.sqrt((b * b).sum(axis=1))
    return 1.0 - num / den


def matched(E: dict[int, np.ndarray], event: int, base: list[int], tag: str) -> dict[str, np.ndarray]:
    """p_Y, m_Y and d_event_m for a given event year and baseline set."""
    out: dict[str, np.ndarray] = {}
    ms = []
    for Y in base:
        others = [b for b in base if b != Y]
        c = np.mean(np.stack([E[b] for b in others]), axis=0)
        out[f"{tag}p_{Y}"] = cos_dist(E[Y], c)
        out[f"{tag}m_{Y}"] = cos_dist(E[event], c)
        ms.append(out[f"{tag}m_{Y}"])
    out[f"{tag}d_event_m"] = np.mean(np.stack(ms), axis=0)
    return out


def all_scores(E: dict[int, np.ndarray]) -> pd.DataFrame:
    """Every score needed for E1, E2 and F10 a-c (plus d_raw, descriptive)."""
    s: dict[str, np.ndarray] = {}
    s.update(matched(E, EVENT, BASE, ""))
    s.update(matched(E, PLC_EVENT, PLC_BASE, "plc_"))
    s.update(matched(E, EVENT, X21_BASE, "x21_"))
    for Y in FD_YEARS:
        s[f"fd_{Y}"] = cos_dist(E[Y], E[Y - 1])
    cB = np.mean(np.stack([E[b] for b in BASE]), axis=0)
    s["d_raw"] = cos_dist(E[EVENT], cB)
    return pd.DataFrame(s)


# ----------------------------------------------------------------------------- AUC
def auc_cols(X: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """Mann-Whitney AUC (ties 0.5) of every column of X; lab is 0/1."""
    r = rankdata(X, method="average", axis=0)
    n1 = int(lab.sum())
    n0 = len(lab) - n1
    return (r[lab == 1].sum(axis=0) - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def district_aucs(S: np.ndarray, lab: np.ndarray, dist: np.ndarray, districts: list) -> tuple[np.ndarray, np.ndarray]:
    """Per-district AUC matrix (K x n_scores) and weights n1*n0."""
    A, w = [], []
    for k in districts:
        m = dist == k
        A.append(auc_cols(S[m], lab[m]))
        n1 = int(lab[m].sum())
        w.append(n1 * (int(m.sum()) - n1))
    return np.array(A), np.array(w, dtype=np.float64)


def estimands(A: np.ndarray, w: np.ndarray, col: dict[str, int]) -> dict[str, float]:
    """Point estimands from a per-district AUC matrix A (rows = district copies)."""
    W = w.sum()
    wa = (w[:, None] * A).sum(axis=0) / W   # weighted AUC per score

    def g(n: str) -> float:
        return float(wa[col[n]])

    def contrast(tag: str, base: list[int]) -> float:
        return float(np.mean([g(f"{tag}m_{Y}") - g(f"{tag}p_{Y}") for Y in base]))

    out = {"E1": g("d_event_m"), "E2": contrast("", BASE),
           "AUC_fd_2024": g("fd_2024"),
           "Contrast_fd": g("fd_2024") - float(np.mean([g(f"fd_{Y}") for Y in FD_YEARS[:-1]])),
           "E1_placebo": g("plc_d_event_m"), "Contrast_m_placebo": contrast("plc_", PLC_BASE),
           "E1_excl2021": g("x21_d_event_m"), "Contrast_m_excl2021": contrast("x21_", X21_BASE),
           "AUC_d_raw": g("d_raw")}
    out["D_placebo"] = out["E2"] - out["Contrast_m_placebo"]
    for n in col:
        out[f"AUC[{n}]"] = g(n)
    return out


def two_stage(S: np.ndarray, lab: np.ndarray, dist: np.ndarray, districts: list,
              col: dict[str, int], B: int, seed: int) -> pd.DataFrame:
    """Independent two-stage bootstrap; returns one row of estimands per replicate."""
    rng = np.random.default_rng(seed)
    pos = {k: np.flatnonzero((dist == k) & (lab == 1)) for k in districts}
    neg = {k: np.flatnonzero((dist == k) & (lab == 0)) for k in districts}
    K = len(districts)
    reps = []
    for _ in range(B):
        ks = rng.integers(0, K, size=K)
        A, w = [], []
        for j in ks:
            k = districts[j]
            i1 = rng.choice(pos[k], size=len(pos[k]), replace=True)
            i0 = rng.choice(neg[k], size=len(neg[k]), replace=True)
            idx = np.concatenate([i1, i0])
            lb = np.concatenate([np.ones(len(i1), int), np.zeros(len(i0), int)])
            A.append(auc_cols(S[idx], lb))
            w.append(len(i1) * len(i0))
        reps.append(estimands(np.array(A), np.array(w, dtype=np.float64), col))
    return pd.DataFrame(reps)


# ----------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R2_20261023")
    ap.add_argument("--out", required=True)
    ap.add_argument("--B", type=int, default=2000)
    ap.add_argument("--no-boot", action="store_true")
    a = ap.parse_args()
    run = REPO / a.run

    pop = pd.read_csv(run / "data/processed/common_population.csv")
    elig_file = sorted(pd.read_csv(run / "data/processed/common_eligible_districts.csv")["OKRES_KOD"].tolist())
    szif = pd.read_csv(run / "data/processed/szif_ground_truth_by_dpb.csv")
    assert szif["ID_DPB"].is_unique
    pop["label_blind"] = pop["ID_DPB"].isin(szif["ID_DPB"]).astype(int)
    print(f"[labels] szif rows {len(szif)}; label_blind sum {pop['label_blind'].sum()}; "
          f"mismatches vs common_population.label: {(pop['label_blind'] != pop['label']).sum()}")

    aef_ids, EA, ameta = load_aef(REPO / "data/raw/gee_exports")
    tes_ids, ET, NT = load_tessera(run / "data/raw/tessera/v1.1_dclimate")
    assert (aef_ids == tes_ids).all()
    ids = aef_ids

    # independent common-population rule
    aef_fin = np.all([np.isfinite(EA[y]).all(axis=1) for y in YEARS], axis=0)
    npw = np.stack([NT[y] for y in YEARS], axis=1)
    med = np.nanmedian(npw, axis=1)
    tv = np.all([np.isfinite(ET[y]).all(axis=1) & (NT[y] >= 0.5 * med) for y in YEARS], axis=0)
    blind_common = pd.Series(aef_fin & tv, index=ids)
    pc = pop.set_index("ID_DPB")
    print(f"[population] AEF finite all years: {aef_fin.sum()}; TESSERA valid: {tv.sum()}; "
          f"common: {blind_common.sum()}; mismatches vs in_common: "
          f"{(blind_common.loc[pc.index] != pc['in_common'].astype(bool)).sum()}")
    # meta agreement
    am = ameta.set_index("ID_DPB").loc[pc.index]
    print(f"[meta] KULTURANAZ mismatches: {(am['KULTURANAZ'] != pc['KULTURANAZ']).sum()}; "
          f"OKRES_KOD mismatches: {(am['OKRES_KOD'] != pc['OKRES_KOD']).sum()}")
    for nm, E in (("AEF", EA), ("TESSERA", ET)):
        nrm = np.sqrt((E[2024] ** 2).sum(axis=1))
        print(f"[{nm}] 2024 vector norm min/median/max: {nrm.min():.6f} {np.median(nrm):.6f} {nrm.max():.6f}")

    orch = pc[(pc["KULTURANAZ"] == ORCHARD) & (pc["in_common"].astype(bool))]
    n1 = int(orch["label_blind"].sum())
    print(f"[orchards] common orchards {len(orch)}; claimed {n1}; unclaimed {len(orch) - n1}")
    g = orch.groupby("OKRES_KOD")["label_blind"].agg(["sum", "count"])
    elig_blind = sorted(g[(g["sum"] >= MIN_PER_CLASS) & (g["count"] - g["sum"] >= MIN_PER_CLASS)].index.tolist())
    print(f"[districts] blind eligible {len(elig_blind)}: {elig_blind}; equal to file: {elig_blind == elig_file}")
    districts = elig_file
    sub = orch[orch["OKRES_KOD"].isin(districts)]
    print(f"[analysis] orchards in eligible districts: {len(sub)} (claimed {int(sub['label_blind'].sum())})")

    rows = []
    t0 = time.time()
    for nm, E in (("AEF", EA), ("TESSERA", ET)):
        sc = all_scores(E)
        sc.index = ids
        S_df = sc.loc[sub.index]
        nan_counts = (~np.isfinite(S_df.to_numpy())).sum(axis=0)
        print(f"[{nm}] non-finite score values in analysis set: {int(nan_counts.sum())} "
              f"(per column max {int(nan_counts.max())})")
        assert nan_counts.sum() == 0, "NaN scores: handling not specified by the plan"
        S = S_df.to_numpy()
        col = {c: i for i, c in enumerate(S_df.columns)}
        lab = sub["label_blind"].to_numpy()
        dist = sub["OKRES_KOD"].to_numpy()
        A, w = district_aucs(S, lab, dist, districts)
        pt = estimands(A, w, col)
        if not a.no_boot:
            reps = two_stage(S, lab, dist, districts, col, a.B, SEED)
            lo = {c: float(np.percentile(reps[c].to_numpy(), 2.5)) for c in reps.columns}
            hi = {c: float(np.percentile(reps[c].to_numpy(), 97.5)) for c in reps.columns}
        for q, v in pt.items():
            rows.append({"model": nm, "quantity": q, "point": repr(v),
                         "ci_lo": repr(lo[q]) if not a.no_boot else "",
                         "ci_hi": repr(hi[q]) if not a.no_boot else "",
                         "n_districts": len(districts), "n_orchards": len(sub),
                         "n_claimed": int(lab.sum()), "B": 0 if a.no_boot else a.B, "seed": SEED})
        print(f"[{nm}] E1 {pt['E1']!r} E2 {pt['E2']!r} Contrast_fd {pt['Contrast_fd']!r} "
              f"placebo {pt['Contrast_m_placebo']!r} D_placebo {pt['D_placebo']!r} "
              f"E1_x21 {pt['E1_excl2021']!r} C_x21 {pt['Contrast_m_excl2021']!r} ({time.time() - t0:.0f} s)")
        if not a.no_boot:
            print(f"[{nm}] E1 CI [{lo['E1']!r}, {hi['E1']!r}]  E2 CI [{lo['E2']!r}, {hi['E2']!r}]")
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print(f"wrote {a.out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
