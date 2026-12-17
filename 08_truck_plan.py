"""
تخطيط جمع النفايات: أقصر مسار لكل الحاويات، تقسيم المدينة بين شاحنات،
ومكان مزدحم يُزار مرتين في اليوم.

الطريقة:
  1) الحاويات المتقاربة (20 م) = وقفة واحدة.
  2) الخلية 100 م التي فيها ≥ BUSY_KG كغم/يوم = مكان مزدحم: وقفته تُزار مرتين.
  3) الشاحنة تبدأ من المستودع، تزور الوقفات بترتيب أقرب جار ثم 2-opt
     (خوارزمية البائع المتجول)، وتعود للمستودع عند امتلاء الحمولة.
  4) المدينة تُقسم إلى قطاعات بزاوية حول المستودع. القطاع الذي يحتاج وقتاً
     أكثر من وردية واحدة يُقسم نصفين، حتى تدخل كل شاحنة في ورديتها.
  5) عدد الشاحنات = عدد القطاعات.

المدخلات:  nablus.gpkg (boundary, containers), nablus_drive.graphml
المخرجات: nablus.gpkg (depot, collection_routes, route_stops)
"""

import math
import networkx as nx
import geopandas as gpd
import numpy as np
import scipy.sparse as sp
from pyproj import Transformer
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point

CRS = 32636

# --- معاملات التشغيل (غيّرها حسب البلدية) ---------------------------------
SHIFT_H = 8.0        # ساعات عمل الشاحنة في الوردية (يوم)
SPEED_KMH = 20.0     # متوسط سرعة الشاحنة داخل المدينة
STOP_MIN = 1.0       # دقائق لكل وقفة: رصف، فتح، رجوع
BIN_MIN = 2.0        # دقائق لكل حاوية: رفع وتفريغ
CAP_KG = 6000.0      # حمولة الشاحنة بالكيلوغرام في الدورة الواحدة
BIN_CAP = 32         # أقصى عدد حاويات في الدورة الواحدة
BUSY_KG = 600.0      # خلية 100 م فيها هذا الوزن أو أكثر = مكان مزدحم
CLUSTER_M = 20.0     # الحاويات الأقرب من هذا البعد = وقفة واحدة
ROAD_FACTOR = 1.35   # طول الطريق = المسافة المستقيمة × هذا المعامل (تقدير)
MAX_TRUCKS = 40      # سقف الحماية
# موقع بلدية نابلس (OSM node 432093623, شارع الساقية): نقطة بداية الشاحنات
DEPOT_LON = 35.2631167
DEPOT_LAT = 32.2215459
SPLIT_MAX = 40       # أقصى عدد مرات تقسيم القطاعات

print("وقت الوردية:", SHIFT_H, "ساعة/يوم | الحمولة:", CAP_KG, "كغم")

# --- 1) الحاويات → وقفات ------------------------------------------------
c = gpd.read_file("nablus.gpkg", layer="containers").to_crs(CRS)
print("حاويات:", len(c))
c["cx"] = np.floor(c.geometry.x / CLUSTER_M).astype(int)
c["cy"] = np.floor(c.geometry.y / CLUSTER_M).astype(int)
st = c.dissolve(by=["cx", "cy"], aggfunc={"bin_id": "size", "kg_day": "sum"})
st = st.rename(columns={"bin_id": "bins", "kg_day": "kg"}).reset_index(drop=True)
st["geometry"] = st.geometry.centroid
print("وقفات (حاويات متقاربة معاً):", len(st))

# --- 2) المكان المزدحم: مرتان في اليوم ----------------------------------
st["bx"] = np.floor(st.geometry.x / 100).astype(int)
st["by"] = np.floor(st.geometry.y / 100).astype(int)
cell = st.groupby(["bx", "by"])["kg"].sum()
st["cell_kg"] = [cell[(a, b)] for a, b in zip(st["bx"], st["by"])]
st["visits"] = np.where(st["cell_kg"] >= BUSY_KG, 2, 1)
busy = np.flatnonzero(st["visits"].values == 2)
print(f"وقفات: {len(st)} | مزدحمة (مرتين/يوم): {len(busy)} | "
      f"نسبة {100*len(busy)/len(st):.1f}%")

# --- 3) الشبكة والمستودع ------------------------------------------------
G = nx.read_graphml("nablus_drive.graphml")        # طول الطريق بالمتر في "length"
for _, _, d in G.edges(data=True):                 # graphml يخزّن الطول كنص
    try:
        d["length"] = float(d["length"])
    except (KeyError, TypeError, ValueError):
        d["length"] = 1.0
tr = Transformer.from_crs(4326, CRS, always_xy=True)   # من درجات إلى أمتار
for n, a in list(G.nodes(data=True)):
    x, y = tr.transform(float(a["x"]), float(a["y"]))
    a["X"], a["Y"] = x, y
keys = list(G.nodes)
NX = np.array([G.nodes[n]["X"] for n in keys])
NY = np.array([G.nodes[n]["Y"] for n in keys])
KT = cKDTree(np.c_[NX, NY])
NI = {n: i for i, n in enumerate(keys)}
print("عقد الشبكة:", len(keys), flush=True)

# مصفوفة أقصر الأطوال على الشبكة بين كل العقد (سريعة، بدل Dijkstra لكل زوج)
r_, c_, w_ = [], [], []
for u, v, d in G.edges(data=True):
    i, j = NI[u], NI[v]
    r_ += [i, j]
    c_ += [j, i]
    w_ += [d["length"], d["length"]]
C = sp.csr_matrix((w_, (r_, c_)), shape=(len(keys), len(keys)))
NDIST = dijkstra(C, directed=False)
CACHE = {}


def node_dist(u, v):
    d = NDIST[NI[u], NI[v]]
    if not np.isfinite(d):
        d = ROAD_FACTOR * math.hypot(G.nodes[u]["X"] - G.nodes[v]["X"],
                                     G.nodes[u]["Y"] - G.nodes[v]["Y"])
    return float(d)


def leg_path(u, v):
    """قائمة عقد الطريق بين عقدتين (للرسم فقط)."""
    k = (u, v)
    if k not in CACHE:
        try:
            CACHE[k] = nx.shortest_path(G, u, v, weight="length")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            CACHE[k] = [u, v]
    return CACHE[k]


def nearest(x, y):
    return [keys[i] for i in KT.query(np.c_[np.atleast_1d(x), np.atleast_1d(y)], k=1)[1]]


st["node"] = nearest(st.geometry.x.values, st.geometry.y.values)

mx, my = tr.transform(DEPOT_LON, DEPOT_LAT)        # موقع البلدية بالأمتار
dep = nearest([mx], [my])[0]                        # أقرب عقدة طريق
DG = gpd.GeoDataFrame([{"name": "Nablus Municipality"}],
                      geometry=[Point(mx, my)], crs=CRS)
dxy = (G.nodes[dep]["X"], G.nodes[dep]["Y"])       # الشاحنة تبدأ من الطريق
print(f"المستودع: بلدية نابلس {round(mx)}, {round(my)} | "
      f"عقدة الطريق {round(dxy[0])}, {round(dxy[1])} | "
      f"بعد {round(math.hypot(mx-dxy[0], my-dxy[1]))} م")

X = st.geometry.x.values
Y = st.geometry.y.values
ND = st["node"].values
KG = st["kg"].values
BINS = st["bins"].values
VIS = st["visits"].values
ANG = np.arctan2(Y - dxy[1], X - dxy[0])



def tsp_order(idx, start_xy):
    """أقرب جار ثم 2-opt: أقصر مسار يزور كل الوقفات ويعود للمستودع."""
    left = list(idx)
    cur = start_xy
    tour = []
    while left:
        d = np.hypot(X[left] - cur[0], Y[left] - cur[1])
        j = left.pop(int(np.argmin(d)))
        tour.append(j)
        cur = (X[j], Y[j])
    tour = np.array(tour)
    if len(tour) < 4:
        return tour

    xy = np.vstack([np.array(start_xy), np.c_[X[tour], Y[tour]]])   # 0 = المستودع
    D = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])
    seq = np.arange(1, len(tour) + 1)          # ترتيب المواقع في xy
    n = len(seq)
    for _ in range(80):                        # سقف للدورات، يمنع الحلقة الطويلة
        improved = False
        for i in range(n - 2):
            a, b = seq[i], seq[i + 1]
            jj = np.arange(i + 2, n)
            cc = seq[jj]
            dd = np.append(seq, 0)[jj + 1]     # 0 = رجوع للمستودع
            delta = D[a, cc] + D[b, dd] - D[a, b] - D[cc, dd]
            k = int(np.argmin(delta))
            if delta[k] < -1e-6:
                j = jj[k]
                seq[i + 1:j + 1] = seq[i + 1:j + 1][::-1]
                improved = True
        if not improved:
            break
    return tour[seq - 1]


def trips_of(order):
    """قص المسار إلى دورات حسب الحمولة وعدد الحاويات."""
    out = []
    cur = []
    kg = bins = 0
    for j in order:
        vkg = KG[j] / VIS[j]
        if cur and (kg + vkg > CAP_KG or bins + BINS[j] > BIN_CAP):
            out.append(cur)
            cur, kg, bins = [], 0.0, 0
        cur.append(int(j))
        kg += vkg
        bins += BINS[j]
    if cur:
        out.append(cur)
    return out


def wave_minutes(idx):
    """دقائق ومسافة دورة كاملة (ذهاب وعودة للمستودع) لوقفات موجة واحدة."""
    if len(idx) == 0:
        return 0.0, 0.0, []
    order = tsp_order(idx, dxy)
    out = []
    total_min = total_m = 0.0
    for trip in trips_of(order):
        prev = dep
        mins = mtrs = 0.0
        for j in trip:
            ln = node_dist(prev, ND[j])
            mtrs += ln
            mins += ln / (SPEED_KMH * 1000.0 / 60.0)
            mins += STOP_MIN + BIN_MIN * BINS[j]
            prev = ND[j]
        ln = node_dist(prev, dep)
        mtrs += ln
        mins += ln / (SPEED_KMH * 1000.0 / 60.0)
        total_min += mins
        total_m += mtrs
        out.append((trip, mins, mtrs))
    return total_min, total_m, out


def split_even(idx, k):
    """قسّم وقفات إلى k قطاعات متساوية الحمل، بترتيب الزاوية حول المستودع."""
    idx = np.asarray(idx)
    if k <= 1 or len(idx) < 2:
        return [idx]
    order = idx[np.argsort(ANG[idx])]
    work = VIS[order] * (STOP_MIN + BIN_MIN * BINS[order])
    cum = np.cumsum(work)
    cuts = [0]
    for i in range(1, k):
        cuts.append(int(np.searchsorted(cum, cum[-1] * i / k)))
    cuts.append(len(order))
    parts = [order[cuts[i]:cuts[i + 1]] for i in range(k)]
    return [p for p in parts if len(p)]


todo = VIS * (STOP_MIN + BIN_MIN * BINS) + \
    2 * ROAD_FACTOR * 120.0 / (SPEED_KMH * 1000.0 / 60.0) * VIS
K = max(2, min(MAX_TRUCKS, int(math.ceil(todo.sum() / (SHIFT_H * 60 * 0.9)))))
print("تقدير أولي لعدد الشاحنات:", K)

MEMO = {}


def day_minutes(idx):
    key = tuple(np.sort(idx).tolist())
    if key in MEMO:
        return MEMO[key]
    m1 = wave_minutes(idx)[0]
    m2 = wave_minutes(np.array([j for j in idx if VIS[j] == 2], dtype=int))[0]
    MEMO[key] = m1 + m2
    return MEMO[key]


# اختبر عدد الشاحنات من K صعوداً، وتوقف عند أول عدد تدخل فيه كل شاحنة
# في وردية واحدة. القطاعات متساوية الحمل وبترتيب الزاوية حول المستودع.
ALL = np.arange(len(st))
sectors = split_even(ALL, K)
for n_truck in range(K, min(MAX_TRUCKS + 40, len(st))):
    trial = split_even(ALL, n_truck)
    mx = max(day_minutes(s) for s in trial)
    print(f"  {n_truck} شاحنة: أطول وردية {mx/60:.1f} ساعة", flush=True)
    sectors = trial
    if mx <= SHIFT_H * 60:
        break

# --- 4) الجداول النهائية وطبقات QGIS -----------------------------------
stop_rows, line_rows = [], []
tot_min = tot_km = tot_bins = 0.0
print("\nشاحنة | وقفات | حاويات | كم/يوم | ساعات | تعبئة الوردية")
print("------+-------+--------+--------+-------+--------------")
for t, idx in enumerate(sectors, start=1):
    m1, km1, trips1 = wave_minutes(idx)
    bi = np.array([j for j in idx if VIS[j] == 2], dtype=int)
    m2, km2, trips2 = wave_minutes(bi)
    mins, kms = m1 + m2, km1 + km2
    nb = float(BINS[idx].sum()) + float(BINS[bi].sum())
    tot_min += mins
    tot_km += kms
    tot_bins += nb
    print(f"{t:>6} | {len(idx)+len(bi):>5} | {nb:>6.0f} | {kms/1000:>6.1f} | "
          f"{mins/60:>5.1f} | {100*mins/(SHIFT_H*60):>5.0f}%")
    for wave, trips in ((1, trips1), (2, trips2)):
        for k, (trip, tm, km) in enumerate(trips, start=1):
            chain, prev = [], dep
            for j in trip:
                chain += leg_path(prev, ND[j])[1:]
                prev = ND[j]
            chain += leg_path(prev, dep)[1:]
            line_rows.append({
                "truck": t, "wave": wave, "trip": k,
                "stops": len(trip), "km": round(km / 1000, 2),
                "minutes": round(tm, 1),
                "geometry": LineString([(G.nodes[n]["X"], G.nodes[n]["Y"])
                                        for n in chain]),
            })
            acc = 0.0
            prev = dep
            for seq, j in enumerate(trip, start=1):
                acc += node_dist(prev, ND[j]) / (SPEED_KMH * 1000.0 / 60.0) \
                    + STOP_MIN + BIN_MIN * BINS[j]
                stop_rows.append({
                    "truck": t, "wave": wave, "trip": k, "seq": seq,
                    "bins": int(BINS[j]),
                    "kg": round(float(KG[j] / VIS[j]), 1),
                    "min_from_start": round(acc, 1),
                    "node": str(ND[j]),
                    "geometry": Point(X[j], Y[j]),
                })
                prev = ND[j]

print("------+-------+--------+--------+-------+--------------")
print(f"{len(sectors):>6} | {int(len(st)+len(busy)):>5} | {tot_bins:>6.0f} | "
      f"{tot_km/1000:>6.1f} | {tot_min/60:>5.1f} | "
      f"{100*tot_min/(len(sectors)*SHIFT_H*60):>5.0f}% (متوسط)")

print(f"\nعدد الشاحنات المطلوب: {len(sectors)} لوردية {SHIFT_H} ساعة")
print(f"مجموع ساعات العمل في اليوم: {tot_min/60:.1f} ساعة")
print(f"مجموع الكيلومترات في اليوم: {tot_km/1000:.0f} كم")
print(f"حاويات تُرفع في اليوم: {tot_bins:.0f}")

depot_gdf = DG.copy()
depot_gdf["node"] = dep
routes = gpd.GeoDataFrame(line_rows, crs=CRS)
stops_out = gpd.GeoDataFrame(stop_rows, crs=CRS)
for lyr, gdf in (("depot", depot_gdf), ("collection_routes", routes),
                 ("route_stops", stops_out)):
    gdf.to_file("nablus.gpkg", layer=lyr, driver="GPKG")
print("تم الحفظ: depot, collection_routes, route_stops")
