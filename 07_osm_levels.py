"""
07_osm_levels.py
Downloads OpenStreetMap building levels and heights for Nablus, because only
118 Overture buildings in the area have a floor count.

Input:  nablus.gpkg (boundary)
Output: nablus.gpkg (osm_levels) - points with levels/height tags
"""

import json
import re
import urllib.parse
import urllib.request

import geopandas as gpd

OVERPASS = "https://overpass-api.de/api/interpreter"

boundary = gpd.read_file("nablus.gpkg", layer="boundary").to_crs(4326)
w, s, e, n = boundary.total_bounds

query = f"""
[out:json][timeout:180];
(
  nwr["building"]["building:levels"]({s},{w},{n},{e});
  nwr["building"]["height"]({s},{w},{n},{e});
);
out center tags;
"""

print("سؤال Overpass...")
req = urllib.request.Request(
    OVERPASS,
    data=urllib.parse.urlencode({"data": query}).encode(),
    headers={"User-Agent": "nablus-waste-gis/1.0 (course project)"},
)
with urllib.request.urlopen(req, timeout=240) as resp:
    data = json.load(resp)

rows = []


def num(txt):
    if txt is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(txt))
    return float(m.group()) if m else None


for el in data.get("elements", []):
    tags = el.get("tags", {})
    cen = el.get("center")
    if cen:
        x, y = cen["lon"], cen["lat"]
    elif "lat" in el and "lon" in el:
        x, y = el["lon"], el["lat"]
    else:
        continue
    lv = num(tags.get("building:levels"))
    ht = num(tags.get("height"))
    if lv is None and ht is None:
        continue
    rows.append({
        "osm_id": f"{el['type']}/{el['id']}",
        "levels": lv,
        "levels_total": num(tags.get("building:levels:total")),
        "height_tag": ht,
        "building": tags.get("building"),
        "lon": x,
        "lat": y,
    })

print("عناصر فيها طوابق أو ارتفاع:", len(rows))
if not rows:
    raise SystemExit("ما في نتائج من Overpass")

gdf = gpd.GeoDataFrame(
    rows,
    geometry=gpd.points_from_xy([r["lon"] for r in rows], [r["lat"] for r in rows]),
    crs=4326,
).drop(columns=["lon", "lat"]).to_crs(32636)

gdf.to_file("nablus.gpkg", layer="osm_levels", driver="GPKG")
print("طوابق معروفة (levels):", int(gdf["levels"].notna().sum()))
print("ارتفاع معروف (height):", int(gdf["height_tag"].notna().sum()))
print("تم الحفظ: osm_levels")
