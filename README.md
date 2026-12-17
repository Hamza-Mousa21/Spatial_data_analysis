# Nablus Waste GIS

Spatial analysis of waste bin siting, capacity and collection routes for Nablus, Palestine.
Built for a spatial data analysis course with Python, QGIS, OpenStreetMap and PCBS population data.

## What it does

1. **Bin siting**: places bins where they cover the most people within a 150 m walk on the road network (Maximal Coverage).
2. **Bin counts**: turns population into daily waste and works out how many bins each site needs from bin capacity and collection frequency.
3. **Collection routes**: orders the bin sites into truck trips of limited capacity along the road network.
4. **Waste areas**: two total waste areas (sanitary landfill and controlled burning) in Nablus Governorate, selected with Apriori rules and verified siting conditions, plus an MCP server and an Arabic LLM interface with RAG.

## Key results (current assumptions)

| Item | Value |
|---|---|
| Study area | 13.9 km² (OSM boundary of Nablus) |
| Population | 184,152 (PCBS, mid-2026 projection, locality 150920) |
| Buildings | 5,120 (2,747 OpenStreetMap + 2,373 Microsoft ML Buildings) |
| Grid | 1,524 cells of 100 m, 1,302 with buildings |
| Bin sites for 95% coverage | 250 |
| Waste generated | about 166 t/day (95% of residents, 1 kg per person per day) |
| Bins needed, daily collection | 881 |

Coverage as the number of bin sites grows (150 m walking distance):

| Bin sites | Population covered |
|---|---|
| 25 | 23.4% |
| 50 | 40.6% |
| 100 | 63.0% |
| 150 | 78.1% |
| 200 | 88.4% |

Total bins depend strongly on waste per person and collection frequency:

| Waste per person | Daily | Every 2 days | Every 3 days |
|---|---|---|---|
| 1.0 kg | 881 | 1,632 | 2,385 |
| 1.5 kg | 1,255 | 2,385 | 3,512 |

## Pipeline

Run the scripts in order. Every step reads and writes layers in `nablus.gpkg`, which you can open in QGIS.

| Script | What it does |
|---|---|
| `01_download_nablus.py` | Study boundary, OSM buildings and drivable road network |
| `01b_overture_buildings.py` | Fuller building footprints from Overture Maps |
| `02_population_grid.py` | Distributes the PCBS population over grid cells by building area |
| `03_select_bins.py` | Greedy Maximal Coverage on the road network |
| `04_capacity.py` | Bin sites and bin counts from waste per person and bin capacity |
| `07_osm_levels.py` | Downloads OSM `building:levels` and `height` tags for Nablus |
| `07b_ghsl_height.py` | Downloads and clips the GHSL building height raster (100 m) |
| `05_buildings_bins.py` | Population per building, 1 m³ containers per building, shared containers for small groups of neighbours |
| `06_add_to_qgis.py` | Adds `buildings_pop` and `containers` to `final_project.qgz` with styles |
| `08_truck_plan.py` | Truck plan: stops, busy places, sectors, tours (nearest neighbour + 2-opt), trip times and the number of trucks |
| `09_routes_to_qgis.py` | Adds `collection_routes`, `route_stops` and `depot` to `final_project.qgz` in group **خطوط جمع النفايات** |

Output layers in `nablus.gpkg`: `boundary`, `buildings_full`, `pop_grid`, `osm_levels`, `buildings_pop`, `containers`, `proposed_bins`, `bin_sites`, `collection_routes`, `route_stops`, `depot`, plus `ghsl_built_h_nablus.tif`.

## Container distribution workflow

1. **Floors for each building.** Priority order: Overture `num_floors` (118 buildings),
   OSM `building:levels` (`07_osm_levels.py`, 120 tagged buildings), Overture `height`
   ÷ 3.3 m, then the GHSL building height raster (`07b_ghsl_height.py`,
   GHS-BUILT-H ANBH 2018, 100 m) ÷ 3.3 m. The GHSL raster gives a height for 99.9% of
   the buildings, so only 7 buildings fall back to 1 floor. Result: median 4 floors,
   maximum 19. Check against the 118 known counts: median difference 1.5 floors,
   correlation 0.12. The GHSL cell is 100 m wide, so its value is an area average and
   not the height of one single building.
2. **People per building.** Weight = footprint area × floors. Each building gets
   184,152 × its weight ÷ the sum of all weights. Median 27 people per building,
   maximum 780.
3. **Waste per building.** People × 1.4 kg/day (Nablus average, MDPI 2023, from
   municipality tonnage 2016–2022) × 0.947 (PCBS share of residents who use
   containers) × 1.15 (reserve for peak days, shop waste and containers out of service).
4. **Containers per building.** One container is 1 m × 1 m × 1 m = 1 m³. At 184 kg/m³
   (the lowest density measured in Nablus) it holds 184 kg. Containers = waste × days
   between collections ÷ 184 kg, rounded down first and then up on the largest
   remainders so that the city total stays correct. Cap: 8 containers per building.
5. **Points for QGIS.** Each container is a point near its building centroid. Buildings
   with more than one container get the points in a small circle, so they stay apart.
6. **Shared containers for small groups.** 3,700 buildings need less than one container
   of their own. The script groups neighbours without a container (up to 5 buildings
   within 40 m) and gives each group one shared container. The point is the nearest
   open spot to the middle of the group, at least 1 m from any wall and 50 m at most
   from the group. Groups average 2 buildings; a few larger groups need 2 containers.
   Result: 1,795 groups and 1,796 shared containers.
7. **Check.** The script reports the share of residents within 150 m of a container
   and the distance from each building to the nearest container (straight line).

Results with the defaults (1.4 kg/person/day, daily collection, 184 kg/m³, 15% reserve):
1,526 containers from the waste calculation, plus 1,796 shared containers = 3,322 points
in total. 281 t/day. Every resident is within 150 m of a container. The median building
is 8 m from its nearest container, 95% are within 31 m, and the farthest is 67 m. For
scale, Nablus municipality had 1,601 containers for 144,981 people in 2006, about 1 per
91 people. Change `PCAP`, `INTERVAL`, `DENSITY`, `MAX_BINS`, `SHARE_D` and `SHARE_MAX`
at the top of the script and run `05_buildings_bins.py` and `06_add_to_qgis.py` again.

The QGIS project opens with a group **توزيع السكان والحاويات** holding `buildings_pop`,
coloured by residents. The planned containers were removed from the project and from
`nablus.gpkg` because their positions are calculated, not surveyed. Run
`05_buildings_bins.py` and then `06_add_to_qgis.py` to build them again: green squares
are building containers and dark blue squares are shared containers. A copy of the
project from before the change is in `final_project_backup.qgz`.

## Truck routes (08_truck_plan.py)

Trucks = sectors. The city is cut into sectors by angle around the depot. Each sector is
worked by one truck. The number of trucks is the first count where every truck fits in
one shift. Inside a sector the truck visits its stops in the shortest order (nearest
neighbour, then 2-opt), and goes back to the depot when it is full.

| Item | Value |
|---|---|
| Containers | 3,322 |
| Stops (containers within 20 m = one stop) | 3,211 |
| Busy stops (a 100 m cell with 600 kg/day or more), visited twice a day | 452 (14.1%) |
| Trucks needed | 52 |
| Longest shift | under 8 h |
| Containers lifted per day | 3,841 |
| Distance per day | about 2,418 km |
| Working hours per day | about 300 h |

Assumptions, at the top of `08_truck_plan.py`:

| Parameter | Value |
|---|---|
| Shift | 8 h per truck per day |
| Average speed in the city | 20 km/h |
| Time per stop | 1 min |
| Time per container | 2 min |
| Truck load | 6,000 kg or 32 containers per trip |
| Busy place | 600 kg per day in one 100 m cell |
| Stop cluster | 20 m |

Wave 1 visits every stop. Wave 2 visits only the busy stops, with the same truck.
The depot is Nablus Municipality on Omar Al-Saqiya Street (OSM node 432093623,
32.2215459 N, 35.2631167 E). The trucks start and end at the road node nearest this
building, 48 m away. If the trucks really leave from a garage, send me its position.
Layers in the project group **خطوط جمع النفايات**: `collection_routes` (one colour per
truck, field `truck`, `wave`, `trip`), `route_stops` and `depot`.

`09_routes_to_qgis.py` writes the project file `final_project_routes.qgz`, not
`final_project.qgz`. QGIS overwrites an open project when you save it, so a separate
file keeps the routes safe. If you change the plan, run `08_truck_plan.py` and then
`09_routes_to_qgis.py` again, and reopen `final_project_routes.qgz` in QGIS.

In the web app, `node rebuild-routes.mjs` builds the plotted collection tours with the same accurate stop order as a service-area route: real road distances that avoid narrow streets and traffic lights, nearest neighbour with single-stop moves, then the return to the depot. Each tour starts at the Nablus Municipality depot, ends at its last stop and returns to the depot. The map uses the same design as the service-area route: white casing, dark line, arrows, green start marker, red end marker and legend. The card shows driving time, collection time, narrow streets and traffic lights.

## Setup

```bash
pip install -r requirements.txt
python 01_download_nablus.py
python 01b_overture_buildings.py
python 02_population_grid.py
python 03_select_bins.py
python 04_capacity.py
python 07_osm_levels.py
python 07b_ghsl_height.py
python 05_buildings_bins.py
python 06_add_to_qgis.py
python 08_truck_plan.py
python 09_routes_to_qgis.py
```

Data files are not in the repository. The scripts generate them. The Overture download can take several minutes.

## Methods

- **Population**: dasymetric distribution. The locality total is split over 100 m cells in proportion to building footprint area.
- **Siting**: greedy Maximal Coverage. Candidate sites are road intersections that are not on motorway, trunk or primary roads. Distance is shortest path on the road network (Dijkstra, 150 m cutoff).
- **Capacity**: each intersection goes to its nearest chosen site (multi-source Dijkstra). Bins = ceil(waste × days between collections ÷ bin capacity).
- **Routing**: shortest path distance matrix, nearest-neighbour tour improved with 2-opt, then split into trips by truck capacity. These are heuristics and do not guarantee optimal routes.

## Two total waste areas (sanitary landfill + controlled burning)

The app shows only these two areas. They are the two best sites for a sanitary landfill with controlled burning, inside Nablus Governorate. The city boundary (13.9 km²) cannot host such a site: the farthest open land there is only about 200 m from homes, and the residential buffer is 1,500 m.

### Method

1. `tools/build_waste_siting.py` reads a real OpenStreetMap extract (Geofabrik, 2026-12-17) and the Nablus Governorate boundary (OSM relation 4733523). It extracts buildings, places, main roads, waterways, springs, wells, archaeological points, land-use polygons and existing waste sites. It builds 500 m cells, screens them against the siting conditions (with a 300 m planning outline margin), gets elevation and slope from the Copernicus DEM (Open-Meteo Elevation API), computes distances and a weighted score, and saves `data/waste_siting.json`. Result: 2,057 cells → 40 pass the static criteria → 22 pass the slope limit (≤15%).
2. `mining.mjs` runs Apriori association rules on the 22 candidate cells (minimum support 8%, confidence 60%, lift 1.1, itemsets up to 3 items). The priority class is score ≥ 87 (13 of 22 cells). Example rule: `road 1–2 km + water ≥ 1.2 km → high priority` (support 31.8%, confidence 100%, lift 1.69). There are 568 rules in total.
3. The selector takes the best two cells that are at least 15 km apart, draws a 300 m planning outline around each center (~28.3 ha), clipped to the governorate, and attaches measured criteria, required limits, source references and matched rules.

Measured values are at the site center. The outline is a planning shape, not a cadastral parcel. A final site needs a detailed EIA and geotechnical study.

### Selected areas

| Area | Location (lon, lat) | Score | Slope | Homes | Main road | Waterway | Well/spring | Protected | Archaeology | Distance to Nablus |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Northeast Nablus, near Al-Bathan (35.325843, 32.275002) | 92.65 | 3.77% | 1,720 m | 1,172 m | 1,267 m | 2,117 m | 1,090 m | 1,688 m | 8.9 km |
| 2 | Southwest Nablus, near Zita Jama'in (35.190289, 32.155675) | 87.94 | 8.44% | 1,515 m | 2,007 m | 1,491 m | 3,070 m | 1,039 m | 2,182 m | 9.5 km |

### Conditions and sources

All measured criteria pass for both areas. The conditions come from these sources (details in `knowledge.mjs`):

| Source | What it gives |
|---|---|
| Palestinian Environmental Law 7/1999 (Arts. 7, 9, 23, 45–48) | Disposal and incineration only at sites authorized by the EQA; EIA and environmental approval required; open burning prohibited |
| EQA EIA Policy 2000; EQA regulations 2004 (via World Bank ESIA 2012) | EIA process, liners, leachate collection, groundwater monitoring, daily cover, fence, 20-year post-closure care |
| Helal 2022 (West Bank GIS model) | ≥1,500 m from residential built-up; ≥100 m from streams/wadis; ≥360 m from wells/springs; ≥300 m from archaeology; ≥100 m from reserves/forest/biodiversity; >500 m and ≤3 km from main road (1–2 km preferred); slope 0–5% best, >15% unsuitable; state/low-value land preferred; Area A excluded |
| Palestinian GIS paper 2010 | Wells 2 km, springs 1.5 km, roads 1 km, reserves 1 km, slope <5%, area >10,000 m² |
| Zahrat al-Finjan study 2017 | Clay/marly clay, shallow wells <25 m, streams and leachate risks |
| ARIJ 2010 Nablus; SESA 2021; WAFA design standards; EQA gaps report | ~200 t/day in Nablus; 88% of governorate waste travels 40 km to the nearly full Zahrat al-Finjan landfill; 8 random dumps; landfill design and gas collection; controlled burning allowed, random burning prohibited |

The numeric buffers are published model and project criteria, not binding national law. The final site needs EIA and EQA approval. Open burning is prohibited. No land-ownership or Area A/B/C layer is available in the project, so those two points are not checked yet.

### API, tools and RAG

- `GET /api/garbage-areas` returns only the two areas, their criteria and sources, the top mined rules and the caveat. The map layer and planning panel also show only these two areas, with the governorate boundary.
- `GET /api/knowledge?q=<question>&limit=<n>` searches the RAG knowledge base.
- `knowledge.mjs` holds 15 Arabic chunks from the cited sources. It uses BM25 with Arabic normalization, light stemming, query expansion and synonym boost. The server adds the best chunks to the assistant prompt, with the measured values of both areas.
- The assistant uses the local Ollama server at `127.0.0.1:11434` (default model `qwen3:4b`). Waste-area and "why chosen" questions go directly to the model with the sourced context; general map questions use the MCP tool loop. The answer cites measured values, limits and source names.
- MCP tools: `get_new_garbage_areas` and `search_waste_knowledge` (19 tools in total).
- Rebuild the data with `python tools/build_waste_siting.py` (uses `cache/osm-extract.pkl` if present; add `--refresh` to re-read the OSM extract).

## Data sources and assumptions

- **Population**: [PCBS](https://www.pcbs.gov.ps) projected mid-year population by locality, 2026.
- **Structural plan land use**: GeoMOLG, Palestinian Ministry of Local Government, approved urban master plans (data/structural_plan.json, retrieved 2026-12-14).
- **Waste per person**: 1 kg/day, the PCBS West Bank average. Nablus as a city may be higher, so the results include 1.5 kg as a sensitivity case.
- **Container use**: 94.7% of housing units use the nearest container (PCBS 2017 census, West Bank).
- **To verify with the municipality**: bin size (1,100 L assumed in `04_capacity.py`), waste density (184 kg/m³ assumed for the 1 m³ containers), truck capacity (6,000 kg assumed), collection schedule, depot location.
- **Waste rate**: 1.4 kg/person/day is the published Nablus average. Municipality tonnage (about 200 t/day) gives about 1.1 kg, so the container count has a range of about 1,100 to 1,530 for daily collection.
- No bin locations are mapped in OpenStreetMap for Nablus, so the analysis plans bins from scratch.

## Data needed to place containers from facts

The container points in this project are calculated. Three datasets would let us place real
containers. Ask for them by name.

| Data | Who to ask | What to ask for |
|---|---|---|
| Container inventory | Nablus Municipality, waste department (دائرة النفايات) and the Joint Services Council for Solid Waste in Nablus Governorate | A list of every container: position (GPS or address), size in m³, condition, and the street it serves. Also the tonnage collected per area, to check the waste rate |
| Floor count per building | Nablus Municipality, buildings and licences department (دائرة الهندسة والترخيص) | Floors and use (home, shop, office) for each building, from the building licence file. A field survey of 200 buildings would also help |
| Collection schedule | Nablus Municipality, waste department, and the private collection contractor | Days and hours per neighbourhood, truck number and capacity, and how many days a full container stays before collection |

With these three, the model can start from the real containers, use real floors per building,
and check the plan against the real collection days.

## Limitations

- Only 118 buildings have a surveyed floor count. The rest use a 100 m height raster, which cannot separate one tall building from its shorter neighbours. Field or municipal floor data would make the population per building more accurate.
- The PCBS figure is for the whole locality, while the study boundary may not match the municipal boundary exactly.
- Satellite-derived footprints do not distinguish residential from commercial buildings.
- The road network is for vehicles. Stairs and footpaths are missing, so real walking distances can differ, especially on slopes.
- The 150 m coverage distance, the 95% target and the capacity parameters are assumptions and need sensitivity analysis.

## Roadmap

- [ ] Cap bins per site and re-run siting where sites exceed the cap
- [x] Landfill and incinerator site selection (constraints and weighted overlay)
- [x] MCP server exposing the analyses as tools
- [x] Arabic chat interface with a map, and RAG over waste siting sources
- [ ] Compare results against QGIS and run a test set of Arabic questions

## Attribution

- © OpenStreetMap contributors (ODbL)
- Overture Maps Foundation, including Microsoft ML Buildings
- Palestinian Central Bureau of Statistics (PCBS)


