import geopandas as gpd
import numpy as np
from shapely.geometry import box

POP = 184152   # PCBS، تجمّع نابلس (150920)، تقدير منتصف 2026
CELL = 100     # حجم الخلية بالمتر

boundary = gpd.read_file("nablus.gpkg", layer="boundary")
b = gpd.read_file("nablus.gpkg", layer="buildings_full")
b["geometry"] = b.geometry.make_valid()
area = boundary.union_all()

# شبكة خلايا فوق منطقة الدراسة
xmin, ymin, xmax, ymax = area.bounds
cells = [box(x, y, x + CELL, y + CELL)
         for x in np.arange(xmin, xmax, CELL)
         for y in np.arange(ymin, ymax, CELL)]
grid = gpd.GeoDataFrame(geometry=cells, crs=boundary.crs)
grid = grid[grid.intersects(area)].reset_index(drop=True)
grid["cell_id"] = grid.index

# مساحة المباني بكل خلية
inter = gpd.overlay(b[["geometry"]], grid, how="intersection")
inter["a"] = inter.area
grid["bldg_area"] = grid["cell_id"].map(inter.groupby("cell_id")["a"].sum()).fillna(0)

# توزيع السكان حسب مساحة المباني
grid["pop"] = grid["bldg_area"] / grid["bldg_area"].sum() * POP

print("عدد الخلايا:", len(grid))
print("خلايا فيها مباني:", int((grid.bldg_area > 0).sum()))
print("مجموع السكان الموزّع:", round(grid["pop"].sum()))
print("أعلى كثافة بخلية:", round(grid["pop"].max()), "شخص")

grid.to_file("nablus.gpkg", layer="pop_grid", driver="GPKG")
print("تم الحفظ")