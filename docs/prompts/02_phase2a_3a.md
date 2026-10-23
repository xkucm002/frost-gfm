<context>
Phases 0–1 are done (commits cd8912c, 15dc1fc). Read CLAUDE.md, docs/PIPELINE.md,
docs/audit/STATUS.md, 01_inventory.md and 02_methods_facts.md before acting.
This session covers Phase 2a (path refactor + reproduction run R1 of the CURRENT code) and
Phase 3a (verification of R1 against _frozen/2026-10-23/).
The issues found in Phase 1 (asymmetric centroids, bootstrap inner realisation, SZIF
leading zeros, population and district mismatches, positive-control bootstrap, AEF
parcel-mean norms) are NOT fixed in this session. They are fixed later in v2, one approved
commit at a time. R1 must reproduce the current code as it is.
</context>

<decisions approved_by="user">
D1 Output paths: one refactor commit routing every path through config.py:
   FROST_ROOT = repo root (code, data/raw); FROST_OUT = base for all derived outputs
   (data/processed, results, outputs). Both are environment variables whose defaults
   reproduce today's behaviour exactly. Only path handling changes.
D2 Shapefile read by 02b: switch from /mnt/c to data/raw/ only if the sha256 of every
   component (.shp .shx .dbf .prj .cpg and any others) is identical; otherwise stop.
D3 Earth Engine in R1: no exports, no asset writes, no re-export. Reuse the downloaded EE
   products. Read-only calls allowed: (a) one call to determine projection, scale,
   reducer weighting and pixel inclusion of the AEF parcel extraction
   (src/01_lpis_national_to_ee.py:493); (b) the calls made by 11 --parse, only after you
   confirm in the code that they are read-only. Log every EE call in the run directory.
D4 TESSERA in R1: no re-download. Reuse local tiles; verify them against the manifest
   sha256 (and geotessera's own hash check if it offers one without downloading).
D5 Manuscript wording (pre-declaration, 2019 in the positive control) is decided outside
   this repository. Do not edit any manuscript text.
</decisions>

<task>
2a.1 Replace the "Current mission" list in CLAUDE.md with:
     0 Freeze — done (cd8912c) · 1 Static audit — done (15dc1fc) ·
     2a Path refactor + reproduction run R1 of current code → runs/R1_20261023/ ·
     3a Verification of R1 vs _frozen → docs/audit/03_comparison.md, 04_claims_ledger.csv, 05_sanity_checks.md ·
     2b v2 fixes, one approved commit each, then run R2 — the manuscript numbers come from R2 ·
     3b Verification of R2 and final claims ledger.
     Commit.
2a.2 Path refactor (D1). Acceptance, all required:
     (i) `grep -rnE "/home/<user>|/mnt/c" src config.py` returns nothing;
     (ii) every changed line in `git diff` is path handling; write
          docs/audit/06_refactor_note.md listing each file changed and why;
     (iii) `python -m py_compile` passes for every script;
     (iv) with FROST_OUT unset, every resolved output path equals the original path
          (print a before/after table for all outputs into the note).
     Commit: "Route all paths through config (no logic change)".
2a.3 Shapefile switch (D2). Separate commit.
2a.4 Read-only EE call (D3a). Record call and output under M16 in 02_methods_facts.md and
     state whether AEF and TESSERA use the same CRS, pixel inclusion rule and weighting.
     Commit.
2a.5 Write docs/audit/run_plan.md for RUN_ID=R1_20261023, FROST_OUT=runs/R1_20261023:
     environment variables; per step: script, exact command, mode RUN / REUSE / SKIP
     (diagnostics), inputs, expected outputs, expected runtime, max wait;
     "Staged inputs" = files R1 reuses instead of regenerating, copied from
     _frozen/2026-10-23/ or data/raw/ into the run directory before the run, each with
     sha256; "Not reproduced" = steps that cannot run without EE writes or downloads, with
     the reason. A script that mixes local computation and EE writes and cannot skip the EE
     part is REUSE and listed as not reproduced. Commit.
2a.6 Delegate execution of run_plan.md to the pipeline-runner subagent.
3a.1 Delegate to the results-verifier subagent: tasks 1–5 of its system prompt for
     runs/R1_20261023/ vs _frozen/2026-10-23/, plus:
     a) the Section 3.2 decision rule evaluated under BOTH readings for every model and
        score — conditions (ii) and (iii) as point estimates and as lower CI bounds — as a
        pass/fail table per condition, in 03_comparison.md;
     b) SZIF join completeness: total SZIF records, matched, unmatched by reason (leading
        zeros, absent from LPIS, outside the three classes, below the area filter, other),
        with the ID pairs of every unmatched record;
     c) for every MISMATCH, whether 01_inventory.md had flagged the original output as stale.
3a.2 Read the verifier's reports yourself, check that every MISMATCH has a discrepancy
     class with evidence, update STATUS.md, commit docs/ and tools/verify/.
</task>

<constraints>
- Code changes only as in 2a.1–2a.4. No change to any computation, parameter, filter,
  seed, threshold or output file name.
- R1 writes only under runs/R1_20261023/. Originals, data/raw/ and _frozen/ stay untouched.
- No EE exports or asset writes, no downloads, no pip install.
- Stop and ask before: any step estimated > 2 h; anything needing EE writes or network
  downloads; any script that would write outside FROST_OUT; any deviation from this plan.
</constraints>

<done_when>
- Commits exist for 2a.1–2a.5 and 3a.2; runs/R1_20261023/RUN_REPORT.md exists;
  docs/audit/03_comparison.md, 04_claims_ledger.csv and 05_sanity_checks.md exist.
- Final reply to me in Czech, at most 30 lines:
  (1) commit hashes; (2) M16 result: do AEF and TESSERA sampling match?;
  (3) R1 steps RUN / REUSE / not reproduced; (4) claims ledger counts by status;
  (5) every MISMATCH with its class (A–E); (6) decision-rule table summary: which model
  and score passes under which reading; (7) SZIF join result; (8) blind recomputation
  agreement; (9) open questions.
</done_when>
