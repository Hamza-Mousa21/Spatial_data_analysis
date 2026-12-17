import subprocess
import geopandas as gpd

BUFFER_M = 0   # زيّدها (مثلاً 1000) لو بدك مباني أبعد من حدودنا

boundary = gpd.read_file("nablus.gpkg", layer="boundary")
area = boundary.buffer(BUFFER_M).union_all() if BUFFER_M else boundary.union_all()
area_ll = gpd.GeoSeries([area], crs=boundary.crs).to_crs(4326).iloc[0]
w, s, e, n = area_ll.bounds

subprocess.run([
    "overturemaps", "download",
    f"--bbox={w},{s},{e},{n}",
    "-f", "geoparquet", "--type=building",
    "-o", "overture_buildings.parquet",
], check=True)

b = gpd.read_parquet("overture_buildings.parquet").to_crs(boundary.crs)
b = b[b.geometry.type.isin(["Polygon", "MultiPolygon"])]
b["geometry"] = b.geometry.make_valid()
b = b[b.intersects(area)].copy()

print("عدد المباني (Overture):", len(b))
print("مساحة المباني (كم²):", round(b.area.sum() / 1e6, 2))
if "sources" in b.columns:
    print(b["sources"].apply(lambda x: x[0]["dataset"] if x is not None and len(x) else "?")
            .value_counts().to_dict())

b[["geometry"]].to_file("nablus.gpkg", layer="buildings_full", driver="GPKG")
print("تم الحفظ")
