#!/usr/bin/env python
"""
05_robustness.py
Robustness checks on the AlphaEarth (AEF) vs SZIF frost-damage validation
carried out in 04_validate_szif.py.

R1 - Baseline without 2021: recompute the Step-2 scores using a 4-year
     baseline B4 = [2019, 2020, 2022, 2023] (drop 2021) and re-run the
     candidate-score AUC / pseudo-event-year analyses, compared to the
     5-year-baseline results of 04.

R2 - Is the 2021 signal a regional composition effect? District-stratified
     AUC (computed within each sufficiently-large district and pooled) vs
     plain pooled AUC, using the scores already computed by 04
     (parcel_scores.csv, 5-year baseline).

v2-F3: R1 and R2 use the common AEF/TESSERA orchard population
(parcel_scores.csv `in_common`); R2's eligible districts must equal
data/processed/common_eligible_districts.csv (written by 04).

Methodology is fixed by this spec; nothing here is tuned on the labels. Any
failed hard check aborts the run with a message (STOP-and-report, no
workarounds).

Reuse note on 04_validate_szif.py
----------------------------------
04_validate_szif.py's main() computation *is* guarded by
`if __name__ == "__main__":`, so importing the module would not, by itself,
execute Step 1-7. However, the module's top level runs unguarded code as
soon as it is imported, including

    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")

which truncates the existing results/04_validate_szif/run_log.txt the
instant the module is imported -- before main() is ever called, and
regardless of it. That would destroy the provenance of 04's already-run
analysis, which we were told not to touch. Because importing 04 therefore
has an unavoidable destructive side effect on 04's own output, we treat this
the same as "importing would run its analysis" and use the explicitly
provided fallback: the needed functions are copied verbatim below instead of
imported, and 04_validate_szif.py is not imported, executed, or edited.

Functions copied verbatim from src/04_validate_szif.py (identical code, only
this docstring/comment added): load_embeddings, cosine_distance,
make_weights, weighted_auc, auc_point, boot_aucs, ci95.
"""
import re
import sys
import glob
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scipy.stats import mannwhitneyu
from sklearn.covariance import LedoitWolf
from sklearn.metrics import roc_auc_score

# =============================================================================
# CONFIG
# =============================================================================
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # repo root, for config.py
from config import RAW_DIR, PROCESSED_DIR, RESULTS_DIR  # noqa: E402
CONFIG = dict(
    csv_dir=RAW_DIR / "gee_exports",
    szif_csv=PROCESSED_DIR / "szif_ground_truth_by_dpb.csv",
    parcel_scores_csv=RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv",
    a_auc_csv=RESULTS_DIR / "04_validate_szif" / "A_auc.csv",
    common_districts_csv=PROCESSED_DIR / "common_eligible_districts.csv",   # v2-F3
    a_pseudo_csv=RESULTS_DIR / "04_validate_szif" / "A_control_pseudo_years.csv",
    out_dir=RESULTS_DIR / "05_robustness",
    baseline_years_5yr=[2019, 2020, 2021, 2022, 2023],
    B4=[2019, 2020, 2022, 2023],
    event_year=2024,
    attr_year=2019,                      # LPIS attributes are taken from this year
    n_chunks=10,
    file_pattern="aef_national_{year}_chunk*.csv",
    emb_regex=r"^A\d{2}$",
    id_col="ID_DPB",
    meta_cols=["ID_DPB", "KULTURANAZ", "KU_KOD", "OKRES_KOD", "PRISL_OPZL",
               "SVAZITOST", "VYMERA", "VYSKA", "geom_area_m2",
               "stability_flag", "width_proxy_m"],
    orchard="ovocný sad",
    expected_rows=18718,
    expected_classes={"vinice": 11470, "ovocný sad": 4800, "chmelnice": 2448},
    n_boot=2000,
    seed=42,
    dpi=300,
    min_class_n_eligible=20,             # min damaged / undamaged orchards per eligible district
    n_top_districts_table=15,
)
OUT = CONFIG["out_dir"]
FIG = OUT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Logging (everything printed is also written to run_log.txt)
# =============================================================================
_LOG = None  # file handle; opened inside main() only (v2-F0: no write at import)
WARNINGS_SEEN = []


def log(*args):
    msg = " ".join(str(a) for a in args)
    print(msg)
    if _LOG is not None:
        _LOG.write(msg + "\n")
        _LOG.flush()


def fail(msg):
    log("\n*** HARD CHECK FAILED - ABORTING ***")
    log(msg)
    if _LOG is not None:
        _LOG.close()
    sys.exit(1)


def _showwarning(message, category, filename, lineno, file=None, line=None):
    text = f"WARNING [{category.__name__}] {message} ({Path(filename).name}:{lineno})"
    WARNINGS_SEEN.append(text)
    log(text)


warnings.simplefilter("always")
warnings.showwarning = _showwarning


def header(t):
    log("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


# =============================================================================
# --- verbatim copies from src/04_validate_szif.py (see module docstring) ---
# =============================================================================
def load_embeddings(csv_dir, years, emb_regex=r"^A\d{2}$"):
    """Return (ids, meta_df, {year: array[n, dim]}).

    ids      : sorted np.ndarray of ID_DPB, common to all years
    meta_df  : LPIS attributes of CONFIG['attr_year'], rows aligned to ids
    arrays   : per-year embeddings aligned to ids (same row order, same columns)
    meta_df.attrs carries loader diagnostics: rows_per_year, attr_mismatch,
    emb_columns, n_files_per_year.
    The loader runs the structural checks (files, unique ids, identical id sets).
    """
    cfg = CONFIG
    idc = cfg["id_col"]
    rx = re.compile(emb_regex)
    csv_dir = Path(csv_dir)
    emb_cols = None
    raw = {}           # year -> (meta_df, emb array) in file order
    rows_per_year, nfiles = {}, {}
    for y in years:
        files = sorted(glob.glob(str(csv_dir / cfg["file_pattern"].format(year=y))))
        nfiles[y] = len(files)
        if len(files) != cfg["n_chunks"]:
            fail(f"Year {y}: found {len(files)} chunk files, expected {cfg['n_chunks']}.")
        metas, embs = [], []
        for f in files:
            cols = list(pd.read_csv(f, nrows=0).columns)
            ecols = sorted(c for c in cols if rx.match(c))
            if not ecols:
                fail(f"{f}: no columns match emb_regex {emb_regex!r}.")
            if emb_cols is None:
                emb_cols = ecols
            elif ecols != emb_cols:
                fail(f"{f}: embedding columns differ from the first file.")
            df = pd.read_csv(f, usecols=ecols + cfg["meta_cols"])   # no .geo, no system:index
            metas.append(df[cfg["meta_cols"]])
            embs.append(df[ecols].to_numpy(dtype=np.float64))
        m = pd.concat(metas, ignore_index=True)
        e = np.vstack(embs)
        rows_per_year[y] = len(m)
        if not m[idc].is_unique:
            fail(f"Year {y}: {idc} is not unique "
                 f"({m[idc].duplicated().sum()} duplicates).")
        raw[y] = (m, e)

    # identical id sets
    ref_year = years[0]
    ref_set = set(raw[ref_year][0][idc])
    for y in years:
        s = set(raw[y][0][idc])
        if s != ref_set:
            fail(f"Year {y}: {idc} set differs from year {ref_year} "
                 f"(only in {y}: {len(s - ref_set)}, only in {ref_year}: {len(ref_set - s)}).")

    # align all years to one sorted ID order
    ids = np.array(sorted(ref_set))
    arrays, metas = {}, {}
    for y in years:
        m, e = raw[y]
        order = pd.Index(m[idc]).get_indexer(ids)
        assert (order >= 0).all()
        arrays[y] = e[order]
        metas[y] = m.iloc[order].reset_index(drop=True)
        assert (metas[y][idc].to_numpy() == ids).all()

    # attributes: taken from attr_year; compare every other year against it
    ay = cfg["attr_year"]
    meta_df = metas[ay].copy()
    mismatch = {}
    for y in years:
        if y == ay:
            continue
        for c in cfg["meta_cols"]:
            a, b = meta_df[c], metas[y][c]
            same = (a == b) | (a.isna() & b.isna())
            nbad = int((~same).sum())
            if nbad:
                mismatch[(y, c)] = nbad
    meta_df.attrs.update(rows_per_year=rows_per_year, attr_mismatch=mismatch,
                         emb_columns=emb_cols, n_files_per_year=nfiles)
    return ids, meta_df, arrays


def l2_normalise(a):
    """Row-wise a / |a| (v2-F8; same as src/common/embed_eval.l2_normalise)."""
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def cosine_distance(a, b):
    """Row-wise 1 - a.b / (|a||b|)."""
    na, nb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    return 1.0 - np.einsum("ij,ij->i", a, b) / (na * nb)


def make_weights(district_codes, n_boot, seed):
    """Spatial block bootstrap: resample districts with replacement.
    Returns W (n_boot x n_parcels) = number of times each parcel's district is drawn
    (a district drawn twice counts twice).  Same seed + same district set =>
    identical resamples, which is what makes the paired bootstrap paired."""
    D = int(district_codes.max()) + 1
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(D, np.full(D, 1.0 / D), size=n_boot)   # (n_boot, D)
    return counts[:, district_codes].astype(np.float64)


def weighted_auc(score, label, W):
    """Weighted AUC = P(score_damaged > score_undamaged) + 0.5 P(tie), vectorised
    over the rows of W (one replicate per row).  NaN where a replicate holds one
    class only."""
    order = np.argsort(score, kind="stable")
    s, lab, Ws = score[order], label[order], W[:, order]
    starts = np.flatnonzero(np.r_[True, s[1:] != s[:-1]])       # tie groups
    w1 = Ws * lab
    w0 = Ws * (1 - lab)
    g1 = np.add.reduceat(w1, starts, axis=1)
    g0 = np.add.reduceat(w0, starts, axis=1)
    below0 = np.cumsum(g0, axis=1) - g0
    num = (g1 * (below0 + 0.5 * g0)).sum(axis=1)
    den = w1.sum(axis=1) * w0.sum(axis=1)
    out = np.full(len(W), np.nan)
    ok = den > 0
    out[ok] = num[ok] / den[ok]
    return out


def auc_point(score, label):
    a = weighted_auc(score, label, np.ones((1, len(score))))[0]
    ref = roc_auc_score(label, score)
    assert abs(a - ref) < 1e-12, (a, ref)
    return ref


def boot_aucs(score, label, W):
    return weighted_auc(score, label, W)


def ci95(x):
    x = x[~np.isnan(x)]
    return np.percentile(x, 2.5), np.percentile(x, 97.5)


# =============================================================================
# MAIN
# =============================================================================
def main():
    global _LOG
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    cfg = CONFIG
    ORCH = cfg["orchard"]
    idc = cfg["id_col"]
    B4 = cfg["B4"]
    ev = cfg["event_year"]

    header("SETUP - reuse note")
    log("Functions copied verbatim from src/04_validate_szif.py (not imported): "
        "load_embeddings, cosine_distance, make_weights, weighted_auc, auc_point, "
        "boot_aucs, ci95.")
    log("Reason: 04_validate_szif.py's module top level runs "
        "`_LOG = open(OUT / \"run_log.txt\", \"w\")` unguarded, which truncates "
        "results/04_validate_szif/run_log.txt on mere import (before main() is "
        "ever called). To avoid touching 04's outputs, the module was not "
        "imported/executed; the small set of needed functions was copied "
        "instead, and src/04_validate_szif.py itself was not modified.")
    log("04_validate_szif.py itself was not imported, executed, or edited.")

    # =========================================================================
    # R1 - Baseline without 2021
    # =========================================================================
    header("R1 - STEP 0: reuse of 04's parcel_scores.csv as parcel metadata/labels")
    sc = pd.read_csv(cfg["parcel_scores_csv"])
    log(f"Loaded {cfg['parcel_scores_csv']} ({len(sc):,} rows)")
    if not sc[idc].is_unique:
        fail(f"parcel_scores.csv: {idc} is not unique.")
    if not sc[idc].is_monotonic_increasing:
        fail("parcel_scores.csv: ID_DPB is not sorted ascending; alignment with "
             "freshly loaded embeddings would be wrong.")
    cc = sc["KULTURANAZ"].value_counts().to_dict()
    log(f"Class counts in parcel_scores.csv: {cc}")
    if cc != cfg["expected_classes"]:
        fail(f"Class counts {cc} != expected {cfg['expected_classes']}.")
    if len(sc) != cfg["expected_rows"]:
        fail(f"parcel_scores.csv has {len(sc)} rows, expected {cfg['expected_rows']}.")

    header("R1 - STEP 1: load raw AEF embeddings for B4 + event year")
    years_needed = sorted(set(B4) | {ev})
    log(f"csv_dir = {cfg['csv_dir']}")
    log(f"Years loaded: {years_needed} (2021 excluded by design)")
    ids, meta_ld, E = load_embeddings(cfg["csv_dir"], years_needed, cfg["emb_regex"])
    LOADER_INFO = dict(meta_ld.attrs)
    dim = E[years_needed[0]].shape[1]
    log(f"Embedding columns matched by {cfg['emb_regex']!r}: {dim} "
        f"({LOADER_INFO['emb_columns'][0]}..{LOADER_INFO['emb_columns'][-1]})")
    log(f"Chunk files per year: {LOADER_INFO['n_files_per_year']}")
    for y in years_needed:
        n = LOADER_INFO["rows_per_year"][y]
        log(f"Year {y}: rows = {n:,}, {idc} unique = True")
        if n != cfg["expected_rows"]:
            fail(f"Year {y}: {n} rows, expected {cfg['expected_rows']}.")
    log(f"{idc} set identical across all {len(years_needed)} loaded years: True "
        f"(n = {len(ids):,})")
    for y in years_needed:
        if np.isnan(E[y]).any():
            fail(f"Year {y}: NaN in embedding columns.")
    log("No NaN in embedding columns (loaded years).")
    cc_ld = meta_ld["KULTURANAZ"].value_counts().to_dict()
    log(f"Class counts from freshly loaded embeddings (attr_year={cfg['attr_year']}): {cc_ld}")
    if cc_ld != cfg["expected_classes"]:
        fail(f"Freshly loaded class counts {cc_ld} != expected {cfg['expected_classes']}.")
    if LOADER_INFO["attr_mismatch"]:
        fail(f"LPIS attribute mismatches across loaded years: {LOADER_INFO['attr_mismatch']}")

    # Hard check: ids from the fresh load must match parcel_scores.csv exactly,
    # in the same order, so that E[y] rows can be indexed against sc rows.
    sc_ids = sc[idc].to_numpy()
    if not np.array_equal(ids, sc_ids):
        fail("ID_DPB set/order from freshly loaded embeddings does not match "
             "parcel_scores.csv; cannot align B4 embeddings with 04's metadata/labels.")
    log("ID_DPB from freshly loaded embeddings matches parcel_scores.csv exactly "
        "(same set, same sorted order): True")

    header("R1 - STEP 2: Scores per parcel, B4 baseline (2019,2020,2022,2023)")
    Eb4 = np.stack([E[y] for y in B4])                      # (4, n, dim)
    sum4 = Eb4.sum(axis=0)
    centroid_4 = sum4 / len(B4)
    loo_d_B4, delta_b4 = {}, {}
    for i, y in enumerate(B4):
        cen_m = (sum4 - Eb4[i]) / (len(B4) - 1)
        loo_d_B4[y] = cosine_distance(Eb4[i], cen_m)
    d_raw_B4 = cosine_distance(E[ev], centroid_4)
    # v2-F8: d_mahal_B4 on L2-normalised parcel vectors; cosine scores on raw vectors
    Eb4n = np.stack([l2_normalise(E[y]) for y in B4])
    sum4n = Eb4n.sum(axis=0)
    for i, y in enumerate(B4):
        delta_b4[y] = Eb4n[i] - (sum4n - Eb4n[i]) / (len(B4) - 1)
    delta_ev_B4 = l2_normalise(E[ev]) - sum4n / len(B4)
    LOO4 = np.column_stack([loo_d_B4[y] for y in B4])
    loo_mean4, loo_sd4 = LOO4.mean(axis=1), LOO4.std(axis=1, ddof=1)
    sd0 = loo_sd4 == 0
    log(f"Parcels with sd(loo_d) == 0 under B4 (z_parcel_B4 set to NaN): {int(sd0.sum())}")
    z_parcel_B4 = np.full(len(ids), np.nan)
    z_parcel_B4[~sd0] = (d_raw_B4[~sd0] - loo_mean4[~sd0]) / loo_sd4[~sd0]
    d_excess_B4 = d_raw_B4 - loo_mean4

    # v2-F3: common AEF/TESSERA population (parcel_scores.csv `in_common`)
    is_orch = ((sc["KULTURANAZ"] == ORCH) & sc["in_common"]).to_numpy()
    X4 = np.vstack([delta_b4[y][is_orch] for y in B4])       # pooled B4 change vectors
    log(f"Ledoit-Wolf fit on pooled B4 change vectors: {X4.shape[0]:,} x {X4.shape[1]} "
        f"({is_orch.sum():,} common orchards x {len(B4)} years); labels not used")
    lw4 = LedoitWolf().fit(X4)
    log(f"  LedoitWolf shrinkage = {lw4.shrinkage_:.6f}")
    dc4 = delta_ev_B4 - lw4.location_
    d_mahal_B4 = np.sqrt(np.einsum("ij,jk,ik->i", dc4, lw4.precision_, dc4))
    if not np.isfinite(d_mahal_B4).all():
        fail("Non-finite d_mahal_B4.")

    SCORES_B4 = {"d_raw_B4": d_raw_B4, "z_parcel_B4": z_parcel_B4,
                 "d_excess_B4": d_excess_B4, "d_mahal_B4": d_mahal_B4}
    sc4 = sc[[idc, "KULTURANAZ", "OKRES_KOD", "stable", "label", "in_common"]].copy()
    for y in B4:
        sc4[f"loo_d_{y}"] = loo_d_B4[y]
    for k, v in SCORES_B4.items():
        sc4[k] = v

    orch4 = sc4[(sc4["KULTURANAZ"] == ORCH) & sc4["in_common"]].reset_index(drop=True)  # v2-F3
    for k in SCORES_B4:
        if orch4[k].isna().any():
            fail(f"NaN in orchard B4 score {k}: {int(orch4[k].isna().sum())} parcels.")
    log(f"Orchards: {len(orch4):,} ({int(orch4['label'].sum())} damaged, "
        f"{int((1 - orch4['label']).sum())} undamaged); districts: {orch4['OKRES_KOD'].nunique()}")

    def subset_ctx(df):
        codes = pd.factorize(df["OKRES_KOD"])[0]
        W = make_weights(codes, cfg["n_boot"], cfg["seed"])
        return dict(df=df, label=df["label"].to_numpy(), W=W, ndist=int(codes.max()) + 1)

    ctx4 = {"all": subset_ctx(orch4),
            "stable": subset_ctx(orch4[orch4["stable"]].reset_index(drop=True))}

    def skipped(c):
        return int(np.isnan(weighted_auc(c["df"]["d_raw_B4"].to_numpy(), c["label"], c["W"])).sum())

    header("R1 - STEP 3: Analysis A on the four B4 scores (orchards)")
    rows = []
    for name, c in ctx4.items():
        df, lab = c["df"], c["label"]
        nd, nu = int(lab.sum()), int((1 - lab).sum())
        log(f"\nSubset '{name}': n_damaged={nd}, n_undamaged={nu}, districts={c['ndist']}, "
            f"bootstrap replicates skipped (one class only): {skipped(c)} / {cfg['n_boot']}")
        if nd == 0 or nu == 0:
            fail(f"Subset {name} has one class only.")
        for k in SCORES_B4:
            s = df[k].to_numpy()
            auc = auc_point(s, lab)
            lo, hi = ci95(boot_aucs(s, lab, c["W"]))
            p = mannwhitneyu(s[lab == 1], s[lab == 0], alternative="greater").pvalue
            rows.append(dict(subset=name, score=k, n_damaged=nd, n_undamaged=nu, auc=auc,
                             ci_low=lo, ci_high=hi, rank_biserial=2 * auc - 1, mwu_p=p))
    R1_auc = pd.DataFrame(rows)
    R1_auc.to_csv(OUT / "R1_auc.csv", index=False)
    log(R1_auc.to_string(index=False))

    header("R1 - STEP 3b: pseudo-event years under B4 (orchards, all)")
    c = ctx4["all"]
    rows = []
    for y in B4:
        s = c["df"][f"loo_d_{y}"].to_numpy()
        lo, hi = ci95(boot_aucs(s, c["label"], c["W"]))
        rows.append(dict(year=y, score_used=f"loo_d_{y}", auc=auc_point(s, c["label"]),
                         ci_low=lo, ci_high=hi))
    s = c["df"]["d_raw_B4"].to_numpy()
    lo, hi = ci95(boot_aucs(s, c["label"], c["W"]))
    rows.append(dict(year=ev, score_used="d_raw_B4", auc=auc_point(s, c["label"]),
                     ci_low=lo, ci_high=hi))
    R1_pseudo = pd.DataFrame(rows).sort_values("year").reset_index(drop=True)
    R1_pseudo.to_csv(OUT / "R1_pseudo_years.csv", index=False)
    log(R1_pseudo.to_string(index=False))

    header("R1 - STEP 4: descriptive per class under B4 (no tests)")
    rows = []
    for cls, g in sc4.groupby("KULTURANAZ"):
        for v in ["d_raw_B4"] + [f"loo_d_{y}" for y in B4]:
            q1, med, q3 = np.percentile(g[v], [25, 50, 75])
            rows.append(dict(KULTURANAZ=cls, n=len(g), variable=v, median=med,
                             q25=q1, q75=q3, iqr=q3 - q1))
    R1_descriptive = pd.DataFrame(rows)
    R1_descriptive.to_csv(OUT / "R1_descriptive.csv", index=False)
    log(R1_descriptive.to_string(index=False))

    header("R1 - STEP 5: R1 vs 04 (subset 'all', 5-year baseline vs B4)")
    A04 = pd.read_csv(cfg["a_auc_csv"])
    need_cols = {"subset", "score", "auc", "ci_low", "ci_high"}
    if not need_cols.issubset(A04.columns):
        fail(f"{cfg['a_auc_csv']} missing expected columns; has {list(A04.columns)}.")
    A04_all = A04[A04["subset"] == "all"].set_index("score")
    R1_all = R1_auc[R1_auc["subset"] == "all"].set_index("score")
    score_map = {"d_raw": "d_raw_B4", "z_parcel": "z_parcel_B4",
                 "d_excess": "d_excess_B4", "d_mahal": "d_mahal_B4"}
    rows = []
    for base_name, b4_name in score_map.items():
        if base_name not in A04_all.index:
            fail(f"Score {base_name!r} not found in {cfg['a_auc_csv']} (subset='all').")
        r04, rb4 = A04_all.loc[base_name], R1_all.loc[b4_name]
        rows.append(dict(score=base_name,
                         auc_5yr=r04["auc"], ci_low_5yr=r04["ci_low"], ci_high_5yr=r04["ci_high"],
                         auc_B4=rb4["auc"], ci_low_B4=rb4["ci_low"], ci_high_B4=rb4["ci_high"],
                         auc_diff_B4_minus_5yr=rb4["auc"] - r04["auc"]))
    R1_vs_04 = pd.DataFrame(rows)
    R1_vs_04.to_csv(OUT / "R1_vs_04.csv", index=False)
    log(R1_vs_04.to_string(index=False))

    # =========================================================================
    # R2 - Is the 2021 signal a regional composition effect?
    # =========================================================================
    header("R2 - STEP 0: eligible districts (>=20 damaged and >=20 undamaged orchards)")
    orch = sc[(sc["KULTURANAZ"] == ORCH) & sc["in_common"]].reset_index(drop=True)  # v2-F3
    g = orch.groupby("OKRES_KOD")["label"].agg(n1="sum", n="count")
    g["n0"] = g["n"] - g["n1"]
    m = cfg["min_class_n_eligible"]
    elig = g[(g["n1"] >= m) & (g["n0"] >= m)].reset_index()
    n_elig = len(elig)
    share_elig = elig["n"].sum() / len(orch)
    log(f"Orchard districts total: {g.shape[0]}; eligible (n_damaged>={m} and "
        f"n_undamaged>={m}): {n_elig}")
    log(f"Orchards covered by eligible districts: {int(elig['n'].sum()):,} / "
        f"{len(orch):,} ({share_elig:.4f})")
    if n_elig == 0:
        fail("No eligible districts found; cannot compute stratified AUC.")
    log(elig.to_string(index=False))

    elig_codes = elig["OKRES_KOD"].to_numpy()
    common_codes = pd.read_csv(cfg["common_districts_csv"])["OKRES_KOD"].to_numpy()
    if set(elig_codes.tolist()) != set(common_codes.tolist()):
        fail(f"v2-F3: eligible districts {sorted(elig_codes.tolist())} != "
             f"{cfg['common_districts_csv']} {sorted(common_codes.tolist())}.")
    log(f"Eligible districts equal {cfg['common_districts_csv'].name}: True (v2-F3)")
    n1_arr = elig["n1"].to_numpy(dtype=np.float64)
    n0_arr = elig["n0"].to_numpy(dtype=np.float64)
    K = len(elig_codes)
    orch_by_district = {dk: g_ for dk, g_ in orch.groupby("OKRES_KOD")}
    Wd = make_weights(np.arange(K), cfg["n_boot"], cfg["seed"])  # (n_boot, K) district bootstrap

    header("R2 - STEP 1: stratified vs pooled AUC, per year")
    scores_R2 = [("loo_d_2019", 2019), ("loo_d_2020", 2020), ("loo_d_2021", 2021),
                 ("loo_d_2022", 2022), ("loo_d_2023", 2023), ("d_raw", 2024)]
    for col, _ in scores_R2:
        if col not in orch.columns:
            fail(f"Column {col!r} not found in parcel_scores.csv.")

    orch_elig_mask = orch["OKRES_KOD"].isin(elig_codes)
    orch_elig = orch[orch_elig_mask]

    rows = []
    for col, yr in scores_R2:
        auc_k = np.array([auc_point(orch_by_district[dk][col].to_numpy(),
                                    orch_by_district[dk]["label"].to_numpy())
                          for dk in elig_codes])
        strat_point = float((auc_k * n1_arr * n0_arr).sum() / (n1_arr * n0_arr).sum())
        boot = (Wd @ (auc_k * n1_arr * n0_arr)) / (Wd @ (n1_arr * n0_arr))
        lo, hi = ci95(boot)
        pooled = auc_point(orch_elig[col].to_numpy(), orch_elig["label"].to_numpy())
        rows.append(dict(year=yr, score_used=col, n_eligible_districts=n_elig,
                         share_orchards_covered=share_elig, stratified_auc=strat_point,
                         ci_low=lo, ci_high=hi, pooled_auc=pooled))
    R2_stratified_auc = pd.DataFrame(rows).sort_values("year").reset_index(drop=True)
    R2_stratified_auc.to_csv(OUT / "R2_stratified_auc.csv", index=False)
    log(R2_stratified_auc.to_string(index=False))

    header("R2 - STEP 2: district table (15 districts with most orchards)")
    tab = orch.groupby("OKRES_KOD").agg(n_orchards=("label", "size"), n_damaged=("label", "sum"))
    tab["share_damaged"] = tab["n_damaged"] / tab["n_orchards"]
    med = orch.groupby("OKRES_KOD")[["loo_d_2021", "d_raw"]].median()
    med.columns = ["median_loo_d_2021", "median_d_raw"]
    tab = tab.join(med).sort_values("n_orchards", ascending=False)
    tab = tab.head(cfg["n_top_districts_table"]).reset_index()
    tab = tab[["OKRES_KOD", "n_orchards", "n_damaged", "share_damaged",
               "median_loo_d_2021", "median_d_raw"]]
    tab.to_csv(OUT / "R2_district_table.csv", index=False)
    log(tab.to_string(index=False))

    # =========================================================================
    # FIGURES
    # =========================================================================
    header("FIGURES")
    A_pseudo_5yr = pd.read_csv(cfg["a_pseudo_csv"])
    need_cols = {"year", "auc", "ci_low", "ci_high"}
    if not need_cols.issubset(A_pseudo_5yr.columns):
        fail(f"{cfg['a_pseudo_csv']} missing expected columns; has {list(A_pseudo_5yr.columns)}.")

    fig, ax = plt.subplots(figsize=(7, 5))
    dx = 0.12
    yerr5 = np.vstack([A_pseudo_5yr["auc"] - A_pseudo_5yr["ci_low"],
                       A_pseudo_5yr["ci_high"] - A_pseudo_5yr["auc"]])
    ax.errorbar(A_pseudo_5yr["year"] - dx, A_pseudo_5yr["auc"], yerr=yerr5, fmt="o",
               capsize=4, label="5-year baseline (04)", color="tab:blue")
    yerrB4 = np.vstack([R1_pseudo["auc"] - R1_pseudo["ci_low"],
                        R1_pseudo["ci_high"] - R1_pseudo["auc"]])
    ax.errorbar(R1_pseudo["year"] + dx, R1_pseudo["auc"], yerr=yerrB4, fmt="s",
               capsize=4, label="B4 baseline, no 2021 (R1)", color="tab:orange")
    ax.axhline(0.5, color="grey", ls="--", lw=1)
    ax.set_xticks(sorted(set(A_pseudo_5yr["year"]) | set(R1_pseudo["year"])))
    ax.set_xlabel("Year (2019-2023: loo_d_y pseudo-events; 2024: d_raw)")
    ax.set_ylabel("AUC (95% block-bootstrap CI)")
    ax.set_title("Pseudo-event-year AUC: 5-year baseline vs B4 (no 2021)")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(FIG / "R1_pseudo_years.png", dpi=cfg["dpi"])
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 5))
    yerr_s = np.vstack([R2_stratified_auc["stratified_auc"] - R2_stratified_auc["ci_low"],
                        R2_stratified_auc["ci_high"] - R2_stratified_auc["stratified_auc"]])
    ax.errorbar(R2_stratified_auc["year"], R2_stratified_auc["stratified_auc"], yerr=yerr_s,
               fmt="o-", capsize=4, label="stratified (within-district, pooled)",
               color="tab:blue")
    ax.plot(R2_stratified_auc["year"], R2_stratified_auc["pooled_auc"], "s--",
           label="pooled (unstratified), same eligible districts", color="tab:orange")
    ax.axhline(0.5, color="grey", ls="--", lw=1)
    ax.set_xticks(R2_stratified_auc["year"])
    ax.set_xlabel("Year (2019-2023: loo_d_y; 2024: d_raw)")
    ax.set_ylabel("AUC")
    ax.set_title(f"Stratified vs pooled AUC across {n_elig} eligible districts (orchards)")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(FIG / "R2_stratified_vs_pooled.png", dpi=cfg["dpi"])
    plt.close(fig)
    log("Saved R1_pseudo_years.png, R2_stratified_vs_pooled.png")

    header("DONE")
    log(f"Warnings raised during run: {len(WARNINGS_SEEN)}")
    for w in WARNINGS_SEEN:
        log("  " + w)
    _LOG.close()


if __name__ == "__main__":
    main()
