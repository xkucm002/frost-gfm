# TESSERA pipeline

Parallel to the AlphaEarth/GEE pipeline in `src/` (`01_*` .. `09_*`), using the
[TESSERA](https://github.com/ucam-eo/geotessera) satellite embeddings instead
of Google's AlphaEarth. All paths and dataset identity (`DATASET_VERSION`,
`DATASET_VARIANT`, years, embedding dimension, column naming) come from
`config_tessera.py`; no script should hard-code a path.

**Environment:** `.venv` (repo root, Python 3.14). `pip install geotessera
exactextract` installed cleanly with prebuilt wheels for Python 3.14 — no
separate `.venv-tessera` was needed. `geotessera==0.11.0`, `exactextract==0.3.0`.

## Scripts

| Script | Purpose | Inputs | Outputs |
|---|---|---|---|
| `config_tessera.py` | Shared constants and paths for all TESSERA scripts (not runnable). | — | — |
| `extract_lib.py` | Shared extraction logic (not runnable): group parcels by 0.1-degree TESSERA tile (`group_parcels_by_tile`), read+dequantise a tile-year window and compute `exactextract` coverage-weighted per-parcel band means + `n_pixels_weighted` (`extract_tile_year`), plus small helpers (`tile_key`, `atomic_write_parquet`, `part_is_readable`). Imported, unchanged, by both `t00_pilot.py` and `t01_extract.py` so they share identical, already-validated numerics. | — | — |
| `t00_pilot.py` | Pilot: report the dataset versions/variants `geotessera` knows about; document the failed v1.1/cambridge probe; probe + gate TESSERA coverage for Czechia under v1.1/dclimate (4 points x 2019-2024) and v2.0 default variant (3 points); extract TESSERA embeddings for district `OKRES_KOD==3704` (years 2023-2024) via `extract_lib`; run pilot sanity diagnostics (timing/disk extrapolation, `n_pixels_weighted`, L2 norms, 2023-vs-2024 distance by class, one-district SZIF AUC). | `data/processed/lpis_filtered_national.gpkg`, `data/processed/szif_ground_truth_by_dpb.csv`, TESSERA zarr store (network) | `results/tessera/t00_pilot/run_log.txt`, `results/tessera/t00_pilot/{coverage_probe,tile_year_timing}.csv`, `data/raw/tessera/v1.1_dclimate/pilot_okres3704.parquet` |
| `t01_extract.py` | National, resumable extraction: all 18,718 parcels x years 2019-2024, grouped by TESSERA tile (587 tiles nationally), via `extract_lib`. One part file per tile-year, written atomically; existing/readable parts are skipped (resumable across crashes/restarts, e.g. under `nohup`). Up to 4 retries with exponential backoff (2/4/8/16s) per tile-year and for opening the store; failures are logged and skipped, with a final list printed. Once all tile parts for a year exist, merges to `tessera_{year}.parquet` and validates (row count, unique/identical `ID_DPB` across years, no NaN, `n_pixels_weighted >= 1`, L2-norm summary). CLI: `--years` (default all), `--max-tiles N` (testing only), `--merge-only`. | `data/processed/lpis_filtered_national.gpkg`, TESSERA zarr store (network) | `results/tessera/t01_extract/run_log.txt`, `data/raw/tessera/v1.1_dclimate/parts/{year}_{tile}.parquet`, `data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet` |
| `t02_validate.py` | Full TESSERA validation, parallel to `src/04_validate_szif.py` (AEF) and `src/07_dose_response.py` (D1), plus a three-way comparison against AEF and Sentinel-2. Step 0: per-year NaN/`n_pixels_weighted<1` report (class/district/tile), a fresh **in-memory** re-read of the affected tile-years over the network to distinguish transient vs. source nodata (confirms source nodata — see "Validation results" below), then the 6-year validity rule (excludes parcels below 0.5x their own 6-year median coverage or with any-year NaN). Scores (cosine primary + Euclidean secondary; `d_mahal` once, via `common.embed_eval.stratified_auc`): `loo_d_y`/`d_raw`/`z_parcel`/`d_excess`/`d_mahal`. Analyses A-E (orchard AUC, pseudo-years, year-level descriptives, dose-response, 3-way comparison) and two figures. | `data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet`, `results/04_validate_szif/parcel_scores.csv`, `data/processed/frost_dose_parcels.csv`, `results/10_s2/S2_auc.csv` (read-only), TESSERA zarr store (network, Step 0 recheck only — never writes to `data/raw/`) | `results/tessera/t02_validate/run_log.txt`, `{step0_flagged_raw,step0_transient_recheck,excluded_parcels,tessera_parcel_scores,T_auc,T_pseudo_years,T_year_level,T_dose_response,COMPARE_models}.csv`, `figures/{compare_stratified_auc,year_level_aef_vs_tessera}.png` |

## Shared code

- `src/common/embed_eval.py` — `cosine_distance`, `make_weights`,
  `weighted_auc`, `auc_point`, `boot_aucs`, `ci95`, copied verbatim from
  `src/04_validate_szif.py` so AlphaEarth and TESSERA scores are evaluated
  with identical, already-validated numerics. `04_validate_szif.py` itself is
  untouched. `stratified_auc` (added by `t02_validate.py`, 2026-10-05) is a
  new function in the same module — district-stratified AUC (eligible
  districts: >=20 damaged and >=20 undamaged; point estimate = weighted mean
  of per-district AUCs, weight = n1*n0; 95% CI = bootstrap over eligible
  districts only, per-district AUCs held fixed) — factored out of the
  near-identical logic already duplicated in `src/10_s2_validate.py`
  (`stratified_and_pooled_auc`) and `src/07_dose_response.py` (D3). No
  existing function in `embed_eval.py` was changed.
- `src/tessera/extract_lib.py` — the tile-grouping + `read_region` +
  `exactextract` extraction logic validated in `t00_pilot.py` Step 4,
  factored out so `t01_extract.py` (national) calls exactly the same code
  as the pilot. Refactoring `t00_pilot.py` to call this module was verified
  to produce a byte-for-byte identical `pilot_okres3704.parquet` (max abs
  diff 0.0 across all embedding + `n_pixels_weighted` columns) to the
  pre-refactor run.

## Dataset variant decision (2026-10-05)

The original spec fixed `DATASET_VARIANT = "cambridge"`. `t00_pilot.py`'s
Step 3 coverage gate found that variant has **zero** coverage anywhere in
Czechia for any year 2019-2024 (confirmed: per `geotessera.registry.DATASETS`
it is a small regional test run — `"Cambridge test run"` — covering only the
area around Cambridge, UK; a direct probe there returns `valid` while every
Czech point returns `nodata`). The script stopped at that gate and reported
it instead of proceeding.

**Resolution:** `DATASET_VARIANT` was changed to **`dclimate`** — the
complete global v1.1 run (`geotessera.registry.DATASETS`: `"Complete global
run"`, zarr path `v1.1-dclimate`, model `https://geotessera.org/model/1.1`,
build `0.10.3`). The Step 3 gate was re-run and extended (4 probe points,
including one inside the South Moravian vineyards, x 6 years = 24 pairs) and
passed 24/24. Raw TESSERA data therefore lives under
`data/raw/tessera/v1.1_dclimate/`. The original (failing) cambridge probe is
kept in `results/tessera/t00_pilot/run_log.txt` as the documented reason for
the switch.

## Pilot results (district OKRES_KOD == 3704, years 2023-2024)

Full numbers in `results/tessera/t00_pilot/run_log.txt`; headline results:

- 7,387 parcels (7,023 vinice, 364 ovocný sad) across 21 TESSERA tiles.
- Wall time: mean 10.3 s/tile-year, 29.4 ms/parcel-year; extrapolated to the
  full national set (18,718 parcels x 6 years) ≈ **55 minutes**, ≈ **0.14 GB**
  on disk, ≈ **68 GB** of decoded array reads (network bytes are smaller —
  the store holds int8-quantised, compressed chunks; not exposed by the API).
- `n_pixels_weighted` (coverage-weighted pixel count): no parcel-years below
  1 pixel; median ≈ 46 (vinice) / 76 (ovocný sad).
- Parcel-mean embedding vectors have L2 norm ≈ 4.7-16.8 (median ≈ 6.1-6.3) —
  **TESSERA is not unit-normalised**, unlike AlphaEarth.
- One-district SZIF-label AUC (2023-2024 cosine distance, orchards only,
  n=364): 0.47 — explicitly a sanity check, not a result (single district,
  no spatial bootstrap).

## National extraction (`t01_extract.py`)

All 18,718 parcels, grouped by 0.1-degree TESSERA tile (**587 tiles**
nationally, vs. 21 for the OKRES_KOD==3704 pilot), x years 2019-2024 = up to
`587 x 6 = 3,522` tile-years.

**Resumability.** Each tile-year is written as its own part file,
`data/raw/tessera/v1.1_dclimate/parts/{year}_{tile_lon}_{tile_lat}.parquet`
(e.g. `2024_16.45_48.85.parquet`), via a temp-file-then-`os.replace` atomic
write (`extract_lib.atomic_write_parquet`). On every run, a part already on
disk and readable as a parquet file (`extract_lib.part_is_readable`) is
skipped **without any network call** — confirmed in testing: a second,
identical invocation completed in <1s and never logged "Opening TESSERA
store". This makes the script safe to run under `nohup` and resume after any
interruption (Ctrl-C, OOM, lost connection, laptop sleep, etc.).

**Network robustness.** Opening the store and each tile-year extraction get
up to 4 retries with exponential backoff (2s, 4s, 8s, 16s). A tile-year that
still fails is logged and skipped; the run continues with the next
tile-year, and a final list of failed tile-years is printed so a rerun of
the same command retries only those (everything else is skipped as already
done).

**Merge + validation.** Once *every* expected tile part for a year exists
(checked against the true national 587-tile set, independent of
`--max-tiles`), that year's parts are concatenated and written to
`data/raw/tessera/v1.1_dclimate/tessera_{year}.parquet` — columns `ID_DPB`,
`n_pixels_weighted`, `T000..T127`, all cast to `float32`. Validation then
runs over **every** `tessera_{year}.parquet` currently on disk (not just the
years touched by the current invocation, so the cross-year check becomes
meaningful as soon as 2+ years have been completed, across however many
separate runs that took): row count == 18,718, `ID_DPB` unique, identical
`ID_DPB` sets across all merged years, no NaN, `n_pixels_weighted >= 1`; plus
a min/median/max L2-norm print per year.

**CLI:**

```
python src/tessera/t01_extract.py [--years Y [Y ...]] [--max-tiles N] [--merge-only]
```

- `--years` — years to extract/merge (default: all of `config_tessera.YEARS`,
  i.e. 2019-2024).
- `--max-tiles N` — restrict to the first N tiles (sorted); **testing only**,
  never use for the real run (the merge step always checks completeness
  against the full 587-tile set, so a `--max-tiles`-limited run will
  correctly never trigger a merge).
- `--merge-only` — skip extraction; only attempt the merge + validation step
  (no network access).

Progress (`[i/total] ... elapsed=... ETA=...`) is printed per tile-year to
stdout and appended to `results/tessera/t01_extract/run_log.txt` (append
mode, since the script is designed to be stopped/resumed across multiple
invocations).

**Test performed (not the full run):**
`python src/tessera/t01_extract.py --years 2024 --max-tiles 1` extracted tile
`(12.25, 50.15)` (2 parcels) in ~20s, wrote
`data/raw/tessera/v1.1_dclimate/parts/2024_12.25_50.15.parquet` (2 rows: cols
`ID_DPB`, `n_pixels_weighted`, `T000..T127`), and correctly reported
"1/587 tile parts present -- NOT merging" (merge only fires once all 587
tiles for a year are done). Rerunning the identical command skipped the part
(<1s, no store opened) and reported "1 part(s) already present and readable
(will be skipped); 0 remaining". The full national run (3,522 tile-years,
extrapolated ≈ 40-55 minutes per the pilot, run under `nohup`) was
intentionally **not** started by this change.

## Validation (`t02_validate.py`, 2026-10-05)

Full numbers in `results/tessera/t02_validate/run_log.txt`; headline results:

**Step 0 — validity filter.** Raw per-year check found 25 flagged
parcel-year rows: 1 in 2020 (`n_pixels_weighted<1`) and 24 in 2021 (15 with
NaN embeddings, 24 with `n_pixels_weighted<1`), spanning 6 tile-years across
5 distinct tiles (one tile, `(18.35, 49.35)`, recurs in both 2020 and 2021 —
the same single orchard parcel, `ID_DPB=[redacted: parcel ID]`, `OKRES_KOD=3810`). A fresh
**in-memory** re-read of exactly those 6 tile-years (network, `extract_lib`,
nothing written to `data/raw/`) reproduced every one of the 25 old
NaN/low-coverage values bit-for-bit — confirmed **source** nodata (real
missing/invalid TESSERA pixels for those tile-years), not a transient read
error; see `step0_transient_recheck.csv`. The 6-year validity rule (no NaN in
any year AND `n_pixels_weighted >= 0.5x` the parcel's own 6-year median, in
every year) then excluded **85 / 18,718 parcels (0.45%)**: 42 vinice (0.37%),
35 chmelnice (1.43%), 8 ovocný sad (0.17%) — see `excluded_parcels.csv`.
L2-norm range per year is materially unaffected by the filter (e.g. 2021:
before = `nan` due to the 15 NaN rows; after = min 4.84 / median 7.22 / max
24.35). **18,633 valid parcels** carry through every analysis below.

**Scores.** `d_mahal`'s Ledoit-Wolf fit (pooled valid-orchard baseline change
vectors, 23,960 x 128) has shrinkage ≈ 0.0016 — much lower than AEF's
64-dimensional fit (TESSERA's 128-dim space needs less regularisation
relative to n here).

**A — orchard AUC (`T_auc.csv`).** TESSERA `d_raw` (cosine, the primary
score) reaches **stratified AUC 0.580** `[0.532, 0.616]` — clearly above the
AEF reference row recomputed on the identical valid-orchard population
(`d_raw` cosine: 0.519 `[0.477, 0.566]`). `z_parcel`/`d_excess` and the
Euclidean variants are all close to 0.50 (no signal once baseline variance or
Euclidean's scale sensitivity is introduced); `d_mahal` ≈ 0.506.

**B — pseudo-years (`T_pseudo_years.csv`).** The real-event year (2024,
`d_raw`, AUC 0.580) is the single highest of the six pseudo-/real-event AUCs
(2019-2023 `loo_d_y`: 0.527-0.577) — directionally consistent with a genuine
signal, though the baseline years are not far behind (same caveat as AEF's
own negative control: year-to-year phenological variance is of comparable
magnitude to the frost-event signal).

**C — year-level pattern (`T_year_level.csv`) / figure.**
`year_level_aef_vs_tessera.png` shows AEF and TESSERA **co-spike in the same
year for the same class** in several places (most strikingly chmelnice,
2021 — both median distances jump far above every other year), even though
the two embedding sources are entirely independent (different
model/training, different native dimensionality) — cross-source agreement
on *when* the anomaly is, even though their stratified-AUC performance on
the frost *label* differs.

**D — dose-response (`T_dose_response.csv`).** 144 rows (3 classes x 6 years
x {3 M0-terms, 5 M1-terms}). 1 of the 18 class-year combinations' M1 fit
needed a degenerate lbfgs retry rejected (chmelnice/2019; flagged
`degenerate_retry_rejected=True`, treat as lower-confidence, same pathology
`07_dose_response.py` documents for AEF). `tmi_fdd_z` (M1 main effect / its
interaction with `gdd_z`) is a statistically significant improvement over M0
(LRT) in most, but not all, class-years — see the CSV for exact
coefficients/CIs/AIC/LRT per class-year.

**E — three-way comparison (`COMPARE_models.csv` /
`compare_stratified_auc.png`).** On orchards, TESSERA `d_raw` (cosine) is the
only row of the 23 whose 95% CI excludes 0.5 entirely; every AEF and
Sentinel-2 row (all 12 Sentinel-2 vegetation-index/window/type combinations)
straddles 0.5. **Read
with caution**: the AEF/TESSERA rows share the TESSERA-valid orchard
population (n=4,792) by construction, but Sentinel-2 uses its own,
differently-sized NOBS<2-filtered population per score (n=4,072-4,796,
noted per-row in `parcel_set_note`) — the three are not on an identical
population and this is *not* a controlled head-to-head.
