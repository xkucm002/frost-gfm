# Addendum to the R2b manifest

`R2b_20261027/manifest.csv` was written at the end of the final run R2b (file time 2026-10-27 13:16:08
+0100) and is published unchanged. Three of its files were changed afterwards in the run folder; the
published copies are the changed versions. This addendum gives, for each, the sha256 in the manifest
(old) and of the published file (new), what changed, why and with which commit. It is not listed in
`SHA256SUMS` (documentation, written by hand on 2026-12-04).

| File (in `R2b_20261027/`) | Manifest line (step) | Old sha256 (manifest) | New sha256 (published) | What changed | Reason | Commit, time (file time in the run folder) |
|---|---|---|---|---|---|---|
| `results/13_controls_ci/MAIN_label_noise_bound.csv` | 106 (`15_13`) | `71a14b8ed71d4176ce68a0929e385f8298f5d0949ecd65f707d98c0b7274372a` | `03dc46639027fa4fe4c490f444d61784ff85d9f9b5d51a26d9a5c5e579dde008` | text of the `assumption` column in all 32 rows; size 7,591 → 10,663 bytes; no number changed | the definition of a and b in `F10_NOISE_NOTE` (`src/common/controls.py`) had the conditionals reversed; the column was rewritten from the corrected constant, without rerunning step 13 | c3f28a3, 2026-10-27 16:01:27 +0100 (file 2026-10-27T15:01:09Z) |
| `results/tessera/t05_controls_ci/MAIN_label_noise_bound.csv` | 116 (`16_t05`) | `a3af840e0f5edecf85cb79bbb8a98c318523cfbe013957cf7b0515468c686f91` | `bad8b3863b2237540f1386c27134a859d841673cdd4e38a45385ba7624702b06` | as above; size 7,708 → 10,780 bytes | as above, without rerunning step t05 | c3f28a3, 2026-10-27 16:01:27 +0100 (file 2026-10-27T15:01:09Z) |
| `results/15_district_influence/lodo_summary.csv` | 124 (`18_15`) | `922ceb3234a67d90a8ebb113e85612dcd9cbd16bdbf5d8de9e04dbea4a794706` | `2cfbf3cc52380708881522d1956972601163ba5c30749645edabd8df299e393d` | `pipeline_value` of four rows (AEF and TESSERA, E2 and Contrast_fd) gained the digits that the default CSV parser had dropped; size 1,518 → 1,527 bytes; every other cell identical | step 15 read its reference values with the default float parser; it was rerun (2026-10-27T13:40:03Z–13:40:09Z) after the parser fix | dbb3677, 2026-10-27 14:39:58 +0100 (file 2026-10-27T13:40:09Z) |

## Verification (2026-12-04)

- Both `MAIN_label_noise_bound.csv`: replacing the corrected `F10_NOISE_NOTE` text in all 32 rows with the
  text it had before commit c3f28a3 reproduces the old sha256 exactly. The copies in the run R2
  (`runs/R2_20261023/`, same code before the correction) have the old sha256 too.
- `lodo_summary.csv`: replacing the four new `pipeline_value` strings with the four old strings listed in the
  run report (`runs/R2b_20261027/RUN_REPORT.md`, addendum "18_15 rerun") reproduces the old sha256 exactly.
  The column is the reference value of a consistency gate and is not used in the manuscript.
- `tools/verify/verify_ms_table3_s1_s10.py` compares every number of the abstract and Section 4.3 that comes
  from these files, every cell of Table 3, the worked example of Supplementary S1 and every cell of Table
  S10.1 with the published files: 82 PASS, 0 FAIL.

## Files without a manifest row

The six files of `results/16_posthoc_calibration/` (post hoc step 16, code at 7ea06a8, run
2026-10-27T13:43:08Z–13:44:03Z) and the six files of `results/17_methods_facts/` (step 17, code at
bb1712e and 53c1cec, run 2026-11-16) were written into the run folder after the manifest. Their published
sha256 are in `SHA256SUMS`; `district_table.csv` and `event_by_class_claim.csv` were changed by the
disclosure control (`CHANGES.csv`).
