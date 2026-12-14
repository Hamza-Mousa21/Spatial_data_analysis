import {readFileSync} from 'node:fs';
import { graph } from './road-graph.mjs';
const { nodes, edges } = graph;

// Road edges to avoid: streets narrower than 4 metres, and entries to traffic
// lights. They cost more, so a route uses them only when no other road exists.
const avoid = (() => {
  try { return JSON.parse(readFileSync(new URL('./data/avoid-roads.json', import.meta.url))); }
  catch { return { trafficLights: [], narrowEdges: [] }; }
})();
const narrowEdges = new Set(avoid.narrowEdges ?? []);
const trafficLights = new Set((avoid.trafficLights ?? []).map(String));
const NARROW_WEIGHT = 6;
const LIGHT_WEIGHT = 1000;

// Trucks use main streets. A minor road costs more per metre, so the route
// leaves it when a wider road gives a similar distance. The class comes from
// OpenStreetMap in data/corridor-graph.json; city edges have no class.
const CLASS_WEIGHT = {
  motorway: 1, trunk: 1, primary: 1,
  motorway_link: 1.1, trunk_link: 1.1, primary_link: 1.1,
  secondary: 1, secondary_link: 1.1,
  tertiary: 2, tertiary_link: 2.1,
  unclassified: 6,
  residential: 7,
  living_street: 8,
  service: 10,
  track: 20,
};
const classWeight = (cls) => CLASS_WEIGHT[cls] ?? 1;

function distances(source, destination) {
  const length = new Map([[source, 0]]);
  const cost = new Map([[source, 0]]);
  const previous = new Map();
  const pending = new Set([source]);
  while (pending.size) {
    let current;
    let currentCost = Infinity;
    for (const candidate of pending) {
      const value = cost.get(candidate);
      if (value < currentCost) { currentCost = value; current = candidate; }
    }
    if (current === destination) break;
    pending.delete(current);
    for (const [to, edgeLength, shape, cls] of edges[current] ?? []) {
      const weight = edgeLength * classWeight(cls) *
        (narrowEdges.has(current + '>' + to) ? NARROW_WEIGHT : 1) +
        (trafficLights.has(to) && to !== destination ? LIGHT_WEIGHT : 0);
      const nextCost = currentCost + weight;
      if (nextCost >= (cost.get(to) ?? Infinity)) continue;
      cost.set(to, nextCost);
      length.set(to, length.get(current) + edgeLength);
      previous.set(to, { from: current, shape });
      pending.add(to);
    }
  }
  return { length, cost, previous };
}

// Weighted cost from one node to every other node. Used to order stops.
export function roadDistances(from) {
  if (!Object.hasOwn(nodes, from)) throw new Error('الوقفة خارج شبكة طرق نابلس.');
  return distances(from).cost;
}

export function shortestRoad(from, to) {
  if (!Object.hasOwn(nodes, from) || !Object.hasOwn(nodes, to)) throw new Error('الوقفة خارج شبكة طرق نابلس.');
  if (from === to) return { km: 0, minutes: null, narrowStreets: 0, trafficLights: 0, geometry: { type: 'LineString', coordinates: [nodes[from], nodes[to]] } };
  const { length, previous } = distances(from, to);
  if (!previous.has(to)) throw new Error('ما في طريق متصل باتجاه السير بين الوقفتين على الشبكة الحالية.');
  const pieces = [];
  let narrowStreets = 0;
  let lights = 0;
  for (let at = to; at !== from;) {
    const edge = previous.get(at);
    pieces.push(edge.shape);
    if (narrowEdges.has(edge.from + '>' + at)) narrowStreets += 1;
    if (trafficLights.has(at)) lights += 1;
    at = edge.from;
  }
  return {
    km: length.get(to) / 1000,
    minutes: null,
    narrowStreets,
    trafficLights: lights,
    geometry: { type: 'LineString', coordinates: pieces.reverse().flatMap((piece, index) => index ? piece.slice(1) : piece) },
  };
}
