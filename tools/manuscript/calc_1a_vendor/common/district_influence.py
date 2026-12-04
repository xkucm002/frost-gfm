"""
common/district_influence.py

POST HOC (D22, 2026-10-27): district-influence numerics for
src/15_district_influence.py. Not part of the v2 analysis plan; nothing here
changes or replaces a planned estimate.

Every planned district-weighted estimand of the plan is a weighted mean of
per-district terms with fixed weights w_k = n1_k * n0_k:

    E1          term_k = AUC_k(d_event_m)
    E2          term_k = mean_Y AUC_k(m_Y) - mean_Y AUC_k(p_Y)
    Contrast_fd term_k = AUC_k(fd_2024) - mean_{Y<2024} AUC_k(fd_Y)
    A1          term_k = sum_{s in k} w_s AUC_s / sum_{s in k} w_s,
                w_k = sum_{s in k} w_s (strata s nested in district k)

so estimate = sum_k w_k term_k / sum_k w_k (identical to agg_eval's point
estimates). Dropping district k leaves the other districts' terms unchanged
(eligibility is per district / per stratum), so the leave-one-district-out
(LODO) estimate is the weighted mean over the remaining districts. The
equal-weight estimate is the plain mean of term_k over districts.
Point estimates only (no bootstrap).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common.agg_eval import per_district_aucs
from common.embed_eval import auc_point

POST_HOC = "post hoc"


def district_terms(label: np.ndarray, district: np.ndarray, event: list[np.ndarray],
                   pseudo: list[np.ndarray] | None = None, min_per_class: int = 20) -> pd.DataFrame:
    """Per eligible district: n1, n0, w = n1*n0 and
    term = mean_j AUC_k(event[j]) - mean_j AUC_k(pseudo[j]) (pseudo empty -> no subtraction).

    Raises if any score is non-finite (the planned populations have finite scores;
    a silent NaN drop would change the population)."""
    pseudo = pseudo or []
    for a in [*event, *pseudo]:
        if not np.isfinite(np.asarray(a, dtype=np.float64)).all():
            raise ValueError("non-finite score in the population")

    def mean_auc(arrs: list[np.ndarray]) -> pd.DataFrame:
        tabs = [per_district_aucs(a, label, district, min_per_class) for a in arrs]
        out = tabs[0][["district", "n1", "n0"]].copy()
        for t in tabs[1:]:
            assert t["district"].tolist() == out["district"].tolist()
        out["auc"] = np.mean([t["auc_k"].to_numpy(dtype=np.float64) for t in tabs], axis=0)
        return out

    ev = mean_auc(event)
    tab = ev[["district", "n1", "n0"]].copy()
    tab["term"] = ev["auc"].to_numpy()
    if pseudo:
        ps = mean_auc(pseudo)
        assert ps["district"].tolist() == tab["district"].tolist()
        tab["term"] = tab["term"].to_numpy() - ps["auc"].to_numpy()
    tab["w"] = tab["n1"].to_numpy(dtype=np.float64) * tab["n0"].to_numpy(dtype=np.float64)
    return tab.reset_index(drop=True)


def strata_terms(pool: pd.DataFrame, stratum: np.ndarray, district_col: str = "OKRES_KOD",
                 min_per_class: int = 10) -> pd.DataFrame:
    """Per eligible stratum (>= min_per_class rows with label 1 AND label 0):
    stratum code, district, n1, n0, w = n1*n0, auc_s. Each stratum must lie in one
    district (strata nested in districts)."""
    df = pd.DataFrame({"s": np.asarray(stratum), "district": pool[district_col].to_numpy(),
                       "label": pool["label"].to_numpy(dtype=np.float64),
                       "score": pool["score"].to_numpy(dtype=np.float64)})
    if not np.isfinite(df["score"]).all():
        raise ValueError("non-finite score in the A1 pool")
    rows = []
    for s, g in df.groupby("s", sort=True):
        n1 = int(g["label"].sum())
        n0 = len(g) - n1
        if n1 < min_per_class or n0 < min_per_class:
            continue
        if g["district"].nunique() != 1:
            raise ValueError(f"stratum {s} spans several districts; LODO by district is not defined")
        rows.append(dict(stratum=s, district=g["district"].iloc[0], n1=n1, n0=n0,
                         w=float(n1) * float(n0),
                         auc_s=auc_point(g["score"].to_numpy(), g["label"].to_numpy())))
    return pd.DataFrame(rows, columns=["stratum", "district", "n1", "n0", "w", "auc_s"])


def strata_to_districts(st: pd.DataFrame) -> pd.DataFrame:
    """Aggregate stratum rows to districts: n1, n0 (summed row counts), n_strata,
    w = sum w_s, term = sum w_s auc_s / sum w_s."""
    g = st.assign(wa=st["w"] * st["auc_s"]).groupby("district", sort=True)
    tab = pd.DataFrame({"n1": g["n1"].sum(), "n0": g["n0"].sum(), "n_strata": g.size(),
                        "w": g["w"].sum(), "wa": g["wa"].sum()}).reset_index()
    tab["term"] = tab["wa"] / tab["w"]
    return tab.drop(columns="wa")


def weighted(tab: pd.DataFrame) -> float:
    """sum_k w_k term_k / sum_k w_k."""
    w = tab["w"].to_numpy(dtype=np.float64)
    return float((w * tab["term"].to_numpy(dtype=np.float64)).sum() / w.sum())


def equal_weight(tab: pd.DataFrame) -> float:
    """mean_k term_k (every district weight 1)."""
    return float(tab["term"].to_numpy(dtype=np.float64).mean())


def lodo(tab: pd.DataFrame) -> pd.DataFrame:
    """One row per district: the estimate without that district and its delta to the full estimate."""
    full = weighted(tab)
    rows = []
    for i, d in enumerate(tab["district"].tolist()):
        rest = tab.drop(index=tab.index[i])
        est = weighted(rest) if len(rest) else np.nan
        rows.append(dict(district_dropped=d, estimate_without=est, delta=est - full))
    return pd.DataFrame(rows)


def lodo_summary(lo: pd.DataFrame) -> dict:
    """min, max, the district whose removal gives each, and the district with the largest |delta|."""
    i_min, i_max = lo["estimate_without"].idxmin(), lo["estimate_without"].idxmax()
    i_abs = lo["delta"].abs().idxmax()
    return dict(lodo_min=float(lo.loc[i_min, "estimate_without"]),
                lodo_min_district=lo.loc[i_min, "district_dropped"],
                lodo_max=float(lo.loc[i_max, "estimate_without"]),
                lodo_max_district=lo.loc[i_max, "district_dropped"],
                most_influential_district=lo.loc[i_abs, "district_dropped"],
                most_influential_delta=float(lo.loc[i_abs, "delta"]))
