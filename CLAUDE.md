# frost-gfm — project instructions for Claude Code

## What this project is
Research code for the article "Do annual geospatial foundation-model embeddings detect
false-spring frost damage? A national parcel-level benchmark" (M. Kučera).
It benchmarks annual AlphaEarth Foundations embeddings (AEF, GEE
`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`) and TESSERA v1.1 embeddings (geotessera),
plus Sentinel-2 NDVI/CIre and CHMI station frost doses, against SZIF "Spring frosts 2024"
(Jarní mrazy 2024) parcel claims on LPIS orchards. Vineyards and hop gardens are context.
Years 2019–2024: 2024 = event year, 2019–2023 = baseline and pseudo-event years.

The code was written iteratively by AI chats in Cursor and has no version history before
the verification snapshot. Treat every script and every existing output as unverified
until the audit says otherwise.

## Current mission: verify the pipeline before the Methods section is written
One prompt per phase. Stop at the end of each phase and report.
- 0 Freeze — done (bb6103f)
- 1 Static audit — done (76fe538)
- 2a Path refactor + reproduction run R1 of current code → runs/R1_20261023/
- 3a Verification of R1 vs _frozen → docs/audit/03_comparison.md, 04_claims_ledger.csv, 05_sanity_checks.md
- 2b v2 fixes, one approved commit each, then run R2 — the manuscript numbers come from R2
- 3b Verification of R2 and final claims ledger
- 3c cleanup + post-hoc diagnostics + R2b → manuscript numbers come from R2b
- 4a Methods facts → docs/audit/11_methods_facts_addendum.md
- Release (GitHub / Zenodo): R1 read-only audit — done; R2 release edits (one commit each) — done
  (README.md, docs/audit/REDACTIONS.md, docs/DATA_DICTIONARY.md, data/derived/); R3 history rewrite
  (git filter-repo, after a git bundle backup) — done 2026-12-04 (docs/audit/COMMIT_MAP.md; not pushed)
Phase status lives in docs/audit/STATUS.md; update it at the end of every phase.
Phase prompts live in docs/prompts/.

## Repository map (repository root; developed in WSL)
- config.py — configuration (paths, parameters); verify its role in Phase 1
- src/NN_*.py — numbered pipeline scripts. Numbering is NOT guaranteed to be the execution
  order; 03 and 08 are missing; 00* and 02a are diagnostics
- src/common/ — shared helpers; src/tessera/ — TESSERA scripts; src/CHMU_export.py — CHMI export (unnumbered)
- data/raw/ — external inputs (LPIS, SZIF claims, CHMI, …); data/processed/ — derived tables
- results/<step>/ — per-script outputs; outputs/ — geometry diagnostics
- .venv/ — Python environment (`source .venv/bin/activate`)
- docs/PIPELINE.md — pipeline map (execution order, lineage); keep it current
- docs/audit/ — audit reports; docs/audit/claims_from_draft.md lists every manuscript number to trace
- _frozen/<date>/ — read-only copy of original outputs
- runs/<RUN_ID>/ — rerun outputs
- tools/verify/ — verification-only code (never imported by src/)

@docs/PIPELINE.md

## Hard rules
- Never modify, move or delete anything in data/raw/ or _frozen/.
- During verification, never write into the original data/processed/, results/ or outputs/;
  reruns write only to runs/<RUN_ID>/.
- Never delete, overwrite or rename Google Earth Engine assets or Google Drive files.
  Rerun exports go to a new EE asset folder / Drive folder suffixed `_rerun_<RUN_ID>`.
- Never print, copy or commit credentials (EE credentials, service-account JSON, tokens).
  Refer to them by path only.
- Do not change pipeline logic. A suspected bug is reported in docs/audit/ with `path:line`
  and evidence; fixes happen only after the user approves them.
- Any approved code change (including a path override in config.py) is its own minimal git
  commit whose message says why.
- No `pip install` or new dependency without asking.
- Stop and ask before: deleting any file; any step expected to run > 2 h or download > 20 GB;
  any EE or Drive write outside the rerun folder; `git push`.
- Never import pipeline scripts or modules to inspect them; several have import-time side
  effects. Inspect with `ast` or text search. Python caches go to PYTHONPYCACHEPREFIX
  (/tmp/frost-gfm-pycache), never into src/.
- Until docs/audit/v2_analysis_plan.md is committed, do not compute any 2024 AUC,
  contrast, z-score or verdict with v2 code on real data.

## Evidence standard
- Every factual statement in docs/audit/ cites evidence: `path:line` for code,
  `path` + column/row for data, or the exact command and its output.
- No evidence → write `UNVERIFIED`. Never take a parameter value from the manuscript draft;
  the draft is what we test, not a source of truth.
- Copy numbers at the precision found in the files; do not round before comparing.

## Environment
- Run scripts from the repo root with the .venv Python unless the audit establishes otherwise.
- earthengine-api is authenticated in WSL; TESSERA is accessed via geotessera.
- Every run records versions of python, earthengine-api, geotessera, numpy, pandas,
  geopandas, scikit-learn, statsmodels and exactextract, plus the git commit hash.

## Standards for new verification code (tools/verify/ only)
- Python 3.10+, type hints, docstrings, fixed seed 42 for anything stochastic,
  explicit NaN handling with logged counts.

## Roles
- Main session = orchestrator: delegates, reads the subagents' reports, updates STATUS.md,
  stops at phase boundaries.
- pipeline-auditor — read-only static analysis (Phase 1)
- pipeline-runner — executes the pipeline into runs/<RUN_ID>/ (Phase 2)
- results-verifier — independent checks, run comparison, claims ledger (Phase 3)
- Writing the manuscript is NOT done in this repository.

## Communication
- The user writes in Czech; reply to the user in Czech. Files in docs/ are in English.
- After each completed step print one line: `✅ <what was completed> (<path to evidence>)`.
