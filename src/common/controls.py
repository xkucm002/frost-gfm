"""
common/controls.py

Shared helpers for the "controls" analyses (src/13_controls_ci.py and
src/tessera/t05_controls_ci.py):

  - Part 0  : LPIS PLATNYOD/KULTURAOD parsing + stability groups
              (``get_shp_path_local``, ``derive_stability_groups``,
              ``compute_lpis_dates``).
  - Part 3  : a generic stratification-level selector and positive-control
              pool builder for the A1 positive control
              (``make_stratum_codes``, ``select_stratification_level``,
              ``build_a1_pool``).
  - B15     : a constructed z-version-from-pseudo-years helper, used for
              Sentinel-2 scores that have no native z-version
              (``zscore_from_pseudo``).

Built entirely on top of ``src/common/agg_eval.py`` (two-stage bootstrap)
and, transitively, ``src/common/embed_eval.py``. Neither is modified or
duplicated here beyond importing what is needed. This module itself is
side-effect-free to import (no file I/O, no log, at module level) -- every
function takes an explicit ``log`` callable (default ``print``) and is only
ever called from inside a caller's own ``main()``.
"""
from __future__ import annotations

import ast
import os
import sys
import warnings
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import pandas as pd
import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # src/ on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for config.py
from common import agg_eval, population  # noqa: E402
from common import embed_eval  # noqa: E402  (v2-F10 constants)
from config import LPIS_SHP  # noqa: E402

__all__ = [
    "STABLE_CUTOFF", "get_shp_path_local", "derive_stability_groups",
    "compute_lpis_dates", "load_lpis_dates_csv", "make_stratum_codes",
    "select_stratification_level", "build_a1_pool", "zscore_from_pseudo",
    "auc_row", "stability_split_one_set", "build_pmean_v0_wide",
    "a1_overall_and_by_class", "a1_event_time_profile",
    "a1_score_fn_parcel_mean", "a1_score_fn_pixel", "a1_cluster_auc",
    "F10_NOISE_RATES", "f10_evaluate",
]

# Identical to src/01_lpis_national_to_ee.py's STABLE_CUTOFF.
STABLE_CUTOFF = pd.Timestamp("2019-01-01")


# =============================================================================
# Part 0a - SHP_PATH_LOCAL, read from 01's source text (01 is never imported:
# it has side effects -- GEE init, local shapefile copy -- at call time, and
# the task spec explicitly says not to import it).
# =============================================================================
def get_shp_path_local(log=print) -> Path:
    """Return ``SHP_PATH_LOCAL`` exactly as defined in
    ``src/01_lpis_national_to_ee.py``, WITHOUT importing that module.

    Parses 01's source with ``ast``, locates the
    ``SHP_PATH_LOCAL = ...`` assignment, and
    evaluates just that one expression in a minimal namespace with ``os``
    and ``PROJECT_ROOT`` / ``LPIS_SHP`` (config.py) bound as 01 binds them (``PROJECT_ROOT
    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))``, i.e.
    the repo root two levels above 01's own file). If 01's path
    construction ever changes, this follows it automatically; nothing here
    is a hardcoded guess at the string value.
    """
    script_01 = Path(__file__).resolve().parents[1] / "01_lpis_national_to_ee.py"
    if not script_01.exists():
        raise FileNotFoundError(f"Expected to find {script_01} (not imported, read as text).")
    src = script_01.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(script_01))

    project_root = str(script_01.resolve().parents[1])
    namespace = {"os": os, "PROJECT_ROOT": project_root, "LPIS_SHP": LPIS_SHP}

    value_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "SHP_PATH_LOCAL":
                    value_node = node.value
    if value_node is None:
        raise RuntimeError(f"Could not find a 'SHP_PATH_LOCAL = ...' assignment in {script_01}.")

    code = compile(ast.Expression(value_node), filename=str(script_01), mode="eval")
    path_str = eval(code, namespace)  # noqa: S307 -- trusted local repo file, not external input
    log(f"  SHP_PATH_LOCAL read from {script_01.name}'s source text (not imported): {path_str}")
    return Path(path_str)


# =============================================================================
# Part 0b - stability groups from already-parsed PLATNYOD/KULTURAOD
# =============================================================================
def derive_stability_groups(df: pd.DataFrame) -> pd.DataFrame:
    """Part 0 step 3: culture_change / change_year / edit_only / stable_full.

    `df` must have columns ID_DPB, PLATNYOD, KULTURAOD (already parsed to
    datetime, NaT allowed). Cutoff = STABLE_CUTOFF (2019-01-01), exactly as
    in the task spec:
      culture_change = KULTURAOD > cutoff; change_year = year(KULTURAOD)
      edit_only       = KULTURAOD <= cutoff and PLATNYOD > cutoff
      stable_full     = KULTURAOD <= cutoff and PLATNYOD <= cutoff

    NaT compares False to anything in pandas, so a row with a NaT in
    either date simply fails to satisfy whichever condition needs that
    date -- it is never an error, just possibly "in none of the three
    groups" (the caller logs this explicitly).

    v2-F7: two stability definitions exist and are deliberately NOT merged:
      - stable_full here (PLATNYOD and KULTURAOD <= 2019-01-01) defines the
        A1 negatives; it equals 01's `stability_flag` rule
        (01_lpis_national_to_ee.py add_stability_diagnostics) that 04 maps to
        `stable`;
      - culture_change (KULTURAOD > 2019-01-01 only) defines the A1 positives
        and the A2 exclusion subset `excl_culture_change` (draft claim C33).
    A parcel with only PLATNYOD > cutoff (edit_only) is neither stable_full
    nor culture_change.

    `change_year` is restricted to the documented 2019-2024 range: a
    culture_change row whose KULTURAOD year falls outside [2019, 2024]
    keeps culture_change=True (it genuinely changed after the cutoff) but
    gets change_year=NaN and change_year_out_of_range=True, so it can
    never silently be used as a positive-control "year" later.
    """
    platnyod, kulturaod = df["PLATNYOD"], df["KULTURAOD"]
    culture_change = (kulturaod > STABLE_CUTOFF).to_numpy()
    edit_only = ((kulturaod <= STABLE_CUTOFF) & (platnyod > STABLE_CUTOFF)).to_numpy()
    stable_full = ((kulturaod <= STABLE_CUTOFF) & (platnyod <= STABLE_CUTOFF)).to_numpy()

    change_year = kulturaod.dt.year.astype("Float64")
    change_year = change_year.where(pd.Series(culture_change, index=df.index))
    in_range = change_year.between(2019, 2024)
    out_of_range = pd.Series(culture_change, index=df.index) & ~in_range.fillna(False)
    change_year = change_year.where(~out_of_range)

    return pd.DataFrame({
        "ID_DPB": df["ID_DPB"].to_numpy(),
        "culture_change": culture_change,
        "change_year": change_year.to_numpy(),
        "edit_only": edit_only,
        "stable_full": stable_full,
        "change_year_out_of_range": out_of_range.to_numpy(),
    })


def compute_lpis_dates(
    gpkg_path: Path, out_csv_path: Path, log=print,
) -> pd.DataFrame:
    """Part 0, steps 1-4 in full: read PLATNYOD/KULTURAOD from the ORIGINAL
    national LPIS shapefile (never from lpis_filtered_national.gpkg, which
    does not have them), parse exactly as 01 does, join onto the national
    parcel set, log NaT counts, save data/processed/lpis_dates.csv, derive
    the three stability groups + change_year, and log class x group and
    class x change_year counts.

    Returns a DataFrame with one row per national parcel: ID_DPB,
    KULTURANAZ, PLATNYOD, KULTURAOD, culture_change, change_year,
    edit_only, stable_full, change_year_out_of_range, OKRES_KOD.
    """
    shp_path = get_shp_path_local(log)
    if not shp_path.exists():
        raise FileNotFoundError(
            f"SHP_PATH_LOCAL resolved to {shp_path}, which does not exist on disk."
        )

    log(f"  Reading ID_DPB, PLATNYOD, KULTURAOD from {shp_path} "
        f"(read-only; ignore_geometry=True, no other columns) ...")
    attrs = gpd.read_file(shp_path, ignore_geometry=True,
                          columns=["ID_DPB", "PLATNYOD", "KULTURAOD"])
    log(f"  Read {len(attrs):,} rows from the national shapefile.")
    if not attrs["ID_DPB"].is_unique:
        raise AssertionError(
            f"{shp_path}: ID_DPB is not unique ({attrs['ID_DPB'].duplicated().sum()} dups)."
        )

    # Parse exactly as src/01_lpis_national_to_ee.py's add_stability_diagnostics() does.
    attrs["PLATNYOD"] = pd.to_datetime(attrs["PLATNYOD"], errors="coerce")
    attrs["KULTURAOD"] = pd.to_datetime(attrs["KULTURAOD"], errors="coerce")
    log("  Parsed PLATNYOD/KULTURAOD via pd.to_datetime(errors='coerce') "
        "(identical call to 01_lpis_national_to_ee.py's add_stability_diagnostics(), "
        "01 itself never imported).")

    gdf = gpd.read_file(gpkg_path, ignore_geometry=True)[["ID_DPB", "KULTURANAZ", "OKRES_KOD"]]
    log(f"  Loaded {len(gdf):,} parcels from {gpkg_path} "
        f"({gdf['KULTURANAZ'].nunique()} classes) -- the 18,718-parcel national set.")

    ids_gdf = set(gdf["ID_DPB"])
    ids_shp = set(attrs["ID_DPB"])
    n_not_in_shp = len(ids_gdf - ids_shp)
    log(f"  National-set ID_DPB entirely absent from the shapefile "
        f"(both dates become NaT via the left join below): {n_not_in_shp}")

    merged = gdf.merge(attrs, on="ID_DPB", how="left")
    if len(merged) != len(gdf):
        raise AssertionError(
            f"Join ID_DPB -> shapefile dates changed row count: "
            f"{len(gdf)} -> {len(merged)} (duplicate ID_DPB in the shapefile?)."
        )

    n_nat_platnyod = int(merged["PLATNYOD"].isna().sum())
    n_nat_kulturaod = int(merged["KULTURAOD"].isna().sum())
    log(f"  PLATNYOD NaT (parse failure OR absent from shapefile): "
        f"{n_nat_platnyod} / {len(merged)}")
    log(f"  KULTURAOD NaT (parse failure OR absent from shapefile): "
        f"{n_nat_kulturaod} / {len(merged)}")

    out = merged[["ID_DPB", "PLATNYOD", "KULTURAOD"]].copy()
    out_csv_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_csv_path, index=False)
    log(f"  Saved {out_csv_path} ({len(out):,} rows, columns: ID_DPB, PLATNYOD, KULTURAOD)")

    return attach_stability_groups(merged, log)


def log_stability_counts(full: pd.DataFrame, log=print) -> None:
    """Part 0 step 4: class x group counts and class x change_year counts."""
    log(f"\n  Group counts overall: culture_change={int(full['culture_change'].sum()):,}  "
        f"edit_only={int(full['edit_only'].sum()):,}  "
        f"stable_full={int(full['stable_full'].sum()):,}  "
        f"(out of {len(full):,} national parcels; groups are NOT mutually "
        f"exhaustive -- see 'none of the three' below)")

    for g in ("culture_change", "edit_only", "stable_full"):
        log(f"\n  {g} x KULTURANAZ:")
        log(pd.crosstab(full["KULTURANAZ"], full[g]).to_string())

    none_of_three = ~(full["culture_change"] | full["edit_only"] | full["stable_full"])
    log(f"\n  Rows in NONE of the three groups (NaT in >= 1 date so neither "
        f"inequality could be evaluated True): {int(none_of_three.sum())}")
    if none_of_three.any():
        log(pd.crosstab(full.loc[none_of_three, "KULTURANAZ"],
                         none_of_three[none_of_three]).to_string())

    n_oor = int(full["change_year_out_of_range"].sum())
    log(f"\n  culture_change rows with KULTURAOD year outside [2019, 2024] "
        f"(change_year forced to NaN, kept out of every A1 year bucket): {n_oor}")

    log("\n  Class x change_year counts (NaN = not a culture_change row, or "
        "out-of-range):")
    log(pd.crosstab(full["KULTURANAZ"], full["change_year"], dropna=False).to_string())


def attach_stability_groups(merged: pd.DataFrame, log=print) -> pd.DataFrame:
    """Derive culture_change / edit_only / stable_full / change_year on a
    frame that already has ID_DPB, KULTURANAZ, OKRES_KOD, PLATNYOD,
    KULTURAOD (parsed), then log Part 0 step-4 counts.
    """
    groups = derive_stability_groups(merged)
    full = merged.merge(groups.drop(columns=["ID_DPB"]), left_index=True, right_index=True)
    assert (full["ID_DPB"].to_numpy() == groups["ID_DPB"].to_numpy()).all()
    log_stability_counts(full, log)
    return full


def load_lpis_dates_csv(csv_path: Path, gpkg_path: Path, log=print) -> pd.DataFrame:
    """t05 path: read ``data/processed/lpis_dates.csv`` written by
    ``src/13_controls_ci.py`` (never rewrite it), re-parse both dates
    with the same ``pd.to_datetime(errors="coerce")`` call 01 uses,
    join onto the 18,718-parcel national set, derive the three stability
    groups, and log the same class x group / class x change_year counts.
    """
    if not csv_path.exists():
        raise FileNotFoundError(
            f"{csv_path} does not exist -- run src/13_controls_ci.py first "
            "(Part 0 writes this file)."
        )
    dates = pd.read_csv(csv_path)
    need = ["ID_DPB", "PLATNYOD", "KULTURAOD"]
    missing = [c for c in need if c not in dates.columns]
    if missing:
        raise ValueError(f"{csv_path}: missing columns {missing}.")
    if not dates["ID_DPB"].is_unique:
        raise AssertionError(
            f"{csv_path}: ID_DPB is not unique ({dates['ID_DPB'].duplicated().sum()} dups)."
        )

    dates["PLATNYOD"] = pd.to_datetime(dates["PLATNYOD"], errors="coerce")
    dates["KULTURAOD"] = pd.to_datetime(dates["KULTURAOD"], errors="coerce")
    log("  Re-parsed PLATNYOD/KULTURAOD via pd.to_datetime(errors='coerce') "
        "(identical call to 01_lpis_national_to_ee.py; CSV was written by "
        "13_controls_ci.py, not re-derived from the shapefile).")

    gdf = gpd.read_file(gpkg_path, ignore_geometry=True)[["ID_DPB", "KULTURANAZ", "OKRES_KOD"]]
    log(f"  Loaded {len(gdf):,} parcels from {gpkg_path} "
        f"({gdf['KULTURANAZ'].nunique()} classes) -- the 18,718-parcel national set.")

    ids_csv, ids_gpkg = set(dates["ID_DPB"]), set(gdf["ID_DPB"])
    if ids_csv != ids_gpkg:
        raise AssertionError(
            f"{csv_path} ID set != national gpkg: "
            f"{len(ids_csv - ids_gpkg)} only-in-csv, {len(ids_gpkg - ids_csv)} only-in-gpkg."
        )

    merged = gdf.merge(dates, on="ID_DPB", how="left")
    if len(merged) != len(gdf):
        raise AssertionError(
            f"Join ID_DPB -> lpis_dates.csv changed row count: {len(gdf)} -> {len(merged)}."
        )
    n_nat_platnyod = int(merged["PLATNYOD"].isna().sum())
    n_nat_kulturaod = int(merged["KULTURAOD"].isna().sum())
    log(f"  PLATNYOD NaT: {n_nat_platnyod} / {len(merged)}")
    log(f"  KULTURAOD NaT: {n_nat_kulturaod} / {len(merged)}")
    return attach_stability_groups(merged, log)


# =============================================================================
# Part 3 - generic stratification-level selector (reuses agg_eval's
# TwoStageDraws machinery unchanged: "district" is any hashable, so a
# composite (Y, OKRES_KOD, KULTURANAZ)-style stratum key works exactly the
# same way a real district code does).
# =============================================================================
def make_stratum_codes(df: pd.DataFrame, cols: list[str]) -> np.ndarray:
    """Dense int codes for the tuple of `cols` (any hashable dtype).

    `sort=True` makes the codes -- and therefore every per-stratum RNG seed
    agg_eval.make_two_stage_draws derives from them -- depend only on the
    set of distinct (cols) combinations present, never on input row order.
    """
    key = df[list(cols)].astype(str).agg("|".join, axis=1)
    codes, _ = pd.factorize(key, sort=True)
    return codes.astype(np.int64)


_LEVEL_NAMES = {
    ("Y", "OKRES_KOD", "KULTURANAZ"): "(Y, OKRES_KOD, KULTURANAZ)",
    ("Y", "KULTURANAZ"): "(Y, KULTURANAZ)",
    ("Y", "OKRES_KOD"): "(Y, OKRES_KOD)",
    ("Y",): "(Y)",
}


def select_stratification_level(
    df: pd.DataFrame, label_col: str, levels: list[tuple[str, ...]],
    min_per_class: int, min_eligible_strata: int, n_boot: int, seed: int,
    log=print,
) -> dict:
    """Try `levels` (finest first); use the first level with
    >= min_eligible_strata eligible strata (each needing
    >= min_per_class positives AND negatives -- agg_eval's own
    eligibility rule). v2-F2b: only the eligible strata are counted here;
    the bootstrap is ``agg_eval.cluster_two_stage_stratified_auc`` (see
    ``a1_cluster_auc``), so `draws` is None.

    If even the coarsest level does not reach the threshold, use it anyway
    (logged as a WARNING -- not a hard failure; the caller still gets a
    valid, just less-precise, two-stage bootstrap).

    Returns
    -------
    dict with keys: level_index, level_cols, level_name, stratum_codes,
    draws (an agg_eval.TwoStageDraws), n_eligible.
    """
    label = df[label_col].to_numpy()
    result = None
    for i, cols in enumerate(levels):
        cols = list(cols)
        codes = make_stratum_codes(df, cols)
        g = pd.DataFrame({"s": codes, "label": label}).groupby("s")["label"].agg(n1="sum", n="count")
        n_elig = int(((g["n1"] >= min_per_class) & ((g["n"] - g["n1"]) >= min_per_class)).sum())
        draws = None
        name = _LEVEL_NAMES.get(tuple(cols), str(cols))
        log(f"    level {i} {name}: {n_elig} eligible strata "
            f"(>= {min_per_class} positives AND negatives each)")
        result = dict(level_index=i, level_cols=cols, level_name=name,
                       stratum_codes=codes, draws=draws, n_eligible=n_elig)
        if n_elig >= min_eligible_strata:
            return result
    log(f"    WARNING: no stratification level reached >= {min_eligible_strata} "
        f"eligible strata; using the coarsest level tried "
        f"({result['level_name']}, {result['n_eligible']} eligible strata) anyway.")
    return result


# =============================================================================
# Part 3 - generic positive-control pool builder
# =============================================================================
def build_a1_pool(
    positives: pd.DataFrame, negatives: pd.DataFrame,
    year_col_positives: str, score_fn: Callable[[np.ndarray, int], np.ndarray],
    id_col: str = "ID_DPB", district_col: str = "OKRES_KOD", class_col: str = "KULTURANAZ",
) -> pd.DataFrame:
    """Build the pooled (positives + repeated negatives) DataFrame for one
    A1-style comparison.

    For every distinct year Y present in `positives[year_col_positives]`
    (NaN dropped), stacks:
      - the positives with that Y (label=1, score=score_fn(their ids, Y))
      - ALL of `negatives` (label=0, score=score_fn(their ids, Y))

    i.e. every negative parcel is reused once per distinct Y (consistent
    with strata=(Y, OKRES_KOD, KULTURANAZ): a given negative can appear in
    more than one Y-stratum, but strata keep it from ever being compared
    to a positive from a *different* Y). `score_fn(ids, year)` must return
    an array aligned to `ids`, NaN where the score is unavailable that
    year; such rows are kept (NaN score) -- the caller drops them and logs
    how many, so the drop count is never silently absorbed here.

    Returns a DataFrame with columns [id_col, "Y", district_col, class_col,
    "label", "score"], one row per (parcel, Y)-occurrence.
    """
    years = sorted(int(y) for y in positives[year_col_positives].dropna().unique())
    frames = []
    for y in years:
        pos_y = positives[positives[year_col_positives] == y]
        pos_ids = pos_y[id_col].to_numpy()
        frames.append(pd.DataFrame({
            id_col: pos_ids, "Y": y,
            district_col: pos_y[district_col].to_numpy(),
            class_col: pos_y[class_col].to_numpy(),
            "label": 1, "score": score_fn(pos_ids, y),
        }))
        neg_ids = negatives[id_col].to_numpy()
        frames.append(pd.DataFrame({
            id_col: neg_ids, "Y": y,
            district_col: negatives[district_col].to_numpy(),
            class_col: negatives[class_col].to_numpy(),
            "label": 0, "score": score_fn(neg_ids, y),
        }))
    if not frames:
        return pd.DataFrame(columns=[id_col, "Y", district_col, class_col, "label", "score"])
    return pd.concat(frames, ignore_index=True)


# =============================================================================
# B15 - constructed z-version-from-pseudo-years (Sentinel-2 scores, which
# have no native z-version the way AEF/TESSERA embeddings do).
# =============================================================================
def zscore_from_pseudo(
    event_vals: np.ndarray, pseudo_vals: np.ndarray, min_valid: int = 3,
) -> tuple[np.ndarray, int]:
    """z = (event - mean(pseudo, non-NaN)) / sd(pseudo, non-NaN, ddof=1),
    per row, requiring >= `min_valid` non-NaN pseudo columns; else z = NaN.

    Parameters
    ----------
    event_vals : (n,) array -- the real event-year RAW score (not yet
        sign-flipped to the damage direction).
    pseudo_vals : (n, k) array -- the k pseudo-year RAW scores (NaN
        allowed per cell).

    Returns
    -------
    z : (n,) array (RAW-score direction; caller applies the same fixed
        sign flip, damage_z = -z, used for the raw scores).
    n_insufficient : int -- rows with < min_valid non-NaN pseudo columns
        (z forced to NaN there; does not count rows additionally NaN'd
        because sd(pseudo) == 0 exactly among the valid ones).
    """
    event_vals = np.asarray(event_vals, dtype=np.float64)
    pseudo_vals = np.asarray(pseudo_vals, dtype=np.float64)
    n_valid = np.sum(~np.isnan(pseudo_vals), axis=1)
    insufficient = n_valid < min_valid
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        mean_b = np.nanmean(pseudo_vals, axis=1)
        sd_b = np.nanstd(pseudo_vals, axis=1, ddof=1)
    sd0 = sd_b == 0
    z = np.full(len(event_vals), np.nan)
    ok = (~insufficient) & (~sd0) & np.isfinite(sd_b)
    z[ok] = (event_vals[ok] - mean_b[ok]) / sd_b[ok]
    return z, int(insufficient.sum())


# =============================================================================
# Shared helper: one row of a MAIN_auc_two_stage.csv-style table from an
# agg_eval.stratified_auc_two_stage() result dict. Used identically by
# 13_controls_ci.py (AEF + Sentinel-2) and t05_controls_ci.py (TESSERA).
# =============================================================================
def auc_row(model: str, score: str, metric: str, year, kind: str,
            n: int, n_damaged: int, res: dict) -> dict:
    """One row for MAIN_auc_two_stage.csv / A2_stability.csv-style tables,
    built from an ``agg_eval.stratified_auc_two_stage()`` result dict.
    """
    return dict(model=model, score=score, metric=metric, year=year, kind=kind,
                n=n, n_damaged=n_damaged, n_eligible=res["n_eligible"],
                auc=res["auc"], ci_low_fixed=res["ci_low_fixed"],
                ci_high_fixed=res["ci_high_fixed"],
                ci_low_two_stage=res["ci_low_two_stage"],
                ci_high_two_stage=res["ci_high_two_stage"],
                share_covered=res["share_covered"])


# =============================================================================
# Part 2 (A2) - one (parcel_set, model) block: event AUC for the primary and
# z scores, pseudo-year AUCs for the primary score, contrast, and the
# 3-condition verdict. Shared verbatim by 13_controls_ci.py (AEF) and
# t05_controls_ci.py (TESSERA) -- only the column names / model name differ.
# =============================================================================
def stability_split_one_set(
    set_name: str, model: str, df, score_primary: str, score_z: str,
    loo_col_fmt: str, baseline_years: list[int], event_year: int,
    min_per_class: int, n_boot: int, seed: int,
    label_col: str = "label", district_col: str = "OKRES_KOD", metric: str = "cosine",
    log=print, matched_col_fmt: Optional[str] = None,
):
    """Returns (rows, res_primary, res_z, cres) for one parcel_set.

    v2-F1: if `matched_col_fmt` is given (e.g. "m_d_{y}"), the contrast is the
    matched contrast ``agg_eval.contrast_matched`` of m_Y (that column) vs p_Y
    (`loo_col_fmt`); otherwise the unmatched ``contrast_vs_pseudo`` of
    `score_primary` vs p_Y.

    `rows` is a list of dicts with columns: parcel_set, model, score, metric,
    year, kind (event/pseudo/summary), n, n_damaged, n_eligible_districts,
    auc, ci_low_fixed, ci_high_fixed, ci_low_two_stage, ci_high_two_stage,
    share_covered, contrast, contrast_ci_low_two_stage,
    contrast_ci_high_two_stage, z_score, z_auc, z_ci_low_two_stage,
    z_ci_high_two_stage, the v2-F4 decision-rule columns of
    ``agg_eval.decision_rule_conditions`` (both readings: point estimate and
    two-stage CI lower bound, plus all_point / all_ci_low) -- NaN except on
    the one "summary" row per parcel_set).
    """
    label = df[label_col].to_numpy()
    district = df[district_col].to_numpy()
    n, nd = len(df), int(label.sum())

    def blank():
        return dict(contrast=np.nan, contrast_ci_low_two_stage=np.nan, contrast_ci_high_two_stage=np.nan,
                     z_score=np.nan, z_auc=np.nan, z_ci_low_two_stage=np.nan, z_ci_high_two_stage=np.nan,
                     **{k: np.nan for k in agg_eval.decision_rule_conditions(
                         np.nan, np.nan, np.nan, np.nan, np.nan, np.nan)})

    rows = []
    arr_primary = df[score_primary].to_numpy()
    res_primary = agg_eval.stratified_auc_two_stage(arr_primary, label, district, min_per_class, n_boot, seed)
    rows.append(dict(parcel_set=set_name, model=model, score=score_primary, metric=metric,
                      year=event_year, kind="event", n=n, n_damaged=nd,
                      n_eligible_districts=res_primary["n_eligible"], auc=res_primary["auc"],
                      ci_low_fixed=res_primary["ci_low_fixed"], ci_high_fixed=res_primary["ci_high_fixed"],
                      ci_low_two_stage=res_primary["ci_low_two_stage"],
                      ci_high_two_stage=res_primary["ci_high_two_stage"],
                      share_covered=res_primary["share_covered"], **blank()))

    arr_z = df[score_z].to_numpy()
    res_z = agg_eval.stratified_auc_two_stage(arr_z, label, district, min_per_class, n_boot, seed)
    rows.append(dict(parcel_set=set_name, model=model, score=score_z, metric=metric,
                      year=event_year, kind="event", n=n, n_damaged=nd,
                      n_eligible_districts=res_z["n_eligible"], auc=res_z["auc"],
                      ci_low_fixed=res_z["ci_low_fixed"], ci_high_fixed=res_z["ci_high_fixed"],
                      ci_low_two_stage=res_z["ci_low_two_stage"],
                      ci_high_two_stage=res_z["ci_high_two_stage"],
                      share_covered=res_z["share_covered"], **blank()))

    for y in baseline_years:
        arrY = df[loo_col_fmt.format(y=y)].to_numpy()
        resY = agg_eval.stratified_auc_two_stage(arrY, label, district, min_per_class, n_boot, seed)
        # D18 (V3): the pseudo row is labelled with the score it holds (p_Y column)
        rows.append(dict(parcel_set=set_name, model=model, score=loo_col_fmt.format(y=y), metric=metric,
                          year=y, kind="pseudo", n=n, n_damaged=nd,
                          n_eligible_districts=resY["n_eligible"], auc=resY["auc"],
                          ci_low_fixed=resY["ci_low_fixed"], ci_high_fixed=resY["ci_high_fixed"],
                          ci_low_two_stage=resY["ci_low_two_stage"],
                          ci_high_two_stage=resY["ci_high_two_stage"],
                          share_covered=resY["share_covered"], **blank()))

    if matched_col_fmt is not None:
        cres = agg_eval.contrast_matched(
            {y: df[matched_col_fmt.format(y=y)].to_numpy() for y in baseline_years},
            {y: df[loo_col_fmt.format(y=y)].to_numpy() for y in baseline_years},
            label, district, baseline_years, min_per_class, n_boot, seed)
        cres.pop("elig_codes")
    else:
        scores_by_year = {y: df[loo_col_fmt.format(y=y)].to_numpy() for y in baseline_years}
        scores_by_year[event_year] = arr_primary
        cres = agg_eval.contrast_vs_pseudo(scores_by_year, label, district, baseline_years, event_year,
                                            min_per_class, n_boot, seed)
    conds = agg_eval.decision_rule_conditions(
        res_primary["auc"], res_primary["ci_low_two_stage"], cres["contrast"], cres["ci_low_two_stage"],
        res_z["auc"], res_z["ci_low_two_stage"])
    rows.append(dict(parcel_set=set_name, model=model, score=score_primary, metric=metric,
                      year=np.nan, kind="summary", n=cres["n"], n_damaged=cres["n_damaged"],
                      n_eligible_districts=cres["n_eligible_districts"], auc=res_primary["auc"],
                      ci_low_fixed=res_primary["ci_low_fixed"], ci_high_fixed=res_primary["ci_high_fixed"],
                      ci_low_two_stage=res_primary["ci_low_two_stage"],
                      ci_high_two_stage=res_primary["ci_high_two_stage"],
                      share_covered=res_primary["share_covered"],
                      contrast=cres["contrast"], contrast_ci_low_two_stage=cres["ci_low_two_stage"],
                      contrast_ci_high_two_stage=cres["ci_high_two_stage"],
                      z_score=score_z, z_auc=res_z["auc"],
                      z_ci_low_two_stage=res_z["ci_low_two_stage"],
                      z_ci_high_two_stage=res_z["ci_high_two_stage"],
                      **conds))
    log(f"  [{set_name}/{model}] n={n} n_damaged={nd}  {score_primary} 2024 AUC={res_primary['auc']:.4f} "
        f"CI_two_stage=[{res_primary['ci_low_two_stage']:.4f},{res_primary['ci_high_two_stage']:.4f}]  "
        f"contrast={cres['contrast']:.4f}  conditions point={conds['all_point']} "
        f"ci_low={conds['all_ci_low']}")
    return rows, res_primary, res_z, cres


# =============================================================================
# Part 3 (A1) - score_fn closures, shared by both scripts.
# =============================================================================
def a1_score_fn_parcel_mean(meta_indexed: pd.DataFrame, loo_col_fmt: str, event_col: str, event_year: int):
    """score_fn(ids, year) for the parcel-mean (embedding-level) score:
    `event_col` (e.g. "d_raw" / "d_raw_cosine") for `year == event_year`,
    else `loo_col_fmt.format(y=year)` (e.g. "loo_d_{y}" / "loo_d_{y}_cosine").
    `meta_indexed` must already be indexed by the parcel id column; ids not
    present yield NaN (via ``reindex``), never a KeyError.
    """
    def fn(ids, year):
        col = event_col if year == event_year else loo_col_fmt.format(y=year)
        if col not in meta_indexed.columns:
            return np.full(len(ids), np.nan)
        return meta_indexed.reindex(ids)[col].to_numpy()
    return fn


def a1_score_fn_pixel(pmean_wide: pd.DataFrame):
    """score_fn(ids, year) for the pixel-level pmean_V0 score (item 3);
    `pmean_wide` = ``build_pmean_v0_wide()``'s output (index=id, columns=year)."""
    def fn(ids, year):
        if year not in pmean_wide.columns:
            return np.full(len(ids), np.nan)
        return pmean_wide[year].reindex(ids).to_numpy()
    return fn


# =============================================================================
# Part 3 (A1) - pixel-level pmean_V0 wide table, shared by both scripts
# (each supplies its own pixel parquet path / exclude-flag column).
# =============================================================================
def build_pmean_v0_wide(pixel_parquet_path: Path, years: list[int], id_col: str = "ID_DPB",
                         exclude_ids_mask_col: Optional[str] = None, log=print) -> pd.DataFrame:
    """pmean_V0 per (parcel, year), pivoted wide (index=id_col, columns=year).

    `tau` (required by ``agg_eval.aggregate``) is computed for provenance
    only -- it affects only the unused ``exc`` column, never ``pmean``.
    """
    pixels = pd.read_parquet(pixel_parquet_path)
    log(f"  Loaded {pixel_parquet_path.name}: {len(pixels):,} pixel rows, "
        f"{pixels[id_col].nunique():,} distinct parcels.")
    if exclude_ids_mask_col is not None and exclude_ids_mask_col in pixels.columns:
        n_before = len(pixels)
        pixels = pixels[~pixels[exclude_ids_mask_col]].reset_index(drop=True)
        log(f"  Dropped {n_before - len(pixels):,} pixel row(s) flagged "
            f"{exclude_ids_mask_col}=True.")
    tau = agg_eval.tau_from_pseudo_years(pixels, set(pixels[id_col]), years[:-1], id_col=id_col)
    log(f"  tau = {tau:.6f} (provenance only; irrelevant to pmean, only affects 'exc').")
    agg_long = agg_eval.aggregate(pixels, tau, "V0", years, id_col=id_col)
    wide = agg_long.pivot(index=id_col, columns="year", values="pmean")
    log(f"  pmean_V0: {wide.shape[0]:,} distinct parcels with >= 1 non-NaN year.")
    return wide


def a1_cluster_auc(pool: pd.DataFrame, sel: dict, min_per_stratum: int, n_boot: int, seed: int,
                   id_col: str = "ID_DPB", district_col: str = "OKRES_KOD") -> dict:
    """v2-F2b: stratified AUC of one A1 pool with the two-stage cluster
    bootstrap (stage 1 districts, stage 2 parcels within district; a parcel
    keeps all of its year-stratum rows)."""
    return agg_eval.cluster_two_stage_stratified_auc(
        pool["score"].to_numpy(), pool["label"].to_numpy(), sel["stratum_codes"],
        pool[district_col].to_numpy(), pool[id_col].to_numpy(),
        strata_within_district=district_col in sel["level_cols"],
        min_per_class=min_per_stratum, n_boot=n_boot, seed=seed)


# =============================================================================
# Part 3 (A1) - overall + by-class AUC for one (model, score_source) pair,
# shared by both scripts.
# =============================================================================
def a1_overall_and_by_class(
    model_name: str, score_source: str, positives_all, negatives_all, score_fn,
    levels_full: list[tuple[str, ...]], levels_by_class: list[tuple[str, ...]],
    min_per_stratum: int, min_eligible_strata: int, n_boot: int, seed: int,
    class_col: str = "KULTURANAZ", log=print,
) -> list[dict]:
    rows = []
    pool = build_a1_pool(positives_all, negatives_all, "change_year", score_fn)
    n_before = len(pool)
    pool = pool.dropna(subset=["score"]).reset_index(drop=True)
    log(f"  [{model_name}/{score_source}] overall pool rows before/after "
        f"dropping NaN score: {n_before} -> {len(pool)}")
    sel = select_stratification_level(
        pool, "label", levels_full, min_per_stratum, min_eligible_strata, n_boot, seed, log=log)
    res = a1_cluster_auc(pool, sel, min_per_stratum, n_boot, seed)
    n_pos, n_neg = int((pool["label"] == 1).sum()), int((pool["label"] == 0).sum())
    rows.append(dict(model=model_name, score_source=score_source, split_type="overall", split_value="all",
                      level_used=sel["level_name"], n_eligible_strata=sel["n_eligible"],
                      n_pos=n_pos, n_neg=n_neg, auc=res["auc"], ci_low_fixed=res["ci_low_fixed"],
                      ci_high_fixed=res["ci_high_fixed"], ci_low_two_stage=res["ci_low_two_stage"],
                      ci_high_two_stage=res["ci_high_two_stage"]))
    log(f"  [{model_name}/{score_source}] OVERALL: level={sel['level_name']}  "
        f"n_pos={n_pos} n_neg={n_neg}  AUC={res['auc']:.4f}  "
        f"CI_two_stage=[{res['ci_low_two_stage']:.4f},{res['ci_high_two_stage']:.4f}]")

    classes = sorted(set(positives_all[class_col].unique()) | set(negatives_all[class_col].unique()))
    for cls in classes:
        pos_c = positives_all[positives_all[class_col] == cls]
        neg_c = negatives_all[negatives_all[class_col] == cls]
        if len(pos_c) == 0 or len(neg_c) == 0:
            log(f"  [{model_name}/{score_source}] class={cls}: skipped (no positives or no negatives).")
            continue
        pool_c = build_a1_pool(pos_c, neg_c, "change_year", score_fn)
        pool_c = pool_c.dropna(subset=["score"]).reset_index(drop=True)
        sel_c = select_stratification_level(
            pool_c, "label", levels_by_class, min_per_stratum, min_eligible_strata, n_boot, seed, log=log)
        res_c = a1_cluster_auc(pool_c, sel_c, min_per_stratum, n_boot, seed)
        n_pos_c, n_neg_c = int((pool_c["label"] == 1).sum()), int((pool_c["label"] == 0).sum())
        rows.append(dict(model=model_name, score_source=score_source, split_type="by_class", split_value=cls,
                          level_used=sel_c["level_name"], n_eligible_strata=sel_c["n_eligible"],
                          n_pos=n_pos_c, n_neg=n_neg_c, auc=res_c["auc"], ci_low_fixed=res_c["ci_low_fixed"],
                          ci_high_fixed=res_c["ci_high_fixed"], ci_low_two_stage=res_c["ci_low_two_stage"],
                          ci_high_two_stage=res_c["ci_high_two_stage"]))
        log(f"  [{model_name}/{score_source}] class={cls}: level={sel_c['level_name']}  "
            f"n_pos={n_pos_c} n_neg={n_neg_c}  AUC={res_c['auc']:.4f}  "
            f"CI_two_stage=[{res_c['ci_low_two_stage']:.4f},{res_c['ci_high_two_stage']:.4f}]")
    return rows


# =============================================================================
# Part 3 (A1) item 2 - event-time profile for one model, shared by both
# scripts.
# =============================================================================
def a1_event_time_profile(
    model_name: str, positives_all, negatives_all, score_fn, k_range: list[int],
    levels_full: list[tuple[str, ...]], min_per_stratum: int, min_eligible_strata: int,
    n_boot: int, seed: int, log=print,
) -> list[dict]:
    rows = []
    for k in k_range:
        pk = positives_all.copy()
        pk["year_k"] = pk["change_year"] + k
        pk = pk[pk["year_k"].between(2019, 2024)].reset_index(drop=True)
        if len(pk) == 0:
            log(f"  [{model_name}] k={k}: no positives with Y+k in [2019,2024]; skipped.")
            continue
        pool = build_a1_pool(pk, negatives_all, "year_k", score_fn)
        pool = pool.dropna(subset=["score"]).reset_index(drop=True)
        sel = select_stratification_level(
            pool, "label", levels_full, min_per_stratum, min_eligible_strata, n_boot, seed, log=log)
        res = a1_cluster_auc(pool, sel, min_per_stratum, n_boot, seed)
        n_pos, n_neg = int((pool["label"] == 1).sum()), int((pool["label"] == 0).sum())
        rows.append(dict(model=model_name, k=k, level_used=sel["level_name"],
                          n_eligible_strata=sel["n_eligible"], n_pos=n_pos, n_neg=n_neg,
                          auc=res["auc"], ci_low_fixed=res["ci_low_fixed"], ci_high_fixed=res["ci_high_fixed"],
                          ci_low_two_stage=res["ci_low_two_stage"], ci_high_two_stage=res["ci_high_two_stage"]))
        log(f"  [{model_name}] k={k}: level={sel['level_name']}  n_pos={n_pos} n_neg={n_neg}  "
            f"AUC={res['auc']:.4f}  CI_two_stage=[{res['ci_low_two_stage']:.4f},{res['ci_high_two_stage']:.4f}]")
    return rows


# =============================================================================
# v2-F10: gap-matched (fd), placebo-2023, excl-2021 and label-noise rows.
# Shared by 13_controls_ci.py (AEF) and t05_controls_ci.py (TESSERA cosine).
# Population = the caller's common orchards; every two-stage call is built on
# the same label/district arrays with the same seed, so its draws equal E1/E2's.
# =============================================================================
F10_NOISE_RATES = [0.0, 0.1, 0.2, 0.3]
F10_NOISE_NOTE = ("U / (1 - a - b); a = P(undamaged | claimed) = share of claimed orchards that were undamaged, "
                  "b = P(damaged | unclaimed) = share of unclaimed orchards that were damaged; "
                  "assumes non-differential label misclassification")


def f10_evaluate(model: str, df: pd.DataFrame, col: Callable[[str], str], label: np.ndarray,
                 district: np.ndarray, common_codes: np.ndarray, e2: dict, e1_draws,
                 metric: str = "cosine", min_per_class: int = 20, n_boot: int = 2000,
                 seed: int = 42, log=print) -> tuple[list[dict], list[dict], list[dict]]:
    """v2-F10 a)-d) on one orchard population.

    `col` maps an F10 score name (embed_eval.f10_scores keys) to the column of
    `df`; `e2` is the E2 result of ``agg_eval.contrast_matched(...,
    return_reps=True)`` on the same population (elig_codes already removed);
    `e1_draws` the TwoStageDraws of E1. Returns (auc_rows, contrast_rows,
    noise_rows)."""
    ev = embed_eval.F10_EXCL_EVENT
    fd_years, pb, xb = embed_eval.F10_FD_YEARS, embed_eval.F10_PLACEBO_BASE, embed_eval.F10_EXCL_BASE
    pev = embed_eval.F10_PLACEBO_EVENT
    label = np.asarray(label, dtype=np.float64)
    n, n_damaged = len(label), int(label.sum())
    population.assert_same_districts(population.eligible_districts(label, district, min_per_class),
                                     common_codes, f"{model} F10 population")
    arr = lambda k: df[col(k)].to_numpy()  # noqa: E731
    for k in [f"fd_{y}" for y in fd_years] + [f"{p}_{t}_{y}" for p, b in (("plc", pb), ("x21", xb))
                                              for t in ("p", "m") for y in b]:
        if not np.isfinite(arr(k)).all():
            raise AssertionError(f"{model} F10: non-finite {col(k)} among common orchards.")

    auc_rows = []

    def _auc(k: str, year: int, kind: str) -> None:
        res = agg_eval.stratified_auc_two_stage(arr(k), label, district, min_per_class, n_boot, seed,
                                                draws=e1_draws)
        auc_rows.append(auc_row(model, col(k), metric, year, kind, n, n_damaged, res))
        log(f"  [{model}] {col(k)} ({kind}, {year}): auc={res['auc']:.4f}  "
            f"CI_two_stage=[{res['ci_low_two_stage']:.4f},{res['ci_high_two_stage']:.4f}]")

    for y in fd_years:
        _auc(f"fd_{y}", y, "fd_event (F10a)" if y == ev else "fd_pseudo (F10a)")
    _auc("plc_d_event_m", pev, "placebo_event (F10b)")
    for y in pb:
        _auc(f"plc_p_{y}", y, "placebo_pseudo (F10b)")
        _auc(f"plc_m_{y}", y, "placebo_matched_event (F10b)")
    _auc("x21_d_event_m", ev, "excl_2021_event (F10c)")
    for y in xb:
        _auc(f"x21_p_{y}", y, "excl_2021_pseudo (F10c)")
        _auc(f"x21_m_{y}", y, "excl_2021_matched_event (F10c)")

    contrast_rows = []
    # a) Contrast_fd = sum_k w_k [AUC_k(fd_2024) - mean_{Y<2024} AUC_k(fd_Y)] / sum_k w_k
    fd = agg_eval.contrast_vs_pseudo({y: arr(f"fd_{y}") for y in fd_years}, label, district,
                                     fd_years[:-1], ev, min_per_class, n_boot, seed)
    assert fd["n"] == n and fd["n_eligible_districts"] == len(common_codes), (model, "fd", fd["n"])
    contrast_rows.append(dict(model=model, score=col(f"fd_{ev}"), metric=metric,
                              contrast_type="fd (F10a)", **fd))
    # b) placebo end year 2023 and D_placebo = E2 - Contrast_m_placebo (paired replicates)
    plc = agg_eval.contrast_matched({y: arr(f"plc_m_{y}") for y in pb}, {y: arr(f"plc_p_{y}") for y in pb},
                                    label, district, pb, min_per_class, n_boot, seed, return_reps=True)
    population.assert_same_districts(plc.pop("elig_codes"), common_codes, f"{model} placebo_2023")
    plc_rf, plc_rt = plc.pop("reps_fixed"), plc.pop("reps_two_stage")
    contrast_rows.append(dict(model=model, score=col("plc_d_event_m"), metric=metric,
                              contrast_type="placebo_2023 (F10b)", **plc))
    assert e2["n"] == n == plc["n"], (model, "D_placebo population", e2["n"], plc["n"], n)
    lo_f, hi_f = agg_eval.ci95(e2["reps_fixed"] - plc_rf)
    lo_t, hi_t = agg_eval.ci95(e2["reps_two_stage"] - plc_rt)
    contrast_rows.append(dict(model=model, score=f"{col('d_event_m')} - {col('plc_d_event_m')}",
                              metric=metric, contrast_type="D_placebo (F10b)",
                              contrast=e2["contrast"] - plc["contrast"],
                              contrast_e2=e2["contrast"], contrast_placebo=plc["contrast"],
                              ci_low_fixed=lo_f, ci_high_fixed=hi_f,
                              ci_low_two_stage=lo_t, ci_high_two_stage=hi_t,
                              n=n, n_damaged=n_damaged, n_eligible_districts=plc["n_eligible_districts"]))
    # c) baseline without 2021
    x21 = agg_eval.contrast_matched({y: arr(f"x21_m_{y}") for y in xb}, {y: arr(f"x21_p_{y}") for y in xb},
                                    label, district, xb, min_per_class, n_boot, seed)
    population.assert_same_districts(x21.pop("elig_codes"), common_codes, f"{model} excl_2021")
    contrast_rows.append(dict(model=model, score=col("x21_d_event_m"), metric=metric,
                              contrast_type="excl_2021 (F10c)", **x21))
    for r in contrast_rows:
        log(f"  [{model}] {r['contrast_type']}: {r['contrast']:.4f}  "
            f"CI_two_stage=[{r['ci_low_two_stage']:.4f},{r['ci_high_two_stage']:.4f}]")

    # d) label-noise translation of the upper CI bound
    noise_rows = []
    for quantity, ctype, res in (("E2 Contrast_m", "matched (v2-F1, E2)", e2),
                                 ("Contrast_fd", "fd (F10a)", fd)):
        U = float(res["ci_high_two_stage"])
        for a in F10_NOISE_RATES:
            for b in F10_NOISE_RATES:
                noise_rows.append(dict(model=model, metric=metric, quantity=quantity, contrast_type=ctype,
                                       estimate=res["contrast"], U_ci_high_two_stage=U, a=a, b=b,
                                       U_adjusted=U / (1.0 - a - b), assumption=F10_NOISE_NOTE))
    return auc_rows, contrast_rows, noise_rows
