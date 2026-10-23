#!/usr/bin/env python
"""
04_validate_szif.py
Validate AlphaEarth (AEF) parcel embeddings against SZIF frost-damage labels
for orchards.  Methodology is fixed by specification; nothing here is tuned on
the labels.  Any failed hard check aborts the run with a message.

v2-F3: every orchard analysis runs on the common AEF/TESSERA population
(TESSERA-valid AND finite AEF in all six years; src/common/population.py).
Scores are still computed and saved for all 18,718 parcels; parcel_scores.csv
carries the flag `in_common`, and data/processed/common_population.csv /
common_eligible_districts.csv record the population. This script therefore
needs the merged TESSERA parquets (src/tessera/t01_extract.py --merge-only).
"""
import re
import sys
import glob
import itertools
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from scipy.stats import mannwhitneyu
from sklearn.covariance import LedoitWolf
from sklearn.metrics import roc_auc_score, roc_curve
import statsmodels.formula.api as smf

# =============================================================================
# CONFIG
# =============================================================================
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # repo root, for config.py
sys.path.insert(0, str(ROOT / "src"))  # for common/, tessera/ (v2-F3)
from config import RAW_DIR, PROCESSED_DIR, RESULTS_DIR  # noqa: E402
from common import population  # noqa: E402
from common.embed_eval import l2_normalise  # noqa: E402  (v2-F8)
from common.embed_eval import f10_scores  # noqa: E402  (v2-F10)
from tessera.config_tessera import RAW_DIR as TESSERA_DIR, EMB_COLS as TESSERA_EMB_COLS  # noqa: E402
CONFIG = dict(
    csv_dir=RAW_DIR / "gee_exports",
    szif_csv=PROCESSED_DIR / "szif_ground_truth_by_dpb.csv",
    out_dir=RESULTS_DIR / "04_validate_szif",
    years=[2019, 2020, 2021, 2022, 2023, 2024],
    baseline_years=[2019, 2020, 2021, 2022, 2023],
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
    expected_labelled=2222,              # v2-F6: +1 (ID_DPB [redacted: parcel ID], leading-zero key)
    min_class_n_eligible=20,             # v2-F3: district eligibility on the common orchard set
    n_boot=2000,
    seed=42,
    dpi=300,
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
# Loader (replaceable, e.g. by a TESSERA loader with the same return contract)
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


# =============================================================================
# Numerics
# =============================================================================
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
    years, base, ev = cfg["years"], cfg["baseline_years"], cfg["event_year"]
    ORCH = cfg["orchard"]
    idc = cfg["id_col"]

    # ---------------------------------------------------------------- Step 1
    header("STEP 1 - Load and verify")
    log(f"csv_dir = {cfg['csv_dir']}")
    ids, meta, E = load_embeddings(cfg["csv_dir"], years, cfg["emb_regex"])
    LOADER_INFO = dict(meta.attrs)          # meta.attrs is lost by later merges
    dim = E[years[0]].shape[1]
    log(f"Embedding columns matched by {cfg['emb_regex']!r}: {dim} "
        f"({LOADER_INFO['emb_columns'][0]}..{LOADER_INFO['emb_columns'][-1]})")
    log(f"Chunk files per year: {LOADER_INFO['n_files_per_year']}")

    # rows per year
    for y in years:
        n = LOADER_INFO["rows_per_year"][y]
        log(f"Year {y}: rows = {n:,}, {idc} unique = True")
        if n != cfg["expected_rows"]:
            fail(f"Year {y}: {n} rows, expected {cfg['expected_rows']}.")
    log(f"{idc} set identical across all {len(years)} years: True (n = {len(ids):,}); "
        "all years aligned to one sorted ID order")

    # NaN + norms
    for y in years:
        if np.isnan(E[y]).any():
            fail(f"Year {y}: NaN in embedding columns "
                 f"({int(np.isnan(E[y]).any(axis=1).sum())} rows).")
    log("No NaN in embedding columns (all years).")
    log("L2 norm per year (min / median / max):")
    for y in years:
        nr = np.linalg.norm(E[y], axis=1)
        log(f"  {y}: {nr.min():.6f} / {np.median(nr):.6f} / {nr.max():.6f}")
        if nr.min() <= 0:
            fail(f"Year {y}: zero-norm embedding, cosine distance undefined.")

    # class counts
    cc = meta["KULTURANAZ"].value_counts().to_dict()
    log(f"Class counts: {cc}")
    if cc != cfg["expected_classes"]:
        fail(f"Class counts {cc} != expected {cfg['expected_classes']}.")

    # labels
    szif = pd.read_csv(cfg["szif_csv"])
    need = ["ID_DPB", "szif_vymera_ha_total", "szif_n_komodit", "szif_komodity", "szif_n_zadatelu"]
    if list(szif.columns) != need:
        fail(f"SZIF columns {list(szif.columns)} != expected {need}.")
    if not szif[idc].is_unique:
        fail(f"SZIF file has duplicate {idc} ({szif[idc].duplicated().sum()}).")
    not_in_aef = int((~szif[idc].isin(ids)).sum())
    log(f"SZIF file: {len(szif):,} rows; IDs not present in AEF parcel set: {not_in_aef}")
    meta["label"] = meta[idc].isin(szif[idc]).astype(int)
    n_lab = int(meta["label"].sum())
    log(f"Labelled parcels (label = 1): {n_lab:,}")
    if n_lab != cfg["expected_labelled"]:
        fail(f"Labelled parcels = {n_lab}, expected {cfg['expected_labelled']}.")
    lab_cls = meta.loc[meta["label"] == 1, "KULTURANAZ"].value_counts().to_dict()
    log(f"Class of labelled parcels: {lab_cls}")
    if set(lab_cls) != {ORCH}:
        fail(f"Labelled parcels are not all in {ORCH!r}: {lab_cls}")
    meta = meta.merge(szif[[idc, "szif_vymera_ha_total"]], on=idc, how="left")
    assert (meta[idc].to_numpy() == ids).all()

    # v2-F3: common AEF/TESSERA population
    header("STEP 1b - Common population (v2-F3): TESSERA-valid AND finite AEF in all years")
    tv = population.load_tessera_validity(TESSERA_DIR, years, TESSERA_EMB_COLS, idc)
    if set(tv[idc]) != set(ids):
        fail(f"TESSERA parquets ({TESSERA_DIR}) {idc} set differs from the AEF set.")
    tv = tv.set_index(idc).loc[ids].reset_index()
    aef_finite = np.all([np.isfinite(E[y]).all(axis=1) for y in years], axis=0)
    meta["tessera_valid"] = tv["tessera_valid"].to_numpy()
    meta["aef_finite"] = aef_finite
    meta["in_common"] = meta["tessera_valid"] & meta["aef_finite"]
    log(f"TESSERA validity rule: no NaN in all {len(years)} years AND n_pixels_weighted >= "
        f"{population.VALIDITY_FRACTION} x own median (src/common/population.py)")
    log(f"TESSERA-valid: {int(meta['tessera_valid'].sum()):,}; AEF finite in all years: "
        f"{int(meta['aef_finite'].sum()):,}; common: {int(meta['in_common'].sum()):,} / {len(meta):,}")
    log("Excluded from the common population, by class:")
    log(pd.crosstab(meta["KULTURANAZ"], meta["in_common"]).to_string())
    is_common_orch = (meta["KULTURANAZ"] == ORCH).to_numpy() & meta["in_common"].to_numpy()
    lab_c = meta.loc[is_common_orch, "label"].to_numpy()
    log(f"Common orchards: {int(is_common_orch.sum()):,} ({int(lab_c.sum())} claimed / "
        f"{int((1 - lab_c).sum())} unclaimed); claimed orchards outside the common set: "
        f"{int(((meta['KULTURANAZ'] == ORCH) & ~meta['in_common'] & (meta['label'] == 1)).sum())}")
    elig_common = population.eligible_districts(
        lab_c, meta.loc[is_common_orch, "OKRES_KOD"].to_numpy(), cfg["min_class_n_eligible"])
    log(f"Eligible districts on the common orchard set (>= {cfg['min_class_n_eligible']} claimed "
        f"AND unclaimed): {len(elig_common)} -> {elig_common.tolist()}")
    meta[[idc, "KULTURANAZ", "OKRES_KOD", "label", "tessera_valid", "aef_finite", "in_common"]].to_csv(
        PROCESSED_DIR / "common_population.csv", index=False)
    pd.DataFrame({"OKRES_KOD": elig_common}).to_csv(
        PROCESSED_DIR / "common_eligible_districts.csv", index=False)
    log(f"Saved {PROCESSED_DIR / 'common_population.csv'} and common_eligible_districts.csv")

    # stability flag
    vc = meta["stability_flag"].value_counts()
    log(f"Unique stability_flag values: {vc.to_dict()}")
    log("stability_flag x KULTURANAZ:")
    log(pd.crosstab(meta["KULTURANAZ"], meta["stability_flag"]).to_string())
    changed = [v for v in vc.index if "chang" in str(v).lower()]
    if len(changed) != 1:
        fail(f"Cannot identify exactly one 'changed after 2019' value among {list(vc.index)}.")
    meta["stable"] = meta["stability_flag"] != changed[0]
    log(f"Mapping used: stable = (stability_flag != {changed[0]!r}); "
        f"stable values = {[v for v in vc.index if v != changed[0]]}")
    log(f"stable counts: {meta['stable'].value_counts().to_dict()}")

    # metadata NaN / attribute consistency
    na = meta[cfg["meta_cols"]].isna().sum()
    log(f"NaN counts in LPIS attributes ({cfg['attr_year']}): "
        f"{na[na > 0].to_dict() if (na > 0).any() else 'none'}")
    mm = LOADER_INFO["attr_mismatch"]
    if mm:
        log(f"LPIS attribute mismatches vs {cfg['attr_year']} (year, column): {mm}")
        fail("LPIS attributes are not identical across years (see above).")
    log(f"LPIS attributes identical across all years for every {idc}: True "
        f"(compared {len(cfg['meta_cols'])} columns x {len(years) - 1} years)")
    if na.any():
        fail("NaN in LPIS attributes; would force silent row dropping downstream.")

    # ---------------------------------------------------------------- Step 2
    header("STEP 2 - Scores per parcel")
    # NOTE: loo distances use 4-year centroids and d_raw a 5-year centroid, so
    # z_parcel and d_excess compare scores with different reference sets.
    # v2-F1: the matched scores below fix this (m_Y uses the same reference
    # years B minus {Y} as p_Y = loo_d_Y); d_raw / z_parcel / d_excess are kept
    # as descriptive scores.
    Eb = np.stack([E[y] for y in base])                     # (5, n, dim)
    sum5 = Eb.sum(axis=0)
    centroid5 = sum5 / len(base)                            # not renormalised
    loo_d, delta_b, m_d = {}, {}, {}
    for i, y in enumerate(base):
        cen_m = (sum5 - Eb[i]) / (len(base) - 1)
        loo_d[y] = cosine_distance(Eb[i], cen_m)            # p_Y
        m_d[y] = cosine_distance(E[ev], cen_m)              # m_Y (v2-F1)
    d_raw = cosine_distance(E[ev], centroid5)
    # v2-F8: d_mahal uses change vectors of L2-normalised parcel vectors (AEF parcel
    # means have norms 0.898-0.999); the cosine scores above use the raw vectors.
    Ebn = np.stack([l2_normalise(E[y]) for y in base])
    sum5n = Ebn.sum(axis=0)
    for i, y in enumerate(base):
        delta_b[y] = Ebn[i] - (sum5n - Ebn[i]) / (len(base) - 1)
    delta_ev = l2_normalise(E[ev]) - sum5n / len(base)
    log("v2-F8: d_mahal computed on L2-normalised parcel vectors; cosine scores on raw vectors")
    LOO = np.column_stack([loo_d[y] for y in base])
    loo_mean, loo_sd = LOO.mean(axis=1), LOO.std(axis=1, ddof=1)
    sd0 = loo_sd == 0
    log(f"Parcels with sd(loo_d) == 0 (z_parcel, z_m set to NaN): {int(sd0.sum())}")
    z_parcel = np.full(len(ids), np.nan)
    z_parcel[~sd0] = (d_raw[~sd0] - loo_mean[~sd0]) / loo_sd[~sd0]
    d_excess = d_raw - loo_mean
    # v2-F1 matched event scores
    d_event_m = np.column_stack([m_d[y] for y in base]).mean(axis=1)
    z_m = np.full(len(ids), np.nan)
    z_m[~sd0] = (d_event_m[~sd0] - loo_mean[~sd0]) / loo_sd[~sd0]
    d_excess_m = d_event_m - loo_mean
    log("v2-F1: m_Y = cos_dist(e_2024, c_-Y); d_event_m = mean_Y m_Y; "
        "z_m = (d_event_m - mean p_Y) / sd(p_Y, ddof=1); d_excess_m = d_event_m - mean p_Y")

    is_orch = is_common_orch                                # v2-F3: common orchards only
    X = np.vstack([delta_b[y][is_orch] for y in base])      # pooled baseline changes
    log(f"Ledoit-Wolf fit on pooled baseline change vectors: {X.shape[0]:,} x {X.shape[1]} "
        f"({is_orch.sum():,} common orchards x {len(base)} years); labels not used")
    lw = LedoitWolf().fit(X)
    log(f"  LedoitWolf shrinkage = {lw.shrinkage_:.6f}")
    dc = delta_ev - lw.location_
    d_mahal = np.sqrt(np.einsum("ij,jk,ik->i", dc, lw.precision_, dc))
    if not np.isfinite(d_mahal).all():
        fail("Non-finite d_mahal.")

    SCORES = {"d_event_m": d_event_m, "z_m": z_m, "d_excess_m": d_excess_m,   # v2-F1
              "d_raw": d_raw, "z_parcel": z_parcel, "d_excess": d_excess, "d_mahal": d_mahal}
    sc = meta[[idc, "KULTURANAZ", "OKRES_KOD", "VYSKA", "SVAZITOST", "geom_area_m2",
               "width_proxy_m", "stability_flag", "stable", "label",
               "szif_vymera_ha_total", "tessera_valid", "in_common"]].copy()
    for y in base:
        sc[f"loo_d_{y}"] = loo_d[y]
    for y in base:
        sc[f"m_d_{y}"] = m_d[y]                             # v2-F1
    for k, v in SCORES.items():
        sc[k] = v
    # v2-F10: first differences, placebo-2023 and excl-2021 matched scores (cosine);
    # evaluated in 13_controls_ci.py, not here
    for k, v in f10_scores(E, cosine_distance).items():
        sc[k] = v
    log("v2-F10: added fd_Y, plc_* (event 2023, B_p = 2019-2022) and x21_* "
        "(B' = 2019, 2020, 2022, 2023) cosine score columns")
    sc.to_csv(OUT / "parcel_scores.csv", index=False)
    log(f"Saved parcel_scores.csv ({len(sc):,} rows)")

    # ------------------------------------------------ orchard subsets/weights
    orch = sc[(sc["KULTURANAZ"] == ORCH) & sc["in_common"]].reset_index(drop=True)  # v2-F3
    for k in SCORES:
        if orch[k].isna().any():
            fail(f"NaN in orchard score {k}: {int(orch[k].isna().sum())} parcels "
                 "(would require dropping parcels).")
    if not (orch["d_raw"] > 0).all():
        fail("d_raw <= 0 among orchards; log(d_raw) undefined.")
    log(f"Common orchards: {len(orch):,} ({int(orch['label'].sum())} damaged, "
        f"{int((1 - orch['label']).sum())} undamaged); districts: {orch['OKRES_KOD'].nunique()}")

    def subset_ctx(df):
        codes = pd.factorize(df["OKRES_KOD"])[0]
        W = make_weights(codes, cfg["n_boot"], cfg["seed"])
        return dict(df=df, label=df["label"].to_numpy(), W=W, ndist=int(codes.max()) + 1)

    ctx = {"all": subset_ctx(orch),
           "stable": subset_ctx(orch[orch["stable"]].reset_index(drop=True))}

    def skipped(c):
        return int(np.isnan(weighted_auc(c["df"]["d_raw"].to_numpy(), c["label"], c["W"])).sum())

    # ---------------------------------------------------------------- Step 3
    header("STEP 3 - Analysis A: AUC of each score vs SZIF label (orchards)")
    log("NOTE: the Mann-Whitney p-value assumes independence of parcels (not satisfied: "
        "parcels are spatially clustered); the block-bootstrap CI is the primary uncertainty.")
    rows = []
    for name, c in ctx.items():
        df, lab = c["df"], c["label"]
        nd, nu = int(lab.sum()), int((1 - lab).sum())
        log(f"\nSubset '{name}': n_damaged={nd}, n_undamaged={nu}, districts={c['ndist']}, "
            f"bootstrap replicates skipped (one class only): {skipped(c)} / {cfg['n_boot']}")
        if nd == 0 or nu == 0:
            fail(f"Subset {name} has one class only.")
        for k in SCORES:
            s = df[k].to_numpy()
            auc = auc_point(s, lab)
            lo, hi = ci95(boot_aucs(s, lab, c["W"]))
            p = mannwhitneyu(s[lab == 1], s[lab == 0], alternative="greater").pvalue
            rows.append(dict(subset=name, score=k, n_damaged=nd, n_undamaged=nu, auc=auc,
                             ci_low=lo, ci_high=hi, rank_biserial=2 * auc - 1, mwu_p=p))
    A = pd.DataFrame(rows)
    A.to_csv(OUT / "A_auc.csv", index=False)
    log(A.to_string(index=False))

    # --------------------------------------------------------------- Step 3b
    header("STEP 3b - Negative control: pseudo-event years (orchards, all)")
    c = ctx["all"]
    rows = []
    for y in base:
        s = c["df"][f"loo_d_{y}"].to_numpy()
        lo, hi = ci95(boot_aucs(s, c["label"], c["W"]))
        rows.append(dict(year=y, score_used=f"loo_d_{y}", auc=auc_point(s, c["label"]),
                         ci_low=lo, ci_high=hi))
    s = c["df"]["d_raw"].to_numpy()
    lo, hi = ci95(boot_aucs(s, c["label"], c["W"]))
    rows.append(dict(year=ev, score_used="d_raw", auc=auc_point(s, c["label"]),
                     ci_low=lo, ci_high=hi))
    P = pd.DataFrame(rows)
    P.to_csv(OUT / "A_control_pseudo_years.csv", index=False)
    log(P.to_string(index=False))

    # ---------------------------------------------------------------- Step 4
    header("STEP 4 - Analysis C: paired block bootstrap of AUC differences (orchards, all)")
    boots = {k: boot_aucs(c["df"][k].to_numpy(), c["label"], c["W"]) for k in SCORES}
    points = {k: auc_point(c["df"][k].to_numpy(), c["label"]) for k in SCORES}
    rows = []
    for a, b in itertools.combinations(SCORES, 2):
        diff = boots[a] - boots[b]
        lo, hi = ci95(diff)
        rows.append(dict(score_a=a, score_b=b, auc_diff=points[a] - points[b],
                         ci_low=lo, ci_high=hi))
    C = pd.DataFrame(rows)
    C.to_csv(OUT / "C_auc_differences.csv", index=False)
    log(f"Same district resample used for both scores in each replicate; "
        f"skipped replicates: {skipped(c)} / {cfg['n_boot']}")
    log("auc_diff = AUC(score_a) - AUC(score_b)")
    log(C.to_string(index=False))

    # ---------------------------------------------------------------- Step 5
    header("STEP 5 - Analysis B: mixed model (orchards)")
    m = orch.copy()
    z = lambda x: (x - x.mean()) / x.std(ddof=1)
    m["VYSKA_z"] = z(m["VYSKA"])
    m["SVAZITOST_z"] = z(m["SVAZITOST"])
    m["log_area_z"] = z(np.log(m["geom_area_m2"]))
    m["width_z"] = z(m["width_proxy_m"])
    m["log_d"] = np.log(m["d_raw"])
    need_cols = ["log_d", "label", "VYSKA_z", "SVAZITOST_z", "log_area_z", "width_z",
                 "stable", "OKRES_KOD"]
    if m[need_cols].isna().any().any():
        fail("NaN in mixed-model inputs.")
    log(f"Covariates standardised within orchards (ddof=1). n = {len(m):,}, "
        f"groups (OKRES_KOD) = {m['OKRES_KOD'].nunique()}")
    forms = {"B1": "log_d ~ label + VYSKA_z + SVAZITOST_z + C(stable)",
             "B2": "log_d ~ label + VYSKA_z + SVAZITOST_z + C(stable) + log_area_z + width_z"}

    def fit(formula):
        def _fit(**kw):
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                res = smf.mixedlm(formula, m, groups=m["OKRES_KOD"]).fit(reml=False, **kw)
            return res, w
        res, w = _fit()
        conv_warn = [x for x in w if "onverg" in (x.category.__name__ + str(x.message))]
        for x in w:
            _showwarning(x.message, x.category, x.filename, x.lineno)
        retried = False
        if (not res.converged) or conv_warn:
            retried = True
            log("  Model did not converge cleanly (converged="
                f"{res.converged}, convergence warnings={len(conv_warn)}): "
                "retrying once with method='lbfgs'")
            res, w = _fit(method="lbfgs")
            for x in w:
                _showwarning(x.message, x.category, x.filename, x.lineno)
            if not res.converged:
                log("  !!! Model STILL not converged after lbfgs retry.")
        return res, retried

    txt, coef_rows = [], []
    for name, f in forms.items():
        log(f"\n--- {name}: {f}")
        res, retried = fit(f)
        log(f"  converged = {res.converged}; lbfgs retry used = {retried}")
        llf = res.llf
        aic = res.aic
        if not np.isfinite(aic):
            k = len(res.fe_params) + len(res.cov_re) + 1
            aic = -2 * llf + 2 * k
            log(f"  (statsmodels AIC not finite; computed -2*llf + 2*k with k={k})")
        log(f"  log-likelihood = {llf:.4f}; AIC = {aic:.4f}")
        ci = res.conf_int().loc[res.fe_params.index]
        for t in res.fe_params.index:
            coef_rows.append(dict(model=name, term=t, coef=res.fe_params[t],
                                  ci_low=ci.loc[t, 0], ci_high=ci.loc[t, 1],
                                  p=res.pvalues[t]))
        b, (lo, hi) = res.fe_params["label"], ci.loc["label"]
        log(f"  label coef = {b:.5f} [{lo:.5f}, {hi:.5f}]  ->  exp(coef) = {np.exp(b):.5f} "
            f"[{np.exp(lo):.5f}, {np.exp(hi):.5f}] (multiplicative effect on d_raw)")
        txt.append(f"##### {name}: {f}\nconverged={res.converged}; lbfgs retry={retried}; "
                   f"llf={llf:.4f}; AIC={aic:.4f}\n{res.summary()}\n")
    (OUT / "B_mixed_model.txt").write_text("\n\n".join(txt), encoding="utf-8")
    Bc = pd.DataFrame(coef_rows)
    Bc.to_csv(OUT / "B_coefficients.csv", index=False)
    log("\nFixed-effect coefficients (95% CI):")
    log(Bc.to_string(index=False))

    # ---------------------------------------------------------------- Step 6
    header("STEP 6 - Descriptive by class (no tests; common population, v2-F3)")
    rows = []
    for cls, g in sc[sc["in_common"]].groupby("KULTURANAZ"):
        for v in ["d_raw"] + [f"loo_d_{y}" for y in base]:
            q1, med, q3 = np.percentile(g[v], [25, 50, 75])
            rows.append(dict(KULTURANAZ=cls, n=len(g), variable=v, median=med,
                             q25=q1, q75=q3, iqr=q3 - q1))
    Dsc = pd.DataFrame(rows)
    Dsc.to_csv(OUT / "descriptive_by_class.csv", index=False)
    log(Dsc.to_string(index=False))

    # ---------------------------------------------------------------- Step 7
    header("STEP 7 - Figures")
    c = ctx["all"]
    fig, ax = plt.subplots(figsize=(6, 6))
    for k in SCORES:
        s = c["df"][k].to_numpy()
        fpr, tpr, _ = roc_curve(c["label"], s)
        ax.plot(fpr, tpr, label=f"{k} (AUC = {auc_point(s, c['label']):.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title("ROC: AEF scores vs SZIF frost-damage label (orchards)")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "roc_candidates.png", dpi=cfg["dpi"])
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 6))
    d0 = c["df"].loc[c["df"]["label"] == 0, "d_raw"]
    d1 = c["df"].loc[c["df"]["label"] == 1, "d_raw"]
    ax.boxplot([d0, d1], tick_labels=[f"undamaged\n(n={len(d0)})", f"damaged\n(n={len(d1)})"],
               showfliers=True)
    ax.set_ylabel(f"d_raw (cosine distance, {ev} vs {base[0]}-{base[-1]} centroid)")
    ax.set_title("d_raw by SZIF label (orchards)")
    fig.tight_layout()
    fig.savefig(FIG / "d_raw_by_label.png", dpi=cfg["dpi"])
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 5))
    yerr = np.vstack([P["auc"] - P["ci_low"], P["ci_high"] - P["auc"]])
    ax.errorbar(P["year"], P["auc"], yerr=yerr, fmt="o", capsize=4)
    ax.axhline(0.5, color="grey", ls="--", lw=1)
    ax.set_xticks(P["year"])
    ax.set_xlabel("Year (2019-2023: loo_d_y pseudo-events; 2024: d_raw)")
    ax.set_ylabel("AUC (95% block-bootstrap CI)")
    ax.set_title("Negative control: AUC by pseudo-event year (orchards)")
    fig.tight_layout()
    fig.savefig(FIG / "pseudo_year_auc.png", dpi=cfg["dpi"])
    plt.close(fig)
    log("Saved roc_candidates.png, d_raw_by_label.png, pseudo_year_auc.png")

    header("DONE")
    log(f"Warnings raised during run: {len(WARNINGS_SEEN)}")
    for w in WARNINGS_SEEN:
        log("  " + w)
    _LOG.close()


if __name__ == "__main__":
    main()
