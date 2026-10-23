<context>
Repository: <repo> (WSL Ubuntu). CLAUDE.md defines the hard rules, paths,
roles and phases; follow it. This session covers Phase 0 (freeze) and Phase 1 (static
audit) only. Git is initialised but has no commits; nothing is tracked. The original
outputs in data/processed/, results/ and outputs/ were produced by scripts that may have
been edited afterwards, so file timestamps are evidence and must be captured first.
</context>

<task>
Phase 0 — Freeze. Do these steps yourself, in this order:

0.1 Before anything else, write docs/audit/00_file_timestamps_original.tsv with mtime
    (ISO, seconds), size and path for every file in the repo except .venv/ and __pycache__/.
0.2 Write docs/audit/00_environment.md: Python version, `pip freeze` of .venv,
    earthengine-api and geotessera versions, OS, free disk space on the repo filesystem,
    `du -sh` of data/raw, data/processed, results, outputs. For EE credentials state only
    whether they exist and at which path.
0.3 Secret scan of the repo (excluding .venv/): credential-like files and strings
    (service-account JSON, "private_key", "refresh_token", API keys). Report paths only,
    never contents.
0.4 Create .gitignore covering: data/, results/, outputs/, runs/, _frozen/, __pycache__/,
    .venv/, *.pyc, CLAUDE.local.md, .claude/settings.local.json, and every secret file from
    0.3. Then make the initial commit of all remaining files (code, config.py, .cursorrules,
    CLAUDE.md, .claude/, docs/) with the message
    "Snapshot of code state before verification (2026-10-23)".
    If git user.name or user.email is not configured, stop and ask me.
0.5 Write docs/audit/00_manifest_original.csv (path, size, sha256, mtime) for every file in
    data/raw/, data/processed/, results/ and outputs/. Run it in the background if large.
0.6 Frozen copy: if free disk ≥ 2 × size(data/processed + results + outputs), copy these
    three with `cp -a` to _frozen/2026-10-23/ and make that tree read-only (chmod -R a-w).
    Otherwise do not copy; report the sizes and stop Phase 0 there.
0.7 Create docs/audit/STATUS.md (table: phase | status | date | key outputs) and mark
    Phase 0 done.

Phase 1 — Static audit:

1.1 Delegate to the pipeline-auditor subagent. Brief: follow your system prompt; inputs are
    CLAUDE.md, docs/audit/claims_from_draft.md and docs/audit/00_*; pay particular attention
    to the missing steps 03 and 08, to outputs older than their producer scripts, and to
    items M01–M04 and M19.
1.2 When it returns, read docs/PIPELINE.md, docs/audit/01_inventory.md and
    docs/audit/02_methods_facts.md yourself. Check that every M-item has `path:line`
    evidence or is marked UNVERIFIED, and that the execution order has no cycle or gap.
    Send gaps back to the auditor once; anything still open becomes an open question.
1.3 Commit docs/ with the message "Phase 1 static audit". Update STATUS.md.
</task>

<constraints>
- Do not run any pipeline script. No Earth Engine calls, no downloads, no network.
- Files you may create: docs/**, .gitignore, _frozen/** (step 0.6). Do not edit src/,
  config.py, data/, results/ or outputs/.
- Stop and ask before any action not listed above.
</constraints>

<done_when>
- docs/audit/00_file_timestamps_original.tsv, 00_environment.md, 00_manifest_original.csv,
  STATUS.md, docs/PIPELINE.md, docs/audit/01_inventory.md and 02_methods_facts.md exist.
- `git log --oneline` shows the snapshot commit and the Phase 1 commit.
- Your final reply to me is in Czech, at most 25 lines:
  (1) snapshot commit hash; (2) frozen copy size, or why it was skipped;
  (3) execution order as found; (4) what 03 and 08 were, if determinable;
  (5) the ten most serious issues ranked by impact on the article's conclusions;
  (6) open questions that need my decision before the full rerun.
</done_when>
