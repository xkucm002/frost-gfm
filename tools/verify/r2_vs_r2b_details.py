#!/usr/bin/env python3
"""Content checks for every file that differs between R2 and R2b (phase 3c, task 4a).

Checks (each prints PASS/FAIL lines with the numbers it used):
  1. run logs: identical after replacing the run-dir name; remaining differing lines printed;
  2. lpis_filtered_national_with_szif.gpkg: every SQLite table compared row by row (only
     gpkg_contents.last_change may differ); GeoDataFrame content, CRS and WKB geometry equal;
  3. both A2_stability.csv: same shape/columns; every differing cell is in column `score` of a
     `kind == pseudo` row; the new label equals loo_d_{year}[_cosine];
  4. 12 outputs (D16): n / n_damaged columns; parcel_mean rows of AGG_auc / AGG_contrast equal the
     13 MAIN rows d_raw / loo_d_Y / z_parcel / unmatched d_raw (string equality);
  5. COMPARE_aggregation.csv: TESSERA rows identical; AEF rows equal the same run's 12 AGG_verdict.csv;
  6. independent recomputation from aef_pixel_distances.parquet: tau (95th pct of orchard V0 pixel
     distances, 2019-2023) and the pmean_V0 2024 within-district AUC (weights n1*n0, districts with
     >= 20 claimed and >= 20 unclaimed) on (a) the 4,792 common orchards (-> R2b) and (b) all 4,800
     orchards (-> R2); also the same for the east-of-18 sensitivity is NOT recomputed (centroid rule
     not re-implemented here).

Usage:
  PYTHONPYCACHEPREFIX=/tmp/frost-gfm-pycache .venv/bin/python -B tools/verify/r2_vs_r2b_details.py \
      --a runs/R2_20261023 --b runs/R2b_20261027
Read-only.
"""
from __future__ import annotations

import argparse
import difflib
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ORCHARD = "ovocný sad"
LOGS = ["results/04_validate_szif/run_log.txt", "results/05_robustness/run_log.txt", "results/06_chmi/run_log.txt",
        "results/07_dose_response/run_log.txt", "results/10_s2/run_log.txt", "results/14_descriptives/run_log.txt",
        "results/tessera/t02_validate/run_log.txt", "results/13_controls_ci/run_log.txt",
        "results/tessera/t05_controls_ci/run_log.txt", "results/tessera/t04_aggregation_test/run_log.txt",
        "results/12_aggregation_test/run_log.txt", "results/12_aggregation_test/sens_excl_east18/run_log.txt"]


def t(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False)


def check_logs(a: Path, b: Path) -> None:
    print("== 1. run logs (run-dir name normalised to RUNID)")
    for rp in LOGS:
        la = (a / rp).read_text().replace(a.name, "RUNID").splitlines()
        lb = (b / rp).read_text().replace(b.name, "RUNID").splitlines()
        d = [x for x in difflib.unified_diff(la, lb, lineterm="", n=0) if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        print(f"{rp}: lines {len(la)} / {len(lb)}; differing lines after normalisation: {len(d)}")
        if rp.startswith("results/12_"):
            continue  # D16 content changes; summarised in 11_r2_vs_r2b.md from the diff
        for x in d:
            print("   " + x[:220])


def check_gpkg(a: Path, b: Path) -> None:
    print("== 2. lpis_filtered_national_with_szif.gpkg")
    rp = "data/processed/lpis_filtered_national_with_szif.gpkg"
    ca = sqlite3.connect(f"file:{a / rp}?mode=ro", uri=True)
    cb = sqlite3.connect(f"file:{b / rp}?mode=ro", uri=True)
    ta = [r[0] for r in ca.execute("select name from sqlite_master where type='table' order by name")]
    tb = [r[0] for r in cb.execute("select name from sqlite_master where type='table' order by name")]
    print(f"tables equal: {ta == tb} ({len(ta)})")
    for name in ta:
        ra = ca.execute(f'select * from "{name}"').fetchall()
        rb = cb.execute(f'select * from "{name}"').fetchall()
        cols = [c[1] for c in ca.execute(f'pragma table_info("{name}")')]
        if ra == rb:
            print(f"  {name}: {len(ra)} rows, identical")
            continue
        diffs = []
        for i, (x, y) in enumerate(zip(ra, rb)):
            for j, (u, v) in enumerate(zip(x, y)):
                if u != v:
                    diffs.append((i, cols[j], u, v))
        print(f"  {name}: {len(ra)} / {len(rb)} rows; differing cells {len(diffs)}: {diffs[:5]}")
    import geopandas as gpd
    ga, gb = gpd.read_file(a / rp), gpd.read_file(b / rp)
    print(f"GeoDataFrame shape {ga.shape} / {gb.shape}; columns equal {list(ga.columns) == list(gb.columns)}; "
          f"CRS equal {ga.crs == gb.crs} ({ga.crs.to_epsg()}); GeoDataFrame.equals {ga.equals(gb)}; "
          f"WKB equal {bool((ga.geometry.to_wkb() == gb.geometry.to_wkb()).all())}")


def check_a2(a: Path, b: Path) -> None:
    print("== 3. A2_stability.csv")
    for rp, suf in (("results/13_controls_ci/A2_stability.csv", ""), ("results/tessera/t05_controls_ci/A2_stability.csv", "_cosine")):
        da, db = t(a / rp), t(b / rp)
        assert da.shape == db.shape and list(da.columns) == list(db.columns)
        ne = da != db
        cells = [(i, c) for c in da.columns for i in da.index[ne[c]]]
        cols = sorted({c for _, c in cells})
        rows = sorted({i for i, _ in cells})
        kinds = sorted(set(da.loc[rows, "kind"]))
        ok_lab = all(db.loc[i, "score"] == f"loo_d_{int(float(db.loc[i, 'year']))}{suf}" for i in rows)
        old = sorted(set(da.loc[rows, "score"]))
        print(f"{rp}: shape {da.shape}; differing cells {len(cells)} in columns {cols}; rows {len(rows)} "
              f"(kind {kinds}; parcel_set {sorted(set(da.loc[rows, 'parcel_set']))}); R2 label {old}; "
              f"R2b label = loo_d_<year>{suf}: {ok_lab}; all other cells (incl. every number) string-equal: "
              f"{cols == ['score'] and kinds == ['pseudo']}")
        # every pseudo row changed?
        n_pseudo = int((da["kind"] == "pseudo").sum())
        print(f"   pseudo rows in file: {n_pseudo}; changed: {len(rows)}")


def check_12(a: Path, b: Path) -> None:
    print("== 4. 12 outputs (D16)")
    for run in (a, b):
        for sub in ("", "sens_excl_east18/"):
            c = t(run / f"results/12_aggregation_test/{sub}AGG_contrast.csv")
            print(f"{run.name} {sub or 'main'} AGG_contrast n/n_damaged/n_elig: "
                  + "; ".join(f"{r.score} {r.n}/{r.n_damaged}/{r.n_eligible_districts}" for r in c.itertuples()))
    m13 = t(b / "results/13_controls_ci/MAIN_auc_two_stage.csv")
    c13 = t(b / "results/13_controls_ci/MAIN_contrast.csv")
    for run in (a, b):
        ag = t(run / "results/12_aggregation_test/AGG_auc.csv")
        cols = ["n", "n_damaged", "auc", "ci_low_fixed", "ci_high_fixed", "ci_low_two_stage", "ci_high_two_stage"]
        res = []
        for _, r in ag[ag["score"].isin(["parcel_mean", "parcel_mean_z"])].iterrows():
            y = r["year"]
            if r["score"] == "parcel_mean":
                sc = "d_raw" if y == "2024" else f"loo_d_{y}"
            else:
                sc = "z_parcel"
            m = m13[(m13["model"] == "AEF") & (m13["score"] == sc) & (m13["metric"] == "cosine") & (m13["year"] == y)]
            if len(m) != 1:
                res.append(f"{r['score']} {y}: 13 row {sc} not unique ({len(m)})")
                continue
            eq = all(r[c] == m.iloc[0][c] for c in cols)
            res.append(f"{r['score']} {y} vs 13 {sc}: equal {eq}")
        print(f"{run.name} AGG_auc parcel_mean rows vs R2b 13 MAIN_auc_two_stage (cols {cols}): " + "; ".join(res))
        ac = t(run / "results/12_aggregation_test/AGG_contrast.csv")
        pm = ac[ac["score"] == "parcel_mean"].iloc[0]
        u = c13[(c13["model"] == "AEF") & (c13["contrast_type"] == "unmatched d_raw (v1, descriptive)")].iloc[0]
        cc = ["contrast", "auc_pseudo_mean", "ci_low_fixed", "ci_high_fixed", "ci_low_two_stage", "ci_high_two_stage", "n", "n_damaged", "auc_event"]
        print(f"{run.name} AGG_contrast parcel_mean vs 13 unmatched d_raw: "
              + ", ".join(f"{c} {pm[c] == u[c]}" for c in cc))


def check_compare(a: Path, b: Path) -> None:
    print("== 5. COMPARE_aggregation.csv")
    ca = t(a / "results/tessera/t04_aggregation_test/COMPARE_aggregation.csv")
    cb = t(b / "results/tessera/t04_aggregation_test/COMPARE_aggregation.csv")
    ta, tb = ca[ca["model"] == "TESSERA"].reset_index(drop=True), cb[cb["model"] == "TESSERA"].reset_index(drop=True)
    print(f"TESSERA rows {len(ta)} / {len(tb)}, identical: {ta.equals(tb)}; AEF rows {int((ca.model == 'AEF').sum())} / {int((cb.model == 'AEF').sum())}")
    for run, c in ((a, ca), (b, cb)):
        v = t(run / "results/12_aggregation_test/AGG_verdict.csv")
        ae = c[c["model"] == "AEF"].reset_index(drop=True)
        common = [x for x in ae.columns if x in v.columns and x != "model"]
        bool_cols = [x for x in common if x.startswith(("cond", "all_", "is_primary"))]
        num_cols = [x for x in common if x not in bool_cols and x != "score"]
        same_bool = all((ae[x] == v[x]).all() for x in bool_cols + ["score"])
        maxd = max(float((ae[x].astype(float) - v[x].astype(float)).abs().max()) for x in num_cols)
        print(f"{run.name}: COMPARE AEF rows vs own 12 AGG_verdict.csv: score/boolean cols equal {same_bool}; "
              f"numeric cols max |diff| {maxd!r} (COMPARE stores fewer digits)")
    # which booleans changed between R2 and R2b?
    va, vb = t(a / "results/12_aggregation_test/AGG_verdict.csv"), t(b / "results/12_aggregation_test/AGG_verdict.csv")
    for sub in ("", "sens_excl_east18/"):
        va = t(a / f"results/12_aggregation_test/{sub}AGG_verdict.csv")
        vb = t(b / f"results/12_aggregation_test/{sub}AGG_verdict.csv")
        bc = [x for x in va.columns if x.startswith(("cond", "all_"))]
        flips = [(va.loc[i, "score"], c, va.loc[i, c], vb.loc[i, c]) for i in va.index for c in bc if va.loc[i, c] != vb.loc[i, c]]
        print(f"AGG_verdict {sub or 'main'} boolean flips R2 -> R2b: {flips}")


def wauc(df: pd.DataFrame, score: str, districts: list[int] | None = None) -> tuple[float, int]:
    """Within-district AUC, weights n1*n0; eligible = >= 20 claimed and >= 20 unclaimed (NaN scores dropped)."""
    df = df.dropna(subset=[score])
    num = den = 0.0
    used = 0
    for k, d in df.groupby("OKRES_KOD"):
        pos = d.loc[d.label == 1, score].to_numpy(float)
        neg = d.loc[d.label == 0, score].to_numpy(float)
        if districts is not None and k not in districts:
            continue
        if districts is None and (len(pos) < 20 or len(neg) < 20):
            continue
        x = pos[:, None] - neg[None, :]
        auc = ((x > 0).sum() + 0.5 * (x == 0).sum()) / x.size
        num += len(pos) * len(neg) * auc
        den += len(pos) * len(neg)
        used += 1
    return num / den, used


def check_pixels(a: Path, b: Path) -> None:
    print("== 6. independent pixel recomputation (pmean_V0 2024, tau)")
    px = pd.read_parquet(b / "data/processed/agg/aef_pixel_distances.parquet",
                         columns=["ID_DPB"] + [f"d{y}" for y in range(2019, 2025)])
    pop = pd.read_csv(b / "data/processed/common_population.csv")
    elig = set(pd.read_csv(b / "data/processed/common_eligible_districts.csv")["OKRES_KOD"].astype(int))
    for label, run, sel in (("common orchards (R2b rule)", b, pop.in_common & (pop.KULTURANAZ == ORCHARD)),
                            ("all orchards (R2 rule)", a, pop.KULTURANAZ == ORCHARD)):
        orch = pop[sel][["ID_DPB", "OKRES_KOD", "label"]]
        p = px[px.ID_DPB.isin(orch.ID_DPB)]
        base = p[[f"d{y}" for y in range(2019, 2024)]].to_numpy().ravel()
        n_nan = int(np.isnan(base).sum())
        tau = float(np.percentile(base[~np.isnan(base)], 95))
        g = p.groupby("ID_DPB")["d2024"].agg(["mean", "count"])
        g.loc[g["count"] < 5, "mean"] = np.nan
        o = orch[orch.ID_DPB.isin(g.index)].merge(g["mean"].rename("pmean"), left_on="ID_DPB", right_index=True)
        auc, used = wauc(o, "pmean")
        auc_e, used_e = wauc(o, "pmean", sorted(elig))
        ref = t(run / "results/12_aggregation_test/AGG_auc.csv")
        ref = ref[(ref.score == "pmean_V0") & (ref.year == "2024") & (ref.kind == "raw")].iloc[0]
        tau_ref = (run / "results/12_aggregation_test/tau.txt").read_text().split()[2]
        print(f"{label}: orchards with pixel rows {o.ID_DPB.nunique()} (claimed {int(o.label.sum())}), pixel rows {len(p)}, "
              f"baseline NaN {n_nan}; tau {tau!r} vs {run.name} tau.txt {tau_ref}; pmean_V0 2024 AUC own-eligibility {float(auc)!r} "
              f"({used} districts), on common_eligible_districts {float(auc_e)!r} ({used_e}); {run.name} AGG_auc {ref['auc']} "
              f"(n {ref['n']}, n_damaged {ref['n_damaged']}); |diff| {float(abs(auc - float(ref["auc"])))!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", type=Path, required=True)
    ap.add_argument("--b", type=Path, required=True)
    x = ap.parse_args()
    check_logs(x.a, x.b)
    check_gpkg(x.a, x.b)
    check_a2(x.a, x.b)
    check_12(x.a, x.b)
    check_compare(x.a, x.b)
    check_pixels(x.a, x.b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
