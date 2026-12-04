#!/usr/bin/env python3
"""Unit check for v2-F1: matched references (synthetic data only).

Notation: baseline B = 2019..2023, event E = 2024, c_-Y = mean of e_b over B minus {Y}.
p_Y = cos(e_Y, c_-Y), m_Y = cos(e_E, c_-Y), d_event_m = mean_Y m_Y, d_raw = cos(e_E, c_B).

Part A: ``metric_scores`` taken from src/tessera/t02_validate.py with ``ast`` (only that
        function is executed) gives the reference values of m_Y, d_event_m, z_m and
        d_excess_m (max |diff| < 1e-12) on random data.
Part B: ``agg_eval.contrast_matched`` (i) is exactly 0 with CI [0, 0] when m_Y == p_Y,
        (ii) matches a hand-computed weighted contrast.
Part C: 200 simulations of exchangeable data (all six years i.i.d. given the parcel;
        no event effect; the label is linked to parcel noise level and heavy tails, so
        the label is informative about every distance). Mean old contrast
        (AUC(d_raw) - mean_Y AUC(p_Y)) and mean new Contrast_m are reported side by side,
        together with the mean AUC - 0.5 of z_parcel vs z_m. Pass: |mean Contrast_m| below
        3 standard errors.

Only side-effect-free common modules (src/common/agg_eval.py, embed_eval.py) are
loaded; no pipeline script is imported.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F1.py [--n-sim 200]
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from common import agg_eval  # noqa: E402  (side-effect-free, see test_v2_F0.py)
from common.embed_eval import cosine_distance  # noqa: E402

SEED = 42
BASE = [2019, 2020, 2021, 2022, 2023]
EV = 2024


def load_metric_scores():
    """Return t02's ``metric_scores`` without importing t02."""
    src = ROOT / "src" / "tessera" / "t02_validate.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "metric_scores"]
    ns: dict = {"np": np}
    exec(compile(ast.Module(body=fn, type_ignores=[]), str(src), "exec"), ns)
    return ns["metric_scores"]


def simulate(rng: np.random.Generator, n_dist: int = 12, n_per: int = 25, dim: int = 16):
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


def part_a(metric_scores) -> int:
    rng = np.random.default_rng(SEED)
    E, _l, _d = simulate(rng, n_dist=2, n_per=20)
    ref = scores(E)
    Eb = np.stack([E[y] for y in BASE])
    s5 = Eb.sum(axis=0)
    cen_m = {y: (s5 - Eb[i]) / 4 for i, y in enumerate(BASE)}
    _loo, d_raw, _z, _dx, _sd0, matched = metric_scores(Eb, s5 / 5, cen_m, BASE, E[EV], cosine_distance)
    diffs = [np.max(np.abs(matched["m_d"][y] - ref["m"][y])) for y in BASE]
    diffs += [np.max(np.abs(matched[k] - ref[k])) for k in ("d_event_m", "z_m", "d_excess_m")]
    diffs.append(np.max(np.abs(d_raw - ref["d_raw"])))
    mx = float(max(diffs))
    print(f"Part A: t02 metric_scores vs reference, max |diff| = {mx:.3e}")
    return int(mx >= 1e-12)


def part_b() -> int:
    rng = np.random.default_rng(SEED)
    E, label, district = simulate(rng)
    s = scores(E)
    same = agg_eval.contrast_matched(s["p"], s["p"], label, district, BASE, 20, 200, SEED)
    ok1 = same["contrast"] == 0 and same["ci_low_two_stage"] == 0 and same["ci_high_two_stage"] == 0
    res = agg_eval.contrast_matched(s["m"], s["p"], label, district, BASE, 20, 200, SEED)
    hand = np.mean([strat_auc(s["m"][y], label, district) - strat_auc(s["p"][y], label, district)
                    for y in BASE])
    ok2 = abs(res["contrast"] - hand) < 1e-12
    print(f"Part B: m_Y == p_Y -> contrast {same['contrast']}, CI [{same['ci_low_two_stage']}, "
          f"{same['ci_high_two_stage']}] ({'ok' if ok1 else 'FAIL'}); contrast_matched "
          f"{res['contrast']:.6f} vs hand {hand:.6f} ({'ok' if ok2 else 'FAIL'})")
    return int(not ok1) + int(not ok2)


def part_c(n_sim: int) -> int:
    rng = np.random.default_rng(SEED)
    old, new, z_old, z_new, dx_old, dx_new = [], [], [], [], [], []
    for _ in range(n_sim):
        E, label, district = simulate(rng)
        s = scores(E)
        pseudo = np.mean([strat_auc(s["p"][y], label, district) for y in BASE])
        old.append(strat_auc(s["d_raw"], label, district) - pseudo)
        new.append(np.mean([strat_auc(s["m"][y], label, district) for y in BASE]) - pseudo)
        z_old.append(strat_auc(s["z_parcel"], label, district) - 0.5)
        z_new.append(strat_auc(s["z_m"], label, district) - 0.5)
        dx_old.append(strat_auc(s["d_excess"], label, district) - 0.5)
        dx_new.append(strat_auc(s["d_excess_m"], label, district) - 0.5)

    def ms(x):
        x = np.asarray(x)
        return x.mean(), x.std(ddof=1) / np.sqrt(len(x))

    print(f"Part C: {n_sim} exchangeable simulations (no event effect), mean (SE):")
    for name, a, b in (("contrast", old, new), ("AUC(z) - 0.5", z_old, z_new),
                       ("AUC(d_excess) - 0.5", dx_old, dx_new)):
        (ma, sa), (mb, sb) = ms(a), ms(b)
        print(f"  {name:20s} old {ma:+.5f} ({sa:.5f})   new {mb:+.5f} ({sb:.5f})")
    m_new, se_new = ms(new)
    ok = abs(m_new) < 3 * se_new
    print(f"  pass criterion |mean Contrast_m| < 3 SE: {abs(m_new):.5f} < {3 * se_new:.5f} -> {ok}")
    return int(not ok)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sim", type=int, default=200)
    args = ap.parse_args()
    fails = part_a(load_metric_scores()) + part_b() + part_c(args.n_sim)
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
