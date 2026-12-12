import { readFileSync } from 'node:fs';
import { shortestRoad } from './local-routing.mjs';

export const loadLayer = (name) => JSON.parse(readFileSync(new URL('./data/' + name + '.json', import.meta.url)));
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
const matchesTruck = ({ properties }, truck) => properties.truck === truck;
export const tools = [
  { name: 'get_bin_sites', description: 'Get proposed bin sites ranked by population served. Each item includes map coordinates.', inputSchema: { type: 'object', properties: { limit: { type: 'integer', minimum: 1, maximum: 30 } }, additionalProperties: false } },
  { name: 'get_truck_route', description: 'Get trips and ordered stop counts for a truck, optionally filtered by wave and trip.', inputSchema: { type: 'object', properties: { truck: { type: 'integer', minimum: 1, maximum: routes.length }, wave: { type: 'integer' }, trip: { type: 'integer' } }, required: ['truck'], additionalProperties: false } },
  { name: 'compare_coverage', description: 'Compare two counts of proposed sites using the existing cumulative coverage model at 150 metres on the project road network. Counts must be from 1 up to the size of the current plan.', inputSchema: {type:'object',properties:{first:{type:'integer',minimum:1,maximum:coverage.length},second:{type:'integer',minimum:1,maximum:coverage.length}},required:['first','second'],additionalProperties:false} },
  { name: 'verify_truck_route', description: 'Verify directed road connectivity from depot through consecutive stops for a truck. Use whenever asked to check or confirm the truck route. Specify wave and trip together to check one trip, or omit both to check all trips.', inputSchema: {type:'object',properties:{truck:{type:'integer',minimum:1,maximum:52},wave:{type:'integer',minimum:1},trip:{type:'integer',minimum:1}},required:['truck'],additionalProperties:false} },
  { name: 'get_disposal_destinations', description: 'Get the Sayrafi transfer station and Zahrat al-Finjan landfill.', inputSchema: { type: 'object', properties: {}, additionalProperties: false } },
];
export function callTool(name, args = {}) {
  if (name === 'verify_truck_route') return verifyTruckRoute(args);
  if (name === 'get_disposal_destinations') return places;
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
export async function disposalRoute({ mode, from }) {
  const base = process.env.REGIONAL_ROUTER_URL;
  if (!['transfer','landfill'].includes(mode)) throw new Error('اختار وجهة تفريغ.');
  if (!base) throw new Error('مسار التفريغ يحتاج محرّك طرق إقليمي مهيأ.');
  const origin = mode === 'landfill' ? places.transfer.point : parsePoint(from);
  const url = base.replace(/\/$/, '') + '/route/v1/' + encodeURIComponent(process.env.ROUTING_PROFILE || 'driving') + '/' + origin.join(',') + ';' + places[mode].point.join(',') + '?overview=full&geometries=geojson&alternatives=true&radiuses=150;150';
  const response = await fetch(url, { signal: AbortSignal.timeout(12000) });
  if (!response.ok) throw new Error('تعذّر الاتصال بمحرّك الطرق.');
  const result = await response.json();
  if (!result.routes?.length) throw new Error('ما في مسار متاح بين النقطتين على الشبكة.');
  return result.routes.sort((a,b) => a.distance - b.distance).map((r) => ({
    km: r.distance / 1000, minutes: r.duration / 60, geometry: r.geometry
  }));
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
