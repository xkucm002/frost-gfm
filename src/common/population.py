"""
common/population.py

v2-F3: the common analysis population shared by every AEF and TESSERA
parcel-level analysis and by the positive control.

  common = parcels that pass the TESSERA validity filter
           AND have a finite AEF embedding in all six years.

The TESSERA validity rule lives here (moved verbatim from
src/tessera/t02_validate.py step0c) so that src/04_validate_szif.py can apply
it before t02 runs: a parcel is valid only if, in ALL six years, its TESSERA
embedding has no NaN AND n_pixels_weighted >= 0.5 x its own six-year median.
The rule reads only the merged TESSERA parquets (t01 --merge-only output); it
uses no label.

Eligible districts (>= MIN_PER_CLASS claimed AND >= MIN_PER_CLASS unclaimed
orchards) are determined once on the common orchard set
(``eligible_districts``) and checked against every AEF/TESSERA score's own
eligible set (``assert_same_districts``).

Side-effect-free to import (no file I/O at module level).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

__all__ = ["VALIDITY_FRACTION", "tessera_validity", "load_tessera_validity",
           "eligible_districts", "assert_same_districts"]

VALIDITY_FRACTION = 0.5   # n_pixels_weighted >= 0.5 x own six-year median (t02 step0c)


def tessera_validity(npw_mat: np.ndarray, nan_mat: np.ndarray):
    """TESSERA six-year validity rule.

    Parameters
    ----------
    npw_mat : (n, n_years) n_pixels_weighted per parcel and year.
    nan_mat : (n, n_years) bool, True where the embedding has any NaN.

    Returns
    -------
    valid_mask : (n,) bool
    low_mat : (n, n_years) bool, n_pixels_weighted < 0.5 x median
    median_npw : (n,) six-year median n_pixels_weighted
    """
    median_npw = np.median(npw_mat, axis=1)
    low_mat = npw_mat < VALIDITY_FRACTION * median_npw[:, None]
    valid_mask = ~(nan_mat | low_mat).any(axis=1)
    return valid_mask, low_mat, median_npw


def load_tessera_validity(tessera_dir: Path, years: list[int], emb_cols: list[str],
                          id_col: str = "ID_DPB") -> pd.DataFrame:
    """Apply ``tessera_validity`` to ``tessera_{year}.parquet`` in `tessera_dir`.

    Returns a DataFrame [id_col, "tessera_valid"] sorted by id_col. Raises if a
    year file is missing or the ID sets differ between years.
    """
    frames = {}
    for y in years:
        p = Path(tessera_dir) / f"tessera_{y}.parquet"
        if not p.exists():
            raise FileNotFoundError(f"{p} missing (run src/tessera/t01_extract.py --merge-only first).")
        df = pd.read_parquet(p, columns=[id_col, "n_pixels_weighted", *emb_cols])
        if not df[id_col].is_unique:
            raise ValueError(f"{p}: {id_col} not unique.")
        frames[y] = df.set_index(id_col).sort_index()
    ids = frames[years[0]].index
    for y in years[1:]:
        if not frames[y].index.equals(ids):
            raise ValueError(f"tessera_{y}.parquet {id_col} set differs from tessera_{years[0]}.")
    npw_mat = np.column_stack([frames[y]["n_pixels_weighted"].to_numpy(dtype=np.float64) for y in years])
    nan_mat = np.column_stack([np.isnan(frames[y][emb_cols].to_numpy(dtype=np.float64)).any(axis=1)
                               for y in years])
    valid, _low, _med = tessera_validity(npw_mat, nan_mat)
    return pd.DataFrame({id_col: ids.to_numpy(), "tessera_valid": valid})


def eligible_districts(label: np.ndarray, district: np.ndarray, min_per_class: int = 20) -> np.ndarray:
    """Sorted district codes with >= min_per_class label==1 AND label==0 rows."""
    df = pd.DataFrame({"district": np.asarray(district), "label": np.asarray(label, dtype=np.float64)})
    g = df.groupby("district")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    return np.sort(g.index[(g["n1"] >= min_per_class) & (g["n0"] >= min_per_class)].to_numpy())


def assert_same_districts(found, expected, what: str) -> None:
    """Raise AssertionError if the eligible-district sets differ."""
    f, e = set(np.asarray(found).tolist()), set(np.asarray(expected).tolist())
    if f != e:
        raise AssertionError(
            f"{what}: eligible districts differ from the common orchard set "
            f"(only here: {sorted(f - e)}, only in common: {sorted(e - f)}).")
