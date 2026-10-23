# Audit status

| Phase | Status | Date | Key outputs |
|---|---|---|---|
| 0 Freeze | done | 2026-10-23 | 00_file_timestamps_original.tsv (6505 files), 00_environment.md, 00_manifest_original.csv (6464 files, sha256), snapshot commit cd8912c, _frozen/2026-10-23/ (448 MB, read-only) |
| 1 Static audit | done | 2026-10-23 | docs/PIPELINE.md, 01_inventory.md, 02_methods_facts.md (M01–M20 evidenced; M09 UNVERIFIED). Open questions for run_plan.md pending user decision |
| 2 Full rerun | not started | | |
| 3 Verification | not started | | |

## Open questions before Phase 2 (need user decision)
1. Rerun output paths: no script takes an output directory and several truncate `results/*/run_log.txt` at import. Approve a path-override commit, or run from a repo copy inside runs/<RUN_ID>/?
2. 02b (and 00b, 02a) read the LPIS shapefile from `/mnt/c/...` (02b:26): rerun against `data/raw/` (same size and mtime) via an approved override?
3. EE steps 01, 09, 11 export to fixed Drive folders and need manual downloads; `11 --parse` calls EE. Rerun all EE exports into `_rerun_<RUN_ID>` folders (hours plus manual work), or reuse the existing downloads in data/raw/?
4. May Phase 2 make one read-only EE call to establish the projection and weighting of the AEF parcel-mean `reduceRegions` (01:493, no crs)?
5. Known suspected issues (not fixed, reported only): see 01_inventory.md section E and 02_methods_facts.md M04, M15, M19.
