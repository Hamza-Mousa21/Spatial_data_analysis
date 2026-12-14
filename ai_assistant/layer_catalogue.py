import sqlite3
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent
GPKG_PATH = PROJECT_DIR / "nablus.gpkg"


LAYER_DESCRIPTIONS = {
    "bin_sites": "Selected container sites.",
    "boundary": "Nablus study area boundary.",
    "buildings": "Building footprints.",
    "buildings_full": "Complete building footprints dataset.",
    "buildings_pop": "Buildings with estimated population and waste data.",
    "collection_routes": "Truck collection routes and trip information.",
    "containers": "Container locations and estimated waste information.",
    "depot": "Main truck depot.",
    "osm_levels": "Building height and floor information.",
    "pop_grid": "Population grid cells.",
    "proposed_bins": "Proposed container locations.",
    "route_stops": "Truck route stops and their sequence.",
    "sairafi_station": "Al-Sairafi waste transfer station.",
    "structural_plan": "Approved Nablus structural plan (المخطط الهيكلي) land use zones, from the MoLG GeoMOLG portal.",

}


def get_layer_catalogue(gpkg_path=GPKG_PATH):
    conn = sqlite3.connect(gpkg_path)
    conn.row_factory = sqlite3.Row

    query = """
        SELECT
            c.table_name,
            g.geometry_type_name,
            g.srs_id
        FROM gpkg_contents c
        LEFT JOIN gpkg_geometry_columns g
        ON c.table_name = g.table_name
        WHERE c.table_name <> 'zahrat_al_finjan'
        ORDER BY c.table_name
    """

    catalogue = []

    for row in conn.execute(query):
        layer = row["table_name"]

        count = conn.execute(
            f'SELECT COUNT(*) FROM "{layer}"'
        ).fetchone()[0]

        columns = conn.execute(
            f'PRAGMA table_info("{layer}")'
        ).fetchall()

        fields = [
            column["name"]
            for column in columns
            if column["name"] not in ("fid", "geom")
        ]

        catalogue.append({
            "name": layer,
            "description": LAYER_DESCRIPTIONS.get(
                layer, "Project GIS layer."
            ),
            "source": "Project data; original provenance should be checked.",
            "feature_count": count,
            "geometry_type": row["geometry_type_name"],
            "crs": f'EPSG:{row["srs_id"]}' if row["srs_id"] else None,
            "fields": fields
        })

    conn.close()
    return catalogue


if __name__ == "__main__":
    layers = get_layer_catalogue()

    print(f"Total layers: {len(layers)}")

    for layer in layers:
        print(f"\n--- {layer['name']} ---")
        print("Description:", layer["description"])
        print("Features:", layer["feature_count"])
        print("Geometry:", layer["geometry_type"])
        print("CRS:", layer["crs"])
        print("Fields:", ", ".join(layer["fields"]))
