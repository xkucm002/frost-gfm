# src/00c_check_dataset_version.py
import ee
ee.Initialize(project="[redacted: GEE project]")

col = ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")

for year in [2019, 2020, 2021, 2022, 2023, 2024]:
    img = col.filterDate(f"{year}-01-01", f"{year}-12-31").first()
    props = img.toDictionary(["DATASET_VERSION", "MODEL_VERSION"]).getInfo()
    print(f"{year}: {props}")