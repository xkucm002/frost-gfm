#!/usr/bin/env python3
"""Byte comparison of two run directories (phase 3c, task 4a): R2 vs R2b.

For every file under {data/processed, results, outputs} (and, as extra information, the
staged files under data/raw) of either run, record size and sha256 on both sides and
whether the bytes are equal (filecmp.cmp with shallow=False, i.e. a byte comparison
independent of the hash). Writes one CSV row per relative path.

Usage:
  PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/compare_r2_r2b.py \
      --a runs/R2_20261023 --b runs/R2b_20261027 --out <csv>

Read-only on both run directories.
"""
from __future__ import annotations

import argparse
import csv
import filecmp
import hashlib
import sys
from pathlib import Path

SUBDIRS = ("data/processed", "results", "outputs", "data/raw")


def sha256(p: Path) -> str:
    """sha256 hex digest of a file (streamed)."""
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def files(root: Path) -> set[str]:
    """Relative paths of all regular files under the SUBDIRS of `root`."""
    out: set[str] = set()
    for sd in SUBDIRS:
        base = root / sd
        if base.is_dir():
            out |= {str(p.relative_to(root)) for p in base.rglob("*") if p.is_file()}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", type=Path, required=True)
    ap.add_argument("--b", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    fa, fb = files(args.a), files(args.b)
    rows = []
    for rp in sorted(fa | fb):
        pa, pb = args.a / rp, args.b / rp
        ina, inb = rp in fa, rp in fb
        if ina and inb:
            same = filecmp.cmp(pa, pb, shallow=False)
            status = "identical" if same else "different"
        else:
            status = "only_in_a" if ina else "only_in_b"
        rows.append(dict(path=rp, scope=("staged data/raw" if rp.startswith("data/raw") else "output"), status=status,
                         size_a=pa.stat().st_size if ina else "", size_b=pb.stat().st_size if inb else "",
                         sha256_a=sha256(pa) if ina else "", sha256_b=sha256(pb) if inb else ""))
    # consistency: the byte comparison and the hash comparison must agree
    for r in rows:
        if r["status"] in ("identical", "different"):
            assert (r["status"] == "identical") == (r["sha256_a"] == r["sha256_b"]), r["path"]
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    c = Counter((r["scope"], r["status"]) for r in rows)
    for k in sorted(c):
        print(f"{k[0]:16s} {k[1]:10s} {c[k]}")
    for r in rows:
        if r["status"] != "identical":
            print(f"{r['status']:10s} {r['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
