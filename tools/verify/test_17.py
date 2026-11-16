#!/usr/bin/env python3
"""Unit check for src/common/methods_facts.py (step 17, descriptive; synthetic data only).

No pipeline script is imported or run; only the helper module. Expected values are
hand-computed (quantiles: linear interpolation, h = (n - 1) p):
  1. quantile_summary([1, 2, 3, 4, NaN]): n 4, NaN dropped 1, median 2.5, P10 1.3,
     P90 3.7, P25 1.75, P75 3.25, min 1, max 4; all-NaN input -> n 0, quantiles NaN.
  2. share_below([-3.5, -2.0, -2.5, 0, NaN], t): t = -2 -> 2/4 = 0.5 (strict: -2.0 is
     not below -2); t = -3 -> 1/4 = 0.25; n = 4.
  3. nn_distances of (0,0), (3,0), (3,4), (10,0): [3, 3, 4, 7]; median 3.5, P10 3.0,
     P90 6.1; a duplicated point gives 0; one point -> NaN.
  4. nearest_distances, sources (0,0), (10,0), targets (1,0), (6,0), (5,5):
     [1, 4, sqrt(50)].
  5. window_dates: 1 Apr-15 May 45 days, 17-27 Apr 11 days, 1 Jan-16 Apr 107 (2024) /
     106 (2023).
  6. qualifying_stations (3-day window 2024-04-01..03, threshold 0.9 -> 3 valid days
     needed; categorical WSI as in the parquet): A 3 days -> yes; B 2 days -> no; C 3 rows
     but only 2 distinct dates -> no; D 3 days of another element -> no; E 2 days in the
     window + 1 outside -> no. Expected {A}.
  7. resolve_station_positions (window 2019-2024): S1 periods ending 2020-06-30 (overlap
     546 d) and from 2020-07-01 (overlap 1644 d) -> the later one; S2 two periods
     covering the whole window (tie) -> the most recent BEGIN_DATE; S3 no overlap -> the
     period closest to the window (ends 2010); S4 not in the restrict list -> absent.

Usage: PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/test_17.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from common import methods_facts as mf  # noqa: E402

TOL = 1e-12
FAILS: list[str] = []


def check(name: str, got, want, tol: float = TOL) -> None:
    """Compare numerically (NaN == NaN) and record a failure."""
    got, want = np.asarray(got, dtype=np.float64), np.asarray(want, dtype=np.float64)
    ok = got.shape == want.shape and bool(np.all((np.abs(got - want) <= tol)
                                                 | (np.isnan(got) & np.isnan(want))))
    print(f"  {'OK  ' if ok else 'FAIL'} {name}: got {got.tolist()!r}, want {want.tolist()!r}")
    if not ok:
        FAILS.append(name)


def check_eq(name: str, got, want) -> None:
    """Compare with == and record a failure."""
    ok = got == want
    print(f"  {'OK  ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        FAILS.append(name)


def main() -> int:
    print("1. quantile_summary")
    s = mf.quantile_summary([1, 2, 3, 4, np.nan], {"median": 0.5, "p10": 0.1, "p90": 0.9, "p25": 0.25,
                                                   "p75": 0.75, "min": 0.0, "max": 1.0})
    check("n, n_nan", [s["n"], s["n_nan_dropped"]], [4, 1])
    check("median, p10, p90, p25, p75, min, max",
          [s["median"], s["p10"], s["p90"], s["p25"], s["p75"], s["min"], s["max"]],
          [2.5, 1.3, 3.7, 1.75, 3.25, 1.0, 4.0])
    e = mf.quantile_summary([np.nan, np.inf], {"median": 0.5})
    check("all non-finite", [e["n"], e["n_nan_dropped"], e["median"]], [0, 2, np.nan])

    print("2. share_below")
    x = [-3.5, -2.0, -2.5, 0.0, np.nan]
    sh2, n2 = mf.share_below(x, -2.0)
    sh3, n3 = mf.share_below(x, -3.0)
    check("share < -2, < -3, n", [sh2, sh3, n2, n3], [0.5, 0.25, 4, 4])

    print("3. nn_distances")
    nn = mf.nn_distances(np.array([[0, 0], [3, 0], [3, 4], [10, 0]], float))
    check("nn", nn, [3, 3, 4, 7])
    q = mf.quantile_summary(nn, {"median": 0.5, "p10": 0.1, "p90": 0.9})
    check("median, p10, p90", [q["median"], q["p10"], q["p90"]], [3.5, 3.0, 6.1])
    check("duplicate point", mf.nn_distances(np.array([[1, 1], [1, 1], [5, 1]], float)), [0, 0, 4])
    check("single point", mf.nn_distances(np.array([[1, 1]], float)), [np.nan])

    print("4. nearest_distances")
    d = mf.nearest_distances(np.array([[0, 0], [10, 0]], float), np.array([[1, 0], [6, 0], [5, 5]], float))
    check("nearest", d, [1, 4, np.sqrt(50)])

    print("5. window_dates")
    check("lengths", [len(mf.window_dates(2024, (4, 1), (5, 15))), len(mf.window_dates(2024, (4, 17), (4, 27))),
                      len(mf.window_dates(2024, (1, 1), (4, 16))), len(mf.window_dates(2023, (1, 1), (4, 16)))],
          [45, 11, 107, 106])

    print("6. qualifying_stations")
    d1, d2, d3, out = (pd.Timestamp("2024-04-01"), pd.Timestamp("2024-04-02"), pd.Timestamp("2024-04-03"),
                       pd.Timestamp("2024-04-05"))
    rows = ([("A", t, "TMI") for t in (d1, d2, d3)] + [("B", t, "TMI") for t in (d1, d2)]
            + [("C", t, "TMI") for t in (d1, d1, d2)] + [("D", t, "TPM") for t in (d1, d2, d3)]
            + [("E", t, "TMI") for t in (d1, d2, out)])
    ld = pd.DataFrame(rows, columns=["WSI", "date", "element"])
    ld["WSI"] = ld["WSI"].astype("category")
    ld["element"] = ld["element"].astype("category")
    ld["date"] = ld["date"].astype("datetime64[us]")
    qs, n_days = mf.qualifying_stations(ld, "TMI", 2024, (4, 1), (4, 3), 0.90)
    check_eq("qualifying set", sorted(qs), ["A"])
    check_eq("n_days", n_days, 3)

    print("7. resolve_station_positions")
    meta1 = pd.DataFrame([
        ("S1", "2010-01-01T00:00Z", "2020-06-30T23:59Z", 14.0, 50.0, 300),
        ("S1", "2020-07-01T00:00Z", "3999-12-31T23:59Z", 14.1, 50.1, 310),
        ("S2", "2000-01-01T00:00Z", "3999-12-31T23:59Z", 15.0, 49.0, 400),
        ("S2", "2010-01-01T00:00Z", "3999-12-31T23:59Z", 15.2, 49.2, 420),
        ("S3", "1990-01-01T00:00Z", "2000-12-31T23:59Z", 16.0, 49.5, 500),
        ("S3", "2001-01-01T00:00Z", "2010-12-31T23:59Z", 16.3, 49.6, 530),
        ("S4", "2000-01-01T00:00Z", "3999-12-31T23:59Z", 17.0, 50.5, 600),
    ], columns=["WSI", "BEGIN_DATE", "END_DATE", "GEOGR1", "GEOGR2", "ELEVATION"])
    pos = mf.resolve_station_positions(meta1, "GEOGR2", "GEOGR1", {"S1", "S2", "S3"}, 2019, 2024)
    check_eq("stations", sorted(pos.index), ["S1", "S2", "S3"])
    check("S1 (largest overlap)", pos.loc["S1", ["lon", "lat", "elevation"]].to_numpy(float), [14.1, 50.1, 310])
    check("S2 (tie -> latest BEGIN_DATE)", pos.loc["S2", ["lon", "lat", "elevation"]].to_numpy(float),
          [15.2, 49.2, 420])
    check("S3 (fallback, closest period)", pos.loc["S3", ["lon", "lat", "elevation"]].to_numpy(float),
          [16.3, 49.6, 530])

    print("\nRESULT:", "PASS" if not FAILS else f"FAIL ({len(FAILS)}): {FAILS}")
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
