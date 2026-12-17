import geopandas as gpd
import osmnx as ox
import networkx as nx
import pandas as pd

CRS = 32636
R = 150                      # أقصى مسافة للحاوية (متر) على الشبكة
P_LIST = [25, 50, 100, 150, 200]
P = max(P_LIST)

grid = gpd.read_file("nablus.gpkg", layer="pop_grid")
grid = grid[grid["pop"] > 0].copy()
cent = grid.geometry.centroid

G = ox.project_graph(ox.load_graphml("nablus_drive.graphml"), to_crs=CRS)
Gu = ox.convert.to_undirected(G)

# نقاط الطلب: نربط كل خلية بأقرب تقاطع
nodes = ox.distance.nearest_nodes(G, X=cent.x.values, Y=cent.y.values)
popd = pd.Series(grid["pop"].values).groupby(nodes).sum().to_dict()
total = sum(popd.values())

# المواقع المرشحة: تقاطعات ليست على الشوارع السريعة
bad = {"motorway", "trunk", "primary", "motorway_link", "trunk_link", "primary_link"}
def ok(n):
    hw = set()
    for _, _, d in Gu.edges(n, data=True):
        h = d.get("highway")
        hw |= set(h) if isinstance(h, list) else {h}
    return not (hw & bad)
cands = [n for n in Gu.nodes if ok(n)]
print("المواقع المرشحة:", len(cands), "من", len(Gu.nodes))

# من كل موقع مرشح، شو بيغطي ضمن R متر
cover = {}
for c in cands:
    d = nx.single_source_dijkstra_path_length(Gu, c, cutoff=R, weight="length")
    cover[c] = {n for n in d if n in popd}

# اختيار greedy
uncovered = set(popd)
covered = 0
rows = []
for i in range(1, P + 1):
    best, gain = None, 0
    for c in cands:
        g = sum(popd[n] for n in cover[c] & uncovered)
        if g > gain:
            best, gain = c, g
    if best is None:
        break
    uncovered -= cover[best]
    covered += gain
    rows.append({"rank": i, "node": best, "gain": round(gain),
                 "cum_pct": round(100 * covered / total, 1),
                 "geometry": gpd.points_from_xy([Gu.nodes[best]["x"]], [Gu.nodes[best]["y"]])[0]})
    if i in P_LIST:
        print(f"{i} حاوية -> تغطية {100*covered/total:.1f}% من السكان")

out = gpd.GeoDataFrame(rows, crs=CRS)
out.to_file("nablus.gpkg", layer="proposed_bins", driver="GPKG")
print("تم الحفظ")
