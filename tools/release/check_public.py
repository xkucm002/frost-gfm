#!/usr/bin/env python3
"""Release check: does a public file disclose SZIF claim information or private details?

Maintainer tool for the public release (GitHub / Zenodo). It needs the private
reference files listed in ``PRIVATE`` (SZIF claims, LPIS, the archived run R2b),
which are not part of the repository: in a public clone it stops with exit code 2.
Nothing private is written anywhere and no identifier or value is printed; findings
name the file, the line (or table cell) and the rule.

Scope
    default          files tracked by git (``git ls-files``), as they are on disk
    --all-history    every blob reachable from any ref, plus every commit message
    --paths P ...    the given files or directories (e.g. a staging folder)

Rules (any finding -> exit code 1)
    parcel-id        a 7-8 digit token that is an LPIS ID_DPB of the study population
                     (common population, filtered LPIS, SZIF-linked parcels of v1 and v2);
                     exception: the probe files in PROBE_ID_ALLOW, which need their parcel
                     IDs to run and must not contain any word about claims
    lpis-square      an LPIS square code (CTVEREC, ``ddd-dddd``) of a study or SZIF parcel
    lpis-zkod        a ZKOD_DPB code (``dddd/d``) of a SZIF record on a line about LPIS keys
    lpis-nkod        an NKOD_DPB code of a study parcel
    claim-column     a table column that carries a per-parcel claim attribute (label,
                     szif_*, claimed, ...), unless listed in GROUP_KEY_ALLOW for an
                     aggregated table (group key, < 1000 rows, no identifier column)
    small-cell       a claimed-parcel count of 1-4 in an aggregated table (a count column
                     of claimed parcels, or the n of a row defined by claim status)
    district-cell    a row of a district table (CSV or markdown; a district key column such
                     as OKRES_KOD plus a claimed count, an unclaimed count or a claimed share)
                     that shows claim information although the district has fewer than
                     DISTRICT_MIN (5) claimed or fewer than 5 unclaimed orchards, 0 included;
                     a missing count is derived from the total (n_orchards, n, ...) and the
                     other count or the share (symmetric rule of 2026-12-07)
    binary           a binary file / blob (BINARY_EXT or a NUL byte) whose SHA-256 is not
                     listed in BINARY_ALLOWLIST (tools/release/binary_allowlist.tsv: path,
                     sha256, date, review statement); binary content is not read otherwise
    value-interval   a decimal value in a row / column / line defined by claim status for
                     which 1-4 parcels have a value inside the rounding interval of the
                     published digits (see below)
    abs-path         an absolute personal path (home directories, Windows user folders,
                     cloud-drive folders, Claude Code session paths)
    project-id       the Google Earth Engine project id (compared as a SHA-256 hash, so
                     the id itself is not in this file; FROST_GEE_PROJECT is added if set)
    secret           private keys, OAuth / API tokens
    email            an e-mail address other than those in EMAIL_ALLOW (the Claude co-author
                     address and the corresponding author's contact address)

Value-interval rule
    A published value v with d decimals stands for the interval [v - 0.5e-d, v + 0.5e-d].
    The rule counts the parcels whose private value lies in that interval. Counts use all
    parcels of the class named in the row or line (anyone can compute these variables
    from the public LPIS and the public satellite / station data, so the attacker's
    candidate set is the class, not the claim group) and, for the long CHMI dose table,
    the year of the row. 0 parcels = the value is no parcel's value (means, shares,
    AUCs); 1-4 = FAIL; >= 5 = the value cannot be attributed to one parcel.
      named        the cell or line names its variable (a private column name in the row
                   or line, a column-name prefix, or VALUE_MAP): FAIL if any of the named
                   columns has 1-4 parcels in the interval;
      alias        a text line names a family of variables only (TMI, NDVI, p_Y, ...):
                   FAIL if the largest count over that family is 1-4;
      all-columns  VALUE_MAP 'ALL' (variable not stored per parcel): FAIL if the largest
                   count over all private columns is 1-4;
      fingerprint  no variable named: only values with >= 10 decimals are tested (an exact
                   copy of a parcel value); FAIL if the largest count over all private
                   columns is 1-4. Shorter unnamed values are counted as not testable
                   (chance matches in some of the ~265 columns would make the test noise).
    Integers, values followed by '%' (shares), values after <, >, <=, >= (thresholds) and
    section numbers ('Section 4.1', the 'section' column of a ledger) are not tested. In
    CSV files a row (not a physical line) is the unit of the text rule. Columns named iqr
    (or *_iqr) are not tested: an interquartile range is the difference of two order
    statistics, not the value of one parcel (user decision of 2026-12-04).

Usage
    .venv/bin/python -B tools/release/check_public.py
    .venv/bin/python -B tools/release/check_public.py --all-history
    .venv/bin/python -B tools/release/check_public.py --paths data/derived
    .venv/bin/python -B tools/release/check_public.py --all-history \\
        --emit-replacements /path/outside/repo/replacements.txt

``--emit-replacements`` writes git-filter-repo ``--replace-text`` expressions for every
finding that can be replaced in place; the path must be outside the repository.

No stochastic step (no seed needed). NaN values of private columns are dropped and
their counts logged.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
RUN = "runs/R2b_20261027"
PRIVATE = {
    "population": f"{RUN}/data/processed/common_population.csv",
    "lpis_gpkg": f"{RUN}/data/processed/lpis_filtered_national.gpkg",
    "szif_v1": "data/processed/szif_ground_truth_by_dpb.csv",
    "szif_raw": "data/raw/szif_jarni_mrazy_2024.csv",
    "lpis_shp": "data/raw/DPB_VEREJNY_GUI_2024-12-31_epsg5514.shp",
    "aef_scores": f"{RUN}/results/04_validate_szif/parcel_scores.csv",
    "tessera_scores": f"{RUN}/results/tessera/t02_validate/tessera_parcel_scores.csv",
    "s2_scores": f"{RUN}/results/10_s2/s2_parcel_scores.csv",
    "frost_dose": f"{RUN}/data/processed/frost_dose_parcels.csv",
}
# SHA-256 of forbidden tokens (the literal is kept out of the repository).
FORBIDDEN_SHA256 = {
    "b3b5c424635911e84178250efc5995f4c6c1e9db27474c64a835bceeb9303967": "GEE project id",
}
EMAIL_ALLOW = {"noreply@anthropic.com", "kuceramartin@fzp.czu.cz"}
# Files that need parcel IDs to run a read-only Earth Engine probe (user decision 3); allowed
# only while the file contains no word about claims (CLAIM_WORD).
PROBE_ID_ALLOW = {
    "tools/verify/ee_17_probe.py": "PROBE_IDS of the read-only EE probe (M16 / step 17)",
    "docs/audit/09_evidence/s2_grid_probe.json": "input / output of the S2 grid probe",
}
# (path glob, column): a column of an aggregated table whose name matches LABEL_COL but which is a
# group key (reviewed by hand).
GROUP_KEY_ALLOW = {
    ("data/derived/R2b_20261027/results/10_s2/S2_ndvi_timecourse.csv", "label"):
        "group key damaged / undamaged of 16 window x period medians",
    ("figures/fig06_change_by_class_data.csv", "class_label"):
        "display name of the land-use class (Vineyards / Orchards / Hop gardens), not a claim attribute",
}
# (path, token): published decimals that are not statistics of parcels (reviewed by hand).
VALUE_ALLOW = {
    ("tools/verify/test_v2_F9.py", "1.08"): "upper bound of a synthetic uniform draw in a unit test",
}
# Published variable -> private column(s) where the cell itself does not name one.
VALUE_MAP = {
    "C05_declared_area_ratio.csv": ["declared_area_ratio"],
    "S2_ndvi_timecourse.csv": ["ALL"],
    "m_s2_pre_anomaly_2024.csv": ["ALL"],
}

BINARY_EXT = {".png", ".pdf", ".jpg", ".jpeg", ".gif", ".zip", ".parquet", ".gpkg", ".docx", ".xlsx", ".pyc"}
# Reviewed binary files (one row per published version; SHA-256 of the file bytes).
BINARY_ALLOWLIST = Path(__file__).resolve().with_name("binary_allowlist.tsv")
# District rule (src/figures/data.py DISTRICT_MIN, tools/release/build_derived.py SUPPRESS).
DISTRICT_MIN = 5
DISTRICT_KEY_COL = re.compile(r"(?i)^(okres_kod|okres|district_code|district_id|district)$")
D_CLAIMED_COL = re.compile(r"(?i)^(n_claimed.*|n_damaged.*|n1|n_label1|claimed_n|n_claim|claimed|damaged)$")
D_UNCLAIMED_COL = re.compile(r"(?i)^(n_unclaimed.*|n_undamaged.*|n0|n_label0|unclaimed_n|unclaimed|undamaged)$")
D_TOTAL_COL = re.compile(r"(?i)^(n_orchards|n_common_orchards|n|n_parcels|orchards|total)$")
D_SHARE_COL = re.compile(r"(?i)^(share|share_claimed|share_damaged|claimed_share|damaged_share|frac_claimed|"
                         r"frac_damaged)$")
ID_RE = re.compile(r"(?<![0-9A-Za-z.])(\d{7,8})(?![0-9A-Za-z])")
SQ_RE = re.compile(r"(?<![0-9-])(\d{3,4}-\d{3,4})(?![0-9-])")
ZK_RE = re.compile(r"(?<![0-9/])(\d{3,4}/\d{0,3})(?![0-9])")
NK_RE = re.compile(r"(?<![0-9])(\d{9,11}(?:/\d{1,3})?)(?![0-9])")
ZK_CONTEXT = re.compile(r"(?i)zkod|nkod|ctverec|čtverec|ČTVEREC|\bDPB\b|square")
PATH_RES = [
    re.compile(r"/home/(?!<)[A-Za-z0-9_.-]+/"),
    re.compile(r"/Users/[A-Za-z0-9_.-]+"),
    re.compile(r"/mnt/[a-z]/(?!Windows/Fonts|\.\.\.)[^\s`'\"),]+"),   # elided '/mnt/c/...' is not personal
    re.compile(r"[A-Za-z]:\\\\?Users\\\\?"),
    re.compile(r"/tmp/claude-\d+"),
    re.compile(r"-home-[a-z][a-z0-9_]*-"),
    re.compile(r"projects/home-(?!<)[a-z][a-z0-9_]*-"),   # Cursor project folder named after the home directory
    re.compile(r"OneDrive\x20-\x20"),                 # cloud-drive folder (written so this file does not match)
]
SECRET_RES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\"private_key(_id)?\"\s*:"),
    re.compile(r"refresh_token[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9/_.\-]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{4,40}")
CLAIM_WORD = re.compile(r"(?i)\b(un)?claimed\b|\b(un)?damaged\b|\blabel(led)?\b|\bclaim[ _-]?status\b")
CLAIM_VALUE = re.compile(r"(?i)^((un)?claimed|(un)?damaged)( orchards| parcels)?$")
CLAIM_GROUP_COL = re.compile(r"(?i)^(claim_status|claim|label|group|population|subset|parcel_set)$")
CLAIM_COUNT_COL = re.compile(r"(?i)^(n_claimed.*|n_damaged.*|n1|n_label1|claimed_n|n_claim)$")
CLAIM_N_COL = re.compile(r"(?i)^(n|n_group|n_parcels|n_orchards)$")
CLAIM_NAMED_COL = re.compile(r"(?i)(^|_)(un)?(claimed|damaged)(_|$)")
LABEL_COL = re.compile(r"(?i)^(label|label_.*|.*_label|szif_.*|claimed|is_claimed|y_true|zadatel.*|komodit.*|"
                       r"vymera_ha.*|ctverec|zkod_dpb|nkod_dpb|id_dpb)$")
ID_COL = re.compile(r"(?i)^(id_dpb|id|zkod_dpb|ctverec|nkod_dpb|geometry|geom)$")
DEC_RE = re.compile(r"(?<![\w.])(?<![<>≤≥]\s)(?<![<>≤≥=]=\s)(?<![<>≤≥])(?<!ection )(?<!§)(?<!§ )([-−+]?)(\d+)\.(\d+)(?:[eE]([-+]?\d+))?"
                    r"(?![\w.])(?!\s?%)")
SKIP_VALUE_COL = re.compile(r"(?i)^(section|claim_id|sec|ms_section)$")
NOT_PARCEL_VALUE_COL = re.compile(r"(?i)^(.*_)?iqr$")   # difference of two order statistics
CLASS_WORDS = {"ovocný sad": re.compile(r"(?i)orchard|ovocn"), "vinice": re.compile(r"(?i)vineyard|vinice"),
               "chmelnice": re.compile(r"(?i)hop garden|chmel")}
YEAR_RE = re.compile(r"\b(2019|2020|2021|2022|2023|2024)\b")
ALIASES = {"p_Y": "loo_d_", "m_Y": "m_d_", "TMI": "tmi_", "TPM": "tpm_", "NDVI": "NDVI", "CIre": "CIre", "GDD": "gdd",
           "air": "tmi_", "ground": "tpm_"}
# Derived private variables: trigger words -> (variable, constituent columns it replaces).
DERIVED = {"declared_area_ratio": ({"szif_vymera_ha_total", "declared"}, {"szif_vymera_ha_total", "geom_area_m2"})}


@dataclass
class Finding:
    """One rule violation; ``where`` is path:line (or path@blob:line); no value is stored."""

    rule: str
    where: str
    detail: str
    token: str = field(default="", repr=False)   # kept in memory for --emit-replacements only


@dataclass
class Query:
    """A published decimal value to test against the private parcel values."""

    lo: float
    hi: float
    cols: list[str] | None         # None = all private columns
    mode: str                      # named | alias | all-columns | fingerprint
    cls: str | None
    year: int | None
    where: str
    token: str


# ----------------------------------------------------------------------------- private data
class Private:
    """Private reference sets and parcel values, loaded at run time (never written)."""

    def __init__(self, root: Path) -> None:
        missing = [p for p in PRIVATE.values() if not (root / p).exists()]
        if missing:
            print("check_public: private reference files missing (maintainer tool, cannot run here):",
                  file=sys.stderr)
            for p in missing:
                print(f"  {p}", file=sys.stderr)
            raise SystemExit(2)
        rd = lambda k, **kw: pd.read_csv(root / PRIVATE[k], encoding="utf-8-sig", low_memory=False, **kw)  # noqa: E731
        pop = rd("population", dtype={"ID_DPB": str})
        self.cls_of = dict(zip(pop["ID_DPB"], pop["KULTURANAZ"]))
        ids = set(pop["ID_DPB"])
        con = sqlite3.connect(f"file:{root / PRIVATE['lpis_gpkg']}?mode=ro", uri=True)
        for (t,) in con.execute("select table_name from gpkg_contents"):
            ids |= {str(r[0]) for r in con.execute(f'select "ID_DPB" from "{t}"')}
        con.close()
        ids |= set(rd("szif_v1", dtype={"ID_DPB": str})["ID_DPB"])
        import pyogrio  # local import: only the maintainer environment needs it
        lp = pyogrio.read_dataframe(root / PRIVATE["lpis_shp"], read_geometry=False,
                                    columns=["ID_DPB", "CTVEREC", "ZKOD_DPB", "NKOD_DPB"])
        lp["ID_DPB"] = lp["ID_DPB"].astype(str)
        lp["key"] = lp["CTVEREC"].astype(str).str.strip() + "|" + lp["ZKOD_DPB"].map(_norm_zkod)
        szif = rd("szif_raw", dtype=str, encoding_errors="replace")
        keys = set(szif["ctverec"].str.strip() + "|" + szif["zkod_dpb"].map(_norm_zkod))
        ids |= set(lp.loc[lp["key"].isin(keys), "ID_DPB"])
        self.ids = ids
        sel = lp[lp["ID_DPB"].isin(ids)]
        self.squares = set(sel["CTVEREC"].dropna().str.strip()) | set(szif["ctverec"].str.strip())
        self.zkods = {_norm_zkod(z) for z in szif["zkod_dpb"].dropna()} | {
            _norm_zkod(z) for z in sel["ZKOD_DPB"].dropna() if "/" in str(z)}
        self.nkods = set(sel["NKOD_DPB"].dropna().str.strip())
        print(f"# private reference: {len(self.ids):,} parcel IDs, {len(self.squares):,} squares, "
              f"{len(self.zkods):,} ZKOD codes, {len(self.nkods):,} NKOD codes", file=sys.stderr)
        self._load_values(root, rd)

    def _load_values(self, root: Path, rd) -> None:
        """Numeric parcel columns: name -> (sorted values, ids, class, year or None)."""
        skip = re.compile(r"(?i)^(ID_DPB|OKRES_KOD|label|in_common|tessera_valid|aef_finite|stable|"
                          r"stability_flag|year)$")
        self.cols: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None]] = {}
        n_nan = 0
        for key in ("aef_scores", "tessera_scores", "s2_scores", "frost_dose"):
            df = rd(key, dtype={"ID_DPB": str}, float_precision="round_trip")
            ids = df["ID_DPB"].to_numpy()
            cls = np.array([self.cls_of.get(i, "") for i in ids], dtype=object)
            yr = df["year"].to_numpy() if "year" in df.columns else None
            extra = {}
            if key == "aef_scores":
                extra["declared_area_ratio"] = df["szif_vymera_ha_total"] * 1e4 / df["geom_area_m2"]
            for c, s in list(df.items()) + list(extra.items()):
                if skip.match(c) or not pd.api.types.is_numeric_dtype(s):
                    continue
                v = s.to_numpy(dtype=float)
                ok = np.isfinite(v)
                n_nan += int((~ok).sum())
                name = c if c not in self.cols else f"{key}:{c}"
                self.cols[name] = (v[ok], ids[ok], cls[ok], None if yr is None else yr[ok])
        self._cache: dict[tuple, tuple[np.ndarray, np.ndarray, bool]] = {}
        print(f"# private values: {len(self.cols)} numeric parcel columns; {n_nan:,} NaN cells dropped",
              file=sys.stderr)

    def sorted_for(self, col: str, cls: str | None, year: int | None) -> tuple[np.ndarray, np.ndarray, bool]:
        """Sorted values and ids of one column, filtered by class and year (cached)."""
        k = (col, cls, year)
        if k not in self._cache:
            v, ids, c, yr = self.cols[col]
            m = np.ones(len(v), bool)
            if cls is not None:
                m &= c == cls
            long = yr is not None
            if long and year is not None:
                m &= yr == year
            o = np.argsort(v[m], kind="stable")
            self._cache[k] = (v[m][o], ids[m][o], long and year is None)
        return self._cache[k]

    def resolve(self, words: set[str]) -> list[str] | None:
        """Private columns named exactly by words of a row or line (a derived variable replaces its parts)."""
        hit = [c for c in self.cols if c.split(":")[-1] in words]
        for var, (trigger, parts) in DERIVED.items():
            if words & trigger:
                hit = [c for c in hit if c.split(":")[-1] not in parts] + [var]
        return hit or None

    def resolve_alias(self, words: set[str]) -> list[str] | None:
        """Private columns of the variable families (ALIASES) named on a line."""
        al = [ALIASES[w] for w in words if w in ALIASES]
        return [c for c in self.cols if any(a in c for a in al)] or None


def _norm_zkod(z: object) -> str:
    """ZKOD key as in the v2 SZIF join: strip, drop a trailing '/', zero-pad the base to 4 digits."""
    z = str(z).strip().rstrip("/")
    base, _, suf = z.partition("/")
    return base.zfill(4) + ("/" + suf if suf else "")


# ----------------------------------------------------------------------------- scanning
class Scanner:
    """Applies the rules to text and tables; collects findings and value queries."""

    def __init__(self, priv: Private) -> None:
        self.p = priv
        self.findings: list[Finding] = []
        self.queries: list[Query] = []
        self.n_untestable = 0
        self.n_allowed_values = 0
        self.allowed_ids: dict[str, int] = defaultdict(int)
        proj = os.environ.get("FROST_GEE_PROJECT")
        self.forbidden = dict(FORBIDDEN_SHA256)
        if proj:
            self.forbidden[hashlib.sha256(proj.encode()).hexdigest()] = "GEE project id (FROST_GEE_PROJECT)"

    def add(self, rule: str, where: str, detail: str, token: str = "") -> None:
        """Record a finding."""
        self.findings.append(Finding(rule, where, detail, token))

    # -- text rules
    def scan_text(self, label: str, text: str, relpath: str) -> None:
        """Line rules for any text file (also run on CSV files)."""
        md_claim = False
        probe = relpath in PROBE_ID_ALLOW and not CLAIM_WORD.search(text)
        is_csv = relpath.endswith((".csv", ".tsv"))
        if is_csv:
            self.csv_rows(label, text, "\t" if relpath.endswith(".tsv") else ",")
        lines = text.splitlines()
        for ln, line in enumerate(lines, 1):
            where = f"{label}:{ln}"
            for m in ID_RE.finditer(line):
                if m.group(1) in self.p.ids:
                    if probe:
                        self.allowed_ids[relpath] += 1
                    else:
                        self.add("parcel-id", where, "LPIS ID_DPB of a study / SZIF parcel", m.group(1))
            for m in SQ_RE.finditer(line):
                if m.group(1) in self.p.squares:
                    self.add("lpis-square", where, "LPIS square code (CTVEREC)", m.group(1))
            if ZK_CONTEXT.search(line):
                for m in ZK_RE.finditer(line):
                    if _norm_zkod(m.group(1)) in self.p.zkods:
                        self.add("lpis-zkod", where, "ZKOD_DPB of a SZIF record", m.group(1))
            for m in NK_RE.finditer(line):
                if m.group(1) in self.p.nkods:
                    self.add("lpis-nkod", where, "NKOD_DPB of a study parcel", m.group(1))
            for rx in PATH_RES:
                for m in rx.finditer(line):
                    self.add("abs-path", where, f"absolute personal path ({rx.pattern[:18]}...)", m.group(0))
            for rx in SECRET_RES:
                if rx.search(line):
                    self.add("secret", where, "credential-like string")
            for m in EMAIL_RE.finditer(line):
                if m.group(0).lower() not in EMAIL_ALLOW:
                    self.add("email", where, "e-mail address", m.group(0))
            for w in WORD_RE.findall(line):
                h = hashlib.sha256(w.encode()).hexdigest()
                if h in self.forbidden:
                    self.add("project-id", where, self.forbidden[h], w)
            # claim-defined lines: words on the line, or the header of the markdown table above
            if is_csv:
                continue
            if line.lstrip().startswith("|"):
                if not md_claim and ln > 1 and not lines[ln - 2].lstrip().startswith("|"):
                    md_claim = bool(CLAIM_WORD.search(line))
                if ln == 1 or not lines[ln - 2].lstrip().startswith("|"):
                    self.md_district_table(label, lines, ln)
            else:
                md_claim = False
            if CLAIM_WORD.search(line) or md_claim:
                self.line_values(where, line)

    def district_rows(self, where_of, header: list[str], rows: list[list[str]]) -> None:
        """district-cell rule for one table: header names, rows of cell strings.

        ``where_of(k)`` names row k for the finding. A table is a district table when one column
        is a district key and one carries claim information (claimed / unclaimed count, share).
        """
        names = [h.strip().strip("`*").strip() for h in header]
        if not any(DISTRICT_KEY_COL.match(h) for h in names):
            return
        pick = lambda rx: next((i for i, h in enumerate(names) if rx.match(h)), None)  # noqa: E731
        ic, iu, it, ish = pick(D_CLAIMED_COL), pick(D_UNCLAIMED_COL), pick(D_TOTAL_COL), pick(D_SHARE_COL)
        if ic is None and iu is None and ish is None:
            return

        def num(row: list[str], i: int | None) -> float | None:
            if i is None or i >= len(row):
                return None
            v = row[i].strip().strip("`*").replace(",", "").replace("\u202f", "").replace(" ", "").rstrip("%")
            try:
                x = float(v)
            except ValueError:
                return None
            return x if np.isfinite(x) else None

        for k, row in enumerate(rows):
            c, u, t, sh = num(row, ic), num(row, iu), num(row, it), num(row, ish)
            if c is None and u is None and sh is None:
                continue                                    # no claim information shown
            if sh is not None and sh > 1:
                sh = sh / 100.0                             # share given in per cent
            if c is None and t is not None:
                c = round(sh * t) if sh is not None else (t - u if u is not None else None)
            if u is None and t is not None and c is not None:
                u = t - c
            if (c is not None and c < DISTRICT_MIN) or (u is not None and u < DISTRICT_MIN):
                self.add("district-cell", where_of(k),
                         f"district with < {DISTRICT_MIN} claimed or < {DISTRICT_MIN} unclaimed orchards "
                         "shows claim counts or share")

    def md_district_table(self, label: str, lines: list[str], ln: int) -> None:
        """district-cell rule for the markdown table whose header is line ``ln`` (1-based)."""
        split = lambda s: [c for c in s.strip().strip("|").split("|")]  # noqa: E731
        header = split(lines[ln - 1])
        body: list[list[str]] = []
        first = ln + 1                                      # line number of the first body row
        for j in range(ln, len(lines)):                     # lines[ln] is the line after the header
            if not lines[j].lstrip().startswith("|"):
                break
            if j == ln and re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", lines[j]):
                first = ln + 2                              # separator row |---|---|
                continue
            body.append(split(lines[j]))
        self.district_rows(lambda k: f"{label}:{first + k}", header, body)

    def csv_rows(self, label: str, text: str, sep: str) -> None:
        """Text value rule for CSV rows: the row is the unit; section-like columns are skipped."""
        rd = csv.reader(io.StringIO(text), delimiter=sep)
        try:
            header = next(rd)
        except (StopIteration, csv.Error):
            return
        keep = [not (SKIP_VALUE_COL.match(h.strip()) or NOT_PARCEL_VALUE_COL.match(h.strip())) for h in header]
        start = rd.line_num + 1
        try:
            for row in rd:
                body = " ".join(c for c, k in zip(row, keep + [True] * len(row)) if k)
                if CLAIM_WORD.search(body):
                    self.line_values(f"{label}:{start}", body)
                start = rd.line_num + 1
        except csv.Error:
            return

    def line_values(self, where: str, line: str) -> None:
        """Queue the decimal values of a claim-defined text line."""
        words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_̄]*", line))
        cols = self.p.resolve(words)
        alias = None if cols else self.p.resolve_alias(words)
        cls = [c for c, rx in CLASS_WORDS.items() if rx.search(line)]
        years = set(YEAR_RE.findall(line))
        for m in DEC_RE.finditer(line):
            self.queue(m, cols or alias, cls[0] if len(cls) == 1 else None,
                       int(next(iter(years))) if len(years) == 1 else None, where,
                       mode="named" if cols else "alias" if alias else None)

    def queue(self, m: re.Match, cols: list[str] | None, cls: str | None, year: int | None, where: str,
              mode: str | None = None) -> None:
        """Turn a matched decimal into a query (or count it as not testable)."""
        sign, ip, fp, ex = m.groups()
        v = float(f"{ip}.{fp}" + (f"e{ex}" if ex else "")) * (-1 if sign in ("-", "−") else 1)
        d = len(fp) - (int(ex) if ex else 0)
        h = 0.5 * 10.0 ** (-d)
        mode = mode or ("named" if cols else "fingerprint")
        if mode == "fingerprint" and d < 10:
            self.n_untestable += 1
            return
        self.queries.append(Query(v - h, v + h, cols if mode in ("named", "alias") else None, mode, cls, year,
                                  where, m.group(0)))

    # -- table rules
    def scan_table(self, label: str, text: str, relpath: str) -> None:
        """Header and cell rules for CSV / TSV files."""
        sep = "\t" if relpath.endswith(".tsv") else ","
        try:
            df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
        except Exception:  # noqa: BLE001 - not a regular table; the line rules still ran
            return
        cols = [str(c) for c in df.columns]
        aggregated = len(df) < 1000 and not any(ID_COL.match(c) for c in cols)
        name = Path(relpath).name
        self.district_rows(lambda k: f"{label}:{k + 2}", cols, df.astype(str).values.tolist())
        for c in cols:
            if LABEL_COL.match(c):
                allowed = any(Path(relpath).match(g) and c == col for g, col in GROUP_KEY_ALLOW)
                if not (allowed and aggregated):
                    self.add("claim-column", f"{label}:header", f"column '{c}' carries a per-parcel attribute")
        group_cols = [c for c in cols if CLAIM_GROUP_COL.match(c)]
        for i, row in df.iterrows():
            where = f"{label}:{i + 2}"
            claim_row = any(CLAIM_VALUE.match(str(row[g]).strip()) for g in group_cols) or any(
                str(row[g]).strip() in ("0", "1") and g.lower() in ("label", "claim") for g in group_cols)
            for c in cols:
                if CLAIM_COUNT_COL.match(c) or (claim_row and CLAIM_N_COL.match(c)):
                    try:
                        n = float(row[c])
                    except ValueError:
                        continue
                    if 1 <= n <= 4:
                        self.add("small-cell", f"{where}:{c}", "claimed count 1-4")
            if not aggregated:
                continue
            words = {str(row[c]).strip() for c in cols}
            row_cls = next((str(row[c]) for c in cols if str(row[c]) in CLASS_WORDS), None)
            if row_cls is None:
                txt = " ".join(str(row[g]) for g in group_cols)
                hits = [k for k, rx in CLASS_WORDS.items() if rx.search(txt)]
                row_cls = hits[0] if len(hits) == 1 else None
            year = None
            if "year" in cols and str(row["year"]).strip()[:4].isdigit():
                year = int(str(row["year"]).strip()[:4])
            for c in cols:
                if not (claim_row or CLAIM_NAMED_COL.search(c)) or CLAIM_COUNT_COL.match(c) or CLAIM_N_COL.match(c):
                    continue
                if NOT_PARCEL_VALUE_COL.match(c):
                    continue
                m = DEC_RE.fullmatch(str(row[c]).strip())
                if m is None:
                    continue
                target = VALUE_MAP.get(name)
                if target and target != ["ALL"]:
                    tcols = target
                else:
                    tcols = self.p.resolve(words) or self.p.resolve(
                        {p.split(":")[-1] for p in self.p.cols if c.startswith(p.split(":")[-1] + "_")})
                yr = year if year is not None else (2024 if any(w.endswith("_ev") for w in words) or
                                                    re.search(r"_ev(_|$)", c) else None)
                self.queue(m, None if target == ["ALL"] else tcols, row_cls, yr, f"{where}:{c}",
                           mode="all-columns" if target == ["ALL"] else None)

    # -- evaluation of value queries
    def evaluate(self) -> None:
        """Count parcels per query interval; 1-4 -> value-interval finding."""
        groups: dict[tuple, list[int]] = defaultdict(list)
        for k, q in enumerate(self.queries):
            groups[(tuple(q.cols) if q.cols else None, q.mode, q.cls, q.year)].append(k)
        n_mode: dict[str, int] = defaultdict(int)
        for (cols, mode, cls, year), idx in groups.items():
            lo = np.array([self.queries[k].lo for k in idx])
            hi = np.array([self.queries[k].hi for k in idx])
            best = np.zeros(len(idx), dtype=int)        # max count (all-columns, fingerprint)
            small = np.zeros(len(idx), dtype=int)       # a count of 1-4 in a named column
            col_of = np.array([""] * len(idx), dtype=object)
            for c in (cols or tuple(self.p.cols)):
                if c not in self.p.cols:
                    continue
                v, ids, long_unfiltered = self.p.sorted_for(c, cls, year)
                i = np.searchsorted(v, lo, "left")
                j = np.searchsorted(v, hi, "right")
                n = j - i
                if long_unfiltered:
                    for t in np.flatnonzero((n > 0) & (n <= 24)):
                        n[t] = len(np.unique(ids[i[t]:j[t]]))
                if mode == "named":
                    hit = (n >= 1) & (n <= 4) & (small == 0)
                    small[hit] = n[hit]
                    col_of[hit] = c
                else:
                    upd = n > best
                    best[upd] = n[upd]
                    col_of[upd] = c
            n_mode[mode] += len(idx)
            for t, k in enumerate(idx):
                cnt = small[t] if mode == "named" else best[t]
                q = self.queries[k]
                if 1 <= cnt <= 4 and (q.where.split("@")[0].split(":")[0], q.token) in VALUE_ALLOW:
                    self.n_allowed_values += 1
                elif 1 <= cnt <= 4:
                    self.add("value-interval", q.where,
                             f"{cnt} parcel(s) in the rounding interval ({mode}; column {col_of[t]})", q.token)
        print("# value-interval tested: " + ", ".join(f"{m}={n:,}" for m, n in sorted(n_mode.items()))
              + f"; not testable (unnamed, < 10 decimals): {self.n_untestable:,}; allowed by VALUE_ALLOW: "
              f"{self.n_allowed_values}", file=sys.stderr)


# ----------------------------------------------------------------------------- inputs
def git(*args: str) -> bytes:
    """Output of a git command in the repository."""
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, check=True).stdout


def iter_tracked() -> list[tuple[str, str, bytes]]:
    """(label, path, bytes) of every tracked file as it is on disk."""
    out = []
    for rel in git("ls-files", "-z").decode().split("\0"):
        if rel and (REPO / rel).is_file():
            out.append((rel, rel, (REPO / rel).read_bytes()))
    return out


def iter_paths(paths: list[str]) -> list[tuple[str, str, bytes]]:
    """(label, path, bytes) of the given files and of every file below the given directories."""
    out = []
    for p in paths:
        p = Path(p).resolve()
        files = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
        for f in files:
            rel = f.relative_to(REPO).as_posix() if f.is_relative_to(REPO) else f.as_posix()
            out.append((rel, rel, f.read_bytes()))
    return out


def iter_history() -> list[tuple[str, str, bytes]]:
    """(label, path, bytes) of every blob reachable from any ref, plus every commit message."""
    paths: dict[str, str] = {}
    for line in git("rev-list", "--objects", "--all").decode().splitlines():
        sha, _, path = line.partition(" ")
        if path and sha not in paths:
            paths[sha] = path
    out = []
    for sha, path in paths.items():
        if git("cat-file", "-t", sha).strip() != b"blob":
            continue
        out.append((f"{path}@{sha[:8]}", path, git("cat-file", "blob", sha)))
    msgs = git("log", "--all", "--format=%H%x00%B%x01").decode("utf-8", "replace")
    for rec in msgs.split("\x01"):
        if "\x00" in rec:
            h, body = rec.strip("\n").split("\x00", 1)
            out.append((f"commit-message@{h[:8]}", "COMMIT_MSG", body.encode()))
    return out


def load_binary_allowlist() -> set[str]:
    """SHA-256 values of the reviewed binary files (tab-separated: path, sha256, date, review)."""
    if not BINARY_ALLOWLIST.is_file():
        return set()
    out = set()
    rd = csv.DictReader(io.StringIO(BINARY_ALLOWLIST.read_text(encoding="utf-8")), delimiter="\t")
    for r in rd:
        sha = (r.get("sha256") or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or not (r.get("review") or "").strip():
            raise SystemExit(f"{BINARY_ALLOWLIST.name}: malformed row {r}")
        out.add(sha)
    return out


# ----------------------------------------------------------------------------- main
def emit(findings: list[Finding], path: Path) -> None:
    """git-filter-repo --replace-text expressions (path must be outside the repository)."""
    if path.resolve().is_relative_to(REPO):
        raise SystemExit("--emit-replacements: refusing to write inside the repository")
    rep = {"parcel-id": "[redacted: parcel ID]", "lpis-square": "[redacted: parcel ID]",
           "lpis-zkod": "[redacted: parcel ID]", "lpis-nkod": "[redacted: parcel ID]",
           "value-interval": "[redacted: value]", "project-id": "[redacted: project]",
           "email": "[redacted: e-mail]"}
    lines = set()
    for f in findings:
        if not f.token:
            continue
        if f.rule in ("parcel-id", "lpis-nkod"):
            lines.add(f"regex:(?<![0-9A-Za-z.]){re.escape(f.token)}(?![0-9A-Za-z])==>{rep[f.rule]}")
        elif f.rule == "lpis-square":
            lines.add(f"regex:(?<![0-9-]){re.escape(f.token)}(?![0-9-])==>{rep[f.rule]}")
        elif f.rule in rep:
            lines.add(f"literal:{f.token}==>{rep[f.rule]}")
        elif f.rule == "abs-path":
            lines.add(f"literal:{f.token}==>[path]")
    path.write_text("\n".join(sorted(lines)) + "\n", encoding="utf-8")
    print(f"# wrote {len(lines)} replacement expressions to {path}", file=sys.stderr)


def main() -> int:
    """Run the checks; exit code 0 = no finding, 1 = findings, 2 = private files missing."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all-history", action="store_true", help="scan every blob and commit message in history")
    ap.add_argument("--paths", nargs="+", help="scan these files / directories instead of the tracked files")
    ap.add_argument("--private-root", default=str(REPO), help="root holding data/ and runs/ (default: repo)")
    ap.add_argument("--emit-replacements", help="write git-filter-repo expressions to this path (outside repo)")
    ap.add_argument("--max-print", type=int, default=400, help="findings printed (all are counted)")
    a = ap.parse_args()

    priv = Private(Path(a.private_root))
    sc = Scanner(priv)
    allowed_bin = load_binary_allowlist()
    items = iter_history() if a.all_history else iter_paths(a.paths) if a.paths else iter_tracked()
    n_text = n_skip = n_bin_ok = 0
    for label, rel, data in items:
        if Path(rel).suffix.lower() in BINARY_EXT or b"\0" in data[:4096]:
            n_skip += 1
            if hashlib.sha256(data).hexdigest() in allowed_bin:
                n_bin_ok += 1
            else:
                sc.add("binary", label, f"binary not in {BINARY_ALLOWLIST.name} (not reviewed)")
            continue
        text = data.decode("utf-8", "replace")
        n_text += 1
        sc.scan_text(label, text, rel)
        if rel.endswith((".csv", ".tsv")):
            sc.scan_table(label, text, rel)
    sc.evaluate()
    for rel, n in sorted(sc.allowed_ids.items()):
        print(f"# allowed probe IDs: {rel} ({n} occurrences; {PROBE_ID_ALLOW[rel]})")
    by_rule: dict[str, int] = defaultdict(int)
    for f in sc.findings:
        by_rule[f.rule] += 1
    for f in sorted(sc.findings, key=lambda f: (f.where, f.rule))[: a.max_print]:
        print(f"FAIL\t{f.rule}\t{f.where}\t{f.detail}")
    print(f"# scanned {n_text} text items ({n_skip} binary: {n_bin_ok} in {BINARY_ALLOWLIST.name}); findings: "
          + (", ".join(f"{k}={v}" for k, v in sorted(by_rule.items())) or "none"))
    if a.emit_replacements:
        emit(sc.findings, Path(a.emit_replacements))
    return 1 if sc.findings else 0


if __name__ == "__main__":
    sys.exit(main())
