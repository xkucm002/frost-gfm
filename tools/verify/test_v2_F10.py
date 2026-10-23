#!/usr/bin/env python3
"""Unit check for v2-F10: gap-matched, placebo and baseline-sensitivity contrasts
(synthetic data only; no pipeline script is imported or run).

Part A: ``embed_eval.f10_scores`` equals an explicit loop reference (max |diff| < 1e-12);
        04 / t02 call it, 13 / t05 call ``controls.f10_evaluate`` (source text).
Part B: ``controls.f10_evaluate`` on one synthetic population: D_placebo = E2 minus
        Contrast_m_placebo exactly, its CI comes from the paired replicate difference,
        Contrast_fd equals a hand-computed weighted contrast, 32 label-noise rows with
        U_adjusted = U / (1 - a - b).
Part C: 200 simulations per scenario (district-stratified AUCs, 12 districts x 25 claimed
        x 25 unclaimed, dim 16, years 2019-2024), mean (SE) of Contrast_m, Contrast_fd,
        Contrast_m_placebo and D_placebo:
  S1 label-linked variance, no trend, no event  -> all four |mean| < 3 SE.
  S2 label-linked linear trend (claimed drift faster), no event
                                                -> |mean Contrast_fd| < 3 SE and
                                                   |mean D_placebo| < 3 SE; Contrast_m bias reported.
  S3 event effect in 2024 for claimed only, no trend
                                                -> Contrast_m, Contrast_fd, D_placebo mean > 3 SE,
                                                   |mean Contrast_m_placebo| < 3 SE.
Point estimates do not depend on the bootstrap, so Part C uses n_boot = 10.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F10.py [--n-sim 200]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from common import agg_eval, controls, embed_eval  # noqa: E402  (side-effect-free)
from common.embed_eval import cosine_distance, f10_scores  # noqa: E402

SEED = 42
YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
BASE = [2019, 2020, 2021, 2022, 2023]
EV = 2024
N_DIST, N_PER, DIM = 12, 25, 16


def simulate(rng: np.random.Generator, scenario: str):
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


def part_a() -> bool:
    print("\n=== Part A: f10_scores vs explicit reference ===")
    rng = np.random.default_rng(SEED)
    E, _l, _d = simulate(rng, "S1")
    f = f10_scores(E, cosine_distance)

    def cos(a, b):
        return np.array([1 - a[i] @ b[i] / (np.linalg.norm(a[i]) * np.linalg.norm(b[i]))
                         for i in range(len(a))])

    ref = {f"fd_{y}": cos(E[y], E[y - 1]) for y in range(2020, 2025)}
    for pref, base, ev in (("plc", [2019, 2020, 2021, 2022], 2023), ("x21", [2019, 2020, 2022, 2023], 2024)):
        ms = []
        for y in base:
            cen = np.mean([E[b] for b in base if b != y], axis=0)
            ref[f"{pref}_p_{y}"] = cos(E[y], cen)
            ref[f"{pref}_m_{y}"] = cos(E[ev], cen)
            ms.append(ref[f"{pref}_m_{y}"])
        ref[f"{pref}_d_event_m"] = np.mean(ms, axis=0)
    keys_ok = set(ref) == set(f)
    dmax = max(float(np.max(np.abs(f[k] - ref[k]))) for k in ref)
    print(f"  columns: {len(f)} (equal key sets: {keys_ok}); max |diff| = {dmax:.3e}")
    txt = {p: (ROOT / p).read_text(encoding="utf-8") for p in (
        "src/04_validate_szif.py", "src/tessera/t02_validate.py",
        "src/13_controls_ci.py", "src/tessera/t05_controls_ci.py")}
    calls = {"src/04_validate_szif.py": "f10_scores(E, cosine_distance)",
             "src/tessera/t02_validate.py": "f10_scores(E, cosine_distance)",
             "src/13_controls_ci.py": "controls.f10_evaluate(",
             "src/tessera/t05_controls_ci.py": "controls.f10_evaluate("}
    calls_ok = all(c in txt[p] for p, c in calls.items())
    out_ok = all("MAIN_label_noise_bound.csv" in txt[p] for p in
                 ("src/13_controls_ci.py", "src/tessera/t05_controls_ci.py"))
    print(f"  call sites present: {calls_ok}; MAIN_label_noise_bound.csv written by 13/t05: {out_ok}")
    ok = keys_ok and dmax < 1e-12 and calls_ok and out_ok
    print(f"  Part A: {'PASS' if ok else 'FAIL'}")
    return ok


def part_b() -> bool:
    print("\n=== Part B: controls.f10_evaluate on one synthetic population (n_boot = 200) ===")
    import pandas as pd
    n_boot = 200
    rng = np.random.default_rng(SEED + 1)
    E, label, district = simulate(rng, "S3")
    p, m, dm = embed_eval.matched_scores(E, BASE, EV, cosine_distance)
    df = pd.DataFrame({"d_event_m": dm, **f10_scores(E, cosine_distance)})
    common = np.arange(N_DIST)
    e1 = agg_eval.stratified_auc_two_stage(dm, label, district, 20, n_boot, SEED)
    e2 = agg_eval.contrast_matched(m, p, label, district, BASE, 20, n_boot, SEED, return_reps=True)
    e2.pop("elig_codes")
    a_rows, c_rows, n_rows = controls.f10_evaluate("SYN", df, lambda k: k, label, district, common, e2,
                                                    e1["draws"], "cosine", 20, n_boot, SEED, log=lambda *a: None)
    C = {r["contrast_type"]: r for r in c_rows}
    plc = C["placebo_2023 (F10b)"]
    d = C["D_placebo (F10b)"]
    ok_d = abs(d["contrast"] - (e2["contrast"] - plc["contrast"])) < 1e-15
    pb = embed_eval.F10_PLACEBO_BASE
    plc2 = agg_eval.contrast_matched({y: df[f"plc_m_{y}"].to_numpy() for y in pb},
                                     {y: df[f"plc_p_{y}"].to_numpy() for y in pb},
                                     label, district, pb, 20, n_boot, SEED, return_reps=True)
    lo, hi = agg_eval.ci95(e2["reps_two_stage"] - plc2["reps_two_stage"])
    ok_ci = abs(lo - d["ci_low_two_stage"]) < 1e-15 and abs(hi - d["ci_high_two_stage"]) < 1e-15
    # hand-computed Contrast_fd: per district AUC_k(fd_2024) - mean_Y AUC_k(fd_Y), weights n1*n0
    num = den = 0.0
    for k in range(N_DIST):
        i = district == k
        lab = label[i]
        auc = {y: embed_eval.auc_point(df[f"fd_{y}"].to_numpy()[i], lab) for y in embed_eval.F10_FD_YEARS}
        w = lab.sum() * (1 - lab).sum()
        num += w * (auc[2024] - np.mean([auc[y] for y in embed_eval.F10_FD_YEARS[:-1]]))
        den += w
    fd_hand = num / den
    ok_fd = abs(C["fd (F10a)"]["contrast"] - fd_hand) < 1e-12
    ok_n = len(n_rows) == 32 and all(abs(r["U_adjusted"] - r["U_ci_high_two_stage"] / (1 - r["a"] - r["b"]))
                                     < 1e-15 for r in n_rows)
    kinds = sorted({r["kind"] for r in a_rows})
    print(f"  D_placebo = E2 - placebo: {ok_d} ({d['contrast']:.6f} = {e2['contrast']:.6f} - "
          f"{plc['contrast']:.6f}); CI from paired replicates: {ok_ci} [{lo:.6f}, {hi:.6f}]")
    print(f"  Contrast_fd {C['fd (F10a)']['contrast']:.6f} vs hand {fd_hand:.6f}: {ok_fd}")
    print(f"  label-noise rows: {len(n_rows)}, formula ok: {ok_n}; AUC rows: {len(a_rows)}, kinds {kinds}")
    print(f"  contrast_type values: {[r['contrast_type'] for r in c_rows]}")
    ok = ok_d and ok_ci and ok_fd and ok_n and len(a_rows) == 23
    print(f"  Part B: {'PASS' if ok else 'FAIL'}")
    return ok


def part_c(n_sim: int) -> bool:
    print(f"\n=== Part C: {n_sim} simulations per scenario ===")
    names = ["Contrast_m", "Contrast_fd", "Contrast_m_placebo", "D_placebo"]
    ok_all = True
    for sc in ("S1", "S2", "S3"):
        rng = np.random.default_rng([SEED, int(sc[1])])
        vals = {k: [] for k in names}
        for _ in range(n_sim):
            E, label, district = simulate(rng, sc)
            for k, v in contrasts(E, label, district).items():
                vals[k].append(v)
        st = {k: (float(np.mean(v)), float(np.std(v, ddof=1) / np.sqrt(len(v)))) for k, v in vals.items()}
        print(f"  {sc}: " + "; ".join(f"{k} {mu:+.5f} ({se:.5f})" for k, (mu, se) in st.items()))
        z = {k: mu / se for k, (mu, se) in st.items()}
        if sc == "S1":
            crit = {k: abs(z[k]) < 3 for k in names}
        elif sc == "S2":
            crit = {"Contrast_fd": abs(z["Contrast_fd"]) < 3, "D_placebo": abs(z["D_placebo"]) < 3}
            print(f"      S2 Contrast_m bias = {st['Contrast_m'][0]:+.5f} (SE {st['Contrast_m'][1]:.5f}); "
                  f"Contrast_m_placebo = {st['Contrast_m_placebo'][0]:+.5f}")
        else:
            crit = {"Contrast_m": z["Contrast_m"] > 3, "Contrast_fd": z["Contrast_fd"] > 3,
                    "D_placebo": z["D_placebo"] > 3,
                    "Contrast_m_placebo": abs(z["Contrast_m_placebo"]) < 3}
        print(f"      mean/SE: " + ", ".join(f"{k} {v:+.2f}" for k, v in z.items()))
        print(f"      criteria: {crit} -> {'PASS' if all(crit.values()) else 'FAIL'}")
        ok_all &= all(crit.values())
    print(f"  Part C: {'PASS' if ok_all else 'FAIL'}")
    return ok_all


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sim", type=int, default=200)
    args = ap.parse_args()
    ok = part_a()
    ok &= part_b()
    ok &= part_c(args.n_sim)
    print(f"\nRESULT: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
