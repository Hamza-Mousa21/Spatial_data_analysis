"""Build shift estimates from the directed round trips shown in the application."""
import json
import math
import sqlite3

from gis_tools import TRANSFER_GPKG_PATH, calculate_transfer_trip
from operations import ESTIMATE_PATH

with sqlite3.connect(TRANSFER_GPKG_PATH) as conn:
    rows = conn.execute("""
        SELECT r.truck,r.wave,r.trip,r.stops,r.unload_min,SUM(s.bins)
        FROM collection_routes r JOIN route_stops s USING(truck,wave,trip)
        GROUP BY r.truck,r.wave,r.trip ORDER BY r.truck,r.wave,r.trip
    """).fetchall()

estimates = []
for truck, wave, trip, stops, unload, bins in rows:
    result = calculate_transfer_trip(truck, wave, trip, False)
    legs = [*result["outbound"], result["return"]]
    if any("error" in leg for leg in legs):
        raise RuntimeError(f"Unroutable trip {truck}/{wave}/{trip}")
    km = sum(leg["distance_m"] for leg in legs) / 1000
    # Published model assumptions: 20 km/h, one minute per stop and two per bin.
    minutes = math.ceil(km * 3 + stops + 2 * bins + unload)
    estimates.append({"truck": truck, "wave": wave, "trip": trip, "minutes": minutes})
ESTIMATE_PATH.write_text(json.dumps(estimates) + "\n")
print(f"Generated {len(estimates)} trip durations")
