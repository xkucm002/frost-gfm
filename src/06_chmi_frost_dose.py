#!/usr/bin/env python3
"""
06_chmi_frost_dose.py
======================
Reads already-downloaded CHMU (CHMI) daily station data and, after a
confirmation gate, estimates a frost dose per LPIS parcel.

Does NOT download anything. Does NOT modify existing scripts or any
existing file under data/processed/ (only NEW files are written there).

Steps
-----
0. Metadata inventory (raw dump of meta1..meta4 headers).
1. Inventory of elements (TMI, TMInoc, TPM, T): descriptions, TPM go/no-go,
   per-element station counts.
2. Parse daily CSVs into one long table, save
   data/processed/chmi_daily_2019_2024.parquet.
3. Frost-window diagnostics (Apr 1 - May 15, 2019-2024) + GDD (Jan 1 - Apr 16; v2-F9b).
   Save results/06_chmi/frost_window_diagnostics.csv and gdd_by_year.csv.
   *** GATE: script STOPS here unless --step4 is passed. ***
4. (only with --step4) Interpolate to LPIS parcel centroids, compute frost
   dose per parcel/year/element, strict leave-one-station-out CV (v2-F9a: the
   left-out station is excluded from both the elevation regression and the
   residual IDW).

Usage
-----
    python src/06_chmi_frost_dose.py            # steps 1-3, then STOP
    python src/06_chmi_frost_dose.py --step4     # steps 1-4 (after you
                                                  # confirmed the Step 3 report)
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# Paths / config
# --------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))  # repo root, for config.py
import config  # noqa: E402
RAW_META_DIR = config.RAW_DIR / "chmi/metadata"
RAW_DAILY_DIR = config.RAW_DIR / "chmi/data/daily/temperature"
PROCESSED_DIR = config.PROCESSED_DIR
RESULTS_DIR = config.RESULTS_DIR / "06_chmi"
LPIS_PATH = PROCESSED_DIR / "lpis_filtered_national.gpkg"

DAILY_PARQUET = PROCESSED_DIR / "chmi_daily_2019_2024.parquet"
FROST_DIAG_CSV = RESULTS_DIR / "frost_window_diagnostics.csv"
GDD_CSV = RESULTS_DIR / "gdd_by_year.csv"
FROST_DOSE_CSV = PROCESSED_DIR / "frost_dose_parcels.csv"
INTERP_CV_CSV = RESULTS_DIR / "interp_cv.csv"
RUN_LOG = RESULTS_DIR / "run_log.txt"

YEARS = [2019, 2020, 2021, 2022, 2023, 2024]
YEAR_MIN, YEAR_MAX = min(YEARS), max(YEARS)

ELEMENTS_CANDIDATE = ["TMI", "TMInoc", "TPM", "T"]

# Czechia bounding ranges given in the task instructions
CZ_LAT_RANGE = (48.5, 51.1)
CZ_LON_RANGE = (12.1, 18.9)

# CHMI generic quality flag (meta4.csv, column FLAG2): 0 Good, 1 Suspect,
# 2 Poor ("not yet to use"), 3 Estimated, 4 Missing, 5 Unknown.
# We exclude values explicitly marked missing (4) or poor/do-not-use (2).
QUALITY_EXCLUDE = {2, 4}

WINDOW_START_MD = (4, 1)   # April 1  (frost window start; override with --window-start)
WINDOW_END_MD = (5, 15)    # May 15   (frost window end;   override with --window-end)
GDD_START_MD = (1, 1)      # January 1
# Step 3 phenology diagnostic uses a FIXED Jan 1 - Apr 16 GDD window, the same
# end date as the Step 4 parcel GDD field (v2-F9b; v1 used Apr 15 here).
GDD_END_MD_STEP3 = (4, 16)
GDD_BASE_T = 5.0           # deg C

COMPLETENESS_THRESHOLD = 0.90

N_NEIGHBORS_IDW = 8
IDW_POWER = 2

# --------------------------------------------------------------------------
# Step 4 settings, as confirmed by the user after the Step 3 gate:
#  - dose elements: TMI (primary) + TPM (secondary); TMInoc dropped from
#    Step 4 (stays in the parquet only - it tracked TMI almost exactly in
#    the Step 3 diagnostics).
#  - primary window: unchanged, Apr 1 - May 15, every year 2019-2024.
#  - secondary "event" window: Apr 17 - Apr 27, 2024 ONLY -> columns suffixed
#    "_ev"; left empty (NaN) for all other years.
#  - GDD field (for parcel interpolation): FIXED Jan 1 - Apr 16, every year
#    (v2-F9b: the Step 3 diagnostic now uses the same Apr 16 end date).
# --------------------------------------------------------------------------
STEP4_ELEMENTS = ["TMI", "TPM"]
EVENT_YEAR = 2024
EVENT_WINDOW_START_MD = (4, 17)
EVENT_WINDOW_END_MD = (4, 27)
EVENT_SUFFIX = "_ev"
GDD_END_MD_STEP4 = (4, 16)


# --------------------------------------------------------------------------
# Tee logger: everything printed also goes to results/06_chmi/run_log.txt
# --------------------------------------------------------------------------
class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for s in self.streams:
            s.write(data)

    def flush(self):
        for s in self.streams:
            s.flush()


def setup_logging():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    log_f = open(RUN_LOG, "w", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, log_f)
    sys.stderr = Tee(sys.__stderr__, log_f)
    return log_f


def hr(title=""):
    print("\n" + "=" * 78)
    if title:
        print(title)
        print("=" * 78)


# --------------------------------------------------------------------------
# Step 0: raw metadata inventory
# --------------------------------------------------------------------------
def safe_read_meta_csv(path):
    """Some CHMI metadata files (observed: meta4.csv) contain a free-text
    description column with UNESCAPED literal commas, which breaks plain
    CSV tokenising. Try the normal parser first; if it fails, fall back to
    a manual split that folds any extra comma-separated tokens into the
    second-to-last column (the free-text one), keeping the true trailing
    empty column intact."""
    try:
        return pd.read_csv(path, low_memory=False)
    except pd.errors.ParserError as exc:
        print(f"  NOTE: standard CSV parser failed on {path.name} ({exc}); "
              f"falling back to a manual parser (file has unescaped commas "
              f"inside a free-text field).")
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        header = lines[0].split(",")
        ncols = len(header)
        rows = []
        for line in lines[1:]:
            if line == "":
                continue
            parts = line.split(",")
            if len(parts) > ncols:
                fixed = parts[: ncols - 2] + [",".join(parts[ncols - 2: -1])] + [parts[-1]]
            else:
                fixed = parts
            rows.append(fixed)
        return pd.DataFrame(rows, columns=header)


def step0_raw_metadata_dump():
    hr("STEP 0 - raw metadata files (header + first 3 rows, as-is)")
    metas = {}
    for i in range(1, 5):
        path = RAW_META_DIR / f"meta{i}.csv"
        df = safe_read_meta_csv(path)
        metas[f"meta{i}"] = df
        print(f"\n--- {path.name} --- columns: {df.columns.tolist()}")
        print(df.head(3).to_string())
    return metas


# --------------------------------------------------------------------------
# Coordinate-column identification (do not assume GEOGR1/GEOGR2 meaning)
# --------------------------------------------------------------------------
def identify_lat_lon_columns(meta1: pd.DataFrame):
    g1 = meta1["GEOGR1"].dropna()
    g2 = meta1["GEOGR2"].dropna()

    def frac_in_range(s, rng):
        return ((s >= rng[0]) & (s <= rng[1])).mean()

    g1_as_lat = frac_in_range(g1, CZ_LAT_RANGE)
    g1_as_lon = frac_in_range(g1, CZ_LON_RANGE)
    g2_as_lat = frac_in_range(g2, CZ_LAT_RANGE)
    g2_as_lon = frac_in_range(g2, CZ_LON_RANGE)

    print(f"GEOGR1 range: [{g1.min():.4f}, {g1.max():.4f}]  "
          f"frac in CZ-lat range {g1_as_lat:.3f}, frac in CZ-lon range {g1_as_lon:.3f}")
    print(f"GEOGR2 range: [{g2.min():.4f}, {g2.max():.4f}]  "
          f"frac in CZ-lat range {g2_as_lat:.3f}, frac in CZ-lon range {g2_as_lon:.3f}")

    if g1_as_lon >= g1_as_lat and g2_as_lat >= g2_as_lon:
        lat_col, lon_col = "GEOGR2", "GEOGR1"
    elif g1_as_lat >= g1_as_lon and g2_as_lon >= g2_as_lat:
        lat_col, lon_col = "GEOGR1", "GEOGR2"
    else:
        raise RuntimeError("Could not unambiguously map GEOGR1/GEOGR2 to lat/lon "
                            "from the observed value ranges - inspect manually.")
    print(f"=> mapping used: latitude = {lat_col}, longitude = {lon_col}")
    return lat_col, lon_col


# --------------------------------------------------------------------------
# Resolve, per station, the metadata row (coords + elevation) valid during
# the 2019-2024 analysis window. Some stations relocated during the window
# (several metadata periods overlap it) -> pick the period with the largest
# overlap with the window; ties broken by the most recent BEGIN_DATE.
# --------------------------------------------------------------------------
def resolve_station_positions(meta1: pd.DataFrame, lat_col: str, lon_col: str,
                               restrict_wsi=None) -> pd.DataFrame:
    df = meta1.copy()
    if restrict_wsi is not None:
        n_before = df["WSI"].nunique()
        df = df[df["WSI"].isin(restrict_wsi)]
        print(f"Restricting meta1 to the {df['WSI'].nunique()} stations that actually have "
              f"a daily temperature file (out of {n_before} stations listed in meta1.csv).")
    df["BEGIN_DATE"] = pd.to_datetime(df["BEGIN_DATE"].astype(str).str.replace("Z", "", regex=False),
                                       errors="coerce")
    df["END_DATE"] = pd.to_datetime(df["END_DATE"].astype(str).str.replace("Z", "", regex=False),
                                     errors="coerce")

    win_start = pd.Timestamp(YEAR_MIN, 1, 1)
    win_end = pd.Timestamp(YEAR_MAX, 12, 31)

    overlap = df[(df["BEGIN_DATE"] <= win_end) & (df["END_DATE"] >= win_start)].copy()
    overlap["overlap_days"] = (
        overlap["END_DATE"].clip(upper=win_end) - overlap["BEGIN_DATE"].clip(lower=win_start)
    ).dt.days

    n_periods = overlap.groupby("WSI").size()
    n_relocated = int((n_periods > 1).sum())
    print(f"Stations with a metadata row overlapping {YEAR_MIN}-{YEAR_MAX}: {overlap['WSI'].nunique()}")
    print(f"Of those, stations with >1 overlapping period (relocation/instrument "
          f"change during the window): {n_relocated}")
    print("  Resolution rule: keep the period with the largest overlap with the "
          "2019-2024 window; ties broken by the most recent BEGIN_DATE.")

    overlap = overlap.sort_values(["WSI", "overlap_days", "BEGIN_DATE"],
                                   ascending=[True, False, False])
    resolved = overlap.groupby("WSI", as_index=False).first()

    # stations with daily files but with NO metadata row overlapping the
    # window at all (should not happen given the checks below, but handle
    # gracefully): fall back to the metadata row closest to the window.
    all_wsi = df["WSI"].unique()
    missing = set(all_wsi) - set(resolved["WSI"])
    if missing:
        print(f"  {len(missing)} station(s) with NO metadata period overlapping the window "
              f"-> falling back to the period closest to it.")
        df["dist_to_win"] = np.where(
            df["END_DATE"] < win_start, (win_start - df["END_DATE"]).abs(),
            (df["BEGIN_DATE"] - win_end).abs(),
        )
        fallback = (df[df["WSI"].isin(missing)]
                    .sort_values(["WSI", "dist_to_win"])
                    .groupby("WSI", as_index=False).first())
        resolved = pd.concat([resolved, fallback], ignore_index=True)

    out = resolved[["WSI", "FULL_NAME", lat_col, lon_col, "ELEVATION"]].rename(
        columns={lat_col: "lat", lon_col: "lon", "ELEVATION": "elevation"}
    )
    out = out.drop_duplicates(subset="WSI").set_index("WSI")
    return out


def flag_czechia_bbox(station_info: pd.DataFrame) -> pd.Series:
    return (
        station_info["lat"].between(*CZ_LAT_RANGE)
        & station_info["lon"].between(*CZ_LON_RANGE)
    )


# --------------------------------------------------------------------------
# Step 1: element inventory (meta2) + TPM go/no-go + per-element file counts
# --------------------------------------------------------------------------
def step1_element_inventory(meta2: pd.DataFrame, station_info: pd.DataFrame, in_cz: pd.Series,
                             file_index: dict):
    hr("STEP 1 - element inventory")

    print("meta2.csv column meanings actually found in the file:")
    print("  NAME            -> Czech element name (e.g. 'Teplota min')")
    print("  UN_DESCRIPTION  -> physical UNIT (e.g. '\u00b0C'), NOT a text description, "
          "despite the column name")
    print("  HEIGHT          -> sensor height above ground in metres (varies by station/period)")
    print("  SCHEDULE        -> the fixed daily reading time(s) used to derive the element\n")

    desc = {}
    for el in ELEMENTS_CANDIDATE:
        sub = meta2[meta2["EG_EL_ABBREVIATION"] == el]
        names = sub["NAME"].dropna().unique()
        units = sub["UN_DESCRIPTION"].dropna().unique()
        heights = sub["HEIGHT"].dropna()
        schedules = sub["SCHEDULE"].dropna().unique()
        desc[el] = dict(names=names, units=units, heights=heights, schedules=schedules)
        print(f"[{el}] NAME={list(names)}  UNIT={list(units)}")
        print(f"       HEIGHT: median={heights.median():.3f} m, "
              f"range=[{heights.min():.3f}, {heights.max():.3f}] m  (n={len(heights)} metadata rows)")
        print(f"       SCHEDULE values seen: {list(schedules)[:10]}")

    # --- TPM go/no-go -----------------------------------------------------
    tpm = desc["TPM"]
    tpm_name = str(tpm["names"][0]) if len(tpm["names"]) else ""
    tpm_height_median = float(tpm["heights"].median()) if len(tpm["heights"]) else np.nan
    ground_name_hit = bool(re.search(r"p[\u0159r][\u00ed i]?z|zem", tpm_name, flags=re.IGNORECASE))
    use_tpm = ground_name_hit and (tpm_height_median <= 0.15)

    print(f"\nTPM decision: NAME='{tpm_name}', median sensor HEIGHT={tpm_height_median:.3f} m")
    if use_tpm:
        print(f"  -> USE TPM: name indicates a near-ground element and median height "
              f"({tpm_height_median:.2f} m) matches the '~5 cm above ground' minimum "
              f"temperature sensor. Treated as ground/near-surface minimum.")
    else:
        print(f"  -> EXCLUDE TPM: name/height do not confirm a near-ground minimum "
              f"(name='{tpm_name}', median height={tpm_height_median} m).")

    elements_used = ["TMI", "TMInoc", "T"] + (["TPM"] if use_tpm else [])
    print(f"\nElements used going forward: {elements_used}")

    # --- per-element file / coordinate / data-presence counts -------------
    hr("STEP 1 - per-element station file counts")
    counts_rows = []
    for el in ELEMENTS_CANDIDATE:
        files = file_index[el]
        wsis = [w for w, _ in files]
        known = [w for w in wsis if w in station_info.index]
        n_cz = sum(1 for w in known if bool(in_cz.get(w, False)))
        counts_rows.append(dict(element=el, n_station_files=len(files),
                                 n_in_czechia_bbox=n_cz,
                                 n_unknown_metadata=len(wsis) - len(known)))
    counts_df = pd.DataFrame(counts_rows)
    print(counts_df.to_string(index=False))
    return elements_used, use_tpm, file_index, counts_df


def list_element_files(element: str):
    pattern = str(RAW_DAILY_DIR / f"dly-*-{element}.csv")
    suffix = f"-{element}.csv"
    out = []
    for f in glob.glob(pattern):
        base = os.path.basename(f)
        if not base.endswith(suffix):
            continue
        wsi = base[len("dly-"):-len(suffix)]
        out.append((wsi, f))
    return out


# --------------------------------------------------------------------------
# Step 2: parse
# --------------------------------------------------------------------------
def peek_one_file_per_element(file_index):
    hr("STEP 2 - raw daily file preview (header + first 5 rows) per element")
    for el in ELEMENTS_CANDIDATE:
        if not file_index[el]:
            continue
        wsi, path = file_index[el][0]
        print(f"\n--- {el}: {os.path.basename(path)} (station {wsi}) ---")
        df = pd.read_csv(path, nrows=5)
        print(df.to_string(index=False))


def parse_element_file(path: str, wsi: str, element: str):
    """Read one daily CSV, restrict to 2019-2024, apply quality/flag rule,
    and (for T only) keep the pre-aggregated AVG row per date."""
    df = pd.read_csv(
        path,
        usecols=["ELEMENT", "TIMEFUNC", "DT", "VALUE", "FLAG", "QUALITY"],
        dtype={"VALUE": "float64", "FLAG": "string", "QUALITY": "float64"},
    )
    if df.empty:
        return df.assign(WSI=wsi, date=pd.Series(dtype="datetime64[ns]"))

    # DT carries a time-of-day (20:00 for TMI, 06:00 for TMInoc/TPM, 00:00 for
    # T's AVG row) that reflects the *reading* time, not a different calendar
    # day. We keep the calendar date exactly as stamped (no shift - see the
    # time-convention note printed in step2_parse_all) and normalise to
    # midnight so all four elements share one daily date key.
    df["date"] = pd.to_datetime(df["DT"].str.replace("Z", "", regex=False),
                                 errors="coerce").dt.normalize()
    df = df[(df["date"] >= f"{YEAR_MIN}-01-01") & (df["date"] <= f"{YEAR_MAX}-12-31")]

    if element == "T":
        # The T files store the daily mean AND the individual synoptic
        # readings (06:00 / 13:00 / 20:00) as separate rows for the same
        # date. Keep only the pre-computed daily-mean row to avoid
        # duplicating the series.
        df = df[df["TIMEFUNC"] == "AVG"]

    # quality-based exclusion (see QUALITY_EXCLUDE / meta4.csv)
    df = df[~df["QUALITY"].isin(QUALITY_EXCLUDE)]
    df = df[df["VALUE"].notna()]

    df["WSI"] = wsi
    df["element"] = element
    return df[["WSI", "date", "element", "VALUE", "FLAG", "QUALITY"]].rename(
        columns={"VALUE": "value", "FLAG": "flag", "QUALITY": "quality"}
    )


def step2_parse_all(elements_used, file_index):
    hr("STEP 2 - parsing all daily files to a long table")

    quality_seen = {}
    flag_seen = {}
    flag_quality_crosstab = {}  # el -> {flag_letter: {quality_code: count}}
    n_files_with_data = {el: 0 for el in ELEMENTS_CANDIDATE}
    n_files_total = {el: len(file_index[el]) for el in ELEMENTS_CANDIDATE}
    timefunc_seen = {}

    frames = []
    for el in ELEMENTS_CANDIDATE:
        tf_set = set()
        q_counter = pd.Series(dtype="int64")
        f_counter = pd.Series(dtype="int64")
        fq_rows = []
        for wsi, path in file_index[el]:
            raw = pd.read_csv(path, usecols=["TIMEFUNC", "DT", "QUALITY", "FLAG"],
                               dtype={"QUALITY": "float64", "FLAG": "string"})
            date = pd.to_datetime(raw["DT"].str.replace("Z", "", regex=False), errors="coerce")
            in_window = (date >= f"{YEAR_MIN}-01-01") & (date <= f"{YEAR_MAX}-12-31")
            win_raw = raw.loc[in_window]
            tf_set.update(win_raw["TIMEFUNC"].dropna().unique().tolist())
            q_counter = q_counter.add(win_raw["QUALITY"].value_counts(), fill_value=0)
            f_counter = f_counter.add(win_raw["FLAG"].value_counts(dropna=True), fill_value=0)
            flagged = win_raw[win_raw["FLAG"].notna()]
            if len(flagged):
                fq_rows.append(flagged[["FLAG", "QUALITY"]])

            if el not in elements_used:
                continue
            parsed = parse_element_file(path, wsi, el)
            if len(parsed):
                n_files_with_data[el] += 1
                frames.append(parsed)
        timefunc_seen[el] = sorted(tf_set)
        quality_seen[el] = q_counter.astype(int).to_dict()
        flag_seen[el] = f_counter.astype(int).to_dict()
        if fq_rows:
            fq_all = pd.concat(fq_rows, ignore_index=True)
            flag_quality_crosstab[el] = (
                fq_all.groupby("FLAG")["QUALITY"]
                .value_counts().unstack(fill_value=0).astype(int)
            )
        else:
            flag_quality_crosstab[el] = pd.DataFrame()

    print("TIMEFUNC value(s) found per element within 2019-2024 (informs the time convention):")
    for el in ELEMENTS_CANDIDATE:
        print(f"  {el}: {timefunc_seen[el]}")
    print("\nGeneric QUALITY flag counts found within 2019-2024 (meta4.csv FLAG2 codes; "
          f"excluded codes = {sorted(QUALITY_EXCLUDE)} = Poor/do-not-use & Missing):")
    for el in ELEMENTS_CANDIDATE:
        print(f"  {el}: {quality_seen[el]}")
    print("\nElement-specific FLAG letter codes found (meta3.csv EL_ABBREVIATION/FLAG; these "
          "are supplementary observation-condition remarks, e.g. TPM 'S'=teplomer zasypan "
          "snehem/thermometer buried in snow, TPM 'V'=teplomer vlhky/thermometer wet):")
    for el in ELEMENTS_CANDIDATE:
        print(f"  {el}: {flag_seen[el]}")
    print("\nRule applied: values are excluded ONLY via the generic QUALITY code (meta4.csv "
          f"FLAG2; excluded codes {sorted(QUALITY_EXCLUDE)} = Poor/do-not-use & Missing) because "
          "that is CHMI's own stated validity judgement. The element-specific letter codes are "
          "NOT used to exclude values -- checked empirically below: for every (letter-flag, "
          "element) combination, cross-tabulating against QUALITY shows CHMI itself still rates "
          "the large majority of these flagged readings QUALITY=0 (Good) or 3 (Estimated), i.e. "
          "it does not treat the condition remark as invalidating the value, so neither do we.")
    for el in ELEMENTS_CANDIDATE:
        xt = flag_quality_crosstab.get(el)
        if xt is not None and len(xt):
            print(f"  {el} FLAG x QUALITY counts:\n{xt.to_string()}")

    print("\nTime convention: NOT explicitly stated by any metadata field or file (meta1-4 "
          "contain no column documenting a calendar-day shift for overnight minima); the "
          "statements below are inferred only from the TIMEFUNC reading-time column, and the "
          "stamped date is used as-is, with NO shift applied in the parser:")
    print("  TMI    -> TIMEFUNC=20:00 (one evening reading per date): classic synoptic "
          "convention is that this is the minimum of the 24h period ending at that evening "
          "reading, stamped on the day of the reading itself. Used as stamped.")
    print("  TMInoc -> TIMEFUNC=06:00 ('noc'=night): consistent with an overnight minimum "
          "read off the following morning's 06:00 reading. Used as stamped (no back-shift to "
          "the previous calendar day, since no field instructs one).")
    print("  TPM    -> TIMEFUNC=06:00: same reading-time pattern as TMInoc. Used as stamped.")
    print("  T      -> only the TIMEFUNC=AVG row is kept per date (pre-computed daily mean); "
          "the individual 06:00/13:00/20:00 readings present in the same file are dropped.")

    print(f"\nFiles with >=1 valid 2019-2024 row, per element (of files matching the pattern):")
    for el in ELEMENTS_CANDIDATE:
        print(f"  {el}: {n_files_with_data[el]} / {n_files_total[el]}")

    long_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["WSI", "date", "element", "value", "flag", "quality"])
    long_df["element"] = long_df["element"].astype("category")
    long_df["WSI"] = long_df["WSI"].astype("category")
    long_df = long_df.sort_values(["element", "WSI", "date"]).reset_index(drop=True)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    long_df.to_parquet(DAILY_PARQUET, index=False)
    print(f"\nSaved {DAILY_PARQUET} : {len(long_df):,} rows, "
          f"elements={sorted(long_df['element'].unique().tolist())}")

    return long_df, n_files_with_data


# --------------------------------------------------------------------------
# Step 3: frost window diagnostics + GDD, then STOP
# --------------------------------------------------------------------------
def window_dates(year, start_md, end_md):
    start = pd.Timestamp(year, *start_md)
    end = pd.Timestamp(year, *end_md)
    return pd.date_range(start, end, freq="D")


def qualifying_stations(long_df, element, year, start_md, end_md, threshold=COMPLETENESS_THRESHOLD):
    """WSI set with >=threshold fraction of days having a valid (already
    quality-filtered) value for `element` within [start_md, end_md] of
    `year`. Returns (set_of_wsi_str, n_days_in_window)."""
    days = window_dates(year, start_md, end_md)
    n_days = len(days)
    sub = long_df[(long_df["element"] == element) & (long_df["date"].isin(days))]
    counts = sub.groupby("WSI")["date"].nunique()
    qualifying = set(counts[counts >= threshold * n_days].index.astype(str))
    return qualifying, n_days


def step3_frost_window_diagnostics(long_df: pd.DataFrame, diag_elements):
    hr("STEP 3 - frost window diagnostics (April 1 - May 15)")

    rows = []
    for year in YEARS:
        days = window_dates(year, WINDOW_START_MD, WINDOW_END_MD)
        for el in diag_elements:
            sub = long_df[(long_df["element"] == el) & (long_df["date"].isin(days))]
            g = sub.groupby("date")["value"]
            day_stats = g.agg(
                n_stations="count",
                median="median",
                p10=lambda s: np.percentile(s, 10),
            )
            share_lt0 = g.apply(lambda s: (s < 0).mean())
            share_ltm2 = g.apply(lambda s: (s < -2).mean())
            day_stats["share_lt0"] = share_lt0
            day_stats["share_lt_m2"] = share_ltm2
            day_stats = day_stats.reindex(days)
            day_stats["year"] = year
            day_stats["element"] = el
            day_stats.index.name = "date"
            rows.append(day_stats.reset_index())

    diag_df = pd.concat(rows, ignore_index=True)
    diag_df = diag_df[["date", "year", "element", "n_stations", "median", "p10",
                        "share_lt0", "share_lt_m2"]]
    diag_df.to_csv(FROST_DIAG_CSV, index=False)
    print(f"Saved {FROST_DIAG_CSV} : {len(diag_df)} rows "
          f"({len(YEARS)} years x {(pd.Timestamp(YEARS[0],*WINDOW_END_MD)-pd.Timestamp(YEARS[0],*WINDOW_START_MD)).days+1} days x {len(diag_elements)} elements)")

    # per-year, per-element: n stations with >=90% complete data in the window
    n_window_days = len(window_dates(YEARS[0], WINDOW_START_MD, WINDOW_END_MD))
    complete_rows = []
    for year in YEARS:
        days = window_dates(year, WINDOW_START_MD, WINDOW_END_MD)
        for el in diag_elements:
            sub = long_df[(long_df["element"] == el) & (long_df["date"].isin(days))]
            counts = sub.groupby("WSI")["date"].nunique()
            n_complete = int((counts >= COMPLETENESS_THRESHOLD * n_window_days).sum())
            complete_rows.append(dict(year=year, element=el, n_stations_total=int((counts > 0).sum()),
                                       n_stations_90pct_complete=n_complete))
    complete_df = pd.DataFrame(complete_rows)

    print(f"\nPer-year / per-element stations with >={COMPLETENESS_THRESHOLD:.0%} complete "
          f"data in the {n_window_days}-day window:")
    print(complete_df.to_string(index=False))

    return diag_df, complete_df


def step3_gdd(long_df: pd.DataFrame):
    hr("STEP 3 - phenology: growing degree days (GDD), Jan 1 - Apr 16")

    t_df = long_df[long_df["element"] == "T"]
    gdd_rows = []
    for year in YEARS:
        days = window_dates(year, GDD_START_MD, GDD_END_MD_STEP3)
        n_days = len(days)
        sub = t_df[t_df["date"].isin(days)].copy()
        sub["gdd_term"] = (sub["value"] - GDD_BASE_T).clip(lower=0)
        g = sub.groupby("WSI")
        gdd = g["gdd_term"].sum()
        n_valid = g["date"].nunique()
        complete = n_valid >= COMPLETENESS_THRESHOLD * n_days
        gdd_station = pd.DataFrame({"gdd": gdd, "n_valid_days": n_valid, "complete": complete})
        gdd_station = gdd_station[gdd_station["complete"]]
        if len(gdd_station):
            q1, med, q3 = np.percentile(gdd_station["gdd"], [25, 50, 75])
        else:
            q1 = med = q3 = np.nan
        gdd_rows.append(dict(
            year=year, n_days_in_gdd_window=n_days,
            n_stations_90pct_complete=len(gdd_station),
            gdd_median=med, gdd_q25=q1, gdd_q75=q3, gdd_iqr=q3 - q1,
        ))

    gdd_df = pd.DataFrame(gdd_rows)
    gdd_df.to_csv(GDD_CSV, index=False)
    print(f"Saved {GDD_CSV}")
    print(gdd_df.to_string(index=False))
    return gdd_df


# --------------------------------------------------------------------------
# Step 3 report
# --------------------------------------------------------------------------
def step3_report(diag_df, complete_df, gdd_df, counts_df, use_tpm, elements_used, n_files_with_data):
    hr("STEP 3 REPORT (GATE - waiting for confirmation before Step 4)")

    print("\n-- Element descriptions & TPM decision --")
    print(f"Elements used for the frost window: {[e for e in elements_used if e != 'T']}")
    print(f"TPM used: {use_tpm}")

    print("\n-- Per-element station counts: files / within Czechia bbox / with any "
          f"data in {YEAR_MIN}-{YEAR_MAX} (Step 1) --")
    counts_df = counts_df.copy()
    counts_df["n_with_any_2019_2024_data"] = counts_df["element"].map(n_files_with_data)
    print(counts_df.to_string(index=False))

    print("\n-- Full daily table for 2024, all minimum elements (Apr 1 - May 15) --")
    diag_2024 = diag_df[diag_df["year"] == 2024].sort_values(["element", "date"])
    with pd.option_context("display.max_rows", None, "display.width", 160):
        print(diag_2024.to_string(index=False))

    print("\n-- Per-year, per-element station counts with >=90% window completeness --")
    print(complete_df.to_string(index=False))

    print("\n-- GDD summary per year (Jan 1 - Apr 16, stations with >=90% complete T) --")
    print(gdd_df.to_string(index=False))

    print(f"\nFull outputs written to:\n"
          f"  {DAILY_PARQUET}\n  {FROST_DIAG_CSV}\n  {GDD_CSV}\n  {RUN_LOG}")
    print("\n*** GATE: Step 3 complete. STOPPING here as instructed. "
          "Re-run this script with --step4 after the frost window (April 1 - May 15) "
          "is confirmed. ***")


# ==========================================================================
# STEP 4 - interpolation to LPIS parcels (only runs with --step4)
# ==========================================================================
def step4_quality3_window_counts(long_df, elements, windows):
    """windows: list of (label, years, start_md, end_md). Logs, per element
    and year, how many of the (already quality-2/4-excluded) values used in
    that window carry QUALITY=3 (Estimated)."""
    hr("STEP 4 - QUALITY=3 (Estimated) value counts inside the frost window(s)")
    rows = []
    for label, years, start_md, end_md in windows:
        for year in years:
            days = window_dates(year, start_md, end_md)
            for el in elements:
                sub = long_df[(long_df["element"] == el) & (long_df["date"].isin(days))]
                n_q3 = int((sub["quality"] == 3).sum())
                n_total = int(len(sub))
                rows.append(dict(window=label, year=year, element=el,
                                  n_quality3=n_q3, n_total_values=n_total,
                                  pct_quality3=round(100 * n_q3 / n_total, 2) if n_total else np.nan))
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    return df


def load_parcels():
    import geopandas as gpd
    gdf = gpd.read_file(LPIS_PATH)
    print(f"Loaded {LPIS_PATH}: {len(gdf)} parcels, CRS={gdf.crs}")
    if gdf.crs is None or gdf.crs.to_epsg() != 5514:
        print(f"  Reprojecting parcels from {gdf.crs} to EPSG:5514")
        gdf = gdf.to_crs(5514)
    centroids = gdf.geometry.centroid
    parcels = gpd.GeoDataFrame(
        {"ID_DPB": gdf["ID_DPB"].values, "VYSKA": gdf["VYSKA"].values,
         "KULTURANAZ": gdf["KULTURANAZ"].values},
        geometry=centroids, crs=5514,
    )
    return parcels


def station_coords_5514(station_info: pd.DataFrame):
    import geopandas as gpd
    from shapely.geometry import Point
    pts = [Point(lon, lat) for lon, lat in zip(station_info["lon"], station_info["lat"])]
    gdf = gpd.GeoDataFrame(station_info.copy(), geometry=pts, crs=4326).to_crs(5514)
    gdf["x"] = gdf.geometry.x
    gdf["y"] = gdf.geometry.y
    return gdf


def fit_elevation_regression(elev: np.ndarray, value: np.ndarray):
    """OLS value ~ a + b*elev. Returns (a, b, hat_diag, fitted)."""
    n = len(elev)
    X = np.column_stack([np.ones(n), elev])
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ X.T @ value
    fitted = X @ beta
    H = X @ XtX_inv @ X.T
    hat_diag = np.clip(np.diag(H), 0, 0.999999)
    return beta, hat_diag, fitted


def idw_predict(tree, source_xy, source_val, target_xy, k, power, exclude_self=False):
    """Inverse-distance-weighted prediction at target_xy from source points.
    exclude_self=True is used for leave-one-out CV where target points ARE
    part of the source tree (their own zero-distance match is dropped)."""
    kq = k + 1 if exclude_self else k
    kq = min(kq, len(source_val))
    dist, idx = tree.query(target_xy, k=kq)
    if kq == 1:
        dist = dist[:, None]
        idx = idx[:, None]
    if exclude_self:
        # drop the (self) column with distance == 0 for each row, if present
        out_d, out_i = [], []
        for d_row, i_row in zip(dist, idx):
            mask = d_row > 1e-9
            if mask.sum() < len(d_row):
                d_row, i_row = d_row[mask], i_row[mask]
            out_d.append(d_row[:k])
            out_i.append(i_row[:k])
        dist = np.array(out_d)
        idx = np.array(out_i)
    dist = np.where(dist < 1e-9, 1e-9, dist)
    w = 1.0 / (dist ** power)
    w /= w.sum(axis=1, keepdims=True)
    vals = source_val[idx]
    return (w * vals).sum(axis=1)


def strict_loso_predict(tree, xy, elev, val, k, power):
    """v2-F9a strict leave-one-station-out prediction at every station i:
    the elevation regression is refitted without i, the residuals of the
    OTHER stations are taken from that refit, and their IDW (k nearest other
    stations, power `power`) is added to the refit's prediction at i. Neither
    step uses station i's own value. (v1 used exact LOO for the regression but
    IDW of full-fit residuals.)"""
    n = len(val)
    # LOO OLS coefficients from sums without station i
    s1, sx, sy = n - 1.0, elev.sum() - elev, val.sum() - val
    sxx, sxy = (elev ** 2).sum() - elev ** 2, (elev * val).sum() - elev * val
    det = s1 * sxx - sx ** 2
    b = np.where(np.abs(det) > 1e-12, (s1 * sxy - sx * sy) / np.where(det == 0, 1, det), 0.0)
    a = (sy - b * sx) / s1
    reg_pred = a + b * elev
    # neighbours excluding the station itself (same rule as idw_predict exclude_self)
    kq = min(k + 1, n)
    dist, idx = tree.query(xy, k=kq)
    if kq == 1:
        dist, idx = dist[:, None], idx[:, None]
    out = np.empty(n)
    for i in range(n):
        keep = (dist[i] > 1e-9) & (idx[i] != i)
        d_i, j = dist[i][keep][:k], idx[i][keep][:k]
        d_i = np.where(d_i < 1e-9, 1e-9, d_i)
        w = 1.0 / d_i ** power
        r_j = val[j] - (a[i] + b[i] * elev[j])        # residuals of the refit without i
        out[i] = reg_pred[i] + (w * r_j).sum() / w.sum()
    return out


def interpolate_field(day_df: pd.DataFrame, station_xy: pd.DataFrame, parcels_xy: np.ndarray,
                       parcels_elev: np.ndarray, min_stations=5):
    """day_df: columns WSI, value, elevation, x, y for stations with a valid
    value on this day/year for this element. Returns (parcel_pred, cv_info)."""
    from scipy.spatial import cKDTree

    n = len(day_df)
    if n < min_stations:
        return None, dict(n_stations=n, rmse=np.nan, bias=np.nan)

    elev = day_df["elevation"].to_numpy(float)
    val = day_df["value"].to_numpy(float)
    xy = day_df[["x", "y"]].to_numpy(float)

    beta, hat_diag, fitted = fit_elevation_regression(elev, val)
    resid = val - fitted

    tree = cKDTree(xy)

    # ---- parcel prediction -------------------------------------------------
    parcel_reg = beta[0] + beta[1] * parcels_elev
    parcel_resid = idw_predict(tree, xy, resid, parcels_xy, N_NEIGHBORS_IDW, IDW_POWER,
                                exclude_self=False)
    parcel_pred = parcel_reg + parcel_resid

    # ---- strict leave-one-station-out CV (v2-F9a) ---------------------------
    loo_pred = strict_loso_predict(tree, xy, elev, val, N_NEIGHBORS_IDW, IDW_POWER)
    loo_err = loo_pred - val
    cv_info = dict(n_stations=n, rmse=float(np.sqrt(np.mean(loo_err ** 2))),
                   bias=float(np.mean(loo_err)), loo_err=loo_err)
    return parcel_pred, cv_info


def step4_interpolate(long_df, station_info, step4_elements, use_tpm):
    hr("STEP 4 - interpolation to LPIS parcels & frost dose")
    print(f"Dose elements (confirmed): {step4_elements} (TMInoc dropped from Step 4; "
          f"kept in the parquet only).")
    print(f"Primary window: {WINDOW_START_MD[0]:02d}-{WINDOW_START_MD[1]:02d} .. "
          f"{WINDOW_END_MD[0]:02d}-{WINDOW_END_MD[1]:02d}, every year {YEAR_MIN}-{YEAR_MAX}.")
    print(f"Event window ('{EVENT_SUFFIX}' columns): {EVENT_WINDOW_START_MD[0]:02d}-"
          f"{EVENT_WINDOW_START_MD[1]:02d} .. {EVENT_WINDOW_END_MD[0]:02d}-"
          f"{EVENT_WINDOW_END_MD[1]:02d}, {EVENT_YEAR} only.")
    print(f"GDD field window: {GDD_START_MD[0]:02d}-{GDD_START_MD[1]:02d} .. "
          f"{GDD_END_MD_STEP4[0]:02d}-{GDD_END_MD_STEP4[1]:02d}, every year "
          f"(fixed; the Step 3 diagnostic uses the same end date, v2-F9b).")
    print(f"Station rule: only stations with >={COMPLETENESS_THRESHOLD:.0%} complete data "
          f"in the respective window, for that element and year, are used.")

    # --- QUALITY=3 ("Estimated") counts inside the window(s), as requested --
    event_label = (f"event({EVENT_WINDOW_START_MD[0]:02d}-{EVENT_WINDOW_START_MD[1]:02d}.."
                   f"{EVENT_WINDOW_END_MD[0]:02d}-{EVENT_WINDOW_END_MD[1]:02d})")
    primary_label = (f"primary({WINDOW_START_MD[0]:02d}-{WINDOW_START_MD[1]:02d}.."
                     f"{WINDOW_END_MD[0]:02d}-{WINDOW_END_MD[1]:02d})")
    q3_df = step4_quality3_window_counts(
        long_df, step4_elements,
        [(primary_label, YEARS, WINDOW_START_MD, WINDOW_END_MD),
         (event_label, [EVENT_YEAR], EVENT_WINDOW_START_MD, EVENT_WINDOW_END_MD)],
    )

    parcels = load_parcels()
    parcels_xy = np.column_stack([parcels.geometry.x.to_numpy(), parcels.geometry.y.to_numpy()])
    parcels_elev = parcels["VYSKA"].to_numpy(float)

    stn = station_coords_5514(station_info)

    # --- nearest-station distance per parcel (using all stations with any
    # 2019-2024 data for the Step 4 dose elements) --------------------------
    from scipy.spatial import cKDTree
    used_wsi = sorted(long_df.loc[long_df["element"].isin(step4_elements), "WSI"].astype(str).unique())
    stn_used = stn.loc[stn.index.isin(used_wsi)]
    tree_all = cKDTree(stn_used[["x", "y"]].to_numpy(float))
    nearest_dist, _ = tree_all.query(parcels_xy, k=1)
    nearest_km = nearest_dist / 1000.0

    dose_records = {p: {} for p in parcels["ID_DPB"].tolist()}
    parcel_index = {p: i for i, p in enumerate(parcels["ID_DPB"].tolist())}
    cv_rows = []

    # =========== daily fields: TMI, TPM x {primary window, event window} ===
    window_specs = [
        ("", YEARS, WINDOW_START_MD, WINDOW_END_MD, "primary"),
        (EVENT_SUFFIX, [EVENT_YEAR], EVENT_WINDOW_START_MD, EVENT_WINDOW_END_MD, "event"),
    ]
    hr("STEP 4 - daily fields (min / fdd / n_below_m2)")
    for suffix, years_list, start_md, end_md, label in window_specs:
        for el in step4_elements:
            el_df_full = long_df[long_df["element"] == el]
            for year in years_list:
                days = window_dates(year, start_md, end_md)
                n_days = len(days)

                qualifying, _ = qualifying_stations(long_df, el, year, start_md, end_md)
                el_df = el_df_full[el_df_full["WSI"].astype(str).isin(qualifying)]

                daily_vals = np.full((len(parcels), n_days), np.nan)
                n_days_used = 0
                year_cv = []
                for di, day in enumerate(days):
                    day_slice = el_df[el_df["date"] == day]
                    if day_slice.empty:
                        continue
                    day_join = day_slice.merge(stn[["elevation", "x", "y"]], left_on="WSI", right_index=True)
                    pred, cv_info = interpolate_field(day_join, stn, parcels_xy, parcels_elev)
                    if pred is None:
                        continue
                    daily_vals[:, di] = pred
                    n_days_used += 1
                    year_cv.append(cv_info)

                if year_cv:
                    # Pool the raw per-station LOO errors across all days of
                    # the window (rather than averaging per-day RMSE/bias)
                    # so the reported metric is the correctly-weighted
                    # RMSE/bias over all (day, station) observations.
                    pooled_err = np.concatenate([c["loo_err"] for c in year_cv])
                    rmse = float(np.sqrt(np.mean(pooled_err ** 2)))
                    bias = float(np.mean(pooled_err))
                    n_stations_med = float(np.median([c["n_stations"] for c in year_cv]))
                else:
                    rmse = bias = np.nan
                    n_stations_med = 0

                field_name = f"{el.lower()}{suffix}"
                cv_rows.append(dict(field=field_name, element=el, window=label, year=year,
                                     n_qualifying_stations=len(qualifying),
                                     n_days_used=n_days_used, n_days_total=n_days,
                                     median_n_stations_per_day=n_stations_med,
                                     rmse=rmse, mean_bias=bias))

                prefix = el.lower()
                dmin = np.nanmin(daily_vals, axis=1) if n_days_used else np.full(len(parcels), np.nan)
                fdd = np.nansum(np.clip(-daily_vals, 0, None), axis=1)
                n_below_m2 = np.nansum(daily_vals < -2, axis=1)
                for pid, i in parcel_index.items():
                    rec = dose_records[pid].setdefault(year, {})
                    rec[f"{prefix}_min{suffix}"] = dmin[i]
                    rec[f"{prefix}_fdd{suffix}"] = fdd[i]
                    rec[f"{prefix}_n_below_m2{suffix}"] = int(n_below_m2[i])
                print(f"  [{label}] {el} {year}: {len(qualifying)} qualifying stations "
                      f"(>={COMPLETENESS_THRESHOLD:.0%} complete), interpolated "
                      f"{n_days_used}/{n_days} days, CV rmse={rmse:.3f} bias={bias:.3f}")

    # =========== yearly field: GDD (fixed Jan 1 - Apr 16, every year) ======
    hr("STEP 4 - yearly field: GDD")
    t_df = long_df[long_df["element"] == "T"]
    for year in YEARS:
        days = window_dates(year, GDD_START_MD, GDD_END_MD_STEP4)
        n_days = len(days)
        qualifying, _ = qualifying_stations(long_df, "T", year, GDD_START_MD, GDD_END_MD_STEP4)
        sub = t_df[t_df["WSI"].astype(str).isin(qualifying) & t_df["date"].isin(days)].copy()
        sub["gdd_term"] = (sub["value"] - GDD_BASE_T).clip(lower=0)
        station_gdd = sub.groupby("WSI")["gdd_term"].sum()
        gdd_join = station_gdd.rename("value").reset_index().merge(
            stn[["elevation", "x", "y"]], left_on="WSI", right_index=True)
        pred, cv_info = interpolate_field(gdd_join, stn, parcels_xy, parcels_elev)
        cv_rows.append(dict(field="gdd", element="T", window="gdd", year=year,
                             n_qualifying_stations=len(qualifying),
                             n_days_used=n_days, n_days_total=n_days,
                             median_n_stations_per_day=cv_info["n_stations"],
                             rmse=cv_info["rmse"], mean_bias=cv_info["bias"]))
        if pred is not None:
            for pid, i in parcel_index.items():
                dose_records[pid].setdefault(year, {})["gdd"] = pred[i]
        print(f"  gdd {year}: {len(qualifying)} qualifying stations, "
              f"CV rmse={cv_info['rmse']:.3f} bias={cv_info['bias']:.3f}")

    # --- assemble the parcel/year output table ------------------------------
    kulturanaz_by_pid = dict(zip(parcels["ID_DPB"], parcels["KULTURANAZ"]))
    out_rows = []
    for pid, i in parcel_index.items():
        for year in YEARS:
            row = dict(ID_DPB=pid, year=year, nearest_station_km=float(nearest_km[i]),
                       KULTURANAZ=kulturanaz_by_pid[pid])
            row.update(dose_records[pid].get(year, {}))
            out_rows.append(row)
    dose_df_full = pd.DataFrame(out_rows)  # keeps KULTURANAZ, for reporting only

    # Fixed column order for the SAVED csv; also guarantees the "_ev" columns
    # exist (as all-NaN for non-event years) even though they are only ever
    # populated for EVENT_YEAR, per spec ("leave these columns empty for
    # other years"). KULTURANAZ is NOT part of the saved schema (per spec).
    expected_cols = ["ID_DPB", "year", "nearest_station_km"]
    for el in step4_elements:
        p = el.lower()
        expected_cols += [f"{p}_min", f"{p}_fdd", f"{p}_n_below_m2"]
    for el in step4_elements:
        p = el.lower()
        expected_cols += [f"{p}_min{EVENT_SUFFIX}", f"{p}_fdd{EVENT_SUFFIX}", f"{p}_n_below_m2{EVENT_SUFFIX}"]
    expected_cols += ["gdd"]
    dose_df = dose_df_full.reindex(columns=expected_cols)

    dose_df.to_csv(FROST_DOSE_CSV, index=False)
    print(f"\nSaved {FROST_DOSE_CSV}: {len(dose_df)} rows "
          f"({len(parcels)} parcels x {len(YEARS)} years), columns={dose_df.columns.tolist()}")

    cv_df = pd.DataFrame(cv_rows)
    cv_df.to_csv(INTERP_CV_CSV, index=False)
    print(f"Saved {INTERP_CV_CSV}")
    print(cv_df.to_string(index=False))

    return dose_df_full, cv_df, q3_df


def step4_report(dose_df_full: pd.DataFrame, cv_df: pd.DataFrame):
    hr("STEP 4 REPORT")

    print("\n-- CV RMSE and mean bias per field (element/window) and year --")
    cv_show = cv_df[["field", "element", "window", "year", "n_qualifying_stations",
                      "n_days_used", "n_days_total", "median_n_stations_per_day",
                      "rmse", "mean_bias"]].sort_values(["field", "year"])
    print(cv_show.to_string(index=False))

    dist_fields = [c for c in ["tmi_fdd", "tpm_fdd", "gdd"] if c in dose_df_full.columns]

    def dist_row(s):
        s = s.dropna()
        if len(s) == 0:
            return dict(n=0, median=np.nan, p10=np.nan, p90=np.nan)
        return dict(n=len(s), median=float(np.median(s)),
                    p10=float(np.percentile(s, 10)), p90=float(np.percentile(s, 90)))

    print(f"\n-- Distribution (median / P10 / P90) of {dist_fields} per year, across all parcels --")
    rows = []
    for year in sorted(dose_df_full["year"].unique()):
        sub = dose_df_full[dose_df_full["year"] == year]
        for f in dist_fields:
            rows.append(dict(year=year, field=f, **dist_row(sub[f])))
    print(pd.DataFrame(rows).to_string(index=False))

    print(f"\n-- Distribution (median / P10 / P90) of {dist_fields} per KULTURANAZ, "
          "pooled across all years --")
    rows = []
    for kult in sorted(dose_df_full["KULTURANAZ"].dropna().unique()):
        sub = dose_df_full[dose_df_full["KULTURANAZ"] == kult]
        for f in dist_fields:
            rows.append(dict(KULTURANAZ=kult, field=f, **dist_row(sub[f])))
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n-- Distribution of nearest_station_km (one value per parcel; static across years) --")
    nn = dose_df_full.drop_duplicates("ID_DPB")["nearest_station_km"]
    print(f"  n_parcels={len(nn)}  median={nn.median():.3f} km  "
          f"P10={np.percentile(nn, 10):.3f} km  P90={np.percentile(nn, 90):.3f} km  "
          f"min={nn.min():.3f} km  max={nn.max():.3f} km")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    global WINDOW_START_MD, WINDOW_END_MD

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--step4", action="store_true",
                     help="Run Step 4 (parcel interpolation). Only use after "
                          "confirming the Step 3 frost-window report.")
    ap.add_argument("--window-start", default="04-01", metavar="MM-DD",
                     help="Frost window start date (default 04-01 = April 1, as specified). "
                          "Only change this after discussing it in the Step 3 gate.")
    ap.add_argument("--window-end", default="05-15", metavar="MM-DD",
                     help="Frost window end date (default 05-15 = May 15, as specified).")
    args = ap.parse_args()

    def parse_md(s, name):
        m, d = s.split("-")
        return (int(m), int(d))

    WINDOW_START_MD = parse_md(args.window_start, "window-start")
    WINDOW_END_MD = parse_md(args.window_end, "window-end")

    log_f = setup_logging()
    try:
        if (WINDOW_START_MD, WINDOW_END_MD) != ((4, 1), (5, 15)):
            print(f"NOTE: frost window overridden via CLI to "
                  f"{WINDOW_START_MD[0]:02d}-{WINDOW_START_MD[1]:02d} .. "
                  f"{WINDOW_END_MD[0]:02d}-{WINDOW_END_MD[1]:02d} (default is 04-01 .. 05-15).")
        metas = step0_raw_metadata_dump()
        meta1, meta2 = metas["meta1"], metas["meta2"]

        hr("Coordinate column identification (GEOGR1 vs GEOGR2)")
        lat_col, lon_col = identify_lat_lon_columns(meta1)

        file_index = {el: list_element_files(el) for el in ELEMENTS_CANDIDATE}
        all_file_wsi = {w for files in file_index.values() for w, _ in files}

        hr("Resolving station position/elevation valid during 2019-2024")
        station_info = resolve_station_positions(meta1, lat_col, lon_col, restrict_wsi=all_file_wsi)
        in_cz = flag_czechia_bbox(station_info)
        print(f"Stations with resolved position inside the Czechia bbox: "
              f"{int(in_cz.sum())} / {len(station_info)}")

        elements_used, use_tpm, file_index, counts_df = step1_element_inventory(
            meta2, station_info, in_cz, file_index)
        diag_elements = [e for e in ["TMI", "TMInoc", "TPM"] if e in elements_used]

        peek_one_file_per_element(file_index)
        long_df, n_files_with_data = step2_parse_all(elements_used, file_index)

        diag_df, complete_df = step3_frost_window_diagnostics(long_df, diag_elements)
        gdd_df = step3_gdd(long_df)

        step3_report(diag_df, complete_df, gdd_df, counts_df, use_tpm, elements_used, n_files_with_data)

        if not args.step4:
            return

        dose_df_full, cv_df, q3_df = step4_interpolate(long_df, station_info, STEP4_ELEMENTS, use_tpm)
        step4_report(dose_df_full, cv_df)
        hr("STEP 4 complete")

    finally:
        sys.stdout = sys.__stdout__
        sys.stderr = sys.__stderr__
        log_f.close()


if __name__ == "__main__":
    main()
