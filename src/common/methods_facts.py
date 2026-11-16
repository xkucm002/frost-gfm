"""
common/methods_facts.py

Numerics for src/17_methods_facts.py (user decision D23, 2026-11-16):
descriptive statistics for the Methods section and Fig. 1-2 only. Nothing here
fits a model, bootstraps, tests or computes an AUC / contrast.

Quantiles use linear interpolation (numpy / pandas default, as in
src/06_chmi_frost_dose.py step-4 report). Every helper drops non-finite values
and returns the number dropped, so the caller can log it.

Two helpers replicate pipeline logic so that 17 can rebuild the CHMI station
sets without importing src/06_chmi_frost_dose.py (pipeline scripts are never
imported):
  resolve_station_positions  = src/06_chmi_frost_dose.py:222-275
  qualifying_stations        = src/06_chmi_frost_dose.py:525-534
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

NOTE = "descriptive (Methods), not part of the analysis plan"


def finite(x) -> tuple[np.ndarray, int]:
    """Return (finite values as float64, number of non-finite values dropped)."""
    a = np.asarray(x, dtype=np.float64)
    ok = np.isfinite(a)
    return a[ok], int((~ok).sum())


def quantile_summary(x, probs: dict[str, float]) -> dict:
    """n, n_nan_dropped and the named quantiles (linear interpolation) of the finite values.

    ``probs`` maps an output name to a probability, e.g. {"median": 0.5, "p10": 0.1}.
    With no finite value every quantile is NaN.
    """
    a, n_nan = finite(x)
    out = {"n": int(a.size), "n_nan_dropped": n_nan}
    for name, p in probs.items():
        out[name] = float(np.quantile(a, p)) if a.size else np.nan
    return out


def share_below(x, threshold: float) -> tuple[float, int]:
    """Share of finite values strictly below ``threshold`` and the number of finite values."""
    a, _ = finite(x)
    return (float((a < threshold).mean()) if a.size else np.nan), int(a.size)


def nn_distances(xy: np.ndarray) -> np.ndarray:
    """Distance from each point to its nearest other point (Euclidean, input units).

    Duplicate positions give 0. Fewer than two points -> all NaN.
    """
    xy = np.asarray(xy, dtype=np.float64)
    if len(xy) < 2:
        return np.full(len(xy), np.nan)
    d, _ = cKDTree(xy).query(xy, k=2)
    return d[:, 1]


def nearest_distances(source_xy: np.ndarray, target_xy: np.ndarray) -> np.ndarray:
    """Distance from each target point to the nearest source point (input units)."""
    d, _ = cKDTree(np.asarray(source_xy, dtype=np.float64)).query(
        np.asarray(target_xy, dtype=np.float64), k=1)
    return d


def window_dates(year: int, start_md: tuple[int, int], end_md: tuple[int, int]) -> pd.DatetimeIndex:
    """Daily dates of a window, both ends inclusive (06:520-523)."""
    return pd.date_range(pd.Timestamp(year, *start_md), pd.Timestamp(year, *end_md), freq="D")


def qualifying_stations(long_df: pd.DataFrame, element: str, year: int,
                        start_md: tuple[int, int], end_md: tuple[int, int],
                        threshold: float = 0.90) -> tuple[set[str], int]:
    """WSI with a valid value on >= threshold of the window's days (06:525-534).

    ``long_df`` has columns WSI, date, element (the quality-filtered
    chmi_daily_2019_2024.parquet). Returns (set of WSI strings, n days).
    """
    days = window_dates(year, start_md, end_md)
    n_days = len(days)
    sub = long_df[(long_df["element"] == element) & (long_df["date"].isin(days))]
    counts = sub.groupby("WSI", observed=True)["date"].nunique()
    return set(counts[counts >= threshold * n_days].index.astype(str)), n_days


def resolve_station_positions(meta1: pd.DataFrame, lat_col: str, lon_col: str,
                              restrict_wsi, year_min: int, year_max: int) -> pd.DataFrame:
    """One position per station, as src/06_chmi_frost_dose.py:222-275.

    Keep the meta1 period with the largest overlap with [year_min-01-01,
    year_max-12-31]; ties -> most recent BEGIN_DATE; stations with no
    overlapping period fall back to the period closest to the window.
    Returns a frame indexed by WSI with columns lat, lon, elevation.
    """
    df = meta1[meta1["WSI"].isin(restrict_wsi)].copy()
    for c in ("BEGIN_DATE", "END_DATE"):
        df[c] = pd.to_datetime(df[c].astype(str).str.replace("Z", "", regex=False), errors="coerce")
    win_start, win_end = pd.Timestamp(year_min, 1, 1), pd.Timestamp(year_max, 12, 31)
    overlap = df[(df["BEGIN_DATE"] <= win_end) & (df["END_DATE"] >= win_start)].copy()
    overlap["overlap_days"] = (overlap["END_DATE"].clip(upper=win_end)
                               - overlap["BEGIN_DATE"].clip(lower=win_start)).dt.days
    overlap = overlap.sort_values(["WSI", "overlap_days", "BEGIN_DATE"], ascending=[True, False, False])
    resolved = overlap.groupby("WSI", as_index=False).first()
    missing = set(df["WSI"].unique()) - set(resolved["WSI"])
    if missing:
        df["dist_to_win"] = np.where(df["END_DATE"] < win_start, (win_start - df["END_DATE"]).abs(),
                                     (df["BEGIN_DATE"] - win_end).abs())
        fallback = (df[df["WSI"].isin(missing)].sort_values(["WSI", "dist_to_win"])
                    .groupby("WSI", as_index=False).first())
        resolved = pd.concat([resolved, fallback], ignore_index=True)
    out = resolved[["WSI", lat_col, lon_col, "ELEVATION"]].rename(
        columns={lat_col: "lat", lon_col: "lon", "ELEVATION": "elevation"})
    return out.drop_duplicates(subset="WSI").set_index("WSI")
