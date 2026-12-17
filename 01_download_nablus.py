import osmnx as ox
import geopandas as gpd

CRS = 32636

# 1) الحدود: جرّب أسماء، وإذا فشلت استخدم دائرة حول المركز
boundary = None
for name in ["Nablus, West Bank", "Nablus Municipality, West Bank",
             "نابلس, الضفة الغربية", "Nablus, Palestine"]:
    try:
        boundary = ox.geocode_to_gdf(name).to_crs(CRS)
        print("لقيت حدود بالاسم:", name)
        break
    except Exception:
        print("ما نفع الاسم:", name)

if boundary is None:
    lat, lon = ox.geocode("Nablus, West Bank")
    pt = gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=4326).to_crs(CRS)
    boundary = gpd.GeoDataFrame(geometry=pt.buffer(5000), crs=CRS)
    print("استخدمت دائرة نصف قطرها 5 كم حول مركز نابلس")

print("مساحة الحدود (كم²):", round(boundary.area.sum() / 1e6, 1))

# 2) نحمّل البيانات داخل الحدود
poly = boundary.to_crs(4326).geometry.union_all()

b = ox.features_from_polygon(poly, tags={"building": True})
b = b[b.geometry.type.isin(["Polygon", "MultiPolygon"])].to_crs(CRS)
print("عدد المباني:", len(b))

G = ox.graph_from_polygon(poly, network_type="drive")
print("عدد التقاطعات:", len(G.nodes), "| عدد الشوارع:", len(G.edges))

try:
    bins = ox.features_from_polygon(
        poly, tags={"amenity": ["waste_basket", "waste_disposal", "recycling"]})
    print("عدد الحاويات المرسومة:", len(bins))
except Exception:
    print("عدد الحاويات المرسومة: 0")

# 3) الحفظ
b[["geometry"]].to_file("nablus.gpkg", layer="buildings", driver="GPKG")
boundary[["geometry"]].to_file("nablus.gpkg", layer="boundary", driver="GPKG")
ox.save_graphml(G, "nablus_drive.graphml")
print("تم الحفظ")