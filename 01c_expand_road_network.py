
import osmnx as ox
import geopandas as gpd

CRS = 32636
BUFFER_M = 5000

# قراءة حدود نابلس المحفوظة
boundary = gpd.read_file("nablus.gpkg", layer="boundary").to_crs(CRS)

# توسيع منطقة تنزيل الطرق فقط بمقدار 5 كم
area = boundary.geometry.union_all().buffer(BUFFER_M)

# تحويل المنطقة إلى WGS84 حتى يستخدمها OSMnx
area_wgs84 = gpd.GeoSeries([area], crs=CRS).to_crs(4326).iloc[0]

print("جاري تنزيل شبكة الطرق الموسعة...")

G = ox.graph_from_polygon(
    area_wgs84,
    network_type="drive"
)

print("عدد عقد الطرق:", len(G.nodes))
print("عدد الشوارع:", len(G.edges))

# حفظها باسم جديد، دون المساس بالشبكة القديمة
ox.save_graphml(G, "nablus_drive_transfer.graphml")

print("تم حفظ شبكة الطرق الموسعة بنجاح.")
