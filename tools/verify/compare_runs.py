#!/usr/bin/env python3
"""Compare a rerun directory with the frozen original outputs, file by file.

Verification-only code (Phase 3a). Never imports anything from src/.

For every output listed in ``<run>/manifest.csv`` (plus the staged inputs) the
script finds the original counterpart (``_frozen/<date>/<path>``; for the merged
TESSERA parquets, which live in ``data/raw/`` and are not frozen, the in-place
original ``<repo>/<path>``) and reports:

* presence and sha256 equality;
* for tables (.csv, .parquet, .gpkg attribute tables): schema, row count, key
  join (ID_DPB x year x KULTURANAZ where present, otherwise all non-float
  columns), and per numeric column max abs / max rel difference and the number
  of values beyond tolerance (integers exact, floats rtol 1e-9);
* for text logs: the residual diff after masking run-specific text (run
  directory prefix, timestamps, durations, ``script.py:<line>`` warning
  locations), as a multiset of normalised lines.

Output: a markdown fragment on stdout and a CSV (``--csv``) with one row per file.

Usage:
    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B tools/verify/compare_runs.py \
        --run runs/R1_20261023 --frozen _frozen/2026-10-23 --csv <out.csv>
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import re
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
RTOL = 1e-9
ATOL = 1e-15
KEY_CANDIDATES = ("ID_DPB", "year", "KULTURANAZ")


def sha256(path: Path) -> str:
    """Return the sha256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_table(path: Path) -> pd.DataFrame:
    """Read a csv / parquet / gpkg attribute table without geometry."""
    if path.suffix == ".csv":
        return pd.read_csv(path, low_memory=False, float_precision="round_trip")
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    if path.suffix == ".gpkg":
        import geopandas as gpd

        gdf = gpd.read_file(path)
        geom = gdf.geometry.to_wkb()
        df = pd.DataFrame(gdf.drop(columns=gdf.geometry.name))
        df["_geom_wkb_hex"] = [g.hex() if g is not None else None for g in geom]
        return df
    raise ValueError(path)


def choose_keys(df: pd.DataFrame) -> list[str]:
    """Pick join keys: ID_DPB x year x KULTURANAZ if present, else non-float columns."""
    keys = [k for k in KEY_CANDIDATES if k in df.columns]
    if "ID_DPB" in keys:
        if not df.duplicated(keys).any():
            return keys
    cand = [c for c in df.columns if not pd.api.types.is_float_dtype(df[c]) and c != "_geom_wkb_hex"]
    if cand and not df.duplicated(cand).any():
        return cand
    return []


def compare_tables(o: pd.DataFrame, r: pd.DataFrame) -> dict:
    """Schema, rows, key join and numeric differences between two tables."""
    res: dict = {
        "schema_equal": list(o.columns) == list(r.columns)
        and all(str(o[c].dtype) == str(r[c].dtype) for c in o.columns if c in r.columns),
        "rows_orig": len(o),
        "rows_rerun": len(r),
        "cols": len(r.columns),
    }
    keys = choose_keys(o)
    res["keys"] = "×".join(keys) if keys else "(row order)"
    if keys and all(k in r.columns for k in keys):
        m = o.merge(r, on=keys, how="outer", suffixes=("_o", "_r"), indicator=True)
        res["only_orig"] = int((m["_merge"] == "left_only").sum())
        res["only_rerun"] = int((m["_merge"] == "right_only").sum())
        res["dup_keys_rerun"] = int(r.duplicated(keys).sum())
        m = m[m["_merge"] == "both"]
        pairs = [(f"{c}_o", f"{c}_r", c) for c in o.columns if c not in keys and c in r.columns]
    else:
        res["only_orig"] = res["only_rerun"] = res["dup_keys_rerun"] = None
        n = min(len(o), len(r))
        m = pd.concat(
            [o.iloc[:n].reset_index(drop=True).add_suffix("_o"), r.iloc[:n].reset_index(drop=True).add_suffix("_r")],
            axis=1,
        )
        pairs = [(f"{c}_o", f"{c}_r", c) for c in o.columns if c in r.columns]
    max_abs = 0.0
    max_rel = 0.0
    n_beyond = 0
    n_nonnum_diff = 0
    n_nan_pattern = 0
    for co, cr, _ in pairs:
        a, b = m[co], m[cr]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b) and not pd.api.types.is_bool_dtype(a):
            av = a.to_numpy(dtype="float64")
            bv = b.to_numpy(dtype="float64")
            na, nb = np.isnan(av), np.isnan(bv)
            n_nan_pattern += int((na != nb).sum())
            ok = ~(na | nb)
            if ok.any():
                d = np.abs(av[ok] - bv[ok])
                rel = d / np.maximum(np.abs(av[ok]), 1e-300)
                max_abs = max(max_abs, float(d.max()))
                max_rel = max(max_rel, float(np.where(d == 0, 0.0, rel).max()))
                if pd.api.types.is_integer_dtype(a) and pd.api.types.is_integer_dtype(b):
                    n_beyond += int((d != 0).sum())
                else:
                    n_beyond += int((d > ATOL + RTOL * np.abs(av[ok])).sum())
        else:
            sa = a.astype("string").fillna("<NA>")
            sb = b.astype("string").fillna("<NA>")
            n_nonnum_diff += int((sa != sb).sum())
    res.update(
        max_abs=max_abs, max_rel=max_rel, n_beyond_tol=n_beyond, n_nan_pattern_diff=n_nan_pattern,
        n_nonnumeric_diff=n_nonnum_diff,
    )
    return res


_REPO = Path(__file__).resolve().parents[2].as_posix()  # repository root (absolute paths in run logs)
_MASKS = [
    (re.compile(re.escape(f"{_REPO}/runs/R1_20261023/")), f"{_REPO}/"),
    (re.compile(r"runs/R1_20261023/"), ""),
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?"), "<TS>"),
    (re.compile(r"\.py:\d+"), ".py:<L>"),
    (re.compile(r"\b\d+(\.\d+)?\s?(s|sec|seconds|min|h)\b"), "<DUR>"),
    (re.compile(r"\b\d+(\.\d+)? ?(MB|GB|kB|KB)\b"), "<SIZE>"),
]


def normalise(line: str) -> str:
    """Mask run-specific text in a log line."""
    for rx, rep in _MASKS:
        line = rx.sub(rep, line)
    return line.rstrip()


def compare_logs(o: Path, r: Path) -> dict:
    """Multiset comparison of normalised log lines (rerun lines missing from the original)."""
    lo = [normalise(x) for x in o.read_text(errors="replace").splitlines()]
    lr = [normalise(x) for x in r.read_text(errors="replace").splitlines()]
    co, cr = collections.Counter(lo), collections.Counter(lr)
    missing = cr - co  # rerun lines without a counterpart in the original
    extra = co - cr  # original lines not in rerun (append-mode history etc.)
    return {
        "lines_orig": len(lo),
        "lines_rerun": len(lr),
        "rerun_lines_not_in_orig": sum(missing.values()),
        "orig_lines_not_in_rerun": sum(extra.values()),
        "examples": list(missing.keys())[:15],
    }


def gpkg_metadata(path: Path) -> list[tuple]:
    """Return gpkg_contents rows (table, last_change) for metadata-only differences."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return con.execute("select table_name, last_change from gpkg_contents").fetchall()
    finally:
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/R1_20261023")
    ap.add_argument("--frozen", default="_frozen/2026-10-23")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--full-tables", action="store_true", help="also compare byte-identical tables cell by cell")
    args = ap.parse_args()
    run = REPO / args.run
    frozen = REPO / args.frozen

    man = pd.read_csv(run / "manifest.csv")
    paths = list(dict.fromkeys(man["path"].tolist()))
    step_of = man.groupby("path")["step"].apply(lambda s: ";".join(s)).to_dict()
    rows = []
    for p in paths:
        rp = run / p
        op = frozen / p
        origin = "_frozen"
        if not op.exists():
            op = REPO / p
            origin = "repo (data/raw, not frozen)"
        row = {"path": p, "step": step_of.get(p, ""), "orig_location": origin, "present_rerun": rp.exists(),
               "present_orig": op.exists()}
        if rp.exists() and op.exists():
            row["sha_equal"] = sha256(rp) == sha256(op)
            row["size_orig"] = op.stat().st_size
            row["size_rerun"] = rp.stat().st_size
            suf = rp.suffix
            if suf in (".csv", ".parquet", ".gpkg") and (args.full_tables or not row["sha_equal"] or suf == ".csv"):
                if suf == ".parquet" and row["sha_equal"]:
                    import pyarrow.parquet as pq

                    md = pq.ParquetFile(rp).metadata
                    row.update(rows_orig=md.num_rows, rows_rerun=md.num_rows, cols=md.num_columns,
                               schema_equal=True, keys="(byte-identical)", max_abs=0.0, max_rel=0.0,
                               n_beyond_tol=0)
                else:
                    t = compare_tables(read_table(op), read_table(rp))
                    row.update(t)
                    if suf == ".gpkg":
                        row["gpkg_contents_orig"] = str(gpkg_metadata(op))
                        row["gpkg_contents_rerun"] = str(gpkg_metadata(rp))
            elif suf in (".txt", ".log", ".out", ".stdout") and not row["sha_equal"]:
                lg = compare_logs(op, rp)
                row.update({k: v for k, v in lg.items() if k != "examples"})
                row["log_examples"] = " || ".join(lg["examples"])
            elif suf in (".parquet",):
                import pyarrow.parquet as pq

                md = pq.ParquetFile(rp).metadata
                row.update(rows_rerun=md.num_rows, cols=md.num_columns)
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(args.csv, index=False)
    with pd.option_context("display.max_rows", 500, "display.max_columns", 50, "display.width", 250,
                           "display.max_colwidth", 80):
        print(out.drop(columns=[c for c in ("log_examples", "gpkg_contents_orig", "gpkg_contents_rerun")
                                if c in out.columns]).to_string())
    print()
    for _, r in out.iterrows():
        if isinstance(r.get("log_examples"), str) and r["log_examples"]:
            print(f"LOG {r['path']}: {r['log_examples'][:3000]}")
        if isinstance(r.get("gpkg_contents_orig"), str):
            print(f"GPKG {r['path']}: orig {r['gpkg_contents_orig']} rerun {r['gpkg_contents_rerun']}")


if __name__ == "__main__":
    sys.exit(main())
