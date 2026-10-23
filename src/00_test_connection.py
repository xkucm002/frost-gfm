import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ee
from config import GEE_PROJECT, AEF_COLLECTION

ee.Initialize(project=GEE_PROJECT)

aef = ee.ImageCollection(AEF_COLLECTION)
img = aef.filter(ee.Filter.calendarRange(2024, 2024, "year")) \
         .filterBounds(ee.Geometry.Point([16.8175, 48.9061])) \
         .first()

print("Pásma:", img.bandNames().getInfo()[:3], "...")
print("Počet pásem:", img.bandNames().size().getInfo())
print("DATASET_VERSION:", img.get("DATASET_VERSION").getInfo())
print("MODEL_VERSION:", img.get("MODEL_VERSION").getInfo())

pt = ee.Geometry.Point([16.8175, 48.9061])  # Velké Pavlovice
vals = img.reduceRegion(ee.Reducer.first(), pt, 10).getInfo()

import numpy as np
v = np.array([vals[b] for b in sorted(vals, key=lambda x: int(x[1:]))])
print("Norma vektoru:", np.linalg.norm(v))