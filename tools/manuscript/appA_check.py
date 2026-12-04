# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""Appendix A: one-off numerical check of AUC_obs - 0.5 = (1 - a - b)(AUC_true - 0.5) (not reported in the text).

Damaged (D) and undamaged (U) orchards have score distributions F_D and F_U that do not depend on the claim.
Claimed group C: share a undamaged; unclaimed group N: share b damaged, i.e. F_C = (1-a)F_D + aF_U and
F_N = bF_D + (1-b)F_U. The observed AUC is computed directly from these mixtures, without the four-pair
decomposition used in the derivation:
  (1) exact, discrete scores with ties: AUC = sum_x sum_y p_C(x) p_N(y) [1(x > y) + 0.5 1(x = y)];
  (2) exact, continuous scores: AUC = integral F_N(s) dF_C(s) by numerical quadrature (normal F_D, F_U);
  (3) weighted within-district AUC (weights n1_k n0_k) and a contrast of two scores, exact as in (2);
  (4) Monte Carlo with finite samples (Mann-Whitney AUC), seed 42, z = (obs - formula) / SE_MC;
  (5) translation U / (1 - a - b) of the reported upper bounds (R2b MAIN_label_noise_bound.csv) and the
      rounded values quoted in the text (0.053 / 0.4, 0.076 / 0.4).
No missing values are generated (asserted).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import integrate, stats

OUT = Path(__file__).resolve().parent / "out"
REPO = Path(__file__).resolve().parents[2]  # [release] added
rng = np.random.default_rng(42)
GRID = [(0.1, 0.1), (0.3, 0.3), (0.2, 0.05), (0.0, 0.4), (0.45, 0.35)]
lines: list[str] = []


def auc_discrete(pc: np.ndarray, pn: np.ndarray) -> float:
    x = np.arange(len(pc))
    gt = (x[:, None] > x[None, :]).astype(float) + 0.5 * (x[:, None] == x[None, :])
    return float(pc @ gt @ pn)


def auc_normal(mc: list[tuple[float, float]], mn: list[tuple[float, float]]) -> float:
    """AUC of mixture C vs mixture N; each mixture is a list of (weight, mean) of unit-variance normals."""
    f_c = lambda s: sum(w * stats.norm.pdf(s, m) for w, m in mc)
    F_n = lambda s: sum(w * stats.norm.cdf(s, m) for w, m in mn)
    return float(integrate.quad(lambda s: F_n(s) * f_c(s), -np.inf, np.inf, epsabs=1e-13, epsrel=1e-13)[0])


# (1) discrete with ties
pd_ = rng.dirichlet(np.ones(6) * 2)
pu_ = rng.dirichlet(np.ones(6) * 2)[::-1]
a_true = auc_discrete(pd_, pu_)
mx = 0.0
for a, b in GRID:
    obs = auc_discrete((1 - a) * pd_ + a * pu_, b * pd_ + (1 - b) * pu_)
    mx = max(mx, abs(obs - 0.5 - (1 - a - b) * (a_true - 0.5)))
lines.append(f"(1) discrete scores with ties, AUC_true={a_true:.6f}: max |AUC_obs - formula| over {len(GRID)} (a,b) = {mx:.2e}")

# (2) continuous
for mu in (0.3, 1.0):
    t = auc_normal([(1, mu)], [(1, 0.0)])
    mx = 0.0
    for a, b in GRID:
        obs = auc_normal([(1 - a, mu), (a, 0.0)], [(b, mu), (1 - b, 0.0)])
        mx = max(mx, abs(obs - 0.5 - (1 - a - b) * (t - 0.5)))
    lines.append(f"(2) normal scores, shift {mu}: AUC_true={t:.6f} (Phi(mu/sqrt2)={stats.norm.cdf(mu / np.sqrt(2)):.6f}); "
                 f"max |AUC_obs - formula| = {mx:.2e}")

# (3) within districts, two scores, a and b equal across districts
a, b = 0.3, 0.3
K = 8
n1, n0 = rng.integers(20, 300, K), rng.integers(20, 300, K)
w = n1 * n0 / (n1 * n0).sum()
sh1, sh2 = rng.uniform(0, 0.8, K), rng.uniform(0, 0.4, K)
true1 = np.array([auc_normal([(1, s)], [(1, 0)]) for s in sh1])
true2 = np.array([auc_normal([(1, s)], [(1, 0)]) for s in sh2])
obs1 = np.array([auc_normal([(1 - a, s), (a, 0)], [(b, s), (1 - b, 0)]) for s in sh1])
obs2 = np.array([auc_normal([(1 - a, s), (a, 0)], [(b, s), (1 - b, 0)]) for s in sh2])
e_obs, e_true = (w * obs1).sum(), (w * true1).sum()
c_obs, c_true = (w * (obs1 - obs2)).sum(), (w * (true1 - true2)).sum()
lines.append(f"(3) weighted within-district AUC: obs-0.5={e_obs - 0.5:.8f}, (1-a-b)(true-0.5)={(1 - a - b) * (e_true - 0.5):.8f}")
lines.append(f"    contrast: obs={c_obs:.8f}, (1-a-b)*true={(1 - a - b) * c_true:.8f}")
a_k = np.array([0.1, 0.5] * (K // 2))
obs_het = np.array([auc_normal([(1 - ak, s), (ak, 0)], [(b, s), (1 - b, 0)]) for ak, s in zip(a_k, sh1)])
lines.append(f"    a unequal across districts (0.1/0.5, b=0.3): obs-0.5={(w * obs_het).sum() - 0.5:.6f} vs "
             f"(1-mean(a)-b)(true-0.5)={(1 - (w * a_k).sum() - b) * (e_true - 0.5):.6f} (equality not expected)")

# (4) Monte Carlo, finite samples with Mann-Whitney AUC
zs = []
for a, b in GRID:
    n = 40_000
    cu, nd = rng.random(n) < a, rng.random(n) < b
    sc = np.where(cu, rng.normal(0, 1, n), rng.normal(0.6, 1, n))
    sn = np.where(nd, rng.normal(0.6, 1, n), rng.normal(0, 1, n))
    assert not (np.isnan(sc).any() or np.isnan(sn).any())
    obs = stats.mannwhitneyu(sc, sn).statistic / n / n
    pred = 0.5 + (1 - a - b) * (stats.norm.cdf(0.6 / np.sqrt(2)) - 0.5)
    se = np.sqrt(2 * 0.25 / (3 * n))      # approx. SE of the MW AUC near 0.5-0.66 (upper bound, n1 = n0 = n)
    zs.append((obs - pred) / se)
lines.append(f"(4) Monte Carlo (n = 40,000 per group): z of (AUC_obs - formula) = " + ", ".join(f"{z:+.2f}" for z in zs))

# (5) reported bounds
nb = pd.concat([pd.read_csv(p) for p in (
    REPO / "runs/R2b_20261027/results/13_controls_ci/MAIN_label_noise_bound.csv",  # [release] was absolute
    REPO / "runs/R2b_20261027/results/tessera/t05_controls_ci/MAIN_label_noise_bound.csv")])  # [release] was absolute
for _, r in nb[(nb.a == nb.b) & nb.a.isin([0.1, 0.3])].iterrows():
    lines.append(f"(5) {r.model} {r.contrast_type} a=b={r.a}: U={r.U_ci_high_two_stage!r}, U/(1-a-b)="
                 f"{r.U_ci_high_two_stage / (1 - r.a - r.b)!r}, file U_adjusted={r.U_adjusted!r}")
lines.append(f"(5) text values: 0.053/(1-0.6)={0.053 / 0.4:.4f}; 0.076/0.4={0.076 / 0.4:.4f} "
             "(unrounded bounds give 0.13275 -> 0.133 and 0.19065 -> 0.191)")
(OUT / "appA_check.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
