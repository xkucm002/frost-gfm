# Copied to tools/manuscript/ in the release audit (2026-12-04): only the path lines marked [release] changed (README.md).
"""1a: share of the positive-control stratum weight (n1*n0) by class, AEF and TESSERA.

Population, positives, negatives, pool, stratification and bootstrap exactly as the A1
primary analysis of the final run R2b (src/13_controls_ci.py part3_a1_aef and
src/tessera/t05_controls_ci.py at commit 65461fe; helper modules copied verbatim from
65461fe into scripts/vendor/). Inputs are read from runs/R2b_20261027 only (read-only).

Reproduction gate (before any new number is reported):
  - overall AUC, two-stage CI, n strata, n_pos, n_neg equal A1_positive_control.csv
    (primary row, parcel_mean_cosine);
  - district 3704 weight share equals 15_district_influence/district_weights.csv (A1).
New quantity (descriptive, no estimate/interval/test): sum of n1*n0 over eligible strata of
each class / total; and share of district 3704 within each class.

Run: PYTHONDONTWRITEBYTECODE=1 .venv/bin/python <this file>
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # [release] was an absolute repo path
RUN = ROOT / "runs" / "R2b_20261027"
os.environ["FROST_ROOT"] = str(ROOT)
os.environ["FROST_OUT"] = str(RUN)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "calc_1a_vendor"))  # [release] was HERE / "vendor"
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import controls  # noqa: E402

OUT = HERE / "out"  # [release] was HERE.parent / "calc" / "out"
OUT.mkdir(parents=True, exist_ok=True)
PROC = RUN / "data" / "processed"
RES = RUN / "results"

ID, CLS, DIST = "ID_DPB", "KULTURANAZ", "OKRES_KOD"
EVENT_YEAR = 2024
LEVELS_FULL = [("Y", "OKRES_KOD", "KULTURANAZ"), ("Y", "OKRES_KOD"), ("Y",)]
MIN_PER_STRATUM, MIN_ELIG, N_BOOT, SEED = 10, 5, 2000, 42
PRIMARY = (2020, 2024)
BRECLAV_CODE = 3704  # code only; the name is taken from the manuscript text, see report
COLS = {"AEF": ("loo_d_{y}", "d_raw"), "TESSERA": ("loo_d_{y}_cosine", "d_raw_cosine")}
REF = {"AEF": RES / "13_controls_ci" / "A1_positive_control.csv",
       "TESSERA": RES / "tessera" / "t05_controls_ci" / "A1_positive_control.csv"}

lines: list[str] = []


def log(*a) -> None:
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def load_meta(model: str) -> pd.DataFrame:
    cp = pd.read_csv(PROC / "common_population.csv")
    common = set(cp.loc[cp["in_common"], ID])
    if model == "AEF":
        m = pd.read_csv(RES / "04_validate_szif" / "parcel_scores.csv")
        assert set(m.loc[m["in_common"], ID]) == common
        m = m[m["in_common"]].reset_index(drop=True)
    else:
        m = pd.read_csv(RES / "tessera" / "t02_validate" / "tessera_parcel_scores.csv")
        assert set(m[ID]) == common
    assert m[ID].is_unique
    return m


def main() -> None:
    dates_full = controls.load_lpis_dates_csv(PROC / "lpis_dates.csv", PROC / "lpis_filtered_national.gpkg",
                                              log=lambda *a: None)
    dw = pd.read_csv(RES / "15_district_influence" / "district_weights.csv", float_precision="round_trip")
    rows = []
    for model in ("AEF", "TESSERA"):
        meta = load_meta(model)
        dates = dates_full[dates_full[ID].isin(set(meta[ID]))].reset_index(drop=True)
        pos = dates.loc[dates["culture_change"] & dates["change_year"].notna(), [ID, DIST, CLS, "change_year"]].copy()
        pos["change_year"] = pos["change_year"].astype(int)
        pos = pos[pos["change_year"].between(*PRIMARY)].reset_index(drop=True)
        neg = dates.loc[dates["stable_full"], [ID, DIST, CLS]].copy()
        loo, ev = COLS[model]
        fn = controls.a1_score_fn_parcel_mean(meta.set_index(ID), loo, ev, EVENT_YEAR)
        pool = controls.build_a1_pool(pos, neg, "change_year", fn)
        n_nan = int(pool["score"].isna().sum())
        pool = pool.dropna(subset=["score"]).reset_index(drop=True)
        log(f"[{model}] pool rows {len(pool) + n_nan} -> {len(pool)} after dropping {n_nan} NaN scores")
        sel = controls.select_stratification_level(pool, "label", LEVELS_FULL, MIN_PER_STRATUM, MIN_ELIG,
                                                   N_BOOT, SEED, log=lambda *a: None)
        res = controls.a1_cluster_auc(pool, sel, MIN_PER_STRATUM, N_BOOT, SEED)

        # --- reproduction gate -------------------------------------------------
        ref = pd.read_csv(REF[model], float_precision="round_trip")
        r = ref[(ref.score_source == "parcel_mean_cosine") & (ref.split_type == "overall")
                & (ref.change_years == "2020-2024 (primary, D6)")].iloc[0]
        n_pos, n_neg = int((pool.label == 1).sum()), int((pool.label == 0).sum())
        log(f"[{model}] level {sel['level_name']} strata {sel['n_eligible']} (ref {r.n_eligible_strata}); "
            f"n_pos {n_pos} (ref {r.n_pos}); n_neg {n_neg} (ref {r.n_neg})")
        for k in ("auc", "ci_low_two_stage", "ci_high_two_stage"):
            log(f"[{model}] {k}: recomputed {res[k]!r} ref {r[k]!r} |diff| {abs(res[k] - r[k]):.3e}")
        assert sel["n_eligible"] == r.n_eligible_strata and n_pos == r.n_pos and n_neg == r.n_neg
        assert abs(res["auc"] - r.auc) < 1e-12
        assert abs(res["ci_low_two_stage"] - r.ci_low_two_stage) < 1e-12
        assert abs(res["ci_high_two_stage"] - r.ci_high_two_stage) < 1e-12

        # --- stratum table ------------------------------------------------------
        g = pool.groupby(["Y", DIST, CLS])["label"].agg(n1="sum", n="count").reset_index()
        g["n0"] = g["n"] - g["n1"]
        st = g[(g.n1 >= MIN_PER_STRATUM) & (g.n0 >= MIN_PER_STRATUM)].copy()
        st["w"] = st.n1.astype(float) * st.n0.astype(float)
        assert len(st) == sel["n_eligible"]
        # weighted AUC from stratum AUCs (gate on the stratum table itself)
        aucs = []
        for _, s in st.iterrows():
            d = pool[(pool.Y == s.Y) & (pool[DIST] == s[DIST]) & (pool[CLS] == s[CLS])]
            sc, lb = d.score.to_numpy(), d.label.to_numpy()
            p, q = sc[lb == 1], sc[lb == 0]
            gt = (p[:, None] > q[None, :]).sum() + 0.5 * (p[:, None] == q[None, :]).sum()
            aucs.append(gt / (len(p) * len(q)))
        st["auc"] = aucs
        auc_w = float((st.auc * st.w).sum() / st.w.sum())
        log(f"[{model}] stratum-table weighted AUC {auc_w!r} vs ref {r.auc!r} |diff| {abs(auc_w - r.auc):.3e}")
        assert abs(auc_w - r.auc) < 1e-12
        tot = st.w.sum()
        bre = st[st[DIST] == BRECLAV_CODE].w.sum() / tot
        ref_bre = dw[(dw.model == model) & (dw.estimand == "A1") & (dw.OKRES_KOD == BRECLAV_CODE)].weight_share.iloc[0]
        log(f"[{model}] district {BRECLAV_CODE} share {bre!r} vs 15 district_weights {ref_bre!r} "
            f"|diff| {abs(bre - ref_bre):.3e}")
        assert abs(bre - ref_bre) < 1e-12
        # district totals equal 15 (all districts)
        dsum = st.groupby(DIST).w.sum()
        ref_d = dw[(dw.model == model) & (dw.estimand == "A1")].set_index("OKRES_KOD").weight
        assert set(dsum.index) == set(ref_d.index.astype(int)) and np.allclose(dsum.sort_index().values,
                                                                                ref_d.sort_index().values, rtol=0, atol=0)
        log(f"[{model}] GATE PASS")
        st.assign(model=model).to_csv(OUT / f"1a_strata_{model}.csv", index=False)

        # --- new descriptive quantity ------------------------------------------
        for cls, sc in st.groupby(CLS):
            w_c = sc.w.sum()
            w_cb = sc[sc[DIST] == BRECLAV_CODE].w.sum()
            rows.append(dict(model=model, klass=cls, n_strata=len(sc),
                             n_districts=sc[DIST].nunique(), n_pos=int(sc.n1.sum()), n_neg=int(sc.n0.sum()),
                             weight=w_c, share_of_total_weight=w_c / tot,
                             n_strata_3704=int((sc[DIST] == BRECLAV_CODE).sum()),
                             share_3704_within_class=w_cb / w_c, share_3704_class_of_total=w_cb / tot))
        log(f"[{model}] total weight {tot!r}; strata {len(st)} in {st[DIST].nunique()} districts")
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "1a_weight_by_class.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.precision", 12):
        log(out.to_string(index=False))
    (OUT / "1a_log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
