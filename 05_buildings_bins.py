"""
توزيع السكان على المباني، ثم توزيع الحاويات (1م × 1م × 1م) حسب عدد السكان.

عدد الطوابق لكل مبنى، بترتيب الأولوية:
  1) Overture num_floors (قيمة معروفة)
  2) وسم OpenStreetMap building:levels (طبقة osm_levels)
  3) Overture height ÷ 3.3 م
  4) ارتفاع المبنى من GHSL (متوسط صافي ارتفاع المبنى، 100 م) ÷ 3.3 م
  5) طابق واحد، إذا ما توفرت أي بيانات

المدخلات:  nablus.gpkg (boundary, pop_grid, osm_levels),
           overture_buildings.parquet, ghsl_built_h_nablus.tif
المخرجات: nablus.gpkg (buildings_pop, containers)
"""

import math
import geopandas as gpd
import numpy as np
from osgeo import gdal
from shapely.geometry import Point

CRS = 32636

# --- معاملات النفايات (غيّرها حسب بيانات البلدية) -------------------------
PCAP = 1.4            # كغم/فرد/يوم — متوسط نابلس (MDPI 2023، بيانات البلدية 2016-2022)
SHARE = 0.947         # نسبة السكان الذين يستخدمون الحاويات (PCBS 2017)
BIN_M3 = 1.0          # حجم الحاوية: 1م × 1م × 1م
DENSITY = 184         # كثافة النفايات كغم/م3 — أدنى قيمة مقاسة في نابلس
INTERVAL = 1          # أيام بين الجمعتين
RESERVE = 1.15        # احتياط 15%: أيام الذروة، نفايات المحلات، حاويات خارج الخدمة
BIN_KG = BIN_M3 * DENSITY              # 184 كغم لكل حاوية
MAX_BINS = 8          # أقصى عدد حاويات بموقع واحد (مساحة أرضية)
FLOOR_H = 3.3         # متر لكل طابق
GHSL_TIF = "ghsl_built_h_nablus.tif"

boundary = gpd.read_file("nablus.gpkg", layer="boundary")
area = boundary.union_all()

# مجموع السكان من طبقة الشبكة، حتى يبقى الرقم متوافقاً مع 02_population_grid.py
POP = float(gpd.read_file("nablus.gpkg", layer="pop_grid")["pop"].sum())

# --- 1) المباني ------------------------------------------------------------
b = gpd.read_parquet("overture_buildings.parquet").to_crs(CRS)
b = b[b.geometry.type.isin(["Polygon", "MultiPolygon"])]
b["geometry"] = b.geometry.make_valid()
b = b[b.intersects(area)].reset_index(drop=True)
b["bldg_id"] = b.index
b["area_m2"] = b.area.clip(lower=0).round(1)

# --- 2) ارتفاع المبنى من GHSL (100 م) -------------------------------------
b["anbh"] = np.nan
try:
    ds = gdal.Open(GHSL_TIF)
    band = ds.GetRasterBand(1)
    gt = ds.GetGeoTransform()
    arr = band.ReadAsArray()
    nod = band.GetNoDataValue()
    p = b.geometry.representative_point()
    col = ((p.x - gt[0]) / gt[1]).astype(int)
    row = ((p.y - gt[3]) / gt[5]).astype(int)
    ok = (col >= 0) & (col < ds.RasterXSize) & (row >= 0) & (row < ds.RasterYSize)
    b.loc[ok, "anbh"] = arr[row[ok], col[ok]]
    b.loc[(b["anbh"] <= 0) | (b["anbh"] == nod), "anbh"] = np.nan
    print("مباني فيها ارتفاع GHSL:", int(b["anbh"].notna().sum()))
except Exception as e:
    print("تنبيه: ما انقرأ", GHSL_TIF, "-", e, "(شغّل 07b_ghsl_height.py)")

# --- 3) عدد الطوابق لكل مبنى ----------------------------------------------
floors = b["num_floors"].astype("float64").where(lambda s: s > 0)
src = np.where(floors.notna(), "overture", "")

try:
    osm = gpd.read_file("nablus.gpkg", layer="osm_levels")
    osm = osm[(osm["levels"] > 0) & (osm["levels"] <= 40)]
    j = gpd.sjoin(osm[["levels", "geometry"]], b[["bldg_id", "geometry"]],
                  predicate="within", how="inner")
    lv = j.groupby("bldg_id")["levels"].max()
    b["osm_levels"] = b["bldg_id"].map(lv)
except Exception as e:
    b["osm_levels"] = np.nan
    print("تنبيه: ما انقرأت osm_levels:", e)
step = b["osm_levels"].where(floors.isna() & b["osm_levels"].notna())
src = np.where(step.notna(), "osm", src)
floors = floors.fillna(step)

step = (b["height"] / FLOOR_H).where(floors.isna() & b["height"].notna())
src = np.where(step.notna(), "height", src)
floors = floors.fillna(step)

step = (b["anbh"] / FLOOR_H).where(floors.isna())
src = np.where(step.notna(), "ghsl", src)
floors = floors.fillna(step)

src = np.where(floors.isna(), "default", src)
b["floor_src"] = src
b["floors"] = floors.fillna(1.0).clip(1, 20).round(1)

print("مصدر الطوابق:", b["floor_src"].value_counts().to_dict())
print("وسيط الطوابق:", round(float(b["floors"].median()), 1),
      "| أدنى:", b["floors"].min(), "| أعلى:", b["floors"].max())

# --- 4) توزيع السكان: وزن = مساحة الأرض × عدد الطوابق ---------------------
b["weight"] = b["area_m2"] * b["floors"]
b["pop"] = (b["weight"] / b["weight"].sum() * POP).round(1)
print("سكان لكل مبنى: وسيط", round(float(b["pop"].median()), 1),
      "| أعلى", round(float(b["pop"].max()), 0))

# --- 5) عدد الحاويات لكل مبنى ---------------------------------------------
b["kg_day"] = (b["pop"] * PCAP * SHARE * RESERVE).round(1)
need = b["kg_day"] * INTERVAL / BIN_KG          # حاويات مطلوبة (كسرية)

capped = need.clip(upper=MAX_BINS)
bins = np.floor(capped).astype(int)
target = int(round(need.sum()))

leftover = target - int(bins.sum())
order = capped.sub(bins).sort_values(ascending=False).index
for j in order:
    if leftover <= 0:
        break
    if bins[j] < MAX_BINS:
        bins[j] += 1
        leftover -= 1
b["bins"] = bins
if int(bins.sum()) != target:
    print(f"تنبيه: سقف {MAX_BINS} حاويات/مبنى خفّض المجموع إلى {int(bins.sum())} بدل {target}")

print("عدد المباني:", len(b))
print("مجموع السكان الموزّع:", round(b["pop"].sum()))
print(f"نفايات يومية: {b.kg_day.sum()/1000:.0f} طن/يوم")
print(f"حاويات مطلوبة (جمع كل {INTERVAL} يوم): {target}")
print(f"حاويات موزّعة: {int(b.bins.sum())} | مباني فيها حاويات: {int((b.bins > 0).sum())}")
print("أكبر عدد حاويات بمبنى:", int(b.bins.max()))
print("سكان يستخدمون حاوية مبنى قريب:",
      round(b.loc[b.bins == 0, "pop"].sum()))

# --- 6) نقاط الحاويات: نقطة لكل حاوية حول مركز المبنى ---------------------
cent = b.geometry.representative_point()
rows = []
for idx, r in b[b.bins > 0].iterrows():
    n = int(r.bins)
    c = cent[idx]
    for k in range(n):
        if n == 1:
            x, y = c.x, c.y
        else:
            a = 2 * math.pi * k / n
            x, y = c.x + 2.0 * math.cos(a), c.y + 2.0 * math.sin(a)
        rows.append({
            "bldg_id": int(r.bldg_id),
            "group_id": -1,
            "kind": "building",
            "bins_here": n,
            "floors": r["floors"],
            "pop": r["pop"],
            "kg_day": round(r.kg_day / n, 1),
            "geometry": Point(x, y),
        })

# --- 6ب) حاويات مشتركة: حاوية واحدة لمجموعة مباني متجاورة بلا حاوية -------
# المباني التي لم تحصل على حاوية خاصة تُجمع في مجموعات صغيرة، وتوضع لها
# حاوية مشتركة واحدة في أرض مفتوحة قريبة من المجموعة.
SHARE_D = 40.0      # متر: أقصى بعد بين مبنى ونقطة وسط المجموعة
SHARE_MAX = 5       # أقصى عدد مباني في المجموعة
SITE_D = 50.0       # متر: أقصى بعد بين نقطة الحاوية والمجموعة
CLEAR = 1.0         # متر: أقل مسافة بين الحاوية وجدار مبنى

zero = b.index[b["bins"] == 0]
print("مباني بلا حاوية خاصة:", len(zero))

n_shared = n_groups = 0
if len(zero):
    zpts = cent.loc[zero]
    xy = np.c_[zpts.x.values, zpts.y.values]
    zpos = {ix: k for k, ix in enumerate(zero)}
    zi = zpts.sindex
    bufs = zpts.buffer(SHARE_D)
    adj = {ix: [] for ix in zero}
    for ix in zero:
        for j in zi.query(bufs.loc[ix], predicate="intersects"):
            jx = zero[j]
            if jx == ix:
                continue
            d = float(np.hypot(*(xy[zpos[ix]] - xy[zpos[jx]])))
            if d <= SHARE_D:
                adj[ix].append((d, jx))
        adj[ix].sort()

    blocked = b.geometry.buffer(CLEAR).union_all()
    angs = np.radians(np.arange(0, 360, 15))
    rads = np.arange(6.0, SITE_D + 0.1, 2.0)
    free = set(zero)
    for ix in b.loc[zero].sort_values("pop", ascending=False).index:
        if ix not in free:
            continue
        free.discard(ix)
        members = [ix]
        for d, jx in adj[ix]:          # الأقرب أولاً
            if len(members) >= SHARE_MAX:
                break
            if jx in free:
                members.append(jx)
                free.discard(jx)
        gp = b.loc[members]
        n = max(1, min(MAX_BINS, int(round(float(need.loc[members].sum())))))
        mid = gp.geometry.union_all().representative_point()
        site = None
        for rad in rads:                     # أقرب حلقة فيها أرض مفتوحة
            best = None
            for a in angs:
                pt = Point(mid.x + rad * math.cos(a), mid.y + rad * math.sin(a))
                if not area.contains(pt) or blocked.contains(pt):
                    continue
                d = sum(pt.distance(cent[j]) for j in members)
                if best is None or d < best[0]:
                    best = (d, pt)
            if best is not None:
                site = best[1]
                break
        if site is None:
            site = mid
        n_groups += 1
        n_shared += n
        for k in range(n):
            if n == 1:
                x, y = site.x, site.y
            else:
                a = 2 * math.pi * k / n
                x, y = site.x + 1.3 * math.cos(a), site.y + 1.3 * math.sin(a)
            rows.append({
                "bldg_id": -1,
                "group_id": n_groups,
                "kind": "shared",
                "bins_here": n,
                "floors": np.nan,
                "pop": round(float(gp["pop"].sum()), 1),
                "kg_day": round(float(gp["kg_day"].sum()) / n, 1),
                "geometry": Point(x, y),
            })

bins_gdf = gpd.GeoDataFrame(rows, crs=CRS)
bins_gdf.insert(0, "bin_id", range(1, len(bins_gdf) + 1))
print(f"مجموعات بحاوية مشتركة: {n_groups} | حاويات مشتركة: {n_shared}")
print("مجموع كل الحاويات:", len(bins_gdf))

# --- 7) تقييم: نسبة السكان على بعد 150 م (خط مستقيم) من حاوية -------------
bpts = b[["pop"]].set_geometry(b.geometry.representative_point())

def nearest(gdf):
    j = gpd.sjoin_nearest(bpts, gdf[["geometry"]], how="left", distance_col="d")
    return j[~j.index.duplicated()]

def cover(j, m):
    return 100 * j.loc[j["d"] <= m, "pop"].sum() / POP

for tag, gdf in (("حاويات المباني فقط", bins_gdf[bins_gdf["kind"] == "building"]),
                 ("مع الحاويات المشتركة", bins_gdf)):
    j = nearest(gdf)
    print(f"سكان ضمن 150 م — {tag}: {cover(j, 150):.1f}%")

j = nearest(bins_gdf)
print("بعد أقرب حاوية (م): وسيط", round(float(j["d"].median())),
      "| 95%", round(float(j["d"].quantile(0.95))), "| أقصى", round(float(j["d"].max())))
for m in (50, 100):
    print(f"  مباني على بعد {m} م أو أقل: {100*j.loc[j['d'] <= m, 'pop'].sum()/POP:.1f}%")

# --- 8) الحفظ -------------------------------------------------------------
out = b[["bldg_id", "area_m2", "floors", "floor_src", "anbh", "pop",
         "kg_day", "bins", "geometry"]].copy()
out["anbh"] = out["anbh"].round(1)
for lyr, gdf in (("buildings_pop", out), ("containers", bins_gdf)):
    gdf.to_file("nablus.gpkg", layer=lyr, driver="GPKG")
print("تم الحفظ: buildings_pop, containers")

# --- 9) حساسية: عدد الحاويات × أيام الجمع × كغم للفرد ---------------------
print("\nحساسية (مجموع الحاويات):")
need_all = b["pop"] * SHARE * RESERVE
for pc in (1.0, 1.4):
    line = []
    for iv in (1, 2, 3):
        line.append(f"{iv} يوم: {math.ceil(need_all.sum()*pc*iv/BIN_KG)}")
    print(f"  {pc} كغم/فرد -> " + " | ".join(line))
