// Service areas: divide the containers of Nablus into areas, so trucks are
// assigned to an area and not to single containers.
import { loadLayer } from './plan-data.mjs';
import { roadDistances, shortestRoad } from './local-routing.mjs';
import { readFileSync } from 'node:fs';
let _streets = null;
function streets() {
  if (!_streets) _streets = JSON.parse(readFileSync('data/streets.json', 'utf8')).streets;
  return _streets;
}

const graph = loadLayer('drive-graph');
const depotNode = String(loadLayer('depot').features[0].properties.node);
const point = (node) => graph.nodes[String(node)];

// Container-level rows of the plan: one row per container, with its road node.
const rows = loadLayer('route_stops').features.map(({ properties }) => properties);
const byNode = new Map();
for (const row of rows) {
  const node = String(row.node);
  if (!point(node)) continue;
  const item = byNode.get(node) ?? { node, bins: 0, kg: 0, min: Infinity };
  item.bins += row.bins ?? 1;
  item.kg += row.kg ?? 0;
  item.min = Math.min(item.min, row.min_from_start ?? Infinity);
  byNode.set(node, item);
}
const containers = [...byNode.values()];
const totalBins = containers.reduce((sum, item) => sum + item.bins, 0);
const totalKg = containers.reduce((sum, item) => sum + item.kg, 0);
const kgPerBin = totalKg / totalBins;

// Duration and capacity model of the project.
const model = {
  speedKmh: 20,
  minutesPerKm: 3,
  minutesPerStop: 1,
  minutesPerBin: 2,
  unloadMinutes: 10,
  shiftMinutes: 480,
  capacityKg: 6000,
};
const limits = (options = {}) => ({
  shiftMinutes: Number(options.shiftMinutes) || model.shiftMinutes,
  capacityKg: Number(options.capacityKg) || model.capacityKg,
  unloadMinutes: options.unloadMinutes === undefined ? model.unloadMinutes : Number(options.unloadMinutes),
});

const metre = (lat) => 111320 * Math.cos(lat * Math.PI / 180);
const distance = (a, b) => Math.hypot((b[0] - a[0]) * metre(b[1]), (b[1] - a[1]) * 111320);

// Deterministic k-means: farthest-point seeding, then Lloyd iterations.
function cluster(points, k) {
  const centres = [points.reduce((best, item) => (item.bins > best.bins ? item : best), points[0]).lonlat];
  while (centres.length < k) {
    let best = null;
    let bestScore = -1;
    for (const item of points) {
      const near = Math.min(...centres.map((centre) => distance(centre, item.lonlat)));
      if (near > bestScore) { bestScore = near; best = item.lonlat; }
    }
    if (!best) break;
    centres.push(best);
  }
  let groups = [];
  for (let step = 0; step < 20; step++) {
    groups = centres.map(() => []);
    for (const item of points) {
      let index = 0;
      let score = Infinity;
      centres.forEach((centre, at) => {
        const value = distance(centre, item.lonlat);
        if (value < score) { score = value; index = at; }
      });
      groups[index].push(item);
    }
    let moved = false;
    groups.forEach((group, index) => {
      if (!group.length) return;
      const weight = group.reduce((sum, item) => sum + item.bins, 0);
      const lon = group.reduce((sum, item) => sum + item.lonlat[0] * item.bins, 0) / weight;
      const lat = group.reduce((sum, item) => sum + item.lonlat[1] * item.bins, 0) / weight;
      if (distance([lon, lat], centres[index]) > 1) moved = true;
      centres[index] = [lon, lat];
    });
    if (!moved) break;
  }
  return groups.filter((group) => group.length);
}

const points = containers.map((item) => ({ ...item, lonlat: point(item.node) }));

function areaNumbers(group, options) {
  const { shiftMinutes, capacityKg, unloadMinutes } = limits(options);
  const bins = group.reduce((sum, item) => sum + item.bins, 0);
  const kg = group.reduce((sum, item) => sum + item.kg, 0);
  const stops = group.length;
  const trips = Math.max(1, Math.ceil(kg / capacityKg));
  const driveOneWay = group.reduce((sum, item) => sum + (Number.isFinite(item.min) ? item.min : 20), 0) / group.length;
  const driveRoundTrip = 2 * driveOneWay;
  const minutes = Math.ceil(trips * (driveRoundTrip + unloadMinutes) + stops * model.minutesPerStop + bins * model.minutesPerBin);
  return {
    containers: bins,
    kg: Number(kg.toFixed(1)),
    stops,
    tripsPerDay: trips,
    driveRoundTripMinutes: Number(driveRoundTrip.toFixed(1)),
    minutes,
    trucksAlone: Math.max(1, Math.ceil(minutes / shiftMinutes)),
    capacityKg,
    capacityBins: Math.floor(capacityKg / kgPerBin),
  };
}

// Nablus boundary. The service areas tile all of it, so the map has no gaps.
const boundaryGeometry = loadLayer('boundary').features[0].geometry;
const boundaryRings = boundaryGeometry.type === 'Polygon' ? boundaryGeometry.coordinates : boundaryGeometry.coordinates.flat();

function insideBoundary(lon, lat) {
  let inside = false;
  for (const ring of boundaryRings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}

// Grid of cells that covers the boundary. Each cell belongs to one area.
const grid = (() => {
  const xs = boundaryRings.flat().map((p) => p[0]);
  const ys = boundaryRings.flat().map((p) => p[1]);
  const lonMin = Math.min(...xs);
  const lonMax = Math.max(...xs);
  const latMin = Math.min(...ys);
  const latMax = Math.max(...ys);
  const step = 0.0006;
  const cols = Math.ceil((lonMax - lonMin) / step);
  const rows = Math.ceil((latMax - latMin) / step);
  const cells = [];
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const lon = lonMin + (col + 0.5) * step;
      const lat = latMax - (row + 0.5) * step;
      if (lat < latMin || !insideBoundary(lon, lat)) continue;
      cells.push({ col, row, lon, lat });
    }
  }
  return { cells, step, lonMin, latMax };
})();

// Follow the border between cells of one area and return closed rings.
function traceRings(cells) {
  const inside = new Set(cells.map(({ col, row }) => col + ',' + row));
  const outgoing = new Map();
  const add = (from, to) => {
    if (!outgoing.has(from)) outgoing.set(from, []);
    outgoing.get(from).push(to);
  };
  for (const { col, row } of cells) {
    const a = col + ',' + row;
    if (!inside.has(col + ',' + (row - 1))) add(a, col + 1 + ',' + row);
    if (!inside.has(col + 1 + ',' + row)) add(col + 1 + ',' + row, col + 1 + ',' + (row + 1));
    if (!inside.has(col + ',' + (row + 1))) add(col + 1 + ',' + (row + 1), col + ',' + (row + 1));
    if (!inside.has(col - 1 + ',' + row)) add(col + ',' + (row + 1), a);
  }
  const rings = [];
  for (const start of [...outgoing.keys()]) {
    while (outgoing.get(start)?.length) {
      const ring = [];
      let point = start;
      for (let guard = 0; guard < 100000; guard++) {
        const list = outgoing.get(point);
        if (!list?.length) break;
        const next = list.pop();
        if (!list.length) outgoing.delete(point);
        ring.push(point);
        point = next;
        if (point === start) break;
      }
      if (ring.length > 3) rings.push(ring);
    }
  }
  return rings;
}

// Douglas-Peucker on projected metres, so the outline stays light on the map.
function simplify(points, tolerance = 40) {
  if (points.length < 4) return points;
  const scale = metre(points[0][1]);
  const flat = points.map(([lon, lat]) => [lon * scale, lat * 111320]);
  const keep = new Set([0, points.length - 1]);
  const stack = [[0, points.length - 1]];
  while (stack.length) {
    const [first, last] = stack.pop();
    const [ax, ay] = flat[first];
    const [bx, by] = flat[last];
    const dx = bx - ax;
    const dy = by - ay;
    const length = Math.hypot(dx, dy) || 1;
    let best = -1;
    let farthest = tolerance;
    for (let index = first + 1; index < last; index++) {
      const [px, py] = flat[index];
      const value = Math.abs(dy * px - dx * py + bx * ay - by * ax) / length;
      if (value > farthest) { farthest = value; best = index; }
    }
    if (best !== -1) {
      keep.add(best);
      stack.push([first, best], [best, last]);
    }
  }
  return [...keep].sort((a, b) => a - b).map((index) => points[index]);
}

const corner = (key) => {
  const [col, row] = key.split(',').map(Number);
  return [grid.lonMin + col * grid.step, grid.latMax - row * grid.step];
};

function territory(cells) {
  if (!cells.length) return { type: 'MultiPolygon', coordinates: [] };
  const rings = traceRings(cells)
    .map((ring) => simplify(ring.map(corner)))
    .filter((ring) => ring.length >= 3)
    .map((ring) => [...ring, ring[0]]);
  return { type: 'MultiPolygon', coordinates: rings.map((ring) => [ring]) };
}

const center = [35.254, 32.221];
function areaName(index, lonlats) {
  const lon = lonlats.reduce((sum, p) => sum + p[0], 0) / lonlats.length;
  const lat = lonlats.reduce((sum, p) => sum + p[1], 0) / lonlats.length;
  const dx = (lon - center[0]) * metre(lat);
  const dy = (lat - center[1]) * 111320;
  const angle = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360;
  const compass = ['الشرق', 'الشمال الشرقي', 'الشمال', 'الشمال الغربي', 'الغرب', 'الجنوب الغربي', 'الجنوب', 'الجنوب الشرقي'];
  const part = compass[Math.round(angle / 45) % 8];
  const radius = Math.max(500, Math.round(Math.hypot(dx, dy) / 500) * 500);
  return `منطقة ${index} — ${part} (${radius} م)`;
}

let cache = null;
export function serviceAreas(options = {}) {
  const { shiftMinutes } = limits(options);
  const wanted = Number(options.areas);
  const lowerBound = Math.ceil((totalBins * model.minutesPerBin + containers.length) / shiftMinutes);
  const count = Number.isInteger(wanted) && wanted > 0
    ? Math.min(60, wanted)
    : Math.max(4, Math.min(40, Math.round(lowerBound * 1.1)));
  const groups = cluster(points, count);
  const centroids = groups.map((group) => {
    const weight = group.reduce((sum, item) => sum + item.bins, 0);
    return [
      group.reduce((sum, item) => sum + item.lonlat[0] * item.bins, 0) / weight,
      group.reduce((sum, item) => sum + item.lonlat[1] * item.bins, 0) / weight,
    ];
  });
  // Every grid cell of the city goes to the nearest area centre, so the areas
  // tile the whole boundary.
  const cellsByArea = groups.map(() => []);
  for (const cell of grid.cells) {
    let best = 0;
    let bestScore = Infinity;
    centroids.forEach((centre, index) => {
      const value = distance(centre, [cell.lon, cell.lat]);
      if (value < bestScore) { bestScore = value; best = index; }
    });
    cellsByArea[best].push(cell);
  }
  const areas = groups.map((group, index) => {
    const lonlats = group.map((item) => item.lonlat);
    return {
      id: index + 1,
      name: areaName(index + 1, lonlats),
      nodes: group.map((item) => item.node),
      nearestNode: nearestGraphNode(centroids[index][0], centroids[index][1]).id,
      polygon: { type: 'Feature', properties: { area: index + 1 }, geometry: territory(cellsByArea[index]) },
      ...areaNumbers(group, options),
    };
  });
  const totalMinutes = areas.reduce((sum, area) => sum + area.minutes, 0);
  cache = areas;
  return {
    areas,
    shiftMinutes,
    totalMinutes,
    totalContainers: totalBins,
    totalKg: Number(totalKg.toFixed(1)),
    trucksPerShift: Math.ceil(totalMinutes / shiftMinutes),
  };
}

export function areaSummary(options = {}) {
  const result = serviceAreas(options);
  const { areas: list, ...rest } = result;
  return {
    ...rest,
    areas: list.map(({ nodes, ...area }) => area),
  };
}

export function findArea(value) {
  const list = cache ?? serviceAreas().areas;
  const text = String(value ?? '').trim();
  const number = Number(text.replace(/[^\d]/g, ''));
  const found = list.find((area) => area.id === Number(text)) ||
    (Number.isInteger(number) && number > 0 ? list.find((area) => area.id === number) : undefined) ||
    list.find((area) => area.name === text) ||
    (text ? list.find((area) => area.name.includes(text)) : undefined);
  if (!found) throw new Error('المنطقة غير معروفة. اختار رقم منطقة من قائمة المناطق.');
  return found;
}

const segmentCache = new Map();
function roadSegment(from, to) {
  const key = from + '>' + to;
  if (!segmentCache.has(key)) {
    try { segmentCache.set(key, { ...shortestRoad(from, to), gap: false }); }
    catch {
      segmentCache.set(key, {
        km: distance(point(from), point(to)) / 1000,
        geometry: { type: 'LineString', coordinates: [point(from), point(to)] },
        gap: true,
      });
    }
  }
  return segmentCache.get(key);
}

// Stop order of one area, from real road distances. The depot and every stop
// give one weighted distance table. Nearest neighbour makes a first tour, then
// single stops move to a shorter place while the tour keeps shrinking.
function orderStops(stops) {
  const sources = [depotNode, ...stops];
  const matrix = sources.map((node) => {
    try { return roadDistances(node); } catch { return new Map(); }
  });
  const cost = (list) => list.slice(1).reduce((sum, node, index) => sum + (matrix[list[index]].get(sources[node]) ?? Infinity), 0);
  const left = stops.map((_, index) => index + 1);
  const order = [];
  let current = 0;
  while (left.length) {
    let bestAt = 0;
    let best = Infinity;
    left.forEach((candidate, position) => {
      const value = matrix[current].get(sources[candidate]) ?? Infinity;
      if (value < best) { best = value; bestAt = position; }
    });
    current = left.splice(bestAt, 1)[0];
    order.push(current);
  }
  const tour = [0, ...order, 0];
  let bestCost = cost(tour);
  for (let pass = 0; pass < 2; pass += 1) {
    let improved = false;
    for (let from = 1; from < tour.length - 1; from += 1) {
      for (let to = 1; to < tour.length - 1; to += 1) {
        if (from === to) continue;
        const candidate = [...tour];
        const [item] = candidate.splice(from, 1);
        candidate.splice(to, 0, item);
        const value = cost(candidate);
        if (value < bestCost - 1) {
          tour.splice(0, tour.length, ...candidate);
          bestCost = value;
          improved = true;
        }
      }
    }
    if (!improved) break;
  }
  return tour.slice(1, -1).map((index) => sources[index]);
}

const routeCache = new Map();

export function shortestPathBetweenNodes(from, to) {
  const route = shortestRoad(String(from), String(to));
  return {
    km: route.km,
    minutes: Math.ceil(route.km * model.minutesPerKm),
    narrowStreets: route.narrowStreets ?? 0,
    trafficLights: route.trafficLights ?? 0,
    geometry: route.geometry,
  };
}

export function nearestGraphNode(lon, lat) {
  let best = null;
  let bestDistance = Infinity;
  for (const [id, at] of Object.entries(graph.nodes)) {
    const value = Math.hypot((at[0] - lon) * 111320 * Math.cos(lat * Math.PI / 180), (at[1] - lat) * 111320);
    if (value < bestDistance) { bestDistance = value; best = id; }
  }
  return { id: best, metres: Math.round(bestDistance) };
}

export function shortestPathBetweenPoints(startLon, startLat, endLon, endLat) {
  const start = nearestGraphNode(startLon, startLat);
  const end = nearestGraphNode(endLon, endLat);
  const route = shortestRoad(start.id, end.id);
  return {
    startNode: start.id,
    endNode: end.id,
    startMetres: start.metres,
    endMetres: end.metres,
    km: route.km,
    minutes: Math.ceil(route.km * model.minutesPerKm),
    narrowStreets: route.narrowStreets ?? 0,
    trafficLights: route.trafficLights ?? 0,
    geometry: route.geometry,
  };
}

export function shortestPathFromStreetToArea(streetName, areaValue) {
  const area = findArea(areaValue);
  const needle = String(streetName || '').trim().toLowerCase();
  const matches = streets().filter(street => street.name.toLowerCase().includes(needle));
  if (!matches.length) throw new Error('لم أجد شارعًا بهذا الاسم.');
  const candidates = new Set();
  for (const street of matches) for (const id of street.nodes) candidates.add(id);
  const ring = area.polygon.geometry.coordinates[0][0];
  const centre = [ring.reduce((sum, point) => sum + point[0], 0) / ring.length, ring.reduce((sum, point) => sum + point[1], 0) / ring.length];
  const areaNode = nearestGraphNode(centre[0], centre[1]).id;
  let bestNode = null;
  let bestDistance = Infinity;
  for (const id of candidates) {
    const at = graph.nodes[id];
    const value = Math.hypot((at[0] - centre[0]) * 111320 * Math.cos(centre[1] * Math.PI / 180), (at[1] - centre[1]) * 111320);
    if (value < bestDistance) { bestDistance = value; bestNode = id; }
  }
  const route = shortestRoad(bestNode, areaNode);
  return {
    street: matches[0].name,
    matchedStreets: matches.map(street => street.name),
    area: area.id,
    name: area.name,
    startNode: bestNode,
    endNode: areaNode,
    km: route.km,
    minutes: Math.ceil(route.km * model.minutesPerKm),
    narrowStreets: route.narrowStreets ?? 0,
    trafficLights: route.trafficLights ?? 0,
    geometry: route.geometry,
  };
}

// Collection route of one area: depot, the area stops, depot.
export function areaRoute(value, options = {}) {
  const area = findArea(value);
  const { capacityKg, shiftMinutes, unloadMinutes } = limits(options);
  const chain = [depotNode, ...orderStops(area.nodes), depotNode];
  const pieces = [];
  let km = 0;
  let gaps = 0;
  let narrowStreets = 0;
  let trafficLights = 0;
  for (let index = 1; index < chain.length; index++) {
    const segment = roadSegment(chain[index - 1], chain[index]);
    km += segment.km;
    pieces.push(segment.geometry.coordinates);
    if (segment.gap) gaps += 1;
    narrowStreets += segment.narrowStreets ?? 0;
    trafficLights += segment.trafficLights ?? 0;
  }
  const trips = Math.max(1, Math.ceil(area.kg / capacityKg));
  const driveMinutes = km * model.minutesPerKm;
  const collectionMinutes = area.stops * model.minutesPerStop + area.containers * model.minutesPerBin;
  const minutes = Math.ceil(trips * (driveMinutes + unloadMinutes) + collectionMinutes);
  routeCache.set(area.id, { lastNode: chain[chain.length - 2] });
  return {
    area: area.id,
    name: area.name,
    km: Number(km.toFixed(2)),
    driveMinutes: Math.ceil(driveMinutes),
    collectionMinutes,
    minutes,
    tripsPerDay: trips,
    trucksAlone: Math.max(1, Math.ceil(minutes / shiftMinutes)),
    containers: area.containers,
    kg: area.kg,
    stops: area.stops,
    capacityKg,
    capacityBins: Math.floor(capacityKg / kgPerBin),
    shiftMinutes,
    geometry: { type: 'MultiLineString', coordinates: pieces },
    polygon: area.polygon,
    gaps,
    narrowStreets,
    trafficLights,
    firstNode: chain[0],
    lastNode: chain[chain.length - 2],
  };
}

const nearestNode = (point) => {
  let best = null;
  let bestDistance = Infinity;
  for (const [id, at] of Object.entries(graph.nodes)) {
    const value = distance(at, point);
    if (value < bestDistance) { bestDistance = value; best = id; }
  }
  return { id: best, metres: bestDistance };
};

// Road from the last stop of an area to a disposal place. The project network
// stops before the place, so the last part is a straight line.
export function areaDisposal(value, destination) {
  if (!destination?.point) throw new Error('حدد وجهة التفريغ.');
  const area = findArea(value);
  const cached = routeCache.get(area.id);
  const lastNode = cached?.lastNode ?? [...orderStops(area.nodes)].pop();
  const target = nearestNode(destination.point);
  const pieces = [];
  let km = 0;
  let narrowStreets = 0;
  let trafficLights = 0;
  try {
    const segment = shortestRoad(lastNode, target.id);
    km += segment.km;
    narrowStreets += segment.narrowStreets ?? 0;
    trafficLights += segment.trafficLights ?? 0;
    pieces.push(segment.geometry.coordinates);
  } catch { /* no road to the last network node */ }
  const straightKm = distance(point(target.id), destination.point) / 1000;
  pieces.push([point(target.id), destination.point]);
  km += straightKm;
  return {
    area: area.id,
    name: area.name,
    destination: destination.name,
    km: Number(km.toFixed(2)),
    straightKm: Number(straightKm.toFixed(2)),
    minutes: Math.ceil(km * model.minutesPerKm),
    narrowStreets,
    trafficLights,
    geometry: { type: 'MultiLineString', coordinates: pieces },
  };
}

export function fleetRequirement(options = {}) {
  const result = serviceAreas(options);
  const shiftsPerDay = Math.max(1, Number(options.shiftsPerDay) || 1);
  return {
    areas: result.areas.length,
    totalMinutes: result.totalMinutes,
    shiftMinutes: result.shiftMinutes,
    shiftsPerDay,
    trucksPerShift: result.trucksPerShift,
    trucksWhenEachTruckDoesAllShifts: Math.ceil(result.totalMinutes / (result.shiftMinutes * shiftsPerDay)),
    totalContainers: result.totalContainers,
    totalKg: result.totalKg,
    areaList: result.areas.map(({ nodes, ...area }) => area),
  };
}
