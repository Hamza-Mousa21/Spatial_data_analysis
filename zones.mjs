// Service areas: divide the containers of Nablus into areas, so trucks are
// assigned to an area and not to single containers.
import { loadLayer } from './plan-data.mjs';
import { shortestRoad } from './local-routing.mjs';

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
export const containers = [...byNode.values()];
const totalBins = containers.reduce((sum, item) => sum + item.bins, 0);
const totalKg = containers.reduce((sum, item) => sum + item.kg, 0);
const kgPerBin = totalKg / totalBins;

// Duration and capacity model of the project.
export const model = {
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

// Plain convex hull (monotone chain) on projected metres.
function hull(lonlats) {
  const lat0 = lonlats[0][1];
  const scale = metre(lat0);
  const flat = lonlats.map(([lon, lat]) => [lon * scale, lat * 111320]);
  const sorted = [...flat].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [];
  for (const p of sorted) {
    while (lower.length >= 2 && cross(lower.at(-2), lower.at(-1), p) <= 0) lower.pop();
    lower.push(p);
  }
  const upper = [];
  for (const p of [...sorted].reverse()) {
    while (upper.length >= 2 && cross(upper.at(-2), upper.at(-1), p) <= 0) upper.pop();
    upper.push(p);
  }
  return { ring: lower.slice(0, -1).concat(upper.slice(0, -1)), scale };
}

// Grow the hull outward by about 120 m to show the area buffer on the map.
function buffer(lonlats, metres = 120) {
  if (lonlats.length < 3) {
    const [lon, lat] = lonlats[0];
    const dLat = metres / 111320;
    const dLon = metres / metre(lat);
    const box = [[lon - dLon, lat - dLat], [lon + dLon, lat - dLat], [lon + dLon, lat + dLat], [lon - dLon, lat + dLat]];
    return [...box, box[0]];
  }
  const { ring, scale } = hull(lonlats);
  const out = ring.map((vertex, index) => {
    const previous = ring[(index - 1 + ring.length) % ring.length];
    const next = ring[(index + 1) % ring.length];
    const before = [vertex[0] - previous[0], vertex[1] - previous[1]];
    const after = [next[0] - vertex[0], next[1] - vertex[1]];
    const n1 = Math.hypot(...before) || 1;
    const n2 = Math.hypot(...after) || 1;
    // Outward normal of the ring side.
    const nx = -(before[1] / n1 + after[1] / n2);
    const ny = before[0] / n1 + after[0] / n2;
    const length = Math.hypot(nx, ny) || 1;
    return [vertex[0] + (nx / length) * metres, vertex[1] + (ny / length) * metres];
  });
  const coordinates = out.map(([x, y]) => [Number((x / scale).toFixed(6)), Number((y / 111320).toFixed(6))]);
  return [...coordinates, coordinates[0]];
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
  const areas = cluster(points, count).map((group, index) => {
    const lonlats = group.map((item) => item.lonlat);
    return {
      id: index + 1,
      name: areaName(index + 1, lonlats),
      nodes: group.map((item) => item.node),
      polygon: { type: 'Feature', properties: { area: index + 1 }, geometry: { type: 'Polygon', coordinates: [buffer(lonlats)] } },
      ...areaNumbers(group, options),
    };
  });
  const totalMinutes = areas.reduce((sum, area) => sum + area.minutes, 0);
  cache = { areas, shiftMinutes };
  return {
    areas,
    shiftMinutes,
    totalMinutes,
    totalContainers: totalBins,
    totalKg: Number(totalKg.toFixed(1)),
    trucksPerShift: Math.ceil(totalMinutes / shiftMinutes),
    trucksIfEachAreaHasItsOwnTruck: areas.reduce((sum, area) => sum + area.trucksAlone, 0),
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
  const list = (cache ?? serviceAreas()).areas;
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

// Ordered collection route of one area: depot, the area stops, depot.
export function areaRoute(value, options = {}) {
  const area = findArea(value);
  const { capacityKg, shiftMinutes, unloadMinutes } = limits(options);
  const remaining = [...area.nodes];
  const path = [];
  let current = depotNode;
  while (remaining.length) {
    let best = 0;
    let bestScore = Infinity;
    remaining.forEach((node, index) => {
      const score = distance(point(current), point(node));
      if (score < bestScore) { bestScore = score; best = index; }
    });
    current = remaining.splice(best, 1)[0];
    path.push(current);
  }
  const chain = [depotNode, ...path, depotNode];
  const pieces = [];
  let km = 0;
  let gaps = 0;
  for (let index = 1; index < chain.length; index++) {
    const segment = roadSegment(chain[index - 1], chain[index]);
    km += segment.km;
    pieces.push(segment.geometry.coordinates);
    if (segment.gap) gaps += 1;
  }
  const trips = Math.max(1, Math.ceil(area.kg / capacityKg));
  const driveMinutes = km * model.minutesPerKm;
  const collectionMinutes = area.stops * model.minutesPerStop + area.containers * model.minutesPerBin;
  const minutes = Math.ceil(trips * (driveMinutes + unloadMinutes) + collectionMinutes);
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
    trucksIfEachAreaHasItsOwnTruck: result.trucksIfEachAreaHasItsOwnTruck,
    trucksPerDayWithOneShift: result.trucksPerShift,
    trucksWhenEachTruckDoesAllShifts: Math.ceil(result.totalMinutes / (result.shiftMinutes * shiftsPerDay)),
    totalContainers: result.totalContainers,
    totalKg: result.totalKg,
    areaList: result.areas.map(({ id, name, containers, kg, minutes, trucksAlone, tripsPerDay }) => ({ id, name, containers, kg, minutes, trucksAlone, tripsPerDay })),
  };
}
