
from mcp.server import MCPServer

try:
    from .gis_tools import (
        get_container_summary as read_container_summary,
        get_route_summary as read_route_summary,
        get_truck_routes as read_truck_routes,
        get_layer_info as read_layer_info,
        get_building_info as read_building_info,
        search_buildings as read_search_buildings,
        find_nearest_containers as read_nearest_containers,
        analyze_container_coverage as read_container_coverage,
        find_shortest_route as read_shortest_route,
        find_route_to_building as read_route_to_building
    )
except ImportError:
    from gis_tools import (
        get_container_summary as read_container_summary,
        get_route_summary as read_route_summary,
        get_truck_routes as read_truck_routes,
        get_layer_info as read_layer_info,
        get_building_info as read_building_info,
        search_buildings as read_search_buildings,
        find_nearest_containers as read_nearest_containers,
        analyze_container_coverage as read_container_coverage,
        find_shortest_route as read_shortest_route,
        find_route_to_building as read_route_to_building
    )


mcp = MCPServer(
    "Nablus Waste GIS",
    version="1.0.0"
)


@mcp.tool()
def get_container_summary() -> dict:
    """Get container counts, estimated population, and daily waste in Nablus."""
    return read_container_summary()


@mcp.tool()
def get_route_summary(mode: str = "transfer") -> dict:
    """Get route statistics. Use transfer for trips via Al-Sairafi or collection for the depot-only plan."""
    return read_route_summary(mode)


@mcp.tool()
def get_truck_routes(truck_id: int, mode: str = "transfer") -> dict:
    """Get truck trips and ordered stops. Use transfer for trips via Al-Sairafi or collection for the depot-only plan."""
    return read_truck_routes(truck_id, mode)


@mcp.tool()
def get_layer_info(layer_name: str) -> dict:
    """Get information about a GeoPackage layer."""
    return read_layer_info(layer_name)


@mcp.tool()
def get_building_info(bldg_id: int) -> dict:
    """Get information about a building."""
    return read_building_info(bldg_id)


@mcp.tool()
def search_buildings(
    min_population: float = None,
    min_waste_kg: float = None,
    min_area_m2: float = None,
    limit: int = 10
) -> dict:
    """Search buildings using minimum population, waste, or area filters."""
    return read_search_buildings(
        min_population=min_population,
        min_waste_kg=min_waste_kg,
        min_area_m2=min_area_m2,
        limit=limit
    )


@mcp.tool()
def find_nearest_containers(
    bldg_id: int,
    limit: int = 5,
    exclude_same_building: bool = True
) -> dict:
    """Find nearest containers to a building and calculate distances in meters."""
    return read_nearest_containers(
        bldg_id=bldg_id,
        limit=limit,
        exclude_same_building=exclude_same_building
    )


@mcp.tool()
def analyze_container_coverage(
    threshold_m: float = 100,
    limit: int = 10
) -> dict:
    """Analyze building coverage by nearest waste containers within a distance threshold in meters."""
    return read_container_coverage(
        threshold_m=threshold_m,
        limit=limit
    )


@mcp.tool()
def find_shortest_route(
    end_node: str,
    start_node: str = "5352785583"
) -> dict:
    """Find the shortest drivable road route between two road network nodes using Dijkstra. Returns distance and GeoJSON geometry."""
    return read_shortest_route(
        end_node=end_node,
        start_node=start_node
    )


@mcp.tool()
def find_route_to_building(
    bldg_id: int,
    start_node: str = "5352785583"
) -> dict:
    """Find the shortest road route from the waste depot to a building using its nearest road network node. Returns route distance, connection distance, and GeoJSON geometry."""
    return read_route_to_building(
        bldg_id=bldg_id,
        start_node=start_node
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
