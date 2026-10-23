# src/00c_check_dataset_version.py
"""Diagnostic: AEF DATASET_VERSION / MODEL_VERSION per year (EE read only).

v2-F9d/e: the GEE project, collection and years come from config.py, and the
values are written to results/00c/aef_versions.csv (v1 printed them only and
hard-coded the project).
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for config.py
from config import GEE_PROJECT, AEF_COLLECTION, ALL_YEARS, RESULTS_DIR  # noqa: E402

OUT = RESULTS_DIR / "00c"


def main():
    import ee
    ee.Initialize(project=GEE_PROJECT)
    col = ee.ImageCollection(AEF_COLLECTION)
    rows = []
    for year in ALL_YEARS:
        img = col.filterDate(f"{year}-01-01", f"{year}-12-31").first()
        props = ee.Dictionary({k: img.get(k) for k in
                               ("DATASET_VERSION", "MODEL_VERSION", "system:index")}).getInfo()
        print(f"{year}: {props}")
        rows.append(dict(year=year, collection=AEF_COLLECTION,
                         first_image=props.get("system:index"),
                         DATASET_VERSION=props.get("DATASET_VERSION"),
                         MODEL_VERSION=props.get("MODEL_VERSION")))
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "aef_versions.csv", index=False)
    print(f"Saved {OUT / 'aef_versions.csv'}")


if __name__ == "__main__":
    main()
