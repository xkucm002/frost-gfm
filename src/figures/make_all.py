"""Build Figures 1-7 and Supplementary Fig. S8 of the manuscript from the archived final-run outputs.

Usage (repo root, project venv):  python src/figures/make_all.py

1. Phase 0 (phase0_check.py): inputs, checksums and expected manuscript values.
   Any FAIL stops the build before a figure is drawn.
2. Figures 1-7 -> figures/figNN_*.pdf/.png (Fig. 2 = fig03_workflow also .svg) + figures/figNN_*_data.csv.
   fig05_sentinel2_vs_embeddings.py writes Fig. 5 (fig5_s2_auc_2024.*, single panel) and
   Supplementary Fig. S8 (figS8_s2_paired_differences.*); the former two-panel
   fig05_sentinel2_vs_embeddings.* files are no longer written.
3. figures/README_figures.md regenerated from the check and data tables.

Nothing here re-runs or changes an analysis: AUCs, intervals and scores are read
from runs/R2b_20261027; only descriptive medians / IQRs are computed (Fig. 3 gate, Fig. 6).
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True                     # keep src/ free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))

FIGURES = ["fig01_study_area", "fig02_gdd_frost_dose", "fig03_workflow", "fig04_auc_by_year",
           "fig05_sentinel2_vs_embeddings",  # -> fig5_s2_auc_2024 + figS8_s2_paired_differences
           "fig06_change_by_class", "fig07_positive_control"]


def main() -> int:
    import phase0_check
    rc = phase0_check.main()
    if rc != 0:
        print("Phase 0 did not pass: no figure was built.")
        return rc
    for name in FIGURES:
        importlib.import_module(name).main()
    import readme
    readme.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
