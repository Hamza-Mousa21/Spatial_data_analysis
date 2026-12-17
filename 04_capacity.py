import math
import geopandas as gpd
import osmnx as ox
import networkx as nx
import pandas as pd

CRS = 32636
R = 150                # أقصى مسافة للحاوية (متر) على الشبكة
COVER_TARGET = 0.95    # نسبة السكان المطلوب تغطيتهم

# معاملات النفايات (غيّرها حسب بيانات البلدية)
PCAP = 1.0             # كغم/فرد/يوم (PCBS، متوسط الضفة)
SHARE = 0.947          # نسبة من بيرموا بالحاويات (تعداد 2017، الضفة)
BIN_L = 1100           # سعة الحاوية بالليتر (افتراض: يلزم تحقق)
DENSITY = 200          # كثافة النفايات كغم/م3 (افتراض: يلزم تحقق)
INTERVAL = 1           # أيام بين مرتين الجمع
BIN_KG = BIN_L / 1000 * DENSITY

grid = gpd.read_file("nablus.gpkg", layer="pop_grid")
grid = grid[grid["pop"] > 0].copy()
cent = grid.geometry.centroid

G = ox.project_graph(ox.load_graphml("nablus_drive.graphml"), to_crs=CRS)
Gu = ox.convert.to_undirected(G)

nodes = ox.distance.nearest_nodes(G, X=cent.x.values, Y=cent.y.values)
popd = pd.Series(grid["pop"].values).groupby(nodes).sum().to_dict()
total = sum(popd.values())

bad = {"motorway", "trunk", "primary", "motorway_link", "trunk_link", "primary_link"}
def ok(n):
    hw = set()
    for _, _, d in Gu.edges(n, data=True):
        h = d.get("highway")
        hw |= set(h) if isinstance(h, list) else {h}
    return not (hw & bad)
cands = [n for n in Gu.nodes if ok(n)]

cover = {}
for c in cands:
    d = nx.single_source_dijkstra_path_length(Gu, c, cutoff=R, weight="length")
    cover[c] = {n for n in d if n in popd}

# 1) اختيار المواقع حتى نصل نسبة التغطية المستهدفة
uncovered, covered, sites = set(popd), 0, []
while covered / total < COVER_TARGET:
    best, gain = None, 0
    for c in cands:
        g = sum(popd[n] for n in cover[c] & uncovered)
        if g > gain:
            best, gain = c, g
    if best is None:
        break
    uncovered -= cover[best]
    covered += gain
    sites.append(best)
print(f"عدد المواقع: {len(sites)} | التغطية: {100*covered/total:.1f}%")

# 2) كل تقاطع يروح لأقرب موقع مختار
dist, paths = nx.multi_source_dijkstra(Gu, sites, cutoff=R, weight="length")
load = {s: 0.0 for s in sites}
for n, p in popd.items():
    if n in paths:
        load[paths[n][0]] += p

# 3) عدد الحاويات من السعة
def bins_for(pop, pcap=PCAP, interval=INTERVAL):
    kg = pop * pcap * SHARE
    return max(1, math.ceil(kg * interval / BIN_KG))

rows = []
for s in sites:
    rows.append({"node": s, "pop": round(load[s]),
                 "kg_day": round(load[s] * PCAP * SHARE),
                 "bins": bins_for(load[s]),
                 "geometry": gpd.points_from_xy([Gu.nodes[s]["x"]], [Gu.nodes[s]["y"]])[0]})
out = gpd.GeoDataFrame(rows, crs=CRS)

print(f"نفايات يومية: {out.kg_day.sum()/1000:.0f} طن/يوم")
print(f"مجموع الحاويات: {out.bins.sum()} | أكبر عدد بموقع: {out.bins.max()} | المتوسط: {out.bins.mean():.1f}")
print("مواقع فيها أكثر من 4 حاويات:", int((out.bins > 4).sum()))

# حساسية: كمية النفايات للفرد × أيام الجمع
print("\nحساسية (مجموع الحاويات):")
for pc in (1.0, 1.5):
    for iv in (1, 2, 3):
        t = sum(bins_for(load[s], pc, iv) for s in sites)
        print(f"  {pc} كغم/فرد، جمع كل {iv} يوم -> {t}")

out.to_file("nablus.gpkg", layer="bin_sites", driver="GPKG")
print("تم الحفظ")
