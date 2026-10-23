GEE_PROJECT = "[redacted: GEE project]"   # nebo tvůj nový, podle toho, co sis zvolil

AEF_COLLECTION = "GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL"
EMB_BANDS = [f"A{i:02d}" for i in range(64)]   # A00, A01, ..., A63

BASELINE_YEARS = [2019, 2020, 2021, 2022, 2023]
EVENT_YEAR = 2024
ALL_YEARS = BASELINE_YEARS + [EVENT_YEAR]