#!/usr/bin/env python3
"""Check for v2-F5: AEF grid sensitivity result and the east-of-18 degE sensitivity flag.

(1) Reads the output of tools/verify/ee_f5_grid_sensitivity.py (default
    runs/F5_20261023/f5_summary.csv, f5_decision.txt) and re-applies the fixed rule:
    pass if Spearman rho >= 0.99 for d_event_m and for p_Y (pooled and every year).
(2) Static: src/12_aggregation_test.py has the --exclude-east-of-18 option, writes to its
    own sub-folder and leaves the default run unchanged (the reproduction gate still runs
    without the flag).

Usage:
    .venv/bin/python -B tools/verify/test_v2_F5.py [--f5-dir runs/F5_20261023]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--f5-dir", default="runs/F5_20261023")
    d = ROOT / ap.parse_args().f5_dir
    s = pd.read_csv(d / "f5_summary.csv")
    rho_d = float(s.loc[s.quantity == "d_event_m", "rho"].iloc[0])
    rho_p = s.loc[s.quantity.str.match(r"^p_(\d{4}|Y pooled)$"), "rho"]
    ok1 = rho_d >= 0.99 and bool((rho_p >= 0.99).all())
    print(f"(1) rho d_event_m {rho_d!r}; rho p_Y min {float(rho_p.min())!r} over {len(rho_p)} rows -> "
          f"{'PASS' if ok1 else 'FAIL'}; decision file: {(d / 'f5_decision.txt').read_text().splitlines()[-1]}")
    t12 = (ROOT / "src" / "12_aggregation_test.py").read_text(encoding="utf-8")
    ok2 = ("--exclude-east-of-18" in t12 and 'SENS_SUBDIR = "sens_excl_east18"' in t12
           and "step2_reproduction_gate(meta_orch)" in t12)
    print(f"(2) 12 --exclude-east-of-18 sensitivity option present -> {'ok' if ok2 else 'FAIL'}")
    fails = int(not ok1) + int(not ok2)
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
