"""
07b_ghsl_height.py
Downloads the GHSL building height raster (GHS-BUILT-H ANBH, 2018, 100 m),
clips it to Nablus and saves it as ghsl_built_h_nablus.tif (EPSG:32636).

ANBH = average net building height in metres. Floors ~ ANBH / 3.3.

Input:  nablus.gpkg (boundary)
Output: ghsl_built_h_nablus.tif, plus a check against known floor counts
"""

import os
import urllib.request
import zipfile

import geopandas as gpd
import numpy as np
from osgeo import gdal

gdal.UseExceptions()

TILE = "GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_54009_100_V1_0_R6_C22"
URL = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_H_GLOBE_R2023A/"
       f"GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_54009_100/V1-0/tiles/{TILE}.zip")
TMP = os.path.join(os.environ.get("TEMP", "/tmp"), "ghsl")
MOLL = "+proj=moll +lon_0=0 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
OUT = "ghsl_built_h_nablus.tif"

os.makedirs(TMP, exist_ok=True)
zp = os.path.join(TMP, TILE + ".zip")
if not os.path.exists(zp):
    print("تنزيل:", TILE)
    urllib.request.urlretrieve(URL, zp)
with zipfile.ZipFile(zp) as z:
    z.extractall(TMP)
tif = os.path.join(TMP, TILE + ".tif")

boundary = gpd.read_file("nablus.gpkg", layer="boundary")
bd = boundary.to_crs(MOLL)
x0, y0, x1, y1 = bd.total_bounds
print("حدود نابلس (Mollweide):", [round(v) for v in (x0, y0, x1, y1)])

gdal.Warp(OUT, tif, dstSRS="EPSG:32636", outputBounds=None,
          xRes=100, yRes=100, srcNodata=255, dstNodata=255,
          resampleAlg="near", outputType=gdal.GDT_Float32)
print("تم القص:", OUT)

# --- تحقّق: قارن ANBH/3.3 بعدد الطوابق المعروف ---------------------------
ds = gdal.Open(OUT)
band = ds.GetRasterBand(1)
gt = ds.GetGeoTransform()
arr = band.ReadAsArray()
nod = band.GetNoDataValue()
print("قيم مسموحة:", int(((arr > 0) & (arr != nod)).sum()), "بكسل | أقصى ارتفاع:",
      round(float(arr[(arr > 0) & (arr != nod)].max()), 1), "م")

b = gpd.read_parquet("overture_buildings.parquet").to_crs(32636)
b = b[b.geometry.type.isin(["Polygon", "MultiPolygon"])]
b["geometry"] = b.geometry.make_valid()
b = b[b.intersects(boundary.union_all())].reset_index(drop=True)
p = b.geometry.representative_point()
col = ((p.x - gt[0]) / gt[1]).astype(int)
row = ((p.y - gt[3]) / gt[5]).astype(int)
v = np.full(len(b), np.nan)
ok = (col >= 0) & (col < ds.RasterXSize) & (row >= 0) & (row < ds.RasterYSize)
v[ok] = arr[row[ok], col[ok]]
v[(v <= 0) | (v == nod)] = np.nan

floors = b["num_floors"].astype("float64")
floors = floors.where(floors > 0, b["height"] / 3.3)
m = (floors > 0) & np.isfinite(v)
print("مباني فيها قياسان (طوابق معروفة + ANBH):", int(m.sum()))
if m.sum() > 5:
    pred = v[m] / 3.3
    print("  طوابق معروفة (وسيط):", round(float(floors[m].median()), 1))
    print("  طوابق من ANBH  (وسيط):", round(float(np.median(pred)), 1))
    print("  فرق وسيط مطلق:", round(float(np.median(np.abs(pred - floors[m]))), 1), "طابق")
    print("  معامل الارتباط:", round(float(np.corrcoef(pred, floors[m])[0, 1]), 2))
print("تغطية ANBH لكل المباني:", round(100 * np.isfinite(v).mean(), 1), "%")
