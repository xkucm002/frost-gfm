# Commit maps of the history rewrites (release R3, 2026-12-04; release R4, 2026-12-07)

The history of this repository was rewritten twice. R3 (sections below R4), before its first publication, with git-filter-repo 2.47.0
(installed outside the project environment). Earlier versions of files still held what the release audit had
removed from the current files (docs/audit/REDACTIONS.md): parcel identifiers and LPIS squares, SZIF record
details (table B.3 and the list of parcels below the area filter in `05_sanity_checks.md`), full-precision
order statistics of claim groups, absolute personal paths and the Earth Engine project id. Every commit was
rewritten, so every commit hash changed. R4 (next section) removed old versions of Fig. 1 and two district
tables and changed the 34 newest commits. This file maps the old hashes to the new ones.

## Release R4: removal of the old Fig. 1 versions and district tables (2026-12-07)

The second rewrite, after the first push to GitHub (origin/main was 83217d0, now b741aa0), removed six blobs
and nothing else (`git filter-repo --force --strip-blobs-with-ids`, git-filter-repo a40bce548d2c, the same
installation as R3):

| Blob | Path | Introduced in (pre-R4 → R4) | Why removed |
|---|---|---|---|
| 383c4a6d | `figures/fig01_study_area.png` | 3e34330 → 29fea04 | panel (b) drew claimed orchards as points (matchable to LPIS parcels) |
| 2870260b | `figures/fig01_study_area.pdf` | 3e34330 → 29fea04 | as above |
| 923c00db | `figures/fig01_study_area.png` | 2a2f55b → cb180ad | district map under the former rule (1–4 claimed orchards hidden; 0 claimed and 1–4 unclaimed shown) |
| 6094bb16 | `figures/fig01_study_area.pdf` | 2a2f55b → cb180ad | as above |
| 4e2bf2a2 | `figures/fig01b_districts_data.csv`, `data/derived/figures/fig01b_districts_data.csv` | 2a2f55b → cb180ad, d698490 → 1056b1e | 15 rows break the rule ≥ 5 claimed and ≥ 5 unclaimed orchards |
| 43758750 | `data/derived/R2b_20261027/results/17_methods_facts/district_table.csv` | c0f6ddd → 4dafc83 | 13 rows break the same rule |

- **Commits**: 34 of 101 rewritten, every commit from c0f6ddd (2026-12-04 16:56:48, now 4dafc83) on; the 67
  earlier commits keep their hashes, among them all eleven hashes cited in the manuscript (table below:
  their "New" column is valid after R4). No commit became empty (101 before and after). Authors, committers,
  dates and trees are unchanged except for the six blobs; the tree of the last commit is identical before and
  after (2674900). One message changed: git-filter-repo remapped the hash it cites, 4204e5c (now 327f8e1)
  "of 5df361d" → "of 1514aa4".
- **Old commits without the files**: `figures/fig01_study_area.png` and `.pdf` are absent from 29fea04 up to
  1056b1e and come back in 1252003; `figures/fig01b_districts_data.csv` is absent in cb180ad and 1056b1e;
  `data/derived/figures/fig01b_districts_data.csv` (in 1056b1e) and `district_table.csv` (from 4dafc83 on) are
  absent until fcdda15. `data/derived/SHA256SUMS` and `figures/README_figures.md` of those commits still
  name them.
- **Hashes in files**: unlike R3, file contents were not edited. Pre-R4 hashes of the 34 rewritten commits
  remain in `docs/audit/STATUS.md` (8), `docs/audit/REDACTIONS.md` (4) and in the R3 tables of this file (24,
  "New" column); translate them with the table below.
- **Backups** before the rewrite, outside the repository and never pushed: `git bundle --all` (`git bundle
  verify` OK, complete history, sha256 recorded) and a copy of `.git` (`git fsck --full` clean). A dry run on a
  scratch clone gave the same commit map byte for byte.
- **Checks after the rewrite**: `tools/release/check_public.py --all-history` no findings (620 text items,
  16 binary blobs, all in `tools/release/binary_allowlist.tsv`); on HEAD no findings (301); `--paths
  data/derived` no findings; `git fsck --full` clean; `src/figures/make_all.py` 79/79 checks PASS, figures/
  byte-identical to the committed files.
- **Remote**: git-filter-repo removed `origin` and its remote-tracking refs; the URL was added back without a
  fetch. GitHub still holds the pre-R4 history until a force push (`--force-with-lease` against 83217d0).

### R4 map (rewritten commits, oldest first)

| Pre-R4 | R4 | Author date | Subject |
|---|---|---|---|
| c0f6ddd | 4dafc83 | 2026-12-04 16:56:48 +0100 | data/derived: publish the aggregated R2b tables and manuscript outputs (decision 1, variant A) |
| 0db3c10 | ae95891 | 2026-12-04 16:57:08 +0100 | requirements-lock.txt: exact package versions of the R2b environment (Python 3.14.4) |
| 54128d7 | 5e16c52 | 2026-12-04 16:58:00 +0100 | .gitignore: also exclude the data table of the superseded two-panel Fig. 5 |
| 4d165bb | 427eb52 | 2026-12-04 16:58:00 +0100 | check_public: allow the class display-name column of the Fig. 6 data table |
| 4992b69 | e896239 | 2026-12-04 16:58:58 +0100 | figures/readme: the superseded fig05_sentinel2_vs_embeddings* files are not published |
| 3e34330 | 29fea04 | 2026-12-04 16:59:16 +0100 | figures: add the manuscript figures, their data tables and the Phase 0 check files |
| 6768a51 | 0129d32 | 2026-12-04 17:08:40 +0100 | LICENSE (MIT, code) and LICENSE-DATA (CC BY 4.0, tables, figures, docs) |
| b159057 | f30a6b1 | 2026-12-04 17:08:40 +0100 | CITATION.cff: software 1.0.0 (Martin Kučera); preferred citation = the article |
| 17e77b2 | eb03850 | 2026-12-04 17:41:37 +0100 | build_derived: correct the docstring on manifest hashes |
| 4ad1bc5 | ac72dff | 2026-12-04 17:46:16 +0100 | docs/DATA_DICTIONARY.md: files and columns of data/derived, disclosure control, LPIS attributes |
| 619ca6e | 5b0f9ee | 2026-12-04 17:46:16 +0100 | docs/audit/REDACTIONS.md: what was removed for the release, by file, line and reason |
| 46f8a0e | aeaaea2 | 2026-12-04 17:46:16 +0100 | README.md: summary, pipeline and manuscript sections, data, reproduction, verification |
| 6d03f1e | f76e089 | 2026-12-04 17:47:36 +0100 | STATUS, CLAUDE.md, PIPELINE.md: release preparation R2 done |
| f7e4589 | f969192 | 2026-12-04 20:33:54 +0100 | check_public: do not test IQR columns in the value-interval rule |
| c092b82 | f86cf53 | 2026-12-04 20:33:59 +0100 | data/derived: IQR cells at the precision of the quantiles, no coarsening (A1) |
| 97bea79 | 3fc6e70 | 2026-12-04 20:34:05 +0100 | data/derived/MANIFEST_ADDENDUM.md: three R2b files changed after the manifest (A2) |
| 10078db | cd3fb3b | 2026-12-04 20:34:10 +0100 | DATA_DICTIONARY, LICENSE-DATA: CHMI reading times, steps.csv writer, Copernicus attribution (A4) |
| 9c63fc2 | bcd8434 | 2026-12-04 20:34:23 +0100 | STATUS: items A1-A4 of the release before the history rewrite |
| 7ce80e2 | 79387a1 | 2026-12-04 20:46:03 +0100 | check_public: report a Cursor project folder named after the home directory |
| 5df361d | 1514aa4 | 2026-12-04 20:46:03 +0100 | docs: replace the user name in the Cursor project folder by <user> |
| 4204e5c | 327f8e1 | 2026-12-04 20:46:13 +0100 | REDACTIONS: the Cursor project folder lines of 1514aa4 |
| fe21f28 | c553fdb | 2026-12-04 20:48:53 +0100 | docs: map commit hashes in Markdown files to the rewritten history (R3) |
| 80a510f | 7302746 | 2026-12-04 20:50:36 +0100 | docs/audit/COMMIT_MAP.md: old -> new commit hashes of the history rewrite (R3) |
| f0e8981 | a944a49 | 2026-12-04 20:53:45 +0100 | STATUS: release R3 (history rewrite) done, with the checks after the rewrite |
| 003a427 | 14df980 | 2026-12-04 20:53:45 +0100 | CLAUDE.md: mission list, R3 history rewrite done |
| 3766292 | 5d77720 | 2026-12-07 12:07:51 +0100 | docs: add contact e-mail to README |
| 10a76cb | d236bac | 2026-12-07 15:21:15 +0100 | docs: Table S6.1 sources in README; correct cause of the 2024 TESSERA gap in STATUS |
| 83217d0 | b741aa0 | 2026-12-07 15:46:13 +0100 | docs: repository URL in CITATION.cff and README |
| 2a2f55b | cb180ad | 2026-12-07 16:39:10 +0100 | Fig. 1b: district map of the share of claimed orchards instead of orchard points |
| d698490 | 1056b1e | 2026-12-07 16:39:10 +0100 | data/derived: publish the Fig. 1 data files |
| 0bbe8f2 | 1252003 | 2026-12-07 17:23:30 +0100 | Fig. 1b: symmetric district rule (>= 5 claimed and >= 5 unclaimed orchards) |
| 5433951 | fcdda15 | 2026-12-07 17:23:46 +0100 | data/derived: symmetric district rule in district_table.csv and fig01b |
| dad8f73 | b216aa0 | 2026-12-07 17:23:46 +0100 | check_public: district-cell rule, binary allowlist, contact e-mail |
| 7ba54db | 2674900 | 2026-12-07 17:23:46 +0100 | docs: ORCIDs in CITATION.cff and README |


## Hash references after R4 (2026-12-07)

The pre-R4 hashes that the R4 section lists as remaining in `docs/audit/STATUS.md` (8), `docs/audit/REDACTIONS.md`
(4) and the R3 part of this file (24) were remapped to the R4 hashes in one later commit, as in R3: whole hex
tokens only, never inside a longer hex string, a sha256 or a file name. The R4 section and the hashes cited in
the manuscript were not changed. The R3 tables below therefore give the current hashes.

## R3: what the rewrite changed

- **Rules** (`--file-info-callback`, `--message-callback`; the expressions are in git-filter-repo
  `--replace-text` format and are kept outside the repository because they contain the identifiers):
  - 11 path expressions (129 replacements), 1 project-id expression (33), 53 parcel-ID and 17 LPIS-square
    expressions from the history scan of `tools/release/check_public.py --all-history` (10 + 1 and 4
    replacements; the rest were already covered by the block rules);
  - 46 block rules: the redaction hunks of the release audit (commits e52f936, 9a581de, a50fd71, b562239 of the
    old history) applied to every earlier version of the same file (75 replacements);
  - 84 value rules for full-precision claim-group values, path-scoped (14 replacements), and 1 ZKOD rule on
    lines that name LPIS keys (1 replacement, in a commit message); 2 section rules for table B.3 and the
    below-area-filter list were not needed (the block rules had already replaced them).
- **Not changed**: the read-only Earth Engine probe files `tools/verify/ee_17_probe.py` and
  `docs/audit/09_evidence/s2_grid_probe.json` (excluded; they keep the parcel IDs they need and say nothing
  about claims), every file under `data/derived/` and every checksum list (manifests, `SHA256SUMS`,
  `*_input_hashes.csv`, `figures/phase0_inputs.csv`): their blobs are identical in all 88 commits
  (2,492 blob comparisons). Authors, committers and dates are unchanged. The tree of the last rewritten
  commit is byte-identical to the tree before the rewrite.
- **Commit messages**: hashes were remapped by git-filter-repo. Two messages changed otherwise: 99c44a5 (now
  75d6873) states that the AEF collection ID is defined in `config.py:7` and that manuscript v8 Table 1
  does not give it (the old message said Table 1 did); 7d24797 (now dc0e7e6) has a parcel ID and a ZKOD
  code replaced by `[redacted: parcel ID]`.
- **Empty commits**: 5805d8a (now 1514aa4), c349878 (now a1a607e), 9a581de (now d642197), a50fd71 (now ebc7c94), b562239 (now 3a9f348) only made redactions that the
  rewrite also applied to the earlier versions; they are kept as empty commits so that every old commit has a
  new one.
- **References in files**: commit hashes in the tracked Markdown files were replaced by the new ones in a
  single commit (c553fdb; 271 references in 24 files; whole tokens only, never inside a longer hex string, a
  sha256 or a file name). Other files
  keep the old hashes and are read with this map: comments in `tools/manuscript/appB_rerun.py`,
  `calc_1a_a1_class_weights.py`, `check_results.py` (65461fe), the vendored file names
  `tools/manuscript/appB_vendor/test_v2_F1_65461fe.py` and `test_v2_F10_65461fe.py`, `tools/verify/build_09.py`
  (0f6011b, 2f4fd8d, 744dc41, ad466d3; it writes `09_primary_results.md`, whose committed text now has the new
  hashes), `tools/verify/test_v2_F2.py`, `test_v2_F3.py`, `test_v2_F6.py`, `test_v2_F8.py`, and the run records
  of the archived runs (not published).

## Hashes cited in the manuscript (v8 and its Supplementary, S3; unchanged by R4)

| Item | Old | New | Date | Subject |
|---|---|---|---|---|
| Analysis plan (`docs/audit/v2_analysis_plan.md`) | 4ddfbe1 | eedbcdd | 2026-10-23 16:57:49 +0200 | v2 analysis plan, fixed before R2 |
| Amendment A | a12c6d1 | e58ac70 | 2026-10-23 20:46:35 +0200 | v2 analysis plan amendment A, fixed before R2 |
| Correction note | 3cd40c4 | c3f28a3 | 2026-10-27 16:01:27 +0100 | Label-noise bound: define a = P(undamaged \| claimed), b = P(damaged \| unclaimed) |
| Supplementary S3 | ad466d3 | 3960ca4 | 2026-10-27 12:53:14 +0100 | D16: script 12 runs on the v2-F3 common orchards |
| Supplementary S3 | 2f4fd8d | 422f471 | 2026-10-27 12:54:14 +0100 | D18: A1 rule text and A2 pseudo-row label (text only) |
| Supplementary S3 | 744dc41 | f2b630c | 2026-10-27 12:59:05 +0100 | Post-hoc district-influence diagnostics (step 15, D22) |
| Supplementary S3 | 0f6011b | dbb3677 | 2026-10-27 14:39:58 +0100 | 15: read pipeline reference CSVs with float_precision='round_trip' |
| Supplementary S3 | 049a40e | 7ea06a8 | 2026-10-27 14:43:04 +0100 | Post-hoc step 16: event-time increment (P1) and per-year trend (P2) |
| Supplementary S3 | 1fb83b7 | bb1712e | 2026-11-16 13:42:27 +0100 | Step 17 (D23): descriptive Methods tables, not part of the analysis plan |
| Supplementary S3 | 11cd75c | 53c1cec | 2026-11-16 13:48:38 +0100 | 17: write station_network.csv count and year columns as integers |
| Supplementary S3 | 7f4e3a6 | 10e81ab | 2026-11-16 13:48:51 +0100 | Phase 4a EE probe (D24): AEF versions of the Czech tiles, S2 reduction grid |

## R3: all commits (oldest first; "New" is the current hash: for the commits from 4dafc83 on, the hash after R4)

| Old | New | Author date | Subject |
|---|---|---|---|
| cd8912c | bb6103f | 2026-10-23 14:10:48 +0200 | Snapshot of code state before verification (2026-10-23) |
| 15dc1fc | 76fe538 | 2026-10-23 14:31:33 +0200 | Phase 1 static audit |
| 8188673 | 3e84cd5 | 2026-10-23 14:44:02 +0200 | Update mission list for phases 2a/3a/2b/3b; add phase 2a/3a prompt |
| 7b49735 | 671c326 | 2026-10-23 14:50:29 +0200 | Route all paths through config (no logic change) |
| f7a8aa1 | 3585216 | 2026-10-23 14:51:08 +0200 | Read LPIS shapefile from data/raw instead of /mnt/c (D2) |
| d24d9b4 | 423eaf0 | 2026-10-23 14:54:28 +0200 | path_table: evaluate temp copies with open() blocked; record run_log incident |
| e092ce9 | eb180e5 | 2026-10-23 14:59:13 +0200 | M16: read-only EE probe of AEF parcel-mean projection and weighting (D3a) |
| 7aba836 | b20fedc | 2026-10-23 15:00:59 +0200 | Run plan for R1_20261023 (reproduction of current code) |
| 21d32d3 | ad23ba4 | 2026-10-23 15:35:26 +0200 | Phase 3a: verification of R1 vs frozen; update STATUS |
| 6445b18 | 8e5aa2f | 2026-10-23 16:20:23 +0200 | Phase 2b housekeeping: D11 ledger status, new hard rules, pycache prefix |
| 27c03e1 | 86717e3 | 2026-10-23 16:21:57 +0200 | v2-F0: open run logs inside main(), not at import time |
| 7d24797 | dc0e7e6 | 2026-10-23 16:23:13 +0200 | v2-F6: SZIF key ignores leading zeros of ZKOD_DPB |
| 445924d | d86f331 | 2026-10-23 16:31:33 +0200 | v2-F3: one common AEF/TESSERA population for all parcel-level analyses |
| 298da49 | 7f3782f | 2026-10-23 16:37:00 +0200 | v2-F1: matched reference years for event and pseudo scores |
| 62be6c9 | 5caa82f | 2026-10-23 16:40:51 +0200 | v2-F2: independent stage-2 resamples; cluster bootstrap for the positive control |
| 44e20f3 | 0552468 | 2026-10-23 16:43:30 +0200 | v2-F4: decision rule under both readings, honest label, A1 fallback as written |
| be9bdbe | 4e14d52 | 2026-10-23 16:44:57 +0200 | v2-F7: positive control change years 2020-2024 (primary), 2019-2024 (sensitivity) |
| d96e6ff | 9f14d22 | 2026-10-23 16:46:11 +0200 | v2-F8: L2-normalise parcel vectors before d_mahal and the Euclidean scores |
| 4cf973a | 6eb052c | 2026-10-23 16:48:59 +0200 | v2-F9: hygiene (strict LOSO, GDD end date, 14_descriptives, 00c, stale docs) |
| ab5f02c | 7e5ef16 | 2026-10-23 16:52:34 +0200 | v2-F5: AEF grid sensitivity probe (read-only EE) and east-of-18E pixel sensitivity |
| 29c16fa | 8af85df | 2026-10-23 16:57:06 +0200 | Phase 2b: v2 change report and pipeline map update |
| 4ddfbe1 | eedbcdd | 2026-10-23 16:57:49 +0200 | v2 analysis plan, fixed before R2 |
| a3e2e64 | b9b613c | 2026-10-23 16:59:12 +0200 | Phase 2b: run plan for R2 (not run) and STATUS update |
| 9b5a2bf | 5cb4d67 | 2026-10-23 20:46:15 +0200 | v2-F10: gap-matched, placebo and baseline-sensitivity contrasts |
| a12c6d1 | e58ac70 | 2026-10-23 20:46:35 +0200 | v2 analysis plan amendment A, fixed before R2 |
| c75d541 | babab0a | 2026-10-23 20:46:59 +0200 | Run plan R2: F10 unit check in P0.5, D13 approvals, D14 check, F10 output rows |
| 0a97ec9 | 3183e06 | 2026-10-23 20:50:06 +0200 | test_v2_F8: add f10_scores to the stub namespace |
| 2a65ab0 | febd9f5 | 2026-10-23 21:28:08 +0200 | Phase 3b: R2 verification (blind v2 recomputation, 08 R1 vs R2, 09 primary results) and STATUS |
| ad466d3 | 3960ca4 | 2026-10-27 12:53:14 +0100 | D16: script 12 runs on the v2-F3 common orchards |
| 2f4fd8d | 422f471 | 2026-10-27 12:54:14 +0100 | D18: A1 rule text and A2 pseudo-row label (text only) |
| e07a392 | 95a3959 | 2026-10-27 12:54:27 +0100 | CLAUDE.md: add phase 3c (cleanup, post-hoc diagnostics, R2b = manuscript numbers) |
| 744dc41 | f2b630c | 2026-10-27 12:59:05 +0100 | Post-hoc district-influence diagnostics (step 15, D22) |
| 80a8eb7 | fd6cd00 | 2026-10-27 12:59:30 +0100 | 07_v2_changes: observed-in-R2 notes for F9a and F2b (D17) |
| 65461fe | e6bbd40 | 2026-10-27 13:00:03 +0100 | Run plan R2b (copy of R2 plan + D16, D18, post-hoc step 15) |
| 2cbdf8b | 67c2685 | 2026-10-27 13:37:51 +0100 | Phase 3c: R2b verification, 09/08 moved to R2b, v2 method facts, STATUS |
| 0f6011b | dbb3677 | 2026-10-27 14:39:58 +0100 | 15: read pipeline reference CSVs with float_precision='round_trip' |
| 049a40e | 7ea06a8 | 2026-10-27 14:43:04 +0100 | Post-hoc step 16: event-time increment (P1) and per-year trend (P2) |
| 34e7b42 | fecbea8 | 2026-10-27 14:46:19 +0100 | Post hoc P1/P2 results (09 section 12), step-15 rerun note, east-18 scatter check, STATUS |
| 3cd40c4 | c3f28a3 | 2026-10-27 16:01:27 +0100 | Label-noise bound: define a = P(undamaged \| claimed), b = P(damaged \| unclaimed) |
| 1fb83b7 | bb1712e | 2026-11-16 13:42:27 +0100 | Step 17 (D23): descriptive Methods tables, not part of the analysis plan |
| 11cd75c | 53c1cec | 2026-11-16 13:48:38 +0100 | 17: write station_network.csv count and year columns as integers |
| 7f4e3a6 | 10e81ab | 2026-11-16 13:48:51 +0100 | Phase 4a EE probe (D24): AEF versions of the Czech tiles, S2 reduction grid |
| dac2b6c | 5a0a8e5 | 2026-11-16 13:53:24 +0100 | Phase 4a: Methods facts addendum, STATUS, mission list, PIPELINE step 17 |
| ac4a22d | cd66fde | 2026-12-04 13:23:35 +0100 | src/figures: add manuscript figure scripts (baseline, unchanged) |
| 52ab0e0 | 4b6d3b4 | 2026-12-04 13:23:35 +0100 | fig5: move panel b to Supplementary Fig. S8 (plotting only, no recomputation) |
| a86a721 | ec2d150 | 2026-12-04 13:36:01 +0100 | figures: register Fig. 5 (single panel) and Fig. S8 in make_all and README |
| 67b982c | fe6b4d5 | 2026-12-04 13:37:36 +0100 | verify: add check of Fig. 5 and Fig. S8 against source CSVs |
| 150c29b | c54509d | 2026-12-04 14:59:48 +0100 | checks: relabel S2 paired-difference checks as Fig. S8 |
| e2df0ae | 978cf8b | 2026-12-04 16:21:53 +0100 | gitignore: prepare public release |
| c4021d0 | db275af | 2026-12-04 16:22:32 +0100 | config: read the Earth Engine project from FROST_GEE_PROJECT |
| 04705b5 | daea055 | 2026-12-04 16:23:05 +0100 | code: remove absolute paths |
| 6148d98 | 88f522c | 2026-12-04 16:24:27 +0100 | figures: label Figs. 2 and 3 as in manuscript v8 |
| 396f009 | d1b6473 | 2026-12-04 16:24:31 +0100 | figures: fix svg.hashsalt so the SVG is reproducible |
| 8f586b1 | cdf1da2 | 2026-12-04 16:38:15 +0100 | tools/release: add check_public.py (disclosure check for the public release) |
| 26a5274 | 3b795b4 | 2026-12-04 16:39:32 +0100 | test_v2_F6: derive the leading-zero parcel at run time |
| 2e6faf9 | 906091b | 2026-12-04 16:39:46 +0100 | 02a: read the known SZIF square / DPB-code pairs at run time |
| b562239 | 3a9f348 | 2026-12-04 16:40:07 +0100 | src: redact parcel IDs in comments and documentation |
| a50fd71 | ebc7c94 | 2026-12-04 16:40:16 +0100 | r1_vs_r2.py: redact parcel IDs in note strings |
| 4c8844d | ffc7bd2 | 2026-12-04 16:44:47 +0100 | check_public: map 'air' / 'ground' dose words to the TMI / TPM variables |
| 9a581de | d642197 | 2026-12-04 16:44:47 +0100 | r1_vs_r2.py: drop full-precision NDVI medians of the claimed group from a note |
| e52f936 | 58cee3b | 2026-12-04 16:44:47 +0100 | docs: redact parcel identifiers, SZIF record details and claim-group fingerprints |
| 231c6e0 | 09c17b5 | 2026-12-04 16:45:39 +0100 | check_public: accept elided '/mnt/c/...' paths; avoid matching its own pattern |
| c349878 | a1a607e | 2026-12-04 16:45:39 +0100 | docs: replace absolute personal paths and the EE project id |
| 99c44a5 | 75d6873 | 2026-12-04 16:45:44 +0100 | CLAUDE.md: correct the AEF collection ID; drop the home path |
| b3f57bb | 1a4adbf | 2026-12-04 16:50:05 +0100 | tools/manuscript: add the scripts behind manuscript tables and statements |
| ea35554 | 9237049 | 2026-12-04 16:55:52 +0100 | check_public: name the published path of the S2 time-course table in GROUP_KEY_ALLOW |
| 039df57 | 916bff1 | 2026-12-04 16:56:09 +0100 | .gitignore: anchor the root-level output folders to the repository root |
| 5592a50 | 4dafc83 | 2026-12-04 16:56:48 +0100 | data/derived: publish the aggregated R2b tables and manuscript outputs (decision 1, variant A) |
| da4f843 | ae95891 | 2026-12-04 16:57:08 +0100 | requirements-lock.txt: exact package versions of the R2b environment (Python 3.14.4) |
| cce4ad1 | 5e16c52 | 2026-12-04 16:58:00 +0100 | .gitignore: also exclude the data table of the superseded two-panel Fig. 5 |
| 5bf3399 | 427eb52 | 2026-12-04 16:58:00 +0100 | check_public: allow the class display-name column of the Fig. 6 data table |
| 646f0c7 | e896239 | 2026-12-04 16:58:58 +0100 | figures/readme: the superseded fig05_sentinel2_vs_embeddings* files are not published |
| 6e659ef | 29fea04 | 2026-12-04 16:59:16 +0100 | figures: add the manuscript figures, their data tables and the Phase 0 check files |
| 8dcb568 | 0129d32 | 2026-12-04 17:08:40 +0100 | LICENSE (MIT, code) and LICENSE-DATA (CC BY 4.0, tables, figures, docs) |
| 472475c | f30a6b1 | 2026-12-04 17:08:40 +0100 | CITATION.cff: software 1.0.0 (Martin Kučera); preferred citation = the article |
| e7308d3 | eb03850 | 2026-12-04 17:41:37 +0100 | build_derived: correct the docstring on manifest hashes |
| 13de1f9 | ac72dff | 2026-12-04 17:46:16 +0100 | docs/DATA_DICTIONARY.md: files and columns of data/derived, disclosure control, LPIS attributes |
| c61a1ad | 5b0f9ee | 2026-12-04 17:46:16 +0100 | docs/audit/REDACTIONS.md: what was removed for the release, by file, line and reason |
| c9f0aff | aeaaea2 | 2026-12-04 17:46:16 +0100 | README.md: summary, pipeline and manuscript sections, data, reproduction, verification |
| 067be24 | f76e089 | 2026-12-04 17:47:36 +0100 | STATUS, CLAUDE.md, PIPELINE.md: release preparation R2 done |
| 5b13d76 | f969192 | 2026-12-04 20:33:54 +0100 | check_public: do not test IQR columns in the value-interval rule |
| 10619dc | f86cf53 | 2026-12-04 20:33:59 +0100 | data/derived: IQR cells at the precision of the quantiles, no coarsening (A1) |
| 3511a78 | 3fc6e70 | 2026-12-04 20:34:05 +0100 | data/derived/MANIFEST_ADDENDUM.md: three R2b files changed after the manifest (A2) |
| 50e5a8c | cd3fb3b | 2026-12-04 20:34:10 +0100 | DATA_DICTIONARY, LICENSE-DATA: CHMI reading times, steps.csv writer, Copernicus attribution (A4) |
| 7dfa70b | bcd8434 | 2026-12-04 20:34:23 +0100 | STATUS: items A1-A4 of the release before the history rewrite |
| d3627dd | 79387a1 | 2026-12-04 20:46:03 +0100 | check_public: report a Cursor project folder named after the home directory |
| 5805d8a | 1514aa4 | 2026-12-04 20:46:03 +0100 | docs: replace the user name in the Cursor project folder by <user> |
| 648d23a | 327f8e1 | 2026-12-04 20:46:13 +0100 | REDACTIONS: the Cursor project folder lines of 1514aa4 |
