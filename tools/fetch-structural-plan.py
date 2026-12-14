"""Download the approved Nablus structural plan (المخطط الهيكلي) land-use polygons.

Source: GeoMOLG, the Palestinian Ministry of Local Government geoportal.
  https://geomolg.ps  ->  ArcGIS service "UrbanMasterPlans_Approved_03"
  layer 1 "Approved Urban Master Plans - Thematic | المخططات الهيكلية المصدقة - بالالوان"

GeoMOLG rotates the ArcGIS token. The script reads a fresh token from the
Geocortex map service description, then queries layer 1.

Run:
    python tools/fetch-structural-plan.py
"""

import json
import ssl
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

SITE = "https://geomolg.ps/Geocortex/Essentials/REST/sites/A3/map/mapservices/287?f=json"
SERVICE = "https://orthophotos.geomolg.ps/adaptor/rest/services/UrbanMasterPlans_Approved_03/MapServer"
LAYER = "1"
COMMUNITY = "نابلس"
BBOX = "35.19,32.19,35.31,32.27"  # xmin,ymin,xmax,ymax in WGS 84
OUT = Path(__file__).resolve().parent.parent / "data" / "structural_plan.json"

SSL_CONTEXT = ssl.create_default_context()


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "nablus-bin/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=120, context=SSL_CONTEXT) as response:
            return response.read().decode("utf-8")
    except ssl.SSLError:
        with urllib.request.urlopen(request, timeout=120, context=ssl._create_unverified_context()) as response:
            return response.read().decode("utf-8")


def token():
    description = json.loads(get(SITE))
    return description["connectionString"].split("token=", 1)[1]


def query(params):
    url = SERVICE + "/" + LAYER + "/query?" + urllib.parse.urlencode(params)
    return json.loads(get(url))


def main():
    auth = token()
    base = {
        "token": auth,
        "f": "json",
        "where": "CommunityName_Arabic = '" + COMMUNITY + "'",
        "geometry": BBOX,
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outSR": "4326",
    }

    count = query({**base, "returnCountOnly": "true"})["count"]
    print("polygons for", COMMUNITY, ":", count)

    features = []
    offset = 0
    while offset < count:
        page = query({
            **base,
            "outFields": "LandUse_Arabic,CommunityName_Arabic,ApprovalYear,Type_Arabic,Status_Arabic,ProjectArea_Donum",
            "returnGeometry": "true",
            "resultOffset": offset,
            "resultRecordCount": 1000,
        })
        rows = page.get("features", [])
        if not rows:
            break
        features.extend(rows)
        offset += len(rows)
        print("fetched", offset)

    zones = []
    for row in features:
        attributes = row["attributes"]
        land_use = (attributes.get("LandUse_Arabic") or "غير محدد").strip()
        rings = []
        for ring in row["geometry"].get("rings", []):
            # 5 decimals is about one metre on the ground.
            rings.append([[round(point[0], 5), round(point[1], 5)] for point in ring])
        if not rings:
            continue
        zones.append({
            "type": "Feature",
            "properties": {
                "land_use": land_use,
                "community": attributes.get("CommunityName_Arabic"),
                "approval_year": attributes.get("ApprovalYear"),
                "plan_type": attributes.get("Type_Arabic"),
                "status": attributes.get("Status_Arabic"),
                "plan_area_donum": attributes.get("ProjectArea_Donum"),
            },
            "geometry": {"type": "Polygon", "coordinates": rings},
        })

    document = {
        "type": "FeatureCollection",
        "name": "structural_plan",
        "source": "GeoMOLG - Palestinian Ministry of Local Government, Approved Urban Master Plans - Thematic",
        "source_url": "https://geomolg.ps",
        "service": SERVICE + "/" + LAYER,
        "retrieved": date.today().isoformat(),
        "community": COMMUNITY,
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": zones,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

    classes = {}
    for zone in zones:
        name = zone["properties"]["land_use"]
        classes[name] = classes.get(name, 0) + 1
    print("saved", len(zones), "zones to", OUT)
    print("size KB:", round(OUT.stat().st_size / 1024))
    for name, total in sorted(classes.items(), key=lambda item: -item[1]):
        print(" ", total, name)


if __name__ == "__main__":
    main()
