#!/usr/bin/env python
"""
14_descriptives.py  (v2-F9c)

Descriptive numbers quoted in the manuscript that no other script computes:

C05  declared SZIF area / geometric parcel area for claimed orchards
     (szif_vymera_ha_total * 1e4 / geom_area_m2): median, quartiles, share > 1.05.
C14  2024: share of parcels whose whole primary-window frost dose (1 Apr - 15 May)
     falls inside the event window 17-27 Apr, i.e. dose_ev == dose
     (np.isclose, rtol 0, atol 1e-9), per class, for TMI (primary) and TPM.

Both are reported for all parcels and for the common AEF/TESSERA population
(parcel_scores.csv `in_common`, v2-F3). No label is used for C14; C05 uses
claimed orchards only. No AUC, no test.

Reads:  results/04_validate_szif/parcel_scores.csv, data/processed/frost_dose_parcels.csv
Writes: results/14_descriptives/{C05_declared_area_ratio.csv, C14_event_window_share.csv,
        run_log.txt}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # repo root, for config.py
from config import PROCESSED_DIR, RESULTS_DIR  # noqa: E402

CONFIG = dict(
    parcel_scores_csv=RESULTS_DIR / "04_validate_szif" / "parcel_scores.csv",
    frost_dose_csv=PROCESSED_DIR / "frost_dose_parcels.csv",
    out_dir=RESULTS_DIR / "14_descriptives",
    orchard="ovocný sad",
    event_year=2024,
    dose_pairs=[("tmi_fdd", "tmi_fdd_ev"), ("tpm_fdd", "tpm_fdd_ev")],
    atol=1e-9,
    ratio_threshold=1.05,
)
OUT = CONFIG["out_dir"]

_LOG = None  # opened inside main() only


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


def c05(ps):
    cfg = CONFIG
    rows = []
    for pop_name, pop in (("all", ps), ("common", ps[ps["in_common"]])):
        c = pop[(pop["label"] == 1) & (pop["KULTURANAZ"] == cfg["orchard"])]
        r = c["szif_vymera_ha_total"] * 1e4 / c["geom_area_m2"]
        n_nan = int(r.isna().sum())
        r = r.dropna()
        rows.append(dict(population=pop_name, n=len(r), n_nan_dropped=n_nan,
                         median=float(r.median()), q25=float(r.quantile(0.25)),
                         q75=float(r.quantile(0.75)),
                         share_gt_threshold=float((r > cfg["ratio_threshold"]).mean()),
                         threshold=cfg["ratio_threshold"]))
        log(f"C05 [{pop_name}] claimed orchards n={len(r)} (NaN dropped {n_nan}): "
            f"median={rows[-1]['median']!r} q25={rows[-1]['q25']!r} q75={rows[-1]['q75']!r}")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "C05_declared_area_ratio.csv", index=False)
    log(f"Saved {OUT / 'C05_declared_area_ratio.csv'}")


def c14(ps, fd):
    cfg = CONFIG
    f = fd[fd["year"] == cfg["event_year"]].merge(
        ps[["ID_DPB", "KULTURANAZ", "in_common"]], on="ID_DPB", how="left")
    if f["KULTURANAZ"].isna().any():
        fail("frost_dose_parcels.csv has parcels missing from parcel_scores.csv.")
    rows = []
    for dose, dose_ev in cfg["dose_pairs"]:
        n_nan = int(f[[dose, dose_ev]].isna().any(axis=1).sum())
        if n_nan:
            log(f"C14 {dose}: {n_nan} parcel(s) with NaN dose dropped")
        g = f.dropna(subset=[dose, dose_ev]).copy()
        g["eq"] = np.isclose(g[dose], g[dose_ev], rtol=0, atol=cfg["atol"])
        for pop_name, pop in (("all", g), ("common", g[g["in_common"]])):
            for cls, h in [("all classes", pop)] + list(pop.groupby("KULTURANAZ")):
                rows.append(dict(element=dose, population=pop_name, KULTURANAZ=cls, n=len(h),
                                 share_whole_dose_in_event_window=float(h["eq"].mean()),
                                 n_zero_window_dose=int((h[dose] == 0).sum())))
                log(f"C14 {dose} [{pop_name}] {cls}: n={len(h)} "
                    f"share={rows[-1]['share_whole_dose_in_event_window']!r}")
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "C14_event_window_share.csv", index=False)
    log(f"Saved {OUT / 'C14_event_window_share.csv'}")


def main():
    global _LOG
    OUT.mkdir(parents=True, exist_ok=True)
    _LOG = open(OUT / "run_log.txt", "w", encoding="utf-8")
    cfg = CONFIG
    log("14_descriptives.py - C05 and C14 (v2-F9c)")
    ps = pd.read_csv(cfg["parcel_scores_csv"])
    fd = pd.read_csv(cfg["frost_dose_csv"])
    need = ["ID_DPB", "KULTURANAZ", "label", "in_common", "szif_vymera_ha_total", "geom_area_m2"]
    missing = [c for c in need if c not in ps.columns]
    if missing:
        fail(f"parcel_scores.csv missing {missing}")
    if not ps["ID_DPB"].is_unique:
        fail("parcel_scores.csv: ID_DPB not unique")
    c05(ps)
    c14(ps, fd)
    log("DONE")
    _LOG.close()


if __name__ == "__main__":
    main()
