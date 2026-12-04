#!/usr/bin/env python3
"""Unit check for v2-F6: SZIF -> LPIS key normalisation (rstrip("/") then lstrip("0")).

Part A (synthetic): ``norm_zkod`` is taken from src/02b_join_szif_ground_truth.py with
``ast`` (only that function definition is executed; the module itself is never
imported, because 02b runs its whole join at top level) and tested on hand-made keys.

Part B (counts, read-only on real inputs; no AUC or score is computed): the join of
02b is replayed in memory with the extracted ``norm_zkod`` and must give
3,008 matched / 36 unmatched SZIF records (all 36 absent from LPIS), exactly one study
orchard claimed only through the leading-zero fix (found at run time as the orchards
matched by the v2 key but not by the v1 key ``rstrip("/")``; no parcel ID is kept in
this file), and 2,222 claimed study orchards. Nothing is written.

Usage:
    .venv/bin/python -B tools/verify/test_v2_F6.py [--skip-real]
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "02b_join_szif_ground_truth.py"
SZIF_CSV = ROOT / "data" / "raw" / "szif_jarni_mrazy_2024.csv"
LPIS_SHP = ROOT / "data" / "raw" / "DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp"
GPKG = ROOT / "_frozen" / "2026-10-23" / "data" / "processed" / "lpis_filtered_national.gpkg"
ORCH = "ovocný sad"


def load_norm_zkod():
    """Return the ``norm_zkod`` function defined in 02b, without importing 02b."""
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "norm_zkod"]
    assert len(fn) == 1, "norm_zkod not found exactly once in 02b"
    ns: dict = {}
    exec(compile(ast.Module(body=fn, type_ignores=[]), str(SRC), "exec"), ns)
    return ns["norm_zkod"]


def part_a(norm) -> int:
    """Synthetic key cases; return number of failures."""
    cases = {"0123": "123", "123/": "123", "123": "123", " 0456/ ": "456",
             "2400/": "2400", "0123/1": "123/1", "1100/2": "1100/2", "10": "10"}   # synthetic codes
    got = norm(pd.Series(list(cases))).tolist()
    fails = [(k, g, v) for (k, v), g in zip(cases.items(), got) if g != v]
    for k, g, v in fails:
        print(f"FAIL norm_zkod({k!r}) = {g!r}, expected {v!r}")
    print(f"Part A: {len(cases) - len(fails)}/{len(cases)} synthetic keys ok")
    return len(fails)


def part_b(norm) -> int:
    """Replay the 02b join on the real inputs; return number of failures."""
    szif = pd.read_csv(SZIF_CSV, dtype={"ctverec": str, "zkod_dpb": str}, encoding="utf-8-sig")
    attrs = pyogrio.read_dataframe(LPIS_SHP, read_geometry=False,
                                   columns=["ID_DPB", "CTVEREC", "ZKOD_DPB", "KULTURANAZ"])
    szif["key"] = szif["ctverec"].str.strip() + "|" + norm(szif["zkod_dpb"])
    attrs["key"] = attrs["CTVEREC"].astype(str).str.strip() + "|" + norm(attrs["ZKOD_DPB"])
    n_dup = int(attrs["key"].duplicated().sum())
    m = szif.merge(attrs[["key", "ID_DPB"]], on="key", how="left")
    matched = int(m["ID_DPB"].notna().sum())
    un = m[m["ID_DPB"].isna()]
    ctv = set(attrs["CTVEREC"].astype(str).str.strip())
    reasons = pd.Series(["ctverec_absent_from_lpis" if c not in ctv else "zkod_dpb_absent_in_ctverec"
                         for c in un["ctverec"].str.strip()]).value_counts().to_dict()
    ids = set(m["ID_DPB"].dropna().astype("int64"))
    # v1 key (strip + rstrip("/") only, cd8912c:src/02b_join_szif_ground_truth.py:36-38)
    v1 = lambda s: s.astype(str).str.strip().str.rstrip("/")  # noqa: E731
    k1 = szif["ctverec"].str.strip() + "|" + v1(szif["zkod_dpb"])
    a1 = attrs.assign(key=attrs["CTVEREC"].astype(str).str.strip() + "|" + v1(attrs["ZKOD_DPB"]))
    ids_v1 = set(pd.DataFrame({"key": k1}).merge(a1[["key", "ID_DPB"]], on="key")["ID_DPB"].astype("int64"))
    study = pyogrio.read_dataframe(GPKG, read_geometry=False, columns=["ID_DPB", "KULTURANAZ"])
    claimed_orch = int(study.loc[study["KULTURANAZ"] == ORCH, "ID_DPB"].isin(ids).sum())
    claimed_other = int(study.loc[study["KULTURANAZ"] != ORCH, "ID_DPB"].isin(ids).sum())
    orch_ids = set(study.loc[study["KULTURANAZ"] == ORCH, "ID_DPB"].astype("int64"))
    new_claimed = (ids - ids_v1) & orch_ids
    checks = {
        "national key unique (0 duplicates)": (n_dup, 0),
        "SZIF records": (len(szif), 3044),
        "matched": (matched, 3008),
        "unmatched": (len(un), 36),
        "study orchards claimed only through the leading-zero fix": (len(new_claimed), 1),
        "claimed study orchards": (claimed_orch, 2222),
        "claimed non-orchard study parcels": (claimed_other, 0),
    }
    print(f"Part B: unmatched by reason {reasons}")
    fails = 0
    for name, (got, exp) in checks.items():
        ok = got == exp
        fails += 0 if ok else 1
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {got} (expected {exp})")
    return fails


def main() -> int:
    """Run both parts."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-real", action="store_true")
    args = ap.parse_args()
    norm = load_norm_zkod()
    fails = part_a(norm)
    if not args.skip_real:
        fails += part_b(norm)
    print("RESULT:", "PASS" if fails == 0 else "FAIL")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
