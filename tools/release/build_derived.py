#!/usr/bin/env python3
"""Build data/derived/: the anonymised derived tables published with the code.

Maintainer tool (release audit 2026-12-04). It needs the archived final run
``runs/R2b_20261027/`` and the outputs of ``tools/manuscript/`` (``tools/manuscript/out/``),
which are not part of the public repository.

What is published (user decision 1, variant A):
  * every CSV of ``runs/R2b_20261027/results/`` except the parcel-level tables and the
    parcel-ID lists (EXCLUDE), plus the three ``tau.txt`` files;
  * ``runs/R2b_20261027/data/processed/common_eligible_districts.csv`` (district codes);
  * ``runs/R2b_20261027/manifest.csv`` and ``runs/R2_20261023/steps.csv`` (no parcel IDs);
  * the aggregated outputs of ``tools/manuscript/`` (descriptives, Table 2, S1, S2, S4, S10);
  * the plotted values of Fig. 1 (``figures/fig01a_parcels_data.csv``: parcel centroids by class and
    CHMI stations, no claim information; ``figures/fig01b_districts_data.csv``: orchards and claimed
    orchards per district, with n_claimed, n_unclaimed and share already left empty by
    ``src/figures/fig01_study_area.py`` in districts with fewer than 5 claimed or fewer than 5
    unclaimed orchards; checked here).
Run logs are not published (some name parcel IDs).

Disclosure control (written to data/derived/CHANGES.csv; docs/DATA_DICTIONARY.md):
  * order statistics (median, quantiles, IQR) of groups defined by claim status are rounded,
    ROUND_HALF_UP on the stored digits, to the precision of the manuscript (ROUND);
  * a rounded cell whose rounding interval still holds 1-4 parcels of its class (the value-interval
    rule of tools/release/check_public.py) is rounded again from the stored value with one decimal
    fewer, until the interval holds 0 or >= 5 parcels (COARSEN_MAX steps at most). IQR cells are
    exempt (user decision of 2026-12-04): an IQR is the difference of two order statistics, not the
    value of one parcel, so it keeps the precision of the quantiles of its table. A value printed in
    manuscript v8 or its Supplementary would be published at the manuscript precision (same decision);
    none of the coarsened cells is printed there (text search of v8, 2026-12-04);
  * district_table.csv: n_claimed_orchards and n_unclaimed_orchards are left empty in districts
    with fewer than 5 claimed or fewer than 5 unclaimed orchards, 0 included (SUPPRESS; symmetric
    rule of 2026-12-07, which replaced the rule "1-4 claimed orchards").
Every other file is a byte copy of the archived run folder. Three of them differ from the run's
manifest.csv because the run folder was updated after the manifest was written: both
MAIN_label_noise_bound.csv (text of the `assumption` column only) and
15_district_influence/lodo_summary.csv (`pipeline_value` of four rows, step 15 rerun); old and new
sha256, reason and commit are in data/derived/MANIFEST_ADDENDUM.md (written by hand, not part of
SHA256SUMS). The step-16 and step-17 files were added later and have no manifest row.
Modified files keep all other cells as stored (text-level edit of the named cells only).

Usage:
    .venv/bin/python -B tools/release/build_derived.py [--out data/derived] [--force]
No stochastic step. NaN / empty cells are left as they are; their count per rounded column is logged.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import hashlib
import io
import re
import shutil
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
R2B = REPO / "runs" / "R2b_20261027"
R2 = REPO / "runs" / "R2_20261023"
MS = REPO / "tools" / "manuscript" / "out"
FIG = REPO / "figures"
FIG_FILES = ["fig01a_parcels_data.csv", "fig01b_districts_data.csv"]  # figures/ -> data/derived/figures

EXCLUDE = {  # parcel-level tables and parcel-ID lists (results/...)
    "04_validate_szif/parcel_scores.csv",
    "tessera/t02_validate/tessera_parcel_scores.csv",
    "10_s2/s2_parcel_scores.csv",
    "tessera/t02_validate/excluded_parcels.csv",
    "tessera/t02_validate/step0_flagged_raw.csv",
    "tessera/t02_validate/step0_transient_recheck.csv",
    "tessera/t04_aggregation_test/part_c_missing_pixel_parcels_years.csv",
    "11_aef_pixel_distances/zero_pixel_parcels.csv",
}
MS_FILES = [  # tools/manuscript/out -> data/derived/manuscript
    *(f"descriptives/{n}" for n in (
        "a_positive_control_counts.csv", "b_event_window_exposure.csv", "c_orchard_score_distributions.csv",
        "e_s2_anomalies_2024.csv", "f_dose_coef_2024_vs_baseline.csv", "g_pixel_parcel_years_missing.csv",
        "i_class_score_distributions.csv", "m_s2_pre_anomaly_2024.csv")),
    "table2_exposure.csv", "appA_check.txt", "appB_per_sim.csv", "appB_summary.csv", "appD_long.csv",
    "appD_checks.txt", "1a_strata_AEF.csv", "1a_strata_TESSERA.csv", "1a_weight_by_class.csv",
]
COARSEN_MAX = 3
CLAIM = re.compile(r"(?i)^((un)?claimed|(un)?damaged)( orchards)?$")
STATS = ("median", "q25", "q75", "p10", "p90", "iqr", "p25", "p75")


# (published path, claim-status column or None = every row, decimals: int or callable(row) -> int, columns, rule)
ROUND = [
    ("R2b_20261027/results/17_methods_facts/event_by_class_claim.csv", "claim_status", 1,
     ["tmi_min_ev_median", "tmi_min_ev_p10", "tmi_min_ev_p90", "tpm_min_ev_median", "tpm_min_ev_p10",
      "tpm_min_ev_p90", "tmi_fdd_ev_median", "tpm_fdd_ev_median"], "0.1 degC / 0.1 degC*d (Table 2)"),
    ("R2b_20261027/results/10_s2/S2_ndvi_timecourse.csv", "label", 3, ["median_ndvi"],
     "3 decimals (NDVI, Supplementary S8)"),
    ("R2b_20261027/results/14_descriptives/C05_declared_area_ratio.csv", None, 4, ["median", "q25", "q75"],
     "4 decimals (Table S5.1: median ratio 0.9998)"),
    ("manuscript/descriptives/b_event_window_exposure.csv", "claim_status", 1, list(STATS),
     "0.1 degC / 0.1 degC*d (Table 2)"),
    ("manuscript/descriptives/c_orchard_score_distributions.csv", "claim_status", 3, list(STATS),
     "3 decimals (distances; Supplementary S7)"),
    ("manuscript/descriptives/e_s2_anomalies_2024.csv", "group", lambda r: 2 if r["index"] == "CIre" else 3,
     list(STATS), "NDVI 3 / CIre 2 decimals (Supplementary S8)"),
    ("manuscript/descriptives/m_s2_pre_anomaly_2024.csv", "group", lambda r: 2 if "CIre" in r["score"] else 3,
     list(STATS), "NDVI 3 / CIre 2 decimals (Supplementary S8)"),
]
# District rule (same as DISTRICT_MIN in src/figures/data.py): claim counts of a district are published
# only if it has >= DISTRICT_MIN claimed AND >= DISTRICT_MIN unclaimed orchards; otherwise
# (0 included) the named columns are left empty. Entries: file, claimed column, unclaimed column,
# columns to empty, reason.
DISTRICT_MIN = 5
SUPPRESS = [
    ("R2b_20261027/results/17_methods_facts/district_table.csv", "n_claimed_orchards", "n_unclaimed_orchards",
     ["n_claimed_orchards", "n_unclaimed_orchards"],
     f"fewer than {DISTRICT_MIN} claimed or fewer than {DISTRICT_MIN} unclaimed orchards in the district"),
]


def sha256(p: Path) -> str:
    """sha256 of a file."""
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rnd(s: str, nd: int) -> str:
    """Round the stored digits half-up to nd decimals; empty / non-numeric cells are returned unchanged."""
    try:
        return f"{Decimal(s).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP):.{nd}f}"
    except (InvalidOperation, ValueError):
        return s


def read_rows(p: Path) -> tuple[list[str], list[list[str]], str]:
    """Header, rows and line terminator of a CSV as stored (cells as text)."""
    raw = p.read_bytes().decode("utf-8")
    term = "\r\n" if "\r\n" in raw else "\n"
    rows = list(csv.reader(io.StringIO(raw, newline="")))
    return rows[0], rows[1:], term


def write_rows(p: Path, header: list[str], rows: list[list[str]], term: str) -> None:
    """Write cells back with the same terminator and minimal quoting (as pandas writes them)."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator=term, quoting=csv.QUOTE_MINIMAL)
    w.writerow(header)
    w.writerows(rows)
    p.write_bytes(buf.getvalue().encode("utf-8"))


def round_file(dst_path: Path, src: Path, dst: str,
               override: dict[tuple[str, int, str], int]) -> dict[str, tuple[int, int, int]]:
    """Write dst_path = src with the ROUND cells rounded from the stored value (override: fewer decimals).

    Returns column -> (cells changed, empty cells left, cells with an override).
    """
    _, rowcol, nd, cols, _ = next(r for r in ROUND if r[0] == dst)
    header, rows, term = read_rows(src)
    idx = {c: i for i, c in enumerate(header)}
    stats: dict[str, tuple[int, int, int]] = {}
    for c in [c for c in cols if c in idx]:
        n_chg = n_empty = n_coarse = 0
        for i, r in enumerate(rows):
            row = dict(zip(header, r))
            if rowcol is not None and not CLAIM.match(row[rowcol].strip()):
                continue
            if r[idx[c]] == "":
                n_empty += 1
                continue
            k = override.get((dst, i, c), nd(row) if callable(nd) else nd)
            n_coarse += (dst, i, c) in override
            new = rnd(r[idx[c]], k)
            if new != r[idx[c]]:
                r[idx[c]] = new
                n_chg += 1
        stats[c] = (n_chg, n_empty, n_coarse)
    write_rows(dst_path, header, rows, term)
    return stats


def coarsen(out: Path, src_of: dict[str, Path]) -> dict[tuple[str, int, str], int]:
    """Cells (file, row index, column) -> decimals, for rounded cells that fail the value-interval rule.

    Uses the scanner of tools/release/check_public.py on the rounded files; a failing cell is rounded
    again from its stored value with one decimal fewer. A failing value that is not a ROUND cell stops
    the build (it would need a decision).
    """
    spec = importlib.util.spec_from_file_location("check_public", REPO / "tools/release/check_public.py")
    cp = importlib.util.module_from_spec(spec)
    sys.modules["check_public"] = cp  # dataclasses look the module up while it executes
    spec.loader.exec_module(cp)
    priv = cp.Private(REPO)
    override: dict[tuple[str, int, str], int] = {}
    for step in range(COARSEN_MAX + 1):
        sc = cp.Scanner(priv)
        for dst, *_ in ROUND:
            round_file(out / dst, src_of[dst], dst, override)
            rel = f"data/derived/{dst}"
            text = (out / dst).read_text(encoding="utf-8")
            sc.scan_text(rel, text, rel)
            sc.scan_table(rel, text, rel)
        sc.evaluate()
        failing: set[tuple[str, int, str]] = set()
        for f in sc.findings:
            if f.rule != "value-interval":
                continue
            rel, line, *col = f.where.split(":")
            dst = rel.removeprefix("data/derived/")
            _, rowcol, nd, cols, _ = next(r for r in ROUND if r[0] == dst)
            header, rows, _ = read_rows(out / dst)
            i = int(line) - 2
            if col:
                cand = [col[0]] if col[0] in cols else []
            else:  # text rule: the cells of that row that hold the token
                cand = [c for c in cols if c in header and rows[i][header.index(c)].lstrip("+") ==
                        f.token.replace("\u2212", "-").lstrip("+")]
            if not cand:
                raise SystemExit(f"value-interval finding outside the rounded cells: {f.where} ({f.detail})")
            failing |= {(dst, i, c) for c in cand}
        if not failing:
            return override
        if step == COARSEN_MAX:
            raise SystemExit(f"{len(failing)} cells still fail after {COARSEN_MAX} coarsening steps")
        for dst, i, c in failing:
            _, rowcol, nd, _, _ = next(r for r in ROUND if r[0] == dst)
            header, rows, _ = read_rows(src_of[dst])
            k = override.get((dst, i, c), nd(dict(zip(header, rows[i]))) if callable(nd) else nd)
            if k == 0:
                raise SystemExit(f"cannot coarsen {dst} row {i + 2} column {c} below 0 decimals")
            override[(dst, i, c)] = k - 1
        print(f"coarsening step {step + 1}: {len(failing)} cells get one decimal fewer", file=sys.stderr)
    return override


def main() -> int:
    """Copy, round and suppress; write CHANGES.csv and SHA256SUMS."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(REPO / "data" / "derived"))
    ap.add_argument("--force", action="store_true", help="replace an existing output folder's files")
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists() and any(out.iterdir()) and not a.force:
        raise SystemExit(f"{out} is not empty; use --force to overwrite its files")
    missing = [p for p in (R2B, R2 / "steps.csv", MS, *(FIG / f for f in FIG_FILES)) if not p.exists()]
    if missing:
        print("build_derived: private inputs missing (maintainer tool):", *missing, sep="\n  ", file=sys.stderr)
        return 2

    plan: list[tuple[Path, str]] = []
    res = R2B / "results"
    for p in sorted(res.rglob("*")):
        rel = p.relative_to(res).as_posix()
        if p.is_file() and (p.suffix == ".csv" or p.name == "tau.txt") and rel not in EXCLUDE:
            plan.append((p, f"R2b_20261027/results/{rel}"))
    plan += [(R2B / "data/processed/common_eligible_districts.csv",
              "R2b_20261027/data/processed/common_eligible_districts.csv"),
             (R2B / "manifest.csv", "R2b_20261027/manifest.csv"),
             (R2 / "steps.csv", "R2_20261023/steps.csv")]
    plan += [(MS / f, f"manuscript/{f}") for f in MS_FILES]
    plan += [(FIG / f, f"figures/{f}") for f in FIG_FILES]
    header, rows, _ = read_rows(FIG / "fig01b_districts_data.csv")
    ic, iu, ish = header.index("n_claimed"), header.index("n_unclaimed"), header.index("share")
    bad = [r for r in rows
           if len({r[ic] == "", r[iu] == "", r[ish] == ""}) > 1                     # partly suppressed
           or (r[ic] != "" and min(float(r[ic]), float(r[iu])) < DISTRICT_MIN)]       # small cell shown
    if bad:
        raise SystemExit(f"figures/fig01b_districts_data.csv: {len(bad)} districts break the rule "
                         f">= {DISTRICT_MIN} claimed and >= {DISTRICT_MIN} unclaimed; rebuild Fig. 1")
    for src, dst in plan:
        d = out / dst
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, d)

    changes = [["file", "column", "rows_changed", "rows_left_empty", "rule"]]
    src_of = {dst: src for src, dst in plan}
    override = coarsen(out, src_of)
    for dst, _, _, cols, why in ROUND:
        stats = round_file(out / dst, src_of[dst], dst, override)
        for c in cols:
            if c in stats:
                n_chg, n_empty, n_coarse = stats[c]
                changes.append([dst, c, str(n_chg), str(n_empty), f"rounded: {why}"])
                print(f"rounded {dst}:{c}: {n_chg} cells; {n_empty} empty (NaN) left", file=sys.stderr)
                if n_coarse:
                    changes.append([dst, c, str(n_coarse), "0", "rounded with fewer decimals: the rounding interval "
                                    "held 1-4 parcels (check_public value-interval rule)"])
                    print(f"  coarser: {n_coarse} cells", file=sys.stderr)
    for dst, claimed_col, unclaimed_col, cols, why in SUPPRESS:
        p = out / dst
        header, rows, term = read_rows(p)
        idx = {c: i for i, c in enumerate(header)}
        n = 0
        for r in rows:
            c_v, u_v = r[idx[claimed_col]], r[idx[unclaimed_col]]
            if c_v == "" or u_v == "":
                raise SystemExit(f"{dst}: empty {claimed_col} or {unclaimed_col} in the source run")
            if min(float(c_v), float(u_v)) < DISTRICT_MIN:
                for c in cols:
                    r[idx[c]] = ""
                n += 1
        write_rows(p, header, rows, term)
        changes.append([dst, ";".join(cols), str(n), str(n), f"suppressed (empty): {why}"])
        print(f"suppressed {dst}: {n} rows", file=sys.stderr)
    write_rows(out / "CHANGES.csv", changes[0], changes[1:], "\n")

    sums = []
    for p in sorted(x for x in out.rglob("*") if x.is_file() and x.name not in ("SHA256SUMS", "MANIFEST_ADDENDUM.md")):
        sums.append(f"{sha256(p)}  {p.relative_to(out).as_posix()}")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(f"wrote {len(plan)} files (+ CHANGES.csv, SHA256SUMS) to {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
