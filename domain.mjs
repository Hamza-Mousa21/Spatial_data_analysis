import { shortestRoad } from './local-routing.mjs';
import { layerCatalogue } from './layer-info.mjs';
import { loadLayer } from './plan-data.mjs';
import { scheduleTrips, dailyStatus } from './operations.mjs';
import { areaSummary, areaRoute, fleetRequirement, nearestGraphNode, shortestPathBetweenPoints, shortestPathFromStreetToArea } from './zones.mjs';
import { newGarbageAreas } from './mining.mjs';
import { searchKnowledge } from './knowledge.mjs';

export { loadLayer };
export const places = {
  transfer: { name: 'محطة الصيرفي', point: [35.30566, 32.23814] },
  landfill: { name: 'مكب زهرة الفنجان', point: [35.207831, 32.379858] },
};
for (const [key, env] of [['transfer', 'TRANSFER_ENTRANCE'], ['landfill', 'LANDFILL_ENTRANCE']]) {
  if (process.env[env]) places[key].point = parsePoint(process.env[env]);
}
function parsePoint(value) {
  const point = String(value ?? '').split(',').map(Number);
  if (point.length !== 2 || !point.every(Number.isFinite) ||
      point[0] < 34 || point[0] > 36 || point[1] < 31 || point[1] > 33) {
    throw new Error('الإحداثيات المطلوبة ضمن منطقة نابلس وجنين، بترتيب خط الطول ثم العرض.');
  }
  return point;
}
const routes = loadLayer('planned_routes').features;
const stops = loadLayer('planned_stops').features;
const sites = loadLayer('allocated_sites').features;
const coverage = loadLayer('planned_coverage').features;
const depotNode=String(loadLayer('depot').features[0].properties.node);
const containers = loadLayer('containers').features.map(({ properties }) => properties);
const matchesTruck = ({ properties }, truck) => properties.truck === truck;
export const tools = [
  { name: 'get_bin_sites', description: 'Get proposed bin sites ranked by population served. Each item includes map coordinates.', inputSchema: { type: 'object', properties: { limit: { type: 'integer', minimum: 1, maximum: 30 } }, additionalProperties: false } },
  { name: 'get_truck_route', description: 'Get trips and ordered stop counts for a truck, optionally filtered by wave and trip.', inputSchema: { type: 'object', properties: { truck: { type: 'integer', minimum: 1, maximum: routes.length }, wave: { type: 'integer' }, trip: { type: 'integer' } }, required: ['truck'], additionalProperties: false } },
  { name: 'compare_coverage', description: 'Compare two counts of proposed sites using the existing cumulative coverage model at 150 metres on the project road network. Counts must be from 1 up to the size of the current plan.', inputSchema: {type:'object',properties:{first:{type:'integer',minimum:1,maximum:coverage.length},second:{type:'integer',minimum:1,maximum:coverage.length}},required:['first','second'],additionalProperties:false} },
  { name: 'verify_truck_route', description: 'Verify directed road connectivity from depot through consecutive stops for a truck. Use whenever asked to check or confirm the truck route. Specify wave and trip together to check one trip, or omit both to check all trips.', inputSchema: {type:'object',properties:{truck:{type:'integer',minimum:1,maximum:52},wave:{type:'integer',minimum:1},trip:{type:'integer',minimum:1}},required:['truck'],additionalProperties:false} },
  { name: 'get_disposal_destinations', description: 'Get the Sayrafi transfer station and Zahrat al-Finjan landfill.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'get_new_garbage_areas', description: 'Get the two new total waste areas inside Nablus Governorate for sanitary landfilling and controlled burning, selected with Apriori association rules and verified Palestinian/West Bank siting conditions (built-up 1500 m, waterways 100 m, wells/springs 360 m, archaeology 300 m, reserves 100 m, main road 500 m to 3 km, slope <= 15%). Returns measured criteria values, source references, mined rules and map polygons. Use it to explain why an area was chosen.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'search_waste_knowledge', description: 'Search the verified knowledge base (RAG) for solid-waste landfill and burning-site conditions in Palestine and Nablus. Returns text excerpts with sources (Law 7/1999, EQA, World Bank 2012, Helal 2022, Palestinian GIS paper 2010, Zahrat al-Finjan 2017, ARIJ Nablus 2010, SESA 2021, WAFA design standards). Use it for questions about conditions, sources, burning rules or why a site was chosen.', inputSchema: { type: 'object', properties: { query: { type: 'string' }, limit: { type: 'integer', minimum: 1, maximum: 10 } }, required: ['query'], additionalProperties: false } },
  { name: 'get_container_summary', description: 'Get container counts, estimated population and daily waste for Nablus. Use it for totals and general figures.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'get_route_summary', description: 'Get summary statistics of the current planned collection plan: trips, stops, distance in km, bins and waste in kg.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'get_daily_status', description: 'Get the recorded stop status of the current plan: counts of done, blocked and remaining stops, with the recorded rows.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
  { name: 'schedule_trips', description: 'Distribute the planned trips over a fleet for one shift. Duration model: 3 minutes per km, 1 minute per stop, 2 minutes per bin. Returns trips per vehicle and the trips that do not fit the shift.', inputSchema: { type: 'object', properties: { fleet: { type: 'integer', minimum: 1 }, shiftMinutes: { type: 'integer', minimum: 30 }, reserveMinutes: { type: 'integer', minimum: 0 } }, required: ['fleet', 'shiftMinutes'], additionalProperties: false } },
  { name: 'find_shortest_route', description: 'Find the shortest drivable route between two road-network nodes of the project, in the direction of travel. Returns distance in km and GeoJSON geometry.', inputSchema: { type: 'object', properties: { startNode: { type: 'string' }, endNode: { type: 'string' } }, required: ['startNode', 'endNode'], additionalProperties: false } },
  { name: 'shortest_path_from_street_to_area', description: 'Find the shortest drivable route from a named street to a service area. The street name is matched against the project street list. Returns distance in km and GeoJSON geometry. The map draws the route.', inputSchema: { type: 'object', properties: { street: { type: 'string' }, area: { type: 'integer', minimum: 1 } }, required: ['street', 'area'], additionalProperties: false } },
  { name: 'shortest_path_between_points', description: 'Find the shortest drivable route between two points given by longitude and latitude. The points are snapped to the nearest road-network node. Returns distance in km and GeoJSON geometry. The map draws the route.', inputSchema: { type: 'object', properties: { startLon: { type: 'number' }, startLat: { type: 'number' }, endLon: { type: 'number' }, endLat: { type: 'number' } }, required: ['startLon', 'startLat', 'endLon', 'endLat'], additionalProperties: false } },
  { name: 'nearest_road_node', description: 'Find the road-network node nearest to a point given by longitude and latitude. Returns the node id and the distance in metres.', inputSchema: { type: 'object', properties: { lon: { type: 'number' }, lat: { type: 'number' } }, required: ['lon', 'lat'], additionalProperties: false } },
  { name: 'get_service_areas', description: 'Divide the containers of Nablus into service areas, so trucks are assigned to an area and not to single containers. The areas tile the whole city boundary, so the map has no gaps. Each area has an id, a name, a boundary polygon on the map, container count, kg per day, working minutes and trucks needed. Pass areas to set how many areas the city is divided into, and pass shiftMinutes or capacityKg for another scenario. The map draws all area boundaries. Use it when asked which areas there are or when asked to divide the city again.', inputSchema: { type: 'object', properties: { areas: { type: 'integer', minimum: 2, maximum: 60 }, shiftMinutes: { type: 'integer', minimum: 60 }, capacityKg: { type: 'integer', minimum: 500 } }, additionalProperties: false } },
  { name: 'get_trucks_required', description: 'Get the minimum number of trucks needed to collect all containers, with the 8 hour shift and the truck capacity. Pass shiftsPerDay when the question is about more than one shift per day. trucksPerShift is the fleet for one shift. trucksWhenEachTruckDoesAllShifts is the fleet when every truck works shiftsPerDay shifts, and it is smaller than trucksPerShift. The map draws all service areas. Use it for how many trucks.', inputSchema: { type: 'object', properties: { areas: { type: 'integer', minimum: 2, maximum: 60 }, shiftMinutes: { type: 'integer', minimum: 60 }, shiftsPerDay: { type: 'integer', minimum: 1, maximum: 4 }, capacityKg: { type: 'integer', minimum: 500 } }, additionalProperties: false } },
  { name: 'get_area_collection_route', description: 'Get the collection route for one truck in one service area. The stops are ordered with real road distances, starting and ending at the depot. Roads narrower than 4 metres and traffic lights cost more, so the route uses them only when no wider road exists. Returns the road geometry, km, driving minutes, collection minutes, total minutes, narrow links, traffic lights, container count, kg, trips per day and truck capacity. The map draws the area and the route. Use it when asked for the shortest path of an area.', inputSchema: { type: 'object', properties: { area: { type: 'integer', minimum: 1 }, shiftMinutes: { type: 'integer', minimum: 60 }, capacityKg: { type: 'integer', minimum: 500 } }, required: ['area'], additionalProperties: false } },
  { name: 'get_layer_catalogue', description: 'List the project GIS layers with their description, fields and feature count. Use it when asked which data or layers the project has. Pass a layer name to get one layer only.', inputSchema: { type: 'object', properties: { layer: { type: 'string' } }, additionalProperties: false } },
];
export function callTool(name, args = {}) {
  if (name === 'verify_truck_route') return verifyTruckRoute(args);
  if (name === 'get_disposal_destinations') return places;
  if (name === 'get_new_garbage_areas') return newGarbageAreas();
  if (name === 'search_waste_knowledge') {
    if (!args.query) throw new Error('اكتب بحثًا عن شروط النفايات.');
    return searchKnowledge(String(args.query), Number(args.limit ?? 5));
  }
  if (name === 'get_container_summary') {
    return {
      containers: containers.length,
      population: Math.round(containers.reduce((sum, item) => sum + (item.pop || 0), 0)),
      wasteKgPerDay: Number(containers.reduce((sum, item) => sum + (item.kg_day || 0), 0).toFixed(1)),
    };
  }
  if (name === 'get_route_summary') {
    const trips = loadLayer('planned_routes').features.map(({ properties }) => properties);
    return {
      trips: trips.length,
      trucks: new Set(trips.map((trip) => trip.truck)).size,
      stops: trips.reduce((sum, trip) => sum + trip.stops, 0),
      km: Number(trips.reduce((sum, trip) => sum + trip.km, 0).toFixed(2)),
      bins: trips.reduce((sum, trip) => sum + trip.bins, 0),
      kg: Number(trips.reduce((sum, trip) => sum + trip.kg, 0).toFixed(1)),
    };
  }
  if (name === 'get_daily_status') return dailyStatus();
  if (name === 'schedule_trips') {
    const shiftMinutes = Number(args.shiftMinutes);
    if (!Number.isInteger(shiftMinutes)) throw new Error('أدخل مدة الوردية بالدقائق.');
    return scheduleTrips(Number(args.fleet), shiftMinutes, Number(args.reserveMinutes ?? 0));
  }
  if (name === 'find_shortest_route') {
    if (!args.startNode || !args.endNode) throw new Error('حدد عقدتي البداية والنهاية.');
    const route = shortestRoad(String(args.startNode), String(args.endNode));
    return {
      startNode: String(args.startNode),
      endNode: String(args.endNode),
      km: Number(route.km.toFixed(3)),
      metres: Math.round(route.km * 1000),
      geojson: { type: 'Feature', properties: {}, geometry: route.geometry },
    };
  }
  if (name === 'shortest_path_from_street_to_area') {
    if (!args.street || args.area === undefined) throw new Error('حدد اسم الشارع ورقم المنطقة.');
    const result = shortestPathFromStreetToArea(String(args.street), Number(args.area));
    return {
      street: result.street,
      area: result.area,
      name: result.name,
      startNode: result.startNode,
      endNode: result.endNode,
      km: Number(result.km.toFixed(3)),
      minutes: result.minutes,
      geojson: { type: 'Feature', properties: {}, geometry: result.geometry },
    };
  }
  if (name === 'shortest_path_between_points') {
    const result = shortestPathBetweenPoints(Number(args.startLon), Number(args.startLat), Number(args.endLon), Number(args.endLat));
    return {
      startNode: result.startNode,
      endNode: result.endNode,
      startMetres: result.startMetres,
      endMetres: result.endMetres,
      km: Number(result.km.toFixed(3)),
      minutes: result.minutes,
      geojson: { type: 'Feature', properties: {}, geometry: result.geometry },
    };
  }
  if (name === 'nearest_road_node') {
    const result = nearestGraphNode(Number(args.lon), Number(args.lat));
    return { node: result.id, metres: result.metres };
  }
  if (name === 'get_service_areas') {
    return { layer: 'areas', ...areaSummary({ areas: args.areas, shiftMinutes: args.shiftMinutes, capacityKg: args.capacityKg }) };
  }
  if (name === 'get_trucks_required') {
    const { areaList, ...rest } = fleetRequirement({
      areas: args.areas, shiftMinutes: args.shiftMinutes, shiftsPerDay: args.shiftsPerDay, capacityKg: args.capacityKg,
    });
    return { layer: 'areas', ...rest, areas: areaList };
  }
  if (name === 'get_area_collection_route') {
    if (args.area === undefined) throw new Error('حدد رقم المنطقة أو اسمها.');
    const result = areaRoute(args.area, { shiftMinutes: args.shiftMinutes, capacityKg: args.capacityKg });
    return { layer: 'area-route', ...result };
  }
  if (name === 'get_layer_catalogue') {
    const layers = layerCatalogue();
    if (args.layer === undefined) return { total: layers.length, layers };
    const wanted = String(args.layer).trim().toLowerCase();
    const found = layers.find((item) => item.name === wanted);
    if (!found) throw new Error('الطبقة غير موجودة في بيانات المشروع.');
    return found;
  }
  if (name === 'compare_coverage') {
    const find = rank => coverage.find(f=>f.properties.rank===rank)?.properties.cum_pct;
    const base = find(args.first), candidate = find(args.second);
    if (base===undefined || candidate===undefined) throw new Error('عدد المواقع لكل سيناريو خارج نطاق الخطة الحالية.');
    return {layer:'coverage',first:args.first,second:args.second,base,candidate,changePercentagePoints:Number((candidate-base).toFixed(1)),radiusMetres:150,network:'project driving-road network'};
  }
  if (name === 'get_bin_sites') {
    const limit = Number(args.limit ?? 10);
    if (!Number.isInteger(limit) || limit < 1 || limit > 30) throw new Error('الحد بين ١ و٣٠.');
    return { layer: 'bin_sites', total: sites.length, sites: [...sites].sort((a,b) => b.properties.pop - a.properties.pop).slice(0, limit) };
  }
  if (name === 'get_truck_route') {
    const truck = Number(args.truck);
    const selected = routes.filter((f) => matchesTruck(f, truck) &&
      (args.wave === undefined || f.properties.wave === args.wave) &&
      (args.trip === undefined || f.properties.trip === args.trip));
    if (!selected.length) throw new Error('ما في جولة مطابقة.');
    return { truck, wave: args.wave, trip: args.trip, trips: selected.map(({ properties }) => ({
      ...properties,
      orderedStops: stops.filter((f) => ['truck','wave','trip'].every((k) => f.properties[k] === properties[k]))
        .sort((a,b) => a.properties.seq - b.properties.seq)
        .map(({ properties: p, geometry }) => ({ seq: p.seq, node:p.node, kg:p.kg, bins: p.bins, coordinates: geometry.coordinates })),
    })) };
  }
  throw new Error('الأداة غير موجودة.');
}
// Route between the city and a disposal place, on the project road graph.
// The graph has the real roads to both places, so no straight line is used.
// Set REGIONAL_ROUTER_URL to use an OSRM engine instead.
export async function disposalRoute({ mode, from }) {
  if (!['transfer','landfill'].includes(mode)) throw new Error('اختار وجهة تفريغ.');
  const origin = mode === 'landfill' ? places.transfer.point : parsePoint(from);
  const base = process.env.REGIONAL_ROUTER_URL;
  if (base) {
    const url = base.replace(/\/$/, '') + '/route/v1/' + encodeURIComponent(process.env.ROUTING_PROFILE || 'driving') + '/' + origin.join(',') + ';' + places[mode].point.join(',') + '?overview=full&geometries=geojson&alternatives=true&radiuses=150;150';
    const response = await fetch(url, { signal: AbortSignal.timeout(12000) });
    if (!response.ok) throw new Error('تعذّر الاتصال بمحرّك الطرق.');
    const result = await response.json();
    if (!result.routes?.length) throw new Error('ما في مسار متاح بين النقطتين على الشبكة.');
    return result.routes.sort((a,b) => a.distance - b.distance).map((r) => ({
      km: r.distance / 1000, minutes: r.duration / 60, geometry: r.geometry
    }));
  }
  const route = shortestPathBetweenPoints(origin[0], origin[1], places[mode].point[0], places[mode].point[1]);
  return [{
    km: Number(route.km.toFixed(2)),
    minutes: route.minutes,
    gateMetres: route.endMetres,
    geometry: route.geometry,
  }];
}

export function verifyTruckRoute({truck,wave,trip,includeGeometry=false}) {
  if ((wave===undefined)!==(trip===undefined)) throw new Error('حدد الموجة والرحلة مع بعض.');
  const {trips}=callTool('get_truck_route',{truck,wave,trip});
  const checked=trips.map(entry=>{
    const points=stops.filter(f=>['truck','wave','trip'].every(k=>f.properties[k]===entry[k]))
      .map(f=>f.properties).sort((a,b)=>a.seq-b.seq);
    const gaps=[];
    const coordinates=[];
    let km=0;
    const path=[{node:depotNode,seq:0},...points];
    for(let i=1;i<path.length;i++){
      const from=path[i-1],to=path[i];
      try{
        const segment=shortestRoad(from.node,to.node);
        km+=segment.km;
        if(includeGeometry)coordinates.push(segment.geometry.coordinates);
      }
      catch(error){gaps.push({from:from.seq,to:to.seq,reason:error.message});}
    }
    return {wave:entry.wave,trip:entry.trip,stops:points.length,segments:points.length,connectedKm:Number(km.toFixed(2)),gaps,geometry:includeGeometry?{type:'MultiLineString',coordinates}:undefined};
  });
  return {truck:Number(truck),wave,trip,scope:'directed connectivity from depot through consecutive collection stops',checked};
}
