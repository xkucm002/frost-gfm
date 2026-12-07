# Redactions for the public release (2026-12-04)

The repository was prepared for publication in a release audit. This file lists what was removed or
changed in the tracked files **for disclosure reasons**: the file, the lines (in this version) and the
reason, never the removed content. Rules and checks: `tools/release/check_public.py` (it reads the private
reference files and reports any parcel identifier, LPIS code, claim column, small claimed count, value
inside a rounding interval of 1–4 parcels, personal path, secret or Earth Engine project id).

## Reasons

- **Parcel identifiers.** LPIS parcel IDs (`ID_DPB`), squares (`ČTVEREC`), DPB codes (`ZKOD_DPB`) and
  national codes (`NKOD_DPB`) of study or claimed parcels were replaced by `[redacted: parcel ID]`. Together
  with the audit text they would identify claimed parcels and, through the public LPIS, their land users.
  Exception: the read-only Earth Engine probes `tools/verify/ee_17_probe.py` and
  `docs/audit/09_evidence/s2_grid_probe.json` keep the parcel IDs they need to run; neither contains any
  information about claims.
- **SZIF record details.** Lists of claimed parcels with their areas, the record keys of unmatched claim
  records, crops, areas and a coordinate of individual claimed parcels were removed or replaced by counts
  (`docs/audit/05_sanity_checks.md`, sections B.2–B.4, and single sentences elsewhere).
- **Order statistics of claim-status groups.** A median or quantile of a group defined by claim status
  equals the value of one parcel. In the audit reports such values were rounded half-up to the precision of
  the manuscript (marked "(rounded in the release audit: disclosure control)" where the line allowed a
  note) or removed. The same rule, with a further coarsening where needed, applies to the published tables;
  the cells changed there are listed in [data/derived/CHANGES.csv](../../data/derived/CHANGES.csv) and the
  rules in [docs/DATA_DICTIONARY.md](../DATA_DICTIONARY.md), Section 2.
- **Personal paths and the Earth Engine project id.** Absolute paths of the author's computer and cloud
  folders were replaced by placeholders (`<repo>`, `<windows-data>/`, `<windows-sync-copy>/`,
  `<cloud-drive>/`, `<claude-session-tmp>/`, `/home/<user>`) or by repository-relative paths and the
  environment variables `FROST_FONT_DIR` and `FROST_GEE_PROJECT`; the project id became
  `[redacted: GEE project]`.
- **Literals in code.** Two scripts that held claim-related literals now derive them at run time from the
  private files (`src/02a_diagnose_szif_crosswalk.py`, `tools/verify/test_v2_F6.py`); their results are
  unchanged (verified against the former literals).

## Files not published

Listed in `.gitignore`: the raw and processed data (`data/` except `data/derived/`), the archived runs
(`runs/`), the original outputs (`_frozen/`, `results/`, `outputs/`), working folders with parcel-level
values or manuscript drafts (`V5_materials/`, `manuscript_review/`, `reports/`,
`docs/prompts/prompt_final_v5.md`), the per-parcel map data of Fig. 1
(`figures/fig01_study_area_data.csv`), the superseded two-panel Fig. 5 (`figures/fig05_sentinel2_vs_embeddings*`)
and the outputs of `tools/manuscript/` reruns. From the final run, `data/derived/` holds only aggregated
tables (`tools/release/build_derived.py`, `EXCLUDE`).

## Lines changed in the tracked files

Lines are those of the files as of the release audit; each row names the commit that made the change.
`docs/audit/08_r1_vs_r2.csv` also changed its line endings from CRLF to LF in commit 58cee3b (no content
change outside the lines listed).

| File | Lines | Reason | Commit |
|---|---|---|---|
| `CLAUDE.md` | 29 | absolute personal path removed | 75d6873 |
| `config.py` | 1–5 | Earth Engine project id: read from FROST_GEE_PROJECT instead of a literal | db275af |
| `docs/PIPELINE.md` | 128 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/PIPELINE.md` | 132 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 12 | personal path (user name in the Cursor project folder) replaced by `<user>` | 1514aa4 |
| `docs/audit/01_inventory.md` | 14 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 26 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 28–30 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 147 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 197 | parcel ID | 58cee3b |
| `docs/audit/01_inventory.md` | 201 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/01_inventory.md` | 230 | personal path (user name in the Cursor project folder) replaced by `<user>` | 1514aa4 |
| `docs/audit/01_inventory.md` | 241 | personal path (user name in the Cursor project folder) replaced by `<user>` | 1514aa4 |
| `docs/audit/02_methods_facts.md` | 14 | parcel ID | 58cee3b |
| `docs/audit/02_methods_facts.md` | 34 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/02_methods_facts.md` | 46–47 | parcel ID | 58cee3b |
| `docs/audit/02_methods_facts.md` | 58 | parcel ID | 58cee3b |
| `docs/audit/02_methods_facts.md` | 63–65 | parcel ID | 58cee3b |
| `docs/audit/03_comparison.md` | 224 | parcel ID | 58cee3b |
| `docs/audit/03_comparison.md` | 358–359 | parcel ID | 58cee3b |
| `docs/audit/04_claims_ledger.csv` | 7 | parcel ID | 58cee3b |
| `docs/audit/04_claims_ledger.csv` | 10 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/04_claims_ledger.csv` | 46 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 67 | list of claimed parcels outside the study set with their areas | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 68–82 | SZIF record detail (record keys, crop, area, coordinate) removed or replaced by counts | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 86 | parcel ID | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 89 | parcel ID | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 90–92 | SZIF record detail (record keys, crop, area, coordinate) removed or replaced by counts | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 141 | parcel ID | 58cee3b |
| `docs/audit/05_sanity_checks.md` | 150–154 | parcel ID | 58cee3b |
| `docs/audit/06_refactor_note.md` | 9 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 17–18 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 69 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 75 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 92 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 97–98 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 102 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 244 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/06_refactor_note.md` | 269 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/07_v2_changes.md` | 17 | parcel ID | 58cee3b |
| `docs/audit/07_v2_changes.md` | 40 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/07_v2_changes.md` | 41 | personal path (user name in the Cursor project folder) replaced by `<user>` | 1514aa4 |
| `docs/audit/07_v2_changes.md` | 42 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/07_v2_changes.md` | 63 | parcel ID | 58cee3b |
| `docs/audit/07_v2_changes.md` | 65 | parcel ID | 58cee3b |
| `docs/audit/07_v2_changes.md` | 235 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/08_r1_vs_r2.csv` | 7 | parcel ID | 58cee3b |
| `docs/audit/08_r1_vs_r2.csv` | 10 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/08_r1_vs_r2.csv` | 46 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/08_r1_vs_r2.csv` | 53 | parcel ID | 58cee3b |
| `docs/audit/08_r1_vs_r2.csv` | 65 | full-precision NDVI medians of the claimed group removed from a note | 58cee3b |
| `docs/audit/09_evidence/blind_boot.log` | 27 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/10_methods_facts_v2.md` | 14 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/10_methods_facts_v2.md` | 83–85 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/10_methods_facts_v2.md` | 87 | parcel ID | 58cee3b |
| `docs/audit/10_methods_facts_v2.md` | 94 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/10_methods_facts_v2.md` | 104 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/10_methods_facts_v2.md` | 403 | parcel ID | 58cee3b |
| `docs/audit/10_methods_facts_v2.md` | 488 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/11_evidence/r1_vs_r2b_build.log` | 1 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/11_evidence/scatter_png_check.log` | 9–16 | parcel ID, parcel label and distance values of claim-group parcels | 58cee3b |
| `docs/audit/11_methods_facts_addendum.md` | 50 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/11_methods_facts_addendum.md` | 52 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/11_methods_facts_addendum.md` | 84 | parcel ID | 58cee3b |
| `docs/audit/11_methods_facts_addendum.md` | 86–88 | parcel ID | 58cee3b |
| `docs/audit/11_r2_vs_r2b.md` | 101 | parcel ID | 58cee3b |
| `docs/audit/11_r2_vs_r2b.md` | 102 | SZIF record detail (record keys, crop, area, coordinate) removed or replaced by counts | 58cee3b |
| `docs/audit/STATUS.md` | 20 | parcel ID | 58cee3b |
| `docs/audit/STATUS.md` | 48 | parcel ID | 58cee3b |
| `docs/audit/STATUS.md` | 53 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/STATUS.md` | 91 | order statistic of a claim-status group rounded (disclosure control) | 58cee3b |
| `docs/audit/run_plan.md` | 15 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/run_plan.md` | 32 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/run_plan.md` | 82 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/run_plan_R2.md` | 86 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/audit/run_plan_R2b.md` | 95 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/prompts/01_phase0_phase1.md` | 2 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/prompts/02_phase2a_3a.md` | 39 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/prompts/03_v2_implement.md` | 20 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `docs/prompts/03_v2_implement.md` | 46 | parcel ID | 58cee3b |
| `docs/prompts/results_digest_prompt.md` | 7 | absolute personal path or Earth Engine project id replaced by a placeholder | a1a607e |
| `src/02a_diagnose_szif_crosswalk.py` | 8 | SZIF square / DPB-code literals replaced by a run-time read of the private claim file | 906091b |
| `src/02a_diagnose_szif_crosswalk.py` | 15 | SZIF square / DPB-code literals replaced by a run-time read of the private claim file | 906091b |
| `src/02a_diagnose_szif_crosswalk.py` | 19–31 | SZIF square / DPB-code literals replaced by a run-time read of the private claim file | 906091b |
| `src/04_validate_szif.py` | 63 | parcel ID in a comment or documentation | 3a9f348 |
| `src/12_aggregation_test.py` | 13 | parcel ID in a comment or documentation | 3a9f348 |
| `src/figures/style.py` | 10–12 | absolute personal path replaced by a repository-relative path or an environment variable | daea055 |
| `src/figures/style.py` | 16 | absolute personal path replaced by a repository-relative path or an environment variable | daea055 |
| `src/figures/style.py` | 41 | absolute personal path replaced by a repository-relative path or an environment variable | daea055 |
| `src/tessera/README.md` | 157 | parcel ID in a comment or documentation | 3a9f348 |
| `tools/verify/compare_runs.py` | 143 | absolute personal path replaced by a repository-relative path or an environment variable | daea055 |
| `tools/verify/compare_runs.py` | 145 | absolute personal path replaced by a repository-relative path or an environment variable | daea055 |
| `tools/verify/r1_vs_r2.py` | 121 | parcel ID in a note string | ebc7c94 |
| `tools/verify/r1_vs_r2.py` | 255 | parcel ID in a note string | ebc7c94 |
| `tools/verify/r1_vs_r2.py` | 301 | full-precision NDVI medians of the claimed group removed from a note | d642197 |
| `tools/verify/test_v2_F6.py` | 10–13 | parcel ID literal replaced by a run-time derivation from the private files | 3b795b4 |
| `tools/verify/test_v2_F6.py` | 48–49 | parcel ID literal replaced by a run-time derivation from the private files | 3b795b4 |
| `tools/verify/test_v2_F6.py` | 73–77 | parcel ID literal replaced by a run-time derivation from the private files | 3b795b4 |
| `tools/verify/test_v2_F6.py` | 81–82 | parcel ID literal replaced by a run-time derivation from the private files | 3b795b4 |
| `tools/verify/test_v2_F6.py` | 88 | parcel ID literal replaced by a run-time derivation from the private files | 3b795b4 |
