# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""Appendix B: one re-run of the synthetic tests of the estimands with copied code (seed 42).

The simulations of tools/verify/test_v2_F1.py (Part C) and tools/verify/test_v2_F10.py (Part C) at the
final-run commit 65461fe are copied verbatim (calc/vendor/test_v2_F*_65461fe.py); the numerics come from
copies of src/common/agg_eval.py and embed_eval.py at 65461fe (calc/vendor/common/, sha256 equal to HEAD).
Only addition: the per-simulation values are kept, so that percentiles across simulations can be reported.
The random-number streams are unchanged (same generators, same order of draws), so the means must equal
the stored outputs (docs/audit/07_v2_changes.md F1 table; docs/audit/09_evidence/test_v2_F10.out).

Outputs: calc/out/appB_per_sim.csv (one row per scenario x simulation), calc/out/appB_summary.csv,
         calc/out/appB_run.log.
Usage: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -I calc/appB_rerun.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "appB_vendor"))  # [release] was HERE / "vendor"
from common import agg_eval, embed_eval  # noqa: E402  (copies, side-effect-free)
from common.embed_eval import cosine_distance, f10_scores  # noqa: E402

SEED = 42
N_SIM = 200
OUT = HERE / "out"

# ---------------------------------------------------------------- test_v2_F1.py (65461fe), lines 54-89, verbatim
BASE = [2019, 2020, 2021, 2022, 2023]
EV = 2024


def simulate_f1(rng: np.random.Generator, n_dist: int = 12, n_per: int = 25, dim: int = 16):
    """Exchangeable six-year embeddings; label linked to noise level / tails."""
    n = n_dist * 2 * n_per
    district = np.repeat(np.arange(n_dist), 2 * n_per)
    label = np.tile(np.r_[np.ones(n_per), np.zeros(n_per)], n_dist)
    mu = 1.0 + 0.3 * rng.normal(size=(n, dim))
    sigma = np.where(label == 1, 0.40, 0.28) * rng.uniform(0.7, 1.3, n)
    df = np.where(label == 1, 3.0, 8.0)
    E = {}
    for y in BASE + [EV]:
        t = rng.standard_t(df[:, None], size=(n, dim)) / np.sqrt(df / (df - 2))[:, None]
        E[y] = mu + sigma[:, None] * t
    return E, label, district


def scores(E: dict) -> dict:
    """Reference implementation of all v1 and v2 scores."""
    Eb = np.stack([E[y] for y in BASE])
    s5 = Eb.sum(axis=0)
    p = {y: cosine_distance(Eb[i], (s5 - Eb[i]) / 4) for i, y in enumerate(BASE)}
    m = {y: cosine_distance(E[EV], (s5 - Eb[i]) / 4) for i, y in enumerate(BASE)}
    d_raw = cosine_distance(E[EV], s5 / 5)
    P = np.column_stack([p[y] for y in BASE])
    mp, sp = P.mean(axis=1), P.std(axis=1, ddof=1)
    d_event_m = np.column_stack([m[y] for y in BASE]).mean(axis=1)
    return dict(p=p, m=m, d_raw=d_raw, d_event_m=d_event_m,
                z_parcel=(d_raw - mp) / sp, z_m=(d_event_m - mp) / sp,
                d_excess=d_raw - mp, d_excess_m=d_event_m - mp)


def strat_auc(score, label, district) -> float:
    """Weighted within-district AUC (weights n1*n0)."""
    t = agg_eval.per_district_aucs(score, label, district, 20)
    w = t["n1"].to_numpy(float) * t["n0"].to_numpy(float)
    return float((t["auc_k"].to_numpy() * w).sum() / w.sum())


def part_c_f1(n_sim: int) -> list[dict]:
    """test_v2_F1.py part_c (lines 123-135), keeping per-simulation values."""
    rng = np.random.default_rng(SEED)
    rows = []
    for i in range(n_sim):
        E, label, district = simulate_f1(rng)
        s = scores(E)
        pseudo = np.mean([strat_auc(s["p"][y], label, district) for y in BASE])
        rows.append(dict(
            test="F1", scenario="N", sim=i,
            E2=np.mean([strat_auc(s["m"][y], label, district) for y in BASE]) - pseudo,
            auc_zm_bias=strat_auc(s["z_m"], label, district) - 0.5,
            auc_dexcess_bias=strat_auc(s["d_excess_m"], label, district) - 0.5,
            old_contrast=strat_auc(s["d_raw"], label, district) - pseudo,
            auc_zparcel_bias=strat_auc(s["z_parcel"], label, district) - 0.5,
            auc_dexcess_old_bias=strat_auc(s["d_excess"], label, district) - 0.5))
    return rows


# ---------------------------------------------------------------- test_v2_F10.py (65461fe), lines 37-85, verbatim
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
N_DIST, N_PER, DIM = 12, 25, 16


def simulate_f10(rng: np.random.Generator, scenario: str):
    """Synthetic six-year parcel embeddings for one scenario. Returns (E, label, district)."""
    n = N_DIST * 2 * N_PER
    district = np.repeat(np.arange(N_DIST), 2 * N_PER)
    label = np.tile(np.r_[np.ones(N_PER), np.zeros(N_PER)], N_DIST)
    mu = 1.0 + 0.3 * rng.normal(size=(n, DIM))
    scale = rng.uniform(0.7, 1.3, n)
    if scenario == "S1":                       # claimed parcels noisier, exchangeable years
        sigma = np.where(label == 1, 0.40, 0.28) * scale
    else:
        sigma = 0.30 * scale
    u = rng.normal(size=(n, DIM))
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    rate = np.where(label == 1, 0.12, 0.06) if scenario == "S2" else np.zeros(n)
    E = {}
    for y in YEARS:
        E[y] = mu + (y - YEARS[0]) * rate[:, None] * u + sigma[:, None] * rng.normal(size=(n, DIM))
    if scenario == "S3":                       # 2024 event, claimed only
        w = rng.normal(size=(n, DIM))
        w /= np.linalg.norm(w, axis=1, keepdims=True)
        E[EV] = E[EV] + (0.25 * label)[:, None] * w
    return E, label, district


def contrasts(E, label, district, n_boot: int = 10) -> dict:
    """Point estimates of Contrast_m, Contrast_fd, Contrast_m_placebo, D_placebo."""
    p, m, _dm = embed_eval.matched_scores(E, BASE, EV, cosine_distance)
    f = f10_scores(E, cosine_distance)
    cm = agg_eval.contrast_matched(m, p, label, district, BASE, 20, n_boot, SEED)["contrast"]
    fd = agg_eval.contrast_vs_pseudo({y: f[f"fd_{y}"] for y in embed_eval.F10_FD_YEARS}, label, district,
                                     embed_eval.F10_FD_YEARS[:-1], EV, 20, n_boot, SEED)["contrast"]
    pb = embed_eval.F10_PLACEBO_BASE
    plc = agg_eval.contrast_matched({y: f[f"plc_m_{y}"] for y in pb}, {y: f[f"plc_p_{y}"] for y in pb},
                                    label, district, pb, 20, n_boot, SEED)["contrast"]
    return {"Contrast_m": cm, "Contrast_fd": fd, "Contrast_m_placebo": plc, "D_placebo": cm - plc}


def part_c_f10(n_sim: int) -> list[dict]:
    """test_v2_F10.py part_c (lines 170-182), keeping per-simulation values."""
    rows = []
    for sc in ("S1", "S2", "S3"):
        rng = np.random.default_rng([SEED, int(sc[1])])
        for i in range(n_sim):
            E, label, district = simulate_f10(rng, sc)
            c = contrasts(E, label, district)
            rows.append(dict(test="F10", scenario=sc, sim=i, E2=c["Contrast_m"], Contrast_fd=c["Contrast_fd"],
                             Contrast_placebo=c["Contrast_m_placebo"], D_placebo=c["D_placebo"]))
    return rows


def main() -> None:
    t0 = time.time()
    log = []
    rows = part_c_f1(N_SIM)
    log.append(f"F1 part C done in {time.time() - t0:.1f} s")
    t1 = time.time()
    rows += part_c_f10(N_SIM)
    log.append(f"F10 part C done in {time.time() - t1:.1f} s")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "appB_per_sim.csv", index=False)
    cols = ["E2", "Contrast_fd", "Contrast_placebo", "D_placebo", "auc_zm_bias", "auc_dexcess_bias",
            "old_contrast", "auc_zparcel_bias", "auc_dexcess_old_bias"]
    summ = []
    for (test, sc), g in df.groupby(["test", "scenario"], sort=False):
        for c in cols:
            v = g[c].to_numpy(float)
            if np.all(np.isnan(v)):
                continue
            n_nan = int(np.isnan(v).sum())
            v = v[~np.isnan(v)]
            summ.append(dict(test=test, scenario=sc, quantity=c, n=len(v), n_nan=n_nan, mean=v.mean(),
                             se=v.std(ddof=1) / np.sqrt(len(v)), p2_5=np.percentile(v, 2.5),
                             p97_5=np.percentile(v, 97.5)))
    s = pd.DataFrame(summ)
    s.to_csv(OUT / "appB_summary.csv", index=False)
    log.append(s.to_string())
    log.append(f"total {time.time() - t0:.1f} s; numpy {np.__version__}, pandas {pd.__version__}")
    (OUT / "appB_run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    print("\n".join(log))


if __name__ == "__main__":
    main()
