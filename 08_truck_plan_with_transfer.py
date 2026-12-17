
"""
تخطيط جمع النفايات مع محطة ترحيل الصيرفي.

- بداية كل موجة تشغيل من بلدية نابلس.
- تفريغ الحمولة في محطة الصيرفي بعد كل رحلة.
- الرحلة التالية تبدأ من محطة الصيرفي.
- بعد آخر تفريغ تعود الشاحنة إلى البلدية.
- المناطق المزدحمة تُزار مرتين.
- النتائج تحفظ في GeoPackage مستقل.
"""

import os
import math
from functools import lru_cache

import networkx as nx
import geopandas as gpd
import numpy as np
import scipy.sparse as sp

from pyproj import Transformer
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point


# ------------------------------------------------------------
# 1. إعدادات التشغيل
# ------------------------------------------------------------

CRS = 32636

SHIFT_H = 8.0
SPEED_KMH = 20.0

STOP_MIN = 1.0
BIN_MIN = 2.0
UNLOAD_MIN = 20.0  # وقت تفريغ افتراضي لكل رحلة بالدقائق

CAP_KG = 6000.0
BIN_CAP = 32

BUSY_KG = 600.0
CLUSTER_M = 20.0
ROAD_FACTOR = 1.35

MAX_TRUCKS = 40

DEPOT_LON = 35.2631167
DEPOT_LAT = 32.2215459

TRANSFER_LAYER = "sairafi_station"

MAX_SNAP_M = 300.0

OUTPUT_FILE = "nablus_transfer_routes.gpkg"

print("وقت الوردية:", SHIFT_H, "ساعة")
print("حمولة الشاحنة:", CAP_KG, "كغم")
print("وقت التفريغ الافتراضي:", UNLOAD_MIN, "دقيقة")


# ------------------------------------------------------------
# 2. قراءة الحاويات ومحطة الصيرفي
# ------------------------------------------------------------

c = gpd.read_file(
    "nablus.gpkg",
    layer="containers"
).to_crs(CRS)

if c.empty:
    raise RuntimeError("طبقة containers فارغة.")

required_columns = ["bin_id", "kg_day"]

for col in required_columns:
    if col not in c.columns:
        raise RuntimeError(
            f"العمود المطلوب غير موجود في containers: {col}"
        )

print("عدد الحاويات:", len(c))

transfer_gdf = gpd.read_file(
    "nablus.gpkg",
    layer=TRANSFER_LAYER
).to_crs(CRS)

if transfer_gdf.empty:
    raise RuntimeError(
        f"طبقة {TRANSFER_LAYER} فارغة."
    )

transfer_point = transfer_gdf.geometry.iloc[0]

if transfer_point.geom_type != "Point":
    raise RuntimeError(
        "موقع محطة الصيرفي يجب أن يكون نقطة Point."
    )

print("تم تحميل موقع محطة الصيرفي.")


# ------------------------------------------------------------
# 3. تجميع الحاويات المتقاربة في وقفات
# ------------------------------------------------------------

c["cx"] = np.floor(
    c.geometry.x / CLUSTER_M
).astype(int)

c["cy"] = np.floor(
    c.geometry.y / CLUSTER_M
).astype(int)

st = c.dissolve(
    by=["cx", "cy"],
    aggfunc={
        "bin_id": "size",
        "kg_day": "sum"
    }
)

st = st.rename(
    columns={
        "bin_id": "bins",
        "kg_day": "kg"
    }
).reset_index(drop=True)

st["geometry"] = st.geometry.centroid

print("عدد الوقفات:", len(st))


# ------------------------------------------------------------
# 4. تحديد المناطق المزدحمة
# ------------------------------------------------------------

st["bx"] = np.floor(
    st.geometry.x / 100
).astype(int)

st["by"] = np.floor(
    st.geometry.y / 100
).astype(int)

cell = st.groupby(
    ["bx", "by"]
)["kg"].sum()

st["cell_kg"] = [
    cell[(a, b)]
    for a, b in zip(st["bx"], st["by"])
]

st["visits"] = np.where(
    st["cell_kg"] >= BUSY_KG,
    2,
    1
)

busy = np.flatnonzero(
    st["visits"].values == 2
)

print(
    f"الوقفات: {len(st)} | "
    f"المناطق المزدحمة: {len(busy)}"
)


# ------------------------------------------------------------
# 5. قراءة شبكة الطرق
# ------------------------------------------------------------

G = nx.read_graphml(
    "nablus_drive_transfer.graphml"
)

G = G.to_undirected()

for _, _, d in G.edges(data=True):
    try:
        d["length"] = float(d["length"])
    except (KeyError, TypeError, ValueError):
        d["length"] = 1.0

tr = Transformer.from_crs(
    4326,
    CRS,
    always_xy=True
)

for n, a in G.nodes(data=True):

    x, y = tr.transform(
        float(a["x"]),
        float(a["y"])
    )

    a["X"] = x
    a["Y"] = y

keys = list(G.nodes)

NX = np.array([
    G.nodes[n]["X"]
    for n in keys
])

NY = np.array([
    G.nodes[n]["Y"]
    for n in keys
])

KT = cKDTree(
    np.c_[NX, NY]
)

NI = {
    n: i
    for i, n in enumerate(keys)
}

print("عدد عقد شبكة الطرق:", len(keys))


# ------------------------------------------------------------
# 6. إنشاء شبكة المسافات
# ------------------------------------------------------------

# نحتفظ بأقصر وصلة بين كل عقدتين.
# هذا يمنع جمع أطوال الطرق المتوازية بالخطأ.

edge_weights = {}

for u, v, d in G.edges(data=True):

    i = NI[u]
    j = NI[v]

    weight = float(d["length"])

    pair = (min(i, j), max(i, j))

    if (
        pair not in edge_weights
        or weight < edge_weights[pair]
    ):
        edge_weights[pair] = weight

rows = []
cols = []
weights = []

for (i, j), weight in edge_weights.items():

    rows.extend([i, j])
    cols.extend([j, i])
    weights.extend([weight, weight])

C = sp.csr_matrix(
    (weights, (rows, cols)),
    shape=(len(keys), len(keys))
)

# حساب المسافات من عقدة واحدة عند الحاجة،
# بدل حساب جميع المسافات بين كل العقد دفعة واحدة.

@lru_cache(maxsize=24)
def distances_from(source):

    return dijkstra(
        C,
        directed=False,
        indices=NI[source]
    )


CACHE = {}


def nearest(x, y):

    indices = KT.query(
        np.c_[
            np.atleast_1d(x),
            np.atleast_1d(y)
        ],
        k=1
    )[1]

    return [
        keys[i]
        for i in np.atleast_1d(indices)
    ]


def node_dist(u, v):

    d = distances_from(u)[NI[v]]

    if not np.isfinite(d):
        raise RuntimeError(
            "لا يوجد اتصال عبر شبكة الطرق بين موقعين. "
            "تحقق من اتصال محطة الصيرفي بالشبكة."
        )

    return float(d)


def leg_path(u, v):

    k = (u, v)

    if k not in CACHE:

        try:
            CACHE[k] = nx.shortest_path(
                G,
                u,
                v,
                weight="length"
            )

        except (
            nx.NetworkXNoPath,
            nx.NodeNotFound
        ):
            raise RuntimeError(
                "تعذر إيجاد طريق بين موقعين. "
                "تحقق من اتصال شبكة الطرق."
            )

    return CACHE[k]


# ------------------------------------------------------------
# 7. تحديد البلدية ومحطة الصيرفي على شبكة الطرق
# ------------------------------------------------------------

mx, my = tr.transform(
    DEPOT_LON,
    DEPOT_LAT
)

tx = transfer_point.x
ty = transfer_point.y

dep = nearest(
    [mx],
    [my]
)[0]

transfer_node = nearest(
    [tx],
    [ty]
)[0]

depot_snap = math.hypot(
    mx - G.nodes[dep]["X"],
    my - G.nodes[dep]["Y"]
)

transfer_snap = math.hypot(
    tx - G.nodes[transfer_node]["X"],
    ty - G.nodes[transfer_node]["Y"]
)

print(
    "بعد البلدية عن أقرب طريق:",
    round(depot_snap),
    "م"
)

print(
    "بعد الصيرفي عن أقرب طريق:",
    round(transfer_snap),
    "م"
)

if depot_snap > MAX_SNAP_M:
    raise RuntimeError(
        "نقطة البلدية بعيدة عن شبكة الطرق."
    )

if transfer_snap > MAX_SNAP_M:
    raise RuntimeError(
        "محطة الصيرفي بعيدة عن شبكة الطرق الحالية. "
        "يجب توسيع الشبكة لتصل إلى المحطة."
    )

depot_transfer_distance = node_dist(
    dep,
    transfer_node
)

print(
    "مسافة الطريق بين البلدية والصيرفي:",
    round(depot_transfer_distance),
    "متر"
)

DG = gpd.GeoDataFrame(
    [{"name": "Nablus Municipality"}],
    geometry=[Point(mx, my)],
    crs=CRS
)

TG = gpd.GeoDataFrame(
    [{"name": "Al-Sairafi Transfer Station"}],
    geometry=[transfer_point],
    crs=CRS
)

dxy = (
    G.nodes[dep]["X"],
    G.nodes[dep]["Y"]
)


# ------------------------------------------------------------
# 8. ربط الوقفات بأقرب عقدة طريق
# ------------------------------------------------------------

st["node"] = nearest(
    st.geometry.x.values,
    st.geometry.y.values
)


# ------------------------------------------------------------
# 9. تجهيز بيانات الوقفات
# ------------------------------------------------------------

X = st.geometry.x.values
Y = st.geometry.y.values

ND = st["node"].values
KG = st["kg"].values
BINS = st["bins"].values
VIS = st["visits"].values

ANG = np.arctan2(
    Y - dxy[1],
    X - dxy[0]
)


# ------------------------------------------------------------
# 10. ترتيب الوقفات
# ------------------------------------------------------------

def tsp_order(idx, start_xy):

    left = list(idx)
    cur = start_xy
    tour = []

    while left:

        d = np.hypot(
            X[left] - cur[0],
            Y[left] - cur[1]
        )

        j = left.pop(
            int(np.argmin(d))
        )

        tour.append(j)
        cur = (X[j], Y[j])

    tour = np.array(tour)

    if len(tour) < 4:
        return tour

    xy = np.vstack([
        np.array(start_xy),
        np.c_[X[tour], Y[tour]]
    ])

    D = np.hypot(
        xy[:, None, 0] - xy[None, :, 0],
        xy[:, None, 1] - xy[None, :, 1]
    )

    seq = np.arange(
        1,
        len(tour) + 1
    )

    n = len(seq)

    for _ in range(80):

        improved = False

        for i in range(n - 2):

            a = seq[i]
            b = seq[i + 1]

            jj = np.arange(
                i + 2,
                n
            )

            cc = seq[jj]
            dd = np.append(seq, 0)[jj + 1]

            delta = (
                D[a, cc]
                + D[b, dd]
                - D[a, b]
                - D[cc, dd]
            )

            k = int(np.argmin(delta))

            if delta[k] < -1e-6:

                j = jj[k]

                seq[i + 1:j + 1] = (
                    seq[i + 1:j + 1][::-1]
                )

                improved = True

        if not improved:
            break

    return tour[seq - 1]


# ------------------------------------------------------------
# 11. تقسيم الوقفات حسب الحمولة
# ------------------------------------------------------------

def trips_of(order):

    out = []

    cur = []
    kg = 0.0
    bins = 0

    for j in order:

        vkg = KG[j] / VIS[j]

        if cur and (
            kg + vkg > CAP_KG
            or bins + BINS[j] > BIN_CAP
        ):

            out.append(cur)

            cur = []
            kg = 0.0
            bins = 0

        if (
            vkg > CAP_KG
            or BINS[j] > BIN_CAP
        ):
            raise RuntimeError(
                f"الوقفة رقم {j} تتجاوز حمولة الشاحنة وحدها."
            )

        cur.append(int(j))

        kg += vkg
        bins += BINS[j]

    if cur:
        out.append(cur)

    return out


# ------------------------------------------------------------
# 12. حساب الرحلات مع محطة الصيرفي
# ------------------------------------------------------------

def wave_plan(idx):

    if len(idx) == 0:
        return 0.0, 0.0, []

    order = tsp_order(
        idx,
        dxy
    )

    trips = trips_of(order)

    current = dep

    total_min = 0.0
    total_m = 0.0

    results = []

    for trip_number, trip in enumerate(
        trips,
        start=1
    ):

        start_node = current

        mins = 0.0
        meters = 0.0

        chain = []

        previous = current

        # زيارة الحاويات
        for j in trip:

            distance = node_dist(
                previous,
                ND[j]
            )

            meters += distance

            mins += distance / (
                SPEED_KMH * 1000.0 / 60.0
            )

            mins += (
                STOP_MIN
                + BIN_MIN * BINS[j]
            )

            chain += leg_path(
                previous,
                ND[j]
            )[1:]

            previous = ND[j]

        # الذهاب إلى محطة الصيرفي
        distance = node_dist(
            previous,
            transfer_node
        )

        meters += distance

        mins += distance / (
            SPEED_KMH * 1000.0 / 60.0
        )

        chain += leg_path(
            previous,
            transfer_node
        )[1:]

        # تفريغ الحمولة
        mins += UNLOAD_MIN

        # آخر رحلة ترجع إلى البلدية
        is_last_trip = (
            trip_number == len(trips)
        )

        if is_last_trip:

            distance = node_dist(
                transfer_node,
                dep
            )

            meters += distance

            mins += distance / (
                SPEED_KMH * 1000.0 / 60.0
            )

            chain += leg_path(
                transfer_node,
                dep
            )[1:]

        total_min += mins
        total_m += meters

        results.append({
            "trip": trip,
            "minutes": mins,
            "meters": meters,
            "start_node": start_node,
            "end_node": (
                dep
                if is_last_trip
                else transfer_node
            ),
            "geometry": LineString([
                (
                    G.nodes[n]["X"],
                    G.nodes[n]["Y"]
                )
                for n in chain
            ])
        })

        current = transfer_node

    return (
        total_min,
        total_m,
        results
    )


# ------------------------------------------------------------
# 13. تقسيم المدينة إلى قطاعات
# ------------------------------------------------------------

todo = (
    VIS * (STOP_MIN + BIN_MIN * BINS)
    +
    2 * ROAD_FACTOR * 120.0
    / (SPEED_KMH * 1000.0 / 60.0)
    * VIS
    +
    UNLOAD_MIN * VIS
)

K = max(
    2,
    min(
        MAX_TRUCKS,
        int(
            math.ceil(
                todo.sum()
                / (SHIFT_H * 60 * 0.9)
            )
        )
    )
)

print(
    "التقدير الأولي للشاحنات:",
    K
)


def split_even(idx, k):

    idx = np.asarray(idx)

    if k <= 1 or len(idx) < 2:
        return [idx]

    order = idx[
        np.argsort(ANG[idx])
    ]

    work = (
        VIS[order]
        * (STOP_MIN + BIN_MIN * BINS[order])
    )

    cum = np.cumsum(work)

    cuts = [0]

    for i in range(1, k):

        cuts.append(
            int(
                np.searchsorted(
                    cum,
                    cum[-1] * i / k
                )
            )
        )

    cuts.append(len(order))

    parts = [
        order[cuts[i]:cuts[i + 1]]
        for i in range(k)
    ]

    return [
        p
        for p in parts
        if len(p)
    ]


MEMO = {}


def day_minutes(idx):

    key = tuple(
        np.sort(idx).tolist()
    )

    if key in MEMO:
        return MEMO[key]

    m1 = wave_plan(idx)[0]

    second_wave = np.array(
        [
            j
            for j in idx
            if VIS[j] == 2
        ],
        dtype=int
    )

    m2 = wave_plan(second_wave)[0]

    MEMO[key] = m1 + m2

    return MEMO[key]


ALL = np.arange(len(st))

sectors = split_even(
    ALL,
    K
)

for n_truck in range(
    K,
    min(MAX_TRUCKS + 40, len(st))
):

    trial = split_even(
        ALL,
        n_truck
    )

    mx = max(
        day_minutes(s)
        for s in trial
    )

    print(
        f"{n_truck} شاحنة: "
        f"أطول وردية {mx / 60:.1f} ساعة"
    )

    sectors = trial

    if mx <= SHIFT_H * 60:
        break

else:

    if mx > SHIFT_H * 60:
        raise RuntimeError(
            "لم نتمكن من تقسيم العمل إلى ورديات "
            "لا تتجاوز 8 ساعات ضمن الحد المسموح."
        )


# ------------------------------------------------------------
# 14. إنشاء المسارات والوقفات النهائية
# ------------------------------------------------------------

stop_rows = []
line_rows = []

tot_min = 0.0
tot_km = 0.0
tot_bins = 0.0

print("\nشاحنة | وقفات | حاويات | كم/يوم | ساعات")
print("------------------------------------------")

for t, idx in enumerate(
    sectors,
    start=1
):

    wave1 = wave_plan(idx)

    bi = np.array(
        [
            j
            for j in idx
            if VIS[j] == 2
        ],
        dtype=int
    )

    wave2 = wave_plan(bi)

    mins = wave1[0] + wave2[0]

    kms = (
        wave1[1] + wave2[1]
    ) / 1000.0

    nb = (
        float(BINS[idx].sum())
        +
        float(BINS[bi].sum())
    )

    tot_min += mins
    tot_km += kms
    tot_bins += nb

    print(
        f"{t:>6} | "
        f"{len(idx) + len(bi):>5} | "
        f"{nb:>7.0f} | "
        f"{kms:>7.1f} | "
        f"{mins / 60:>5.1f}"
    )

    for wave_number, result in (
        (1, wave1),
        (2, wave2)
    ):

        trips = result[2]

        elapsed = 0.0

        for trip_number, trip_data in enumerate(
            trips,
            start=1
        ):

            trip = trip_data["trip"]

            line_rows.append({
                "truck": t,
                "wave": wave_number,
                "trip": trip_number,
                "stops": len(trip),
                "km": round(
                    trip_data["meters"] / 1000.0,
                    2
                ),
                "minutes": round(
                    trip_data["minutes"],
                    1
                ),
                "start": (
                    "Nablus Municipality"
                    if trip_number == 1
                    else "Al-Sairafi"
                ),
                "unload": "Al-Sairafi",
                "unload_min": UNLOAD_MIN,
                "end": (
                    "Nablus Municipality"
                    if trip_number == len(trips)
                    else "Al-Sairafi"
                ),
                "geometry": trip_data["geometry"]
            })

            previous = trip_data["start_node"]

            for seq, j in enumerate(
                trip,
                start=1
            ):

                distance = node_dist(
                    previous,
                    ND[j]
                )

                elapsed += (
                    distance
                    / (SPEED_KMH * 1000.0 / 60.0)
                    + STOP_MIN
                    + BIN_MIN * BINS[j]
                )

                stop_rows.append({
                    "truck": t,
                    "wave": wave_number,
                    "trip": trip_number,
                    "seq": seq,
                    "bins": int(BINS[j]),
                    "kg": round(
                        float(KG[j] / VIS[j]),
                        1
                    ),
                    "min_from_start": round(
                        elapsed,
                        1
                    ),
                    "node": str(ND[j]),
                    "geometry": Point(
                        X[j],
                        Y[j]
                    )
                })

                previous = ND[j]

            # الطريق إلى الصيرفي
            elapsed += node_dist(
                previous,
                transfer_node
            ) / (
                SPEED_KMH * 1000.0 / 60.0
            )

            # وقت التفريغ
            elapsed += UNLOAD_MIN

            # العودة إلى البلدية بعد آخر رحلة
            if trip_number == len(trips):

                elapsed += node_dist(
                    transfer_node,
                    dep
                ) / (
                    SPEED_KMH * 1000.0 / 60.0
                )


print("------------------------------------------")

print(
    "عدد الشاحنات:",
    len(sectors)
)

print(
    "مجموع ساعات العمل:",
    round(tot_min / 60, 1)
)

print(
    "مجموع الكيلومترات:",
    round(tot_km, 1)
)

print(
    "حاويات تُرفع يوميًا:",
    round(tot_bins)
)


# ------------------------------------------------------------
# 15. حفظ النتائج في GeoPackage مستقل
# ------------------------------------------------------------

depot_gdf = DG.copy()
depot_gdf["node"] = str(dep)

transfer_out = TG.copy()
transfer_out["node"] = str(transfer_node)

routes = gpd.GeoDataFrame(
    line_rows,
    crs=CRS
)

stops_out = gpd.GeoDataFrame(
    stop_rows,
    crs=CRS
)

outputs = [
    ("depot", depot_gdf),
    ("transfer_station", transfer_out),
    ("collection_routes", routes),
    ("route_stops", stops_out)
]

# حذف ملف النتائج السابق فقط عند إعادة التشغيل.
# لا نلمس nablus.gpkg إطلاقًا.

if os.path.exists(OUTPUT_FILE):
    os.remove(OUTPUT_FILE)

for layer_name, gdf in outputs:

    gdf.to_file(
        OUTPUT_FILE,
        layer=layer_name,
        driver="GPKG",
        mode="w"
    )

    print(
        "تم حفظ الطبقة:",
        layer_name
    )

print("\nاكتمل تخطيط الشاحنات مع محطة الصيرفي.")
print("ملف النتائج:", OUTPUT_FILE)
