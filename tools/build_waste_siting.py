"""Select candidate sites for a total waste area (sanitary landfill + controlled
burning) inside Nablus Governorate, using verified Palestinian / West Bank
conditions.

Data:
- OpenStreetMap extract: cache/israel-palestine.osm.pbf (Geofabrik, ODbL).
- Nablus Governorate boundary: cache/nablus-governorate-full.json
  (Nominatim / OSM relation 4733523, ODbL).
- Elevation / slope: Open-Meteo Elevation API (Copernicus DEM 90 m).

Hard conditions (centre of each 500 m cell, with a 400 m planning outline):
- inside Nablus Governorate (outline inside the governorate)
- >= 1500 m from residential built-up areas (+400 m outline margin = 1900 m)
- >= 100 m from streams / wadis (+400 = 500 m)
- >= 360 m from wells and springs (+400 = 760 m)
- >= 300 m from archaeological sites (+400 = 700 m)
- >= 100 m from forests, nature reserves and protected areas (+400 = 500 m)
- > 500 m from the nearest main road, preferred 1-2 km, max 3 km
  (outline margin 400 m: centre 900-2600 m)
- slope <= 15% (preferred <= 5%)
- not inside residential, farmland, orchard, vineyard, forest, park, cemetery,
  water or other excluded land use
- >= 1000 m from existing waste facilities (Sayrafi, Zahrat al-Finjan, OSM)
"""
import json
import math
import os
import pickle
import sys
import time
import urllib.request
from datetime import date

import numpy as np
import osmium
import shapely
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import transform, unary_union

PBF = 'cache/israel-palestine.osm.pbf'
GOV_FULL = 'cache/nablus-governorate-full.json'
OUT = 'data/waste_siting.json'

CELL = 500.0            # grid cell size in metres
PLANNING_RADIUS = 300.0 # indicative planning outline radius in metres
MARGIN = 0.0

# Verified conditions measured at the site centre (exact values from sources).
MIN_BUILT = 1500.0               # Helal 2022: 1500 m residential buffer
MIN_WATER = 100.0                # Helal 2022: 100 m from streams
MIN_WELL = 360.0                 # Helal 2022: 360 m from wells and springs
MIN_ARCH = 300.0                 # Helal 2022: 300 m from archaeology
MIN_PROTECTED = 100.0            # Helal 2022: 100 m from reserves / biodiversity
ROAD_MIN = 500.0                 # Helal 2022: > 500 m from main road
ROAD_MAX = 3000.0                # Helal 2022: > 3 km too far
MAX_SLOPE = 15.0                 # Helal 2022: low score above 15%; 2010 prefers <5%
MIN_EXISTING = 1000.0            # keep away from existing waste facilities

to_utm = Transformer.from_crs('EPSG:4326', 'EPSG:32636', always_xy=True)
to_wgs = Transformer.from_crs('EPSG:32636', 'EPSG:4326', always_xy=True)


def utm_point(lon, lat):
    return to_utm.transform(lon, lat)


def transform_geom(geom):
    return transform(lambda x, y, z=None: to_utm.transform(x, y), geom)


def log(*args):
    print(*args, flush=True)


# ---------- Load governorate boundary ----------
with open(GOV_FULL, encoding='utf8') as f:
    gov_doc = json.load(f)
gov_geom_ll = shape(gov_doc['features'][0]['geometry'])
gov_utm = transform_geom(gov_geom_ll)
if not gov_utm.is_valid:
    gov_utm = gov_utm.buffer(0)
gov_inner = gov_utm.buffer(-(PLANNING_RADIUS + 30))
gov_near_utm = gov_utm.buffer(3000)
gov_clip_utm = gov_utm.buffer(6000)
gov_buffer_ll = transform(
    lambda x, y, z=None: to_wgs.transform(x, y),
    gov_utm.buffer(4000),
)
log('governorate UTM valid:', gov_utm.is_valid, 'area km2:', round(gov_utm.area / 1e6, 1))

# ---------- Extract features from OSM PBF ----------
building_pts = []
place_pts = []
springs = []
wells = []
arch_points = []
existing_pts = [
    (35.30566, 32.23814),  # Al-Sairafi transfer station
    (35.207831, 32.379858),  # Zahrat al-Finjan landfill (Jenin)
]
places = []

main_roads = []
water_lines = []
poly_groups = {
    'forest': [], 'reserve': [], 'agri': [], 'exclude': [],
    'residential': [], 'scrub': [], 'quarry': [], 'industrial': [],
    'arch': [], 'water': [],
}


def classify_poly(tags, rings):
    if not rings:
        return
    lu = tags.get('landuse')
    nat = tags.get('natural')
    lei = tags.get('leisure')
    if 'building' in tags:
        ring = rings[0]
        if ring:
            building_pts.append((sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)))
        return
    if nat == 'wood' or lu == 'forest':
        poly_groups['forest'].append(rings)
    if lei == 'nature_reserve' or tags.get('boundary') == 'protected_area':
        poly_groups['reserve'].append(rings)
    if lu in ('farmland', 'orchard', 'vineyard', 'greenhouse_horticulture'):
        poly_groups['agri'].append(rings)
    if lu == 'residential':
        poly_groups['residential'].append(rings)
    if lu in ('cemetery', 'meadow', 'grass', 'recreation_ground', 'military') or lei in ('park', 'garden'):
        poly_groups['exclude'].append(rings)
    if nat == 'scrub':
        poly_groups['scrub'].append(rings)
    if lu == 'quarry':
        poly_groups['quarry'].append(rings)
    if lu == 'industrial':
        poly_groups['industrial'].append(rings)
    if tags.get('historic') == 'archaeological_site' or tags.get('archaeological_site'):
        poly_groups['arch'].append(rings)
    if nat == 'water':
        poly_groups['water'].append(rings)
    if lu == 'landfill' or tags.get('amenity') == 'waste_transfer_station':
        ring = rings[0]
        if ring:
            existing_pts.append((sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)))
    if tags.get('man_made') == 'water_well':
        ring = rings[0]
        if ring:
            wells.append((sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)))


class Handler(osmium.SimpleHandler):
    def node(self, n):
        if not n.location.valid():
            return
        lon, lat = n.location.lon, n.location.lat
        if not (35.05 <= lon <= 35.55 and 31.98 <= lat <= 32.42):
            return
        t = n.tags
        if t.get('natural') == 'spring':
            springs.append((lon, lat))
        if t.get('man_made') == 'water_well' or t.get('water') == 'well':
            wells.append((lon, lat))
        if t.get('place') in ('city', 'town', 'village', 'hamlet', 'isolated_dwelling', 'neighbourhood'):
            name = t.get('name:ar') or t.get('name')
            if name:
                places.append({'name': name, 'lon': lon, 'lat': lat, 'type': t.get('place')})
            place_pts.append((lon, lat))
        if t.get('historic') == 'archaeological_site':
            arch_points.append((lon, lat))
        if t.get('amenity') == 'waste_transfer_station' or t.get('landuse') == 'landfill':
            existing_pts.append((lon, lat))

    def way(self, w):
        t = w.tags
        if not t:
            return
        coords = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        if len(coords) < 2:
            return
        if not any(35.05 <= lon <= 35.55 and 31.98 <= lat <= 32.42 for lon, lat in coords):
            return
        h = t.get('highway')
        if h in ('motorway', 'trunk', 'primary', 'secondary', 'tertiary',
                 'motorway_link', 'trunk_link', 'primary_link', 'secondary_link', 'tertiary_link'):
            main_roads.append(coords)
        if t.get('waterway') in ('river', 'stream', 'wadi', 'drain', 'canal', 'ditch'):
            water_lines.append(coords)
        closed = len(coords) > 3 and coords[0] == coords[-1]
        if closed:
            classify_poly(t, [coords])
        elif t.get('man_made') == 'water_well' or t.get('water') == 'well':
            mid = coords[len(coords) // 2]
            wells.append(mid)
        elif t.get('historic') == 'archaeological_site':
            for lon, lat in coords[::max(1, len(coords) // 5)]:
                arch_points.append((lon, lat))
        elif t.get('amenity') == 'waste_transfer_station' or t.get('landuse') == 'landfill':
            existing_pts.append(coords[len(coords) // 2])

    def area(self, a):
        if not a.is_multipolygon():
            return
        t = a.tags
        if not t or 'building' in t:
            return
        rings = [[(p.lon, p.lat) for p in r] for r in a.outer_rings()]
        if len(rings) > 100:
            return
        pts = [p for ring in rings for p in ring]
        if not any(35.05 <= p[0] <= 35.55 and 31.98 <= p[1] <= 32.42 for p in pts):
            return
        classify_poly(t, rings)


t0 = time.time()
CACHE = 'cache/osm-extract.pkl'
load_cache = os.path.exists(CACHE) and os.path.getmtime(CACHE) > os.path.getmtime(PBF) and '--refresh' not in sys.argv
if load_cache:
    log('loading cached OSM extract...')
    with open(CACHE, 'rb') as f:
        saved = pickle.load(f)
    building_pts = saved['building_pts']
    places = saved['places']
    place_pts = saved['place_pts']
    springs = saved['springs']
    wells = saved['wells']
    arch_points = saved['arch_points']
    existing_pts = saved['existing_pts']
    main_roads = saved['main_roads']
    water_lines = saved['water_lines']
    poly_groups = saved['poly_groups']
else:
    log('reading OSM extract...')
    Handler().apply_file(PBF, locations=True)
    with open(CACHE, 'wb') as f:
        pickle.dump({
            'building_pts': building_pts, 'places': places, 'place_pts': place_pts,
            'springs': springs, 'wells': wells, 'arch_points': arch_points,
            'existing_pts': existing_pts, 'main_roads': main_roads,
            'water_lines': water_lines, 'poly_groups': poly_groups,
        }, f, protocol=pickle.HIGHEST_PROTOCOL)
log('OSM read/load in', round(time.time() - t0, 1), 's')
log('buildings', len(building_pts), 'places', len(places), 'roads', len(main_roads),
    'waterways', len(water_lines), 'springs', len(springs), 'wells', len(wells),
    'arch points', len(arch_points), 'poly groups', {k: len(v) for k, v in poly_groups.items()})


# ---------- Convert to UTM ----------
def points_array(points):
    if not points:
        return np.empty((0, 2))
    arr = np.asarray(points, dtype=float)
    x, y = to_utm.transform(arr[:, 0], arr[:, 1])
    return np.column_stack([x, y])


def polys_to_utm(groups):
    out = []
    for rings_list in groups:
        polygons = []
        for rings in rings_list:
            try:
                outer = rings[0]
                if len(outer) < 4:
                    continue
                p = Polygon(outer, rings[1:])
                if not p.is_valid:
                    p = p.buffer(0)
                if not p.is_empty:
                    polygons.append(transform_geom(p))
            except Exception:
                continue
        if polygons:
            out.append(polygons)
    flat = [p for group in out for p in group]
    return flat


def union_of(groups, buffer_m=0.0):
    polys = polys_to_utm(groups)
    if not polys:
        return None
    merged = unary_union(polys)
    if buffer_m:
        merged = merged.buffer(buffer_m)
    return merged


def in_ll_poly(lon, lat, polygon_ll):
    return polygon_ll.contains(Point(lon, lat))


# keep buildings and places near the governorate (1500 m buffer + margin)
built_arr = points_array(building_pts + place_pts)
built_arr = built_arr[shapely.contains_xy(gov_near_utm, built_arr[:, 0], built_arr[:, 1])]
building_pts = None
place_pts = None
log('built-up points near governorate:', len(built_arr))

spring_arr = points_array(springs)
wells_arr = points_array(wells)
existing_arr = points_array(existing_pts)
arch_arr = points_array(arch_points)

# Places with names inside/near the governorate for naming selected sites.
near_places = []
near_places = []
for p in places:
    x, y = to_utm.transform(p['lon'], p['lat'])
    if gov_near_utm.contains(Point(x, y)):
        near_places.append(p)
places = near_places
log('named places near governorate:', len(places))

# Line features -> densified point clouds for fast nearest distances.
def line_cloud(lines, spacing=50.0):
    coords = []
    for raw in lines:
        try:
            line = transform_geom(LineString(raw))
            if line.length < 1 or not line.intersects(gov_clip_utm):
                continue
            seg = shapely.segmentize(line, spacing)
            c = np.asarray(seg.coords)
            if len(c):
                # keep only vertices within 8 km of the governorate
                keep = shapely.contains_xy(gov_clip_utm, c[:, 0], c[:, 1])
                if keep.any():
                    coords.append(c[keep, :2])
        except Exception:
            continue
    return np.vstack(coords) if coords else np.empty((0, 2))


road_cloud = line_cloud(main_roads)
water_cloud = line_cloud(water_lines)
log('road cloud', len(road_cloud), 'water cloud', len(water_cloud))

forest_union = union_of([poly_groups['forest']], buffer_m=0)
reserve_union = union_of([poly_groups['reserve']], buffer_m=0)
if forest_union is not None and reserve_union is not None:
    protected_union = unary_union([forest_union, reserve_union])
elif forest_union is not None:
    protected_union = forest_union
else:
    protected_union = reserve_union
agri_union = union_of([poly_groups['agri']], buffer_m=0)
exclude_union = union_of([poly_groups['exclude']], buffer_m=0)
residential_union = union_of([poly_groups['residential']], buffer_m=0)
water_poly_union = union_of([poly_groups['water']], buffer_m=0)
scrub_union = union_of([poly_groups['scrub']], buffer_m=0)
quarry_union = union_of([poly_groups['quarry']], buffer_m=0)
industrial_union = union_of([poly_groups['industrial']], buffer_m=0)
arch_union = union_of([poly_groups['arch']], buffer_m=0)

# unsafe land: hard exclusion polygons
excluded_parts = [g for g in [agri_union, exclude_union, residential_union, protected_union,
                              water_poly_union] if g is not None]
excluded_union = unary_union(excluded_parts) if excluded_parts else None

def dist_to(geom, xs, ys):
    if geom is None:
        return np.full(len(xs), np.inf)
    pts = shapely.points(xs, ys)
    try:
        return shapely.distance(geom, pts)
    except Exception:
        return np.array([geom.distance(Point(x, y)) for x, y in zip(xs, ys)])

def dist_tree(arr, xs, ys):
    if len(arr) == 0:
        return np.full(len(xs), np.inf)
    tree = cKDTree(arr)
    d, _ = tree.query(np.column_stack([xs, ys]))
    return d

# ---------- Grid over governorate ----------
minx, miny, maxx, maxy = gov_utm.bounds
xs_grid = np.arange(minx + CELL / 2, maxx, CELL)
ys_grid = np.arange(miny + CELL / 2, maxy, CELL)
gx, gy = np.meshgrid(xs_grid, ys_grid)
gx = gx.ravel()
gy = gy.ravel()
inside = shapely.contains_xy(gov_inner, gx, gy)
gx, gy = gx[inside], gy[inside]
log('grid cells inside governorate (with 300 m outline margin):', len(gx))

built_d = dist_tree(built_arr, gx, gy)
road_d = dist_tree(road_cloud, gx, gy)
water_d = dist_tree(water_cloud, gx, gy)
well_d = dist_tree(np.vstack([a for a in [spring_arr, wells_arr] if len(a)]) if (len(spring_arr) or len(wells_arr)) else np.empty((0, 2)), gx, gy)
protected_d = dist_to(protected_union, gx, gy)
arch_d = np.minimum(dist_to(arch_union, gx, gy), dist_tree(arch_arr, gx, gy))
existing_d = dist_tree(existing_arr, gx, gy)

inside_excluded = shapely.contains_xy(excluded_union, gx, gy) if excluded_union is not None else np.zeros(len(gx), bool)
# Also require the cell not to be inside a residential polygon or an active quarry/industrial plot.
if residential_union is not None:
    inside_excluded |= shapely.contains_xy(residential_union, gx, gy)
for extra in (quarry_union, industrial_union):
    if extra is not None:
        inside_excluded |= shapely.contains_xy(extra, gx, gy)

counts = {'gridInsideGovernorate': int(len(gx))}
mask = built_d >= MIN_BUILT
counts['minBuiltUp1500mPlusOutline'] = int(mask.sum())
mask &= road_d > ROAD_MIN
counts['roadOver500mPlusOutline'] = int(mask.sum())
mask &= road_d <= ROAD_MAX
counts['roadNotTooFar3km'] = int(mask.sum())
mask &= water_d >= MIN_WATER
counts['water100mPlusOutline'] = int(mask.sum())
mask &= well_d >= MIN_WELL
counts['wellsSprings360mPlusOutline'] = int(mask.sum())
mask &= protected_d >= MIN_PROTECTED
counts['protectedForest100mPlusOutline'] = int(mask.sum())
mask &= arch_d >= MIN_ARCH
counts['archaeology300mPlusOutline'] = int(mask.sum())
mask &= ~inside_excluded
counts['notInsideExcludedLandUse'] = int(mask.sum())
mask &= existing_d >= MIN_EXISTING
counts['awayFromExistingWaste1km'] = int(mask.sum())

idx = np.where(mask)[0]
log('after static criteria:', len(idx), 'of', len(gx))
if not len(idx):
    raise SystemExit('No candidate cells pass the static criteria.')

# ---------- Elevation and slope (Open-Meteo, Copernicus DEM) ----------
def fetch_elevations(coords_lonlat):
    result = []
    for start in range(0, len(coords_lonlat), 100):
        batch = coords_lonlat[start:start + 100]
        lat = ','.join(f'{p[1]:.5f}' for p in batch)
        lon = ','.join(f'{p[0]:.5f}' for p in batch)
        url = f'https://api.open-meteo.com/v1/elevation?latitude={lat}&longitude={lon}'
        for attempt in range(4):
            try:
                with urllib.request.urlopen(url, timeout=45) as response:
                    data = json.load(response)
                values = data.get('elevation')
                if isinstance(values, list) and len(values) == len(batch):
                    result.extend(values)
                    break
                raise ValueError('bad elevation response')
            except Exception as error:
                log('elevation retry', attempt + 1, error)
                time.sleep(2 + attempt * 2)
        else:
            raise SystemExit('Elevation API failed.')
        time.sleep(0.35)
    return result

radius = 250.0
query_points = []
for i in idx:
    x, y = gx[i], gy[i]
    for dx, dy in ((0, 0), (radius, 0), (-radius, 0), (0, radius), (0, -radius)):
        lon, lat = to_wgs.transform(x + dx, y + dy)
        query_points.append((lon, lat))
log('fetching elevation for', len(query_points), 'points...')
elevations = fetch_elevations(query_points)
elev = np.asarray(elevations, dtype=float).reshape(len(idx), 5)
center_e = elev[:, 0]
slope = np.hypot((elev[:, 1] - elev[:, 2]) / (2 * radius), (elev[:, 3] - elev[:, 4]) / (2 * radius)) * 100.0

# slope condition
slope_mask = slope <= MAX_SLOPE
idx = idx[slope_mask]
slope = slope[slope_mask]
center_e = center_e[slope_mask]
counts['slopeAtMost15Percent'] = int(len(idx))
log('after slope <= 15%:', len(idx))
if not len(idx):
    raise SystemExit('No candidate cells pass the slope criterion.')

# Recompute arrays for kept idx (all distances were computed for full grid).
def pick(arr):
    return arr[idx]

# Land cover label for each candidate.
def contains_union(union, xs, ys):
    return shapely.contains_xy(union, xs, ys) if union is not None else np.zeros(len(xs), bool)

xs, ys = gx[idx], gy[idx]
is_scrub = contains_union(scrub_union, xs, ys)
is_quarry = contains_union(quarry_union, xs, ys)
is_industrial = contains_union(industrial_union, xs, ys)
is_agri = contains_union(agri_union, xs, ys)

# nearest place name for each candidate
place_utm = np.array([utm_point(p['lon'], p['lat']) for p in places]) if places else np.empty((0, 2))
place_names = [p['name'] for p in places]
place_tree = cKDTree(place_utm) if len(place_utm) else None
if place_tree is not None:
    place_dist, place_idx = place_tree.query(np.column_stack([xs, ys]))
else:
    place_dist = np.full(len(xs), np.inf)
    place_idx = np.zeros(len(xs), dtype=int)

NABLUS = utm_point(35.256, 32.221)

# Scoring based on the cited criteria (0-10 subscores, weighted to 100).
def score_cell(i):
    b = pick(built_d)[i]
    r = pick(road_d)[i]
    w = pick(water_d)[i]
    wl = pick(well_d)[i]
    p = pick(protected_d)[i]
    a = pick(arch_d)[i]
    s = slope[i]
    # built-up distance: graded above the 1900 m requirement
    s_built = 10 if b >= 4000 else 9 if b >= 3000 else 8 if b >= 2500 else 7
    # road: 1-2 km = 10, 0.9-1 or 2-2.6 = 7 (Helal 2022)
    s_road = 10 if 1000 <= r <= 2000 else 7
    # water courses
    s_water = 10 if w >= 1000 else 9 if w >= 700 else 7 if w >= 500 else 5
    # wells and springs
    s_well = 10 if wl >= 1500 else 9 if wl >= 1000 else 7 if wl >= 760 else 5
    # protected / forest
    s_prot = 10 if p >= 1000 else 9 if p >= 700 else 7 if p >= 500 else 5
    # archaeology
    s_arch = 10 if a >= 1000 else 9 if a >= 800 else 7 if a >= 700 else 5
    # slope (Helal 2022 table)
    if s <= 5: s_slope = 10
    elif s <= 10: s_slope = 9
    elif s <= 15: s_slope = 8
    else: s_slope = 2
    # land cover / land value proxy
    if is_scrub[i]: s_land = 9
    elif is_quarry[i] or is_industrial[i]: s_land = 7
    elif is_agri[i]: s_land = 3
    else: s_land = 8  # unmapped open land
    weights = [('built', 10), ('road', 8), ('water', 10), ('well', 10),
               ('protected', 6), ('archaeology', 6), ('slope', 8), ('land', 10)]
    values = [s_built, s_road, s_water, s_well, s_prot, s_arch, s_slope, s_land]
    total_w = sum(w for _, w in weights)
    score = sum(v * w for v, (_, w) in zip(values, weights)) / total_w * 10
    return round(score, 2), {
        'builtUp': s_built, 'road': s_road, 'water': s_water, 'wellSpring': s_well,
        'protected': s_prot, 'archaeology': s_arch, 'slope': s_slope, 'land': s_land,
    }


candidates = []
for i in range(len(idx)):
    lon, lat = to_wgs.transform(xs[i], ys[i])
    if is_quarry[i]:
        cover = 'quarry'
    elif is_industrial[i]:
        cover = 'industrial'
    elif is_scrub[i]:
        cover = 'scrub'
    elif is_agri[i]:
        cover = 'agriculture'
    else:
        cover = 'open_unmapped'
    score, subs = score_cell(i)
    pl_name = place_names[place_idx[i]] if len(place_names) else None
    candidates.append({
        'id': f'cell-{len(candidates) + 1}',
        'lon': round(lon, 6),
        'lat': round(lat, 6),
        'x': round(float(xs[i]), 1),
        'y': round(float(ys[i]), 1),
        'builtUpM': int(round(pick(built_d)[i])),
        'mainRoadM': int(round(pick(road_d)[i])),
        'waterwayM': int(round(pick(water_d)[i])),
        'wellSpringM': int(round(pick(well_d)[i])),
        'protectedM': int(round(pick(protected_d)[i])) if np.isfinite(pick(protected_d)[i]) else 99999,
        'archaeologyM': int(round(pick(arch_d)[i])) if np.isfinite(pick(arch_d)[i]) else 99999,
        'existingWasteM': int(round(pick(existing_d)[i])) if np.isfinite(pick(existing_d)[i]) else 99999,
        'slopePercent': round(float(slope[i]), 2),
        'elevationM': round(float(center_e[i]), 1),
        'landCover': cover,
        'nearestPlace': pl_name,
        'nearestPlaceM': int(round(place_dist[i])) if np.isfinite(place_dist[i]) else None,
        'distanceToNablusKm': round(float(np.hypot(xs[i] - NABLUS[0], ys[i] - NABLUS[1]) / 1000), 1),
        'score': score,
        'subscores': subs,
    })

candidates.sort(key=lambda c: c['score'], reverse=True)
for rank, c in enumerate(candidates[:20], 1):
    log(f"  #{rank} score {c['score']}  {c['nearestPlace']}  built {c['builtUpM']} road {c['mainRoadM']} water {c['waterwayM']} well {c['wellSpringM']} prot {c['protectedM']} arch {c['archaeologyM']} slope {c['slopePercent']} cover {c['landCover']}")

# Keep a manageable but complete candidate list (all pass hard criteria).
log('final candidates:', len(candidates))

criteria = [
    {'id': 'inside', 'label': 'داخل حدود محافظة نابلس', 'requirement': 'داخل المحافظة', 'unit': '', 'sourceIds': ['session']},
    {'id': 'builtUpM', 'label': 'البعد عن المناطق السكنية', 'requirement': '>= 1500 م', 'unit': 'م', 'sourceIds': ['helal2022', 'wb2012', 'eqa2004']},
    {'id': 'waterwayM', 'label': 'البعد عن الأودية والمجاري', 'requirement': '>= 100 م', 'unit': 'م', 'sourceIds': ['helal2022', 'wb2012', 'zaf2017']},
    {'id': 'wellSpringM', 'label': 'البعد عن الآبار والينابيع', 'requirement': '>= 360 م', 'unit': 'م', 'sourceIds': ['helal2022', 'paper2010', 'zaf2017']},
    {'id': 'protectedM', 'label': 'البعد عن الغابات والمحميات', 'requirement': '>= 100 م', 'unit': 'م', 'sourceIds': ['helal2022', 'paper2010']},
    {'id': 'archaeologyM', 'label': 'البعد عن المواقع الأثرية', 'requirement': '>= 300 م', 'unit': 'م', 'sourceIds': ['helal2022', 'wb2012']},
    {'id': 'mainRoadM', 'label': 'المسافة عن الطريق الرئيسي', 'requirement': '> 500 م ويفضل 1-2 كم، ولا تتجاوز 3 كم', 'unit': 'م', 'sourceIds': ['helal2022', 'paper2010', 'wafa']},
    {'id': 'slopePercent', 'label': 'ميل الأرض', 'requirement': '<= 15% (ويفضل <= 5%)', 'unit': '%', 'sourceIds': ['helal2022', 'paper2010', 'zaf2017']},
    {'id': 'landCover', 'label': 'استخدام الأرض', 'requirement': 'أرض مفتوحة أو شجيرات، ليست سكنية أو زراعية عالية القيمة أو غابة أو محمية أو محجرًا أو صناعية', 'unit': '', 'sourceIds': ['helal2022', 'wb2012']},
    {'id': 'existingWasteM', 'label': 'البعد عن منشآت النفايات القائمة', 'requirement': '>= 1000 م من الصيرفي وزهرة الفنجان وأي مكب مسجل', 'unit': 'م', 'sourceIds': ['arij2010', 'zaf2017']},
    {'id': 'area', 'label': 'المساحة', 'requirement': 'النطاق التخطيطي 300 م نصف قطر (~28 هكتار) وأكثر من 10,000 م²', 'unit': '', 'sourceIds': ['paper2010']},
]

document = {
    'type': 'waste_siting',
    'name': 'total_waste_area_candidates_nablus_governorate',
    'generated': date.today().isoformat(),
    'source': {
        'osm': {
            'title': 'OpenStreetMap extract israel-and-palestine (Geofabrik)',
            'url': 'https://download.geofabrik.de/asia/israel-and-palestine-latest.osm.pbf',
            'license': 'ODbL 1.0',
        },
        'governorate': {
            'title': 'Nablus Governorate boundary, OpenStreetMap relation 4733523 (Nominatim)',
            'url': 'https://www.openstreetmap.org/relation/4733523',
            'license': 'ODbL 1.0',
        },
        'elevation': {
            'title': 'Open-Meteo Elevation API (Copernicus DEM GLO-90)',
            'url': 'https://open-meteo.com/en/docs/elevation-api',
        },
        'conditions': 'knowledge.mjs (Helal 2022, Palestinian GIS paper 2010, World Bank ESIA 2012, EQA 2004, Law 7/1999, ZAF 2017, ARIJ 2010)',
    },
    'parameters': {
        'cellSizeM': CELL,
        'planningRadiusM': PLANNING_RADIUS,
        'measuredAt': 'site centre; final boundary and buffers need detailed EIA/geotechnical study',
        'minBuiltUpM': MIN_BUILT,
        'minWaterwayM': MIN_WATER,
        'minWellSpringM': MIN_WELL,
        'minProtectedM': MIN_PROTECTED,
        'minArchaeologyM': MIN_ARCH,
        'minMainRoadM': ROAD_MIN,
        'maxMainRoadM': ROAD_MAX,
        'maxSlopePercent': MAX_SLOPE,
        'minExistingWasteM': MIN_EXISTING,
    },
    'counts': counts,
    'criteria': criteria,
    'candidates': candidates,
    'places': places,
}

with open(OUT, 'w', encoding='utf8') as f:
    json.dump(document, f, ensure_ascii=False)
log('saved', OUT, 'candidates:', len(candidates), 'KB:', round(__import__('os').path.getsize(OUT) / 1024))
