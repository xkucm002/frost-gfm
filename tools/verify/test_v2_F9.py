#!/usr/bin/env python3
"""Unit check for v2-F9 (hygiene), synthetic data and static checks only.

(a) ``strict_loso_predict`` (taken from src/06_chmi_frost_dose.py with ``ast``): on
    synthetic stations the prediction at station i does not change when val_i is
    perturbed (strict LOSO; max |diff| < 1e-12), its regression part equals the exact
    hat-matrix LOO prediction, and the v1 rule (IDW of full-fit residuals) does depend
    on val_i.
(b) GDD_END_MD_STEP3 == GDD_END_MD_STEP4 == (4, 16) in 06 (``ast.literal_eval``).
(c) src/14_descriptives.py runs as a subprocess with FROST_OUT set to a scratch
    directory holding synthetic parcel_scores.csv / frost_dose_parcels.csv; its C05 and
    C14 tables equal a hand computation.
(d)/(e) 00c reads GEE_PROJECT/AEF_COLLECTION/ALL_YEARS from config.py and writes
    results/00c/aef_versions.csv (static; no EE call); no file hard-codes the GEE project
    (config.py reads it from FROST_GEE_PROJECT since the 2026-12-04 release audit).
(f) the stale 12 docstring ("has NOT been run") and the stale README CI values are gone.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F9.py --scratch <dir>
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
SRC06 = ROOT / "src" / "06_chmi_frost_dose.py"


def load_06(names):
    tree = ast.parse(SRC06.read_text(encoding="utf-8"))
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try:
                consts[n.targets[0].id] = ast.literal_eval(n.value)
            except ValueError:
                pass
    ns: dict = {"np": np}
    exec(compile(ast.Module(body=fns, type_ignores=[]), str(SRC06), "exec"), ns)
    return ns, consts


def part_a() -> int:
    ns, _c = load_06(["strict_loso_predict", "fit_elevation_regression", "idw_predict"])
    rng = np.random.default_rng(42)
    n = 60
    xy = rng.uniform(0, 1e5, (n, 2))
    elev = rng.uniform(150, 1200, n)
    val = 10 - 0.006 * elev + rng.normal(0, 1, n)
    tree = cKDTree(xy)
    p0 = ns["strict_loso_predict"](tree, xy, elev, val, 8, 2)
    i = 7
    v2 = val.copy()
    v2[i] += 25.0
    p1 = ns["strict_loso_predict"](tree, xy, elev, v2, 8, 2)
    d_self = abs(p1[i] - p0[i])
    # regression part vs hat-matrix LOO
    beta, hat, fitted = ns["fit_elevation_regression"](elev, val)
    reg_hat = val - (val - fitted) / (1 - hat)
    s1, sx, sy = n - 1.0, elev.sum() - elev, val.sum() - val
    sxx, sxy = (elev ** 2).sum() - elev ** 2, (elev * val).sum() - elev * val
    b = (s1 * sxy - sx * sy) / (s1 * sxx - sx ** 2)
    a = (sy - b * sx) / s1
    d_reg = float(np.max(np.abs((a + b * elev) - reg_hat)))

    def old(vv):
        beta, hat, fitted = ns["fit_elevation_regression"](elev, vv)
        resid = vv - fitted
        return vv - resid / (1 - hat) + ns["idw_predict"](tree, xy, resid, xy, 8, 2, exclude_self=True)
    d_old = abs(old(v2)[i] - old(val)[i])
    ok = d_self < 1e-12 and d_reg < 1e-8 and d_old > 1e-6
    print(f"(a) strict LOSO: |pred_i change| after perturbing val_i = {d_self:.3e}; regression vs "
          f"hat-matrix LOO {d_reg:.3e}; v1 rule change {d_old:.3e} -> {'ok' if ok else 'FAIL'}")
    return int(not ok)


def part_b() -> int:
    _ns, c = load_06([])
    ok = c.get("GDD_END_MD_STEP3") == c.get("GDD_END_MD_STEP4") == (4, 16)
    print(f"(b) GDD end dates: Step 3 {c.get('GDD_END_MD_STEP3')}, Step 4 {c.get('GDD_END_MD_STEP4')} "
          f"-> {'ok' if ok else 'FAIL'}")
    return int(not ok)


def part_c(scratch: Path) -> int:
    rng = np.random.default_rng(42)
    out = scratch / "f9_frost_out"
    (out / "results" / "04_validate_szif").mkdir(parents=True, exist_ok=True)
    (out / "data" / "processed").mkdir(parents=True, exist_ok=True)
    n = 300
    cls = rng.choice(["ovocný sad", "vinice", "chmelnice"], n)
    label = ((cls == "ovocný sad") & (rng.random(n) < 0.5)).astype(int)
    area = rng.uniform(1000, 50000, n)
    ps = pd.DataFrame({"ID_DPB": np.arange(n), "KULTURANAZ": cls, "label": label,
                       "in_common": rng.random(n) > 0.05, "geom_area_m2": area,
                       "szif_vymera_ha_total": np.where(label == 1, area * rng.uniform(0.95, 1.08, n) / 1e4, np.nan)})
    fdd = rng.uniform(0, 30, n)
    ev = np.where(rng.random(n) < 0.9, fdd, fdd * 0.8)
    fd = pd.DataFrame({"ID_DPB": np.arange(n), "year": 2024, "tmi_fdd": fdd, "tmi_fdd_ev": ev,
                       "tpm_fdd": fdd, "tpm_fdd_ev": ev * 0.5})
    ps.to_csv(out / "results" / "04_validate_szif" / "parcel_scores.csv", index=False)
    fd.to_csv(out / "data" / "processed" / "frost_dose_parcels.csv", index=False)
    env = dict(os.environ, FROST_OUT=str(out))
    r = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "14_descriptives.py")], env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("(c) FAIL 14_descriptives.py:", r.stdout[-500:], r.stderr[-500:])
        return 1
    c05 = pd.read_csv(out / "results" / "14_descriptives" / "C05_declared_area_ratio.csv")
    c14 = pd.read_csv(out / "results" / "14_descriptives" / "C14_event_window_share.csv")
    claimed = ps[(ps.label == 1) & (ps.KULTURANAZ == "ovocný sad")]
    ratio = claimed.szif_vymera_ha_total * 1e4 / claimed.geom_area_m2
    ok1 = np.isclose(c05.loc[c05.population == "all", "median"].iloc[0], ratio.median(), rtol=0, atol=1e-15)
    eq = np.isclose(fd.tmi_fdd, fd.tmi_fdd_ev, rtol=0, atol=1e-9)
    got = c14[(c14.element == "tmi_fdd") & (c14.population == "all") & (c14.KULTURANAZ == "all classes")]
    ok2 = np.isclose(got["share_whole_dose_in_event_window"].iloc[0], eq.mean(), rtol=0, atol=1e-15)
    print(f"(c) 14_descriptives on synthetic data: C05 median {c05.loc[0, 'median']!r} vs hand "
          f"{ratio.median()!r}; C14 TMI share {got['share_whole_dose_in_event_window'].iloc[0]!r} vs "
          f"hand {eq.mean()!r} -> {'ok' if ok1 and ok2 else 'FAIL'}")
    return int(not (ok1 and ok2))


def part_def() -> int:
    fails = 0
    t00c = (ROOT / "src" / "00c_check_dataset_version.py").read_text(encoding="utf-8")
    hard = re.compile(r"""project\s*=\s*["']""")
    ok = ("GEE_PROJECT" in t00c and "aef_versions.csv" in t00c and not hard.search(t00c))
    print(f"(d/e) 00c uses config and writes aef_versions.csv -> {'ok' if ok else 'FAIL'}")
    fails += int(not ok)
    hits = [str(p.relative_to(ROOT)) for p in list((ROOT / "src").rglob("*.py")) + [ROOT / "config.py"]
            if hard.search(p.read_text(encoding="utf-8"))]
    cfg = (ROOT / "config.py").read_text(encoding="utf-8")
    ok = hits == [] and 'os.environ.get("FROST_GEE_PROJECT")' in cfg
    print(f"(e) files hard-coding a GEE project: {hits}; config reads FROST_GEE_PROJECT -> "
          f"{'ok' if ok else 'FAIL'}")
    fails += int(not ok)
    t12 = (ROOT / "src" / "12_aggregation_test.py").read_text(encoding="utf-8")
    readme = (ROOT / "src" / "tessera" / "README.md").read_text(encoding="utf-8")
    ok = "has NOT been run" not in t12 and "0.580" not in readme and "[0.532, 0.616]" not in readme
    print(f"(f) stale 12 docstring / README CI values removed -> {'ok' if ok else 'FAIL'}")
    fails += int(not ok)
    return fails


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True, help="scratch directory for the synthetic 14 run")
    args = ap.parse_args()
    fails = part_a() + part_b() + part_c(Path(args.scratch)) + part_def()
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
