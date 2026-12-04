# tools/manuscript — scripts behind manuscript tables and statements

These scripts compute the manuscript numbers that no pipeline step (`src/`) writes directly. They were
written during the manuscript review in working folders that are not published (`reports/results_digest/`
and a manuscript-review folder; both are listed in `.gitignore`). In the release audit (2026-12-04) they
were copied here **without any change of logic**: only the lines that name input / output paths changed;
each such line carries the comment `[release]`, and each script starts with a one-line comment that says
so. The docstrings still name the old output folders (`calc/out`, `reports/results_digest/...`); the
outputs now go to `tools/manuscript/out/`, which is not version-controlled.

All scripts read the archived final run `runs/R2b_20261027/` (and `compute_descriptives.py` also
`data/raw/s2_exports/`). These hold the parcel-level SZIF claim label and are **not published**, so the
scripts cannot be run from the public repository; their aggregated, disclosure-controlled outputs are in
`data/derived/manuscript/` (see `docs/DATA_DICTIONARY.md`).

## Scripts

| Script | Manuscript (v8) | Outputs (in `out/`) | Original sha256 (before the path edits) |
|---|---|---|---|
| `compute_descriptives.py` | Table 2 (via `b_` and `check_results.py`), Supplementary S7 (medians of the TESSERA p_Y by claim status, `c_`) and S8 (medians of the Sentinel-2 anomalies by claim status, `e_`, `m_`); `a_`, `f_`, `g_`, `i_` are further descriptives of the results digest | `descriptives/a_…m_*.csv`, `descriptives/compute_descriptives.log` | `ac272ec2b08159e4176bac45f1f07094d2248871fd625a93055546e6a31eaa8e` |
| `check_results.py` | Table 2 (`table2_exposure.csv`, rounded as printed); checks of the result statements | `table2_exposure.csv`, `results_checks.md` | `0d77ed6b766195a9122679c686d22934f335f91fc068199a2c35c54679fcae32` |
| `appA_check.py` | Supplementary S1 (numerical check of the attenuation relation, Table S1.1) | `appA_check.txt` | `7d91b134a16bedba4c34fa2ddbb634c9a65e3459ea25915b3dd18b462bbbf7c5` |
| `appB_rerun.py` | Supplementary S2, Table S2.1 (synthetic tests, 200 simulations per scenario, seed 42) | `appB_per_sim.csv`, `appB_summary.csv`, `appB_run.log` | `2da4229ec99749d4254077cd7c470532e6eb371819b461900ac012cf2069d069` |
| `appD_tables.py` | Supplementary S4, Tables S4.1–S4.3 (per-year frost-dose model statistics) | `appD_long.csv`, `appD_checks.txt` | `72379bce23f801f07d1a23ade19d86e45b117281b73cc11709716012d3e0e6e0` |
| `calc_1a_a1_class_weights.py` | Supplementary S10 (stratum weight of the positive control by class: vineyards 96.7%, hop gardens 2.7%, orchards 0.6%) | `1a_strata_AEF.csv`, `1a_strata_TESSERA.csv`, `1a_weight_by_class.csv`, `1a_log.txt` | `87659ed5011750c3816164a2385278bf13a31282362261b072b2c273ce15ebdf` |

Vendored code (unchanged copies, as the scripts import them):

- `appB_vendor/`: `test_v2_F1_65461fe.py` and `test_v2_F10_65461fe.py` equal `tools/verify/test_v2_F1.py`
  and `test_v2_F10.py` at commit 65461fe (the code of the final run R2b); `common/{__init__,agg_eval,embed_eval}.py`
  equal `src/common/` at 65461fe (and at the time of the release audit).
- `calc_1a_vendor/`: `common/*.py` equal `src/common/` at 65461fe (`controls.py` differs from the later
  `src/common/controls.py`; the copy is the state used by R2b). `config.py` is the repository `config.py`
  (the review copy differed only in the hard-coded Earth Engine project, which is now read from
  `FROST_GEE_PROJECT`; the scripts do not use it).

## Run

From the repository root, with the archived run `runs/R2b_20261027/` present (maintainers only):

```bash
mkdir -p tools/manuscript/out          # appA_check.py and appD_tables.py do not create it
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -B tools/manuscript/compute_descriptives.py   # ~2 s
.venv/bin/python -B tools/manuscript/check_results.py          # after compute_descriptives.py
.venv/bin/python -B tools/manuscript/appA_check.py             # ~4 s
.venv/bin/python -B tools/manuscript/appB_rerun.py             # ~1 min
.venv/bin/python -B tools/manuscript/appD_tables.py            # < 1 s
.venv/bin/python -B tools/manuscript/calc_1a_a1_class_weights.py   # ~10 s
```

## Verification of the copies (2026-12-04)

All six scripts were run from here and their outputs compared with the outputs of the originals:
every output file is byte-identical except `appB_run.log` (run times only) and `results_checks.md`
(generation date and the script / output paths in its header and two sentences). This includes all
nine `descriptives/*` files, `table2_exposure.csv`, `appA_check.txt`, `appB_per_sim.csv`,
`appB_summary.csv`, `appD_long.csv`, `appD_checks.txt` and the four `1a_*` files.
