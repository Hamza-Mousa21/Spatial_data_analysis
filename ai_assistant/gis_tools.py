
import sqlite3
import json
from pathlib import Path
from functools import lru_cache

import geopandas as gpd
import networkx as nx
from shapely import wkt
from shapely.geometry import Point
from scipy.spatial import cKDTree


PROJECT_DIR = Path(__file__).resolve().parent.parent
GPKG_PATH = PROJECT_DIR / "nablus.gpkg"

TRANSFER_GPKG_PATH = PROJECT_DIR / "nablus_transfer_routes.gpkg"

ROAD_GRAPH_PATH = PROJECT_DIR / "nablus_drive_transfer.graphml"
DEPOT_NODE = "5352785583"


def _map_geojson(frame, properties=None):
    """Return a GeoJSON FeatureCollection in WGS84 for display on Folium."""
    if frame is None or frame.empty:
        return {"type": "FeatureCollection", "features": []}

    if frame.crs is None:
        raise ValueError("Cannot map a GIS layer without a defined CRS.")

    mapped = frame.copy().to_crs("EPSG:4326")

    if properties:
        keep = [field for field in properties if field in mapped.columns]
        mapped = mapped[keep + ["geometry"]]

    return json.loads(mapped.to_json(drop_id=True))


def get_container_summary():
    conn = sqlite3.connect(GPKG_PATH)

    summary = conn.execute("""
        SELECT COUNT(*), SUM(bins_here), SUM(pop), SUM(kg_day)
        FROM containers
    """).fetchone()

    by_kind = conn.execute("""
        SELECT kind, COUNT(*), SUM(bins_here)
        FROM containers
        GROUP BY kind
        ORDER BY COUNT(*) DESC
    """).fetchall()

    conn.close()

    return {
        "container_records": summary[0],
        "total_bins_here": summary[1],
        "estimated_population": summary[2],
        "estimated_waste_kg_per_day": summary[3],
        "distribution_by_kind": [
            {
                "kind": row[0],
                "records": row[1],
                "bins_here": row[2]
            }
            for row in by_kind
        ]
    }


def _route_package(mode):
    if mode == "transfer":
        return TRANSFER_GPKG_PATH
    if mode == "collection":
        return GPKG_PATH
    raise ValueError("Route mode must be transfer or collection.")


def get_route_summary(mode="transfer"):
    source = _route_package(mode)
    with sqlite3.connect(source) as conn:

        summary = conn.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT truck),
            SUM(km),
            SUM(minutes),
            SUM(stops),
            MAX(km)
        FROM collection_routes
    """).fetchone()

    return {
        "mode": mode,
        "total_trips": summary[0],
        "total_trucks": summary[1],
        "total_distance_km": round(summary[2], 2),
        "total_duration_minutes": round(summary[3], 2),
        "total_stops": summary[4],
        "longest_trip_km": round(summary[5], 2)
    }


def get_truck_routes(truck_id, mode="transfer"):
    """Return trip information and route geometries for one truck."""
    source = _route_package(mode)
    with sqlite3.connect(source) as conn:

        rows = conn.execute("""
        SELECT truck, wave, trip, stops, km, minutes
        FROM collection_routes
        WHERE CAST(truck AS TEXT) = ?
        ORDER BY wave, trip
    """, (str(truck_id),)).fetchall()

        stop_rows = conn.execute("""
            SELECT wave, trip, seq, node, bins, kg
            FROM route_stops
            WHERE CAST(truck AS TEXT) = ?
            ORDER BY wave, trip, seq
        """, (str(truck_id),)).fetchall()
    stops_by_trip = {}
    for wave, trip, seq, node, bins, kg in stop_rows:
        stops_by_trip.setdefault((wave, trip), []).append(
            {"seq": seq, "node": node, "bins": bins, "kg": kg}
        )

    routes = gpd.read_file(
        source,
        layer="collection_routes"
    )

    routes = routes[
        routes["truck"].astype(str) == str(truck_id)
    ].copy()

    return {
        "truck": truck_id,
        "mode": mode,
        "total_trips": len(rows),
        "total_distance_km": round(
            sum(float(row[4] or 0) for row in rows), 2
        ),
        "total_stops": sum(
            int(row[3] or 0) for row in rows
        ),
        "routes": [
            {
                "wave": row[1],
                "trip": row[2],
                "stops": row[3],
                "distance_km": row[4],
                "duration_minutes": row[5],
                "ordered_stops": stops_by_trip.get((row[1], row[2]), [])
            }
            for row in rows
        ],
        "map_geojson": _map_geojson(
            routes,
            ["truck", "wave", "trip", "stops", "km", "minutes", "start", "unload", "end"]
        )
    }


def get_layer_info(layer_name: str):
    conn = sqlite3.connect(GPKG_PATH)

    available_layers = conn.execute("""
        SELECT table_name FROM gpkg_contents WHERE table_name <> 'zahrat_al_finjan'
    """).fetchall()

    layer_names = [row[0] for row in available_layers]

    if layer_name not in layer_names:
        conn.close()
        return {
            "error": "Layer not found",
            "available_layers": layer_names
        }

    geometry = conn.execute("""
        SELECT geometry_type_name, srs_id
        FROM gpkg_geometry_columns
        WHERE table_name = ?
    """, (layer_name,)).fetchone()

    fields = conn.execute(
        f'PRAGMA table_info("{layer_name}")'
    ).fetchall()

    count = conn.execute(
        f'SELECT COUNT(*) FROM "{layer_name}"'
    ).fetchone()[0]

    conn.close()

    return {
        "layer_name": layer_name,
        "feature_count": count,
        "geometry_type": geometry[0] if geometry else None,
        "crs": f"EPSG:{geometry[1]}" if geometry else None,
        "fields": [field[1] for field in fields]
    }


def get_building_info(bldg_id: int):
    conn = sqlite3.connect(GPKG_PATH)

    row = conn.execute("""
        SELECT
            bldg_id, area_m2, floors, floor_src,
            anbh, pop, kg_day, bins
        FROM buildings_pop
        WHERE bldg_id = ?
    """, (bldg_id,)).fetchone()

    conn.close()

    if row is None:
        return {
            "error": "Building not found",
            "bldg_id": bldg_id
        }

    frame = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop"
    )

    frame = frame[
        frame["bldg_id"] == bldg_id
    ].copy()

    return {
        "building_id": row[0],
        "area_m2": row[1],
        "floors": row[2],
        "floor_source": row[3],
        "average_building_height_m": row[4],
        "estimated_population": row[5],
        "estimated_waste_kg_per_day": row[6],
        "estimated_bins": row[7],
        "map_geojson": _map_geojson(
            frame,
            ["bldg_id", "area_m2", "floors", "pop", "kg_day", "bins"]
        )
    }


def search_buildings(
    min_population=None,
    min_waste_kg=None,
    min_area_m2=None,
    limit=10
):
    limit = max(1, min(int(limit), 100))

    conn = sqlite3.connect(GPKG_PATH)

    query = """
        SELECT bldg_id, area_m2, floors, pop, kg_day, bins
        FROM buildings_pop
        WHERE 1 = 1
    """

    params = []

    if min_population is not None:
        query += " AND pop >= ?"
        params.append(min_population)

    if min_waste_kg is not None:
        query += " AND kg_day >= ?"
        params.append(min_waste_kg)

    if min_area_m2 is not None:
        query += " AND area_m2 >= ?"
        params.append(min_area_m2)

    query += " ORDER BY pop DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()

    ids = [row[0] for row in rows]

    frame = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop"
    )

    frame = frame[
        frame["bldg_id"].isin(ids)
    ].copy()

    ordered = {
        value: index
        for index, value in enumerate(ids)
    }

    if not frame.empty:
        frame["_order"] = frame["bldg_id"].map(ordered)
        frame = frame.sort_values("_order").drop(columns="_order")

    return {
        "results_count": len(rows),
        "filters": {
            "min_population": min_population,
            "min_waste_kg": min_waste_kg,
            "min_area_m2": min_area_m2
        },
        "buildings": [
            {
                "building_id": row[0],
                "area_m2": row[1],
                "floors": row[2],
                "estimated_population": row[3],
                "estimated_waste_kg_per_day": row[4],
                "estimated_bins": row[5]
            }
            for row in rows
        ],
        "map_geojson": _map_geojson(
            frame,
            ["bldg_id", "area_m2", "floors", "pop", "kg_day", "bins"]
        )
    }


def find_nearest_containers(
    bldg_id: int,
    limit: int = 5,
    exclude_same_building: bool = True
):
    limit = max(1, min(int(limit), 50))

    buildings = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop"
    )

    containers = gpd.read_file(
        GPKG_PATH,
        layer="containers"
    )

    building = buildings[
        buildings["bldg_id"] == bldg_id
    ]

    if building.empty:
        return {
            "error": "Building not found",
            "bldg_id": bldg_id
        }

    if containers.crs != buildings.crs:
        containers = containers.to_crs(buildings.crs)

    if exclude_same_building:
        containers = containers[
            containers["bldg_id"] != bldg_id
        ].copy()

    if containers.empty:
        return {
            "building_id": bldg_id,
            "results_count": 0,
            "nearest_containers": [],
            "map_geojson": {
                "type": "FeatureCollection",
                "features": []
            }
        }

    containers["distance_m"] = containers.geometry.distance(
        building.iloc[0].geometry
    )

    nearest = containers.nsmallest(
        limit,
        "distance_m"
    ).copy()

    return {
        "building_id": bldg_id,
        "excluded_same_building": exclude_same_building,
        "results_count": len(nearest),
        "nearest_containers": [
            {
                "bin_id": row.bin_id,
                "kind": row.kind,
                "bins_here": row.bins_here,
                "distance_m": round(float(row.distance_m), 2)
            }
            for row in nearest.itertuples()
        ],
        "map_geojson": _map_geojson(
            nearest,
            [
                "bin_id", "bldg_id", "kind",
                "bins_here", "distance_m", "pop", "kg_day"
            ]
        )
    }


def analyze_container_coverage(
    threshold_m: float = 100,
    limit: int = 10
):
    if threshold_m < 0 or limit < 1:
        return {
            "error": "threshold_m must be non-negative and limit must be at least 1"
        }

    buildings = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop"
    )

    containers = gpd.read_file(
        GPKG_PATH,
        layer="containers"
    )

    if buildings.crs is None or containers.crs is None:
        return {
            "error": "Missing CRS information"
        }

    buildings = buildings.to_crs(epsg=32636)
    containers = containers.to_crs(epsg=32636)

    nearest = gpd.sjoin_nearest(
        buildings,
        containers[["bin_id", "kind", "geometry"]],
        how="left",
        distance_col="distance_m"
    ).sort_values("distance_m")

    nearest = nearest.drop_duplicates(
        subset="bldg_id",
        keep="first"
    )

    total = len(nearest)

    covered = nearest[
        nearest["distance_m"] <= threshold_m
    ]

    uncovered = nearest[
        nearest["distance_m"] > threshold_m
    ]

    covered_count = len(covered)
    uncovered_count = len(uncovered)

    coverage = (
        covered_count / total * 100
        if total else 0
    )

    farthest = uncovered.sort_values(
        "distance_m",
        ascending=False
    ).head(min(int(limit), 100)).copy()

    return {
        "threshold_m": threshold_m,
        "total_buildings": total,
        "covered_buildings": covered_count,
        "uncovered_buildings": uncovered_count,
        "coverage_percentage": round(coverage, 2),
        "uncovered_percentage": round(100 - coverage, 2),
        "farthest_uncovered_buildings": [
            {
                "building_id": row.bldg_id,
                "estimated_population": row.pop,
                "estimated_waste_kg_per_day": row.kg_day,
                "nearest_container_id": row.bin_id,
                "nearest_container_kind": row.kind,
                "nearest_distance_m": round(float(row.distance_m), 2)
            }
            for row in farthest.itertuples()
        ],
        "map_geojson": _map_geojson(
            farthest,
            ["bldg_id", "pop", "kg_day", "bin_id", "kind", "distance_m"]
        )
    }


@lru_cache(maxsize=1)
def load_road_graph():
    if not ROAD_GRAPH_PATH.exists():
        raise FileNotFoundError(
            f"Road network file not found: {ROAD_GRAPH_PATH}"
        )

    graph = nx.read_graphml(ROAD_GRAPH_PATH)

    for _, _, data in graph.edges(data=True):
        data["length"] = float(data["length"])

    return graph


@lru_cache(maxsize=1)
def load_road_nodes_index():
    graph = load_road_graph()

    node_ids = []
    coordinates = []

    for node, data in graph.nodes(data=True):
        node_ids.append(str(node))
        coordinates.append([
            float(data["x"]),
            float(data["y"])
        ])

    nodes_gdf = gpd.GeoDataFrame(
        {"node_id": node_ids},
        geometry=[
            Point(x, y) for x, y in coordinates
        ],
        crs="EPSG:4326"
    ).to_crs("EPSG:32636")

    projected_coordinates = [
        [point.x, point.y]
        for point in nodes_gdf.geometry
    ]

    tree = cKDTree(projected_coordinates)

    return node_ids, tree


def get_nearest_road_node(point):
    node_ids, tree = load_road_nodes_index()

    point_gdf = gpd.GeoSeries(
        [point],
        crs="EPSG:32636"
    )

    x = point_gdf.geometry.iloc[0].x
    y = point_gdf.geometry.iloc[0].y

    distance, index = tree.query([x, y])

    return node_ids[index], float(distance)


def get_edge_data(graph, start, end):
    edge_data = graph.get_edge_data(start, end)

    if edge_data is None:
        return None

    if graph.is_multigraph():
        return min(
            edge_data.values(),
            key=lambda data: float(data["length"])
        )

    return edge_data


def get_edge_coordinates(graph, start, end, edge_data):
    start_data = graph.nodes[start]
    end_data = graph.nodes[end]

    start_coord = (
        float(start_data["x"]),
        float(start_data["y"])
    )

    end_coord = (
        float(end_data["x"]),
        float(end_data["y"])
    )

    geometry = edge_data.get("geometry")

    if geometry:
        try:
            line = wkt.loads(geometry)

            coordinates = [
                [float(x), float(y)]
                for x, y in line.coords
            ]

            if coordinates:
                first = coordinates[0]
                last = coordinates[-1]

                start_distance = (
                    (first[0] - start_coord[0]) ** 2
                    + (first[1] - start_coord[1]) ** 2
                )

                end_distance = (
                    (last[0] - end_coord[0]) ** 2
                    + (last[1] - end_coord[1]) ** 2
                )

                if start_distance > end_distance:
                    coordinates.reverse()

                return coordinates

        except (ValueError, TypeError):
            pass

    return [
        list(start_coord),
        list(end_coord)
    ]


def find_shortest_route(
    end_node: str,
    start_node: str = DEPOT_NODE
):
    start_node = str(start_node)
    end_node = str(end_node)

    try:
        graph = load_road_graph()

    except (FileNotFoundError, OSError) as error:
        return {
            "error": "Road network could not be loaded",
            "details": str(error)
        }

    if start_node not in graph:
        return {
            "error": "Starting node not found in road network",
            "start_node": start_node
        }

    if end_node not in graph:
        return {
            "error": "Destination node not found in road network",
            "end_node": end_node
        }

    try:
        distance_m, path = nx.single_source_dijkstra(
            graph, start_node, end_node, weight="length"
        )

    except nx.NetworkXNoPath:
        return {
            "error": "No directed route exists between these nodes",
            "start_node": start_node,
            "end_node": end_node
        }

    coordinates = []

    for index in range(len(path) - 1):
        edge = get_edge_data(
            graph,
            path[index],
            path[index + 1]
        )

        if edge is None:
            continue

        edge_coordinates = get_edge_coordinates(
            graph,
            path[index],
            path[index + 1],
            edge
        )

        if coordinates and edge_coordinates:
            edge_coordinates = edge_coordinates[1:]

        coordinates.extend(edge_coordinates)

    if len(path) == 1:
        node = graph.nodes[path[0]]

        coordinates = [[
            float(node["x"]),
            float(node["y"])
        ]]

    return {
        "start_node": start_node,
        "end_node": end_node,
        "distance_m": round(distance_m, 2),
        "distance_km": round(distance_m / 1000, 3),
        "number_of_nodes": len(path),
        "path": path,
        "geojson": {
            "type": "Feature",
            "properties": {
                "distance_m": round(distance_m, 2),
                "distance_km": round(distance_m / 1000, 3)
            },
            "geometry": {
                "type": "LineString",
                "coordinates": coordinates
            }
        }
    }


@lru_cache(maxsize=1)
def transfer_access_nodes(depot):
    graph = load_road_graph()
    connected = (nx.descendants(graph, depot) & nx.ancestors(graph, depot)) | {depot}
    node_ids, road_index = load_road_nodes_index()
    retained = [i for i, node in enumerate(node_ids) if node in connected]
    return connected, [node_ids[i] for i in retained], cKDTree(road_index.data[retained])


def resolve_stop_node(node, depot):
    connected, node_ids, access_index = transfer_access_nodes(depot)
    if node in connected:
        return node, 0
    graph = load_road_graph()
    if node not in graph:
        return node, None
    coordinates = graph.nodes[node]
    point = gpd.GeoSeries(
        [Point(float(coordinates["x"]), float(coordinates["y"]))], crs="EPSG:4326"
    ).to_crs("EPSG:32636").iloc[0]
    distance, index = access_index.query([point.x, point.y])
    # Only suggest nearby road access. The marker remains a field-check candidate.
    if distance > 100:
        return node, None
    return node_ids[index], round(float(distance), 1)


@lru_cache(maxsize=96)
def directed_distances(node):
    graph = load_road_graph()
    return nx.single_source_dijkstra_path_length(graph, node, weight="length") if node in graph else {}


def improve_stop_order(stops, depot, station):
    def cost(order):
        nodes = [depot, *(stop["node"] for stop in order), station]
        return sum(directed_distances(a).get(b, float("inf")) for a, b in zip(nodes, nodes[1:]))

    baseline = cost(stops)
    if baseline == float("inf"):
        return stops, None, None
    best_order, best_distance = stops, baseline
    # Evaluate the full directed cost because reversing changes every leg in the segment.
    while True:
        candidate_order, candidate_distance = best_order, best_distance
        for i in range(len(best_order)):
            for j in range(i + 1, len(best_order)):
                order = best_order[:i] + best_order[i:j + 1][::-1] + best_order[j + 1:]
                distance = cost(order)
                if distance + 0.01 < candidate_distance:
                    candidate_order, candidate_distance = order, distance
        if candidate_distance == best_distance:
            return best_order, baseline, best_distance
        best_order, best_distance = candidate_order, candidate_distance


@lru_cache(maxsize=128)
def calculate_transfer_trip(truck, wave, trip, include_next=True):
    with sqlite3.connect(TRANSFER_GPKG_PATH) as conn:
        stops = conn.execute("""
            SELECT seq, node FROM route_stops
            WHERE truck = ? AND wave = ? AND trip = ?
            ORDER BY seq
        """, (truck, wave, trip)).fetchall()
        station = conn.execute("SELECT node FROM transfer_station").fetchone()
        depot = conn.execute("SELECT node FROM depot").fetchone()
        next_stop = conn.execute("""
            SELECT wave, trip, node FROM route_stops
            WHERE truck = ? AND (wave > ? OR (wave = ? AND trip > ?))
            ORDER BY wave, trip, seq LIMIT 1
        """, (truck, wave, wave, trip)).fetchone()
    if not stops or not station or not depot:
        return {"error": "بيانات الوقفات أو البلدية أو محطة الصيرفي غير متوفرة."}

    depot, station = depot[0], station[0]
    original_order = []
    graph = load_road_graph()
    for sequence, original in stops:
        node, offset = resolve_stop_node(original, depot)
        location = graph.nodes.get(node)
        original_order.append({
            "seq": sequence, "original_node": original, "node": node, "offset": offset,
            "point": [float(location["y"]), float(location["x"])] if location else None,
        })
    order, baseline, distance = improve_stop_order(original_order, depot, station)
    outbound_points = [("البلدية", depot)]
    outbound_points.extend(
        (f"وقفة {position} (الأصلية {stop['seq']})", stop["node"])
        for position, stop in enumerate(order, 1)
    )
    outbound_points.append(("الصيرفي", station))

    def leg(start, end):
        route = find_shortest_route(end[1], start[1])
        return {"from": start[0], "to": end[0], **route}

    next_leg = None
    if next_stop and include_next:
        next_wave, next_trip, _ = next_stop
        next_order = calculate_transfer_trip(truck, next_wave, next_trip, False).get("stops", [])
        if next_order:
            next_leg = leg(outbound_points[-1], (
                f"أول وقفة في الموجة {next_wave}، الرحلة {next_trip}", next_order[0]["node"]
            ))

    return {
        "outbound": [leg(start, end) for start, end in zip(outbound_points, outbound_points[1:])],
        "return": leg(outbound_points[-1], outbound_points[0]),
        "next": next_leg, "stops": order, "baseline_m": baseline, "optimized_m": distance,
    }


def find_route_to_building(
    bldg_id: int,
    start_node: str = DEPOT_NODE
):
    buildings = gpd.read_file(
        GPKG_PATH,
        layer="buildings_pop"
    ).to_crs("EPSG:32636")

    building = buildings[
        buildings["bldg_id"] == bldg_id
    ]

    if building.empty:
        return {
            "error": "Building not found",
            "building_id": bldg_id
        }

    building_center = building.geometry.iloc[0].centroid

    nearest_node, connection_distance = get_nearest_road_node(
        building_center
    )

    route = find_shortest_route(
        end_node=nearest_node,
        start_node=start_node
    )

    if "error" in route:
        return route

    return {
        "building_id": bldg_id,
        "nearest_road_node": nearest_node,
        "building_to_road_distance_m": round(
            connection_distance, 2
        ),
        "route_distance_m": route["distance_m"],
        "route_distance_km": route["distance_km"],
        "number_of_nodes": route["number_of_nodes"],
        "path": route["path"],
        "geojson": route["geojson"]
    }


if __name__ == "__main__":
    results = {
        "container_summary": get_container_summary(),
        "route_summary": get_route_summary(),
        "truck_5_routes": get_truck_routes(5),
        "containers_layer_info": get_layer_info("containers"),
        "building_info": get_building_info(1),
        "building_search": search_buildings(
            min_population=100,
            limit=5
        ),
        "nearest_containers": find_nearest_containers(2219),
        "shortest_route_test": find_shortest_route("431988687"),
        "route_to_building_test": find_route_to_building(2219)
    }

    print(json.dumps(results, indent=4, ensure_ascii=False))
