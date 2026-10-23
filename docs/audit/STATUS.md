# Audit status

| Phase | Status | Date | Key outputs |
|---|---|---|---|
| 0 Freeze | done | 2026-10-23 | 00_file_timestamps_original.tsv (6505 files), 00_environment.md, 00_manifest_original.csv (6464 files, sha256), snapshot commit cd8912c, _frozen/2026-10-23/ (448 MB, read-only) |
| 1 Static audit | done | 2026-10-23 | docs/PIPELINE.md, 01_inventory.md, 02_methods_facts.md; commit 15dc1fc |
| 2a Path refactor + R1 | done | 2026-10-23 | 8188673 mission list; 7b49735 path refactor (147/147 paths equal); f7a8aa1 shapefile /mnt/c → data/raw (sha256 identical); d24d9b4 path_table fix + incident; e092ce9 M16 EE probe; 7aba836 run_plan.md; runs/R1_20261023/RUN_REPORT.md (15/15 steps exit 0, F.1 no writes outside the run dir) |
| 3a Verification of R1 | done | 2026-10-23 | 03_comparison.md, 04_claims_ledger.csv (79 rows: 68 MATCH, 3 MISMATCH, 4 AMBIGUOUS, 3 NOT_COMPUTED_BY_CODE, 1 NOT_FOUND), 05_sanity_checks.md, tools/verify/* |
| 2b v2 fixes + R2 | not started | | one approved commit per fix |
| 3b Verification of R2 | not started | | |

## Phase 2a/3a results (evidence in the files named)
- R1 reproduces every original data output byte for byte. The orchestrator's own `cmp` over
  runs/R1_20261023/{data/processed,results,outputs} vs _frozen gives 93 identical and 13 different
  files: 12 run logs (paths, timestamps, line numbers) and `lpis_filtered_national_with_szif.gpkg`
  (only `gpkg_contents.last_change`). No numeric difference (03_comparison.md §2-3).
- Not reproduced (run_plan.md §5): 01 (gpkg staged), 09, 11 export side, CHMU download, TESSERA
  extraction loops (parts staged, merges rerun), diagnostics.
- M16: AEF parcel mean = EPSG:4326 grid at 10 m scale (≈ 10 × 6.5 m), coverage-weighted, partial pixels
  included; TESSERA = native UTM, exactextract coverage-weighted. Same rule, different grid → sampling
  not identical (02_methods_facts.md M16 addendum).
- Discrepancy classes (03_comparison.md §4): no C/D/E between runs. Step 10 EE task status 0/28 COMPLETED
  (orig. 26/28), classed B; it affects only a log check, not the parquet (11:1124 disk glob).
- Ledger MISMATCH C21b, C21c, C25a: the draft contradicts the code and every rule text; none was flagged
  stale. The verifier labelled them "class E (draft-side)". Orchestrator note: classes A–E are for
  run-vs-run discrepancies; these are draft errors with full evidence, not unexplained results.
- Decision rule: under the coded reading (lower CI bounds) no model passes. Under the point-estimate
  reading (draft C21) TESSERA parcel d_raw and the TESSERA pixel primary pmean_V0 pass; AEF and all S2
  scores fail both (03_comparison.md §5).
- SZIF join: 3,044 records, 3,006 matched, 38 unmatched (2 leading zeros, 36 absent from LPIS). Only
  ID_DPB [redacted: parcel ID] is a claimed orchard mislabelled 0. This corrects 01_inventory.md E.8 (05_sanity_checks.md B).
- Blind recomputation: 16/16 within-district AUCs exact; d_raw for 5 orchards within 2.2e-16 (05_sanity_checks.md C).

## Incidents in Phase 2a (repaired, documented in 06_refactor_note.md C and E)
- `py_compile` overwrote `src/**/__pycache__/*.pyc` (Phase 1 evidence). The originals remain in
  <windows-sync-copy>/src/**/__pycache__.
- The first path_table.py truncated 6 original results/*/run_log.txt. Restored from _frozen; all 6464
  manifest files were re-verified OK.

## Open questions (user decision)
1. Section 3.2 rule wording (lower bound vs point estimate) and 2019 in the positive control: D5, outside this repo.
2. v2 fix list for 2b (01_inventory.md E; M04, M15, M19), one approved commit each.
3. Archive the original pyc files from the sync copy into a read-only evidence folder?
4. Whether the 3 draft-side MISMATCHes should keep "class E" in the ledger or get a separate label.
