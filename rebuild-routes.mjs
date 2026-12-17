// Rebuild the collection tours with the same accurate stop ordering used for
// service areas: real road distances that avoid narrow streets and traffic
// lights, nearest neighbour, then single-stop moves (2-opt style). Every tour
// starts and ends at the depot, and the route data records driving time,
// collection time, narrow streets and traffic lights.
import {readFileSync, writeFileSync} from 'node:fs';
import {shortestRoad} from './local-routing.mjs';
import {orderStops} from './zones.mjs';

const read = name => JSON.parse(readFileSync(new URL('./data/' + name + '.json', import.meta.url)));
const save = (name, value) => writeFileSync(new URL('./data/' + name + '.json', import.meta.url), JSON.stringify(value));

const depot = String(read('depot').features[0].properties.node);
const oldStops = read('planned_stops').features;
if (!oldStops.length) throw new Error('No planned stops found.');

// Keep the same groups of stops per truck, so the number of trucks and the
// progression keys stay valid, then improve the order inside every tour.
const groups = new Map();
for (const feature of oldStops) {
  const p = feature.properties;
  const truck = Number(p.truck);
  if (!groups.has(truck)) groups.set(truck, []);
  groups.get(truck).push({
    id: String(p.node),
    bins: Number(p.bins ?? 1),
    kg: Number(p.kg ?? 0),
    geometry: feature.geometry,
  });
}

const SPEED_MIN_PER_KM = 3;
const MIN_PER_STOP = 1;
const MIN_PER_BIN = 2;
const UNLOAD_MIN = 10;
const CAPACITY_KG = 6000;
const CAPACITY_BINS = 32;

const routeFeatures = [];
const stopFeatures = [];
let totalKm = 0;
let totalNarrow = 0;
let totalLights = 0;
let totalGaps = 0;
const started = Date.now();

for (const truck of [...groups.keys()].sort((a, b) => a - b)) {
  const sites = groups.get(truck);
  const byNode = new Map(sites.map(site => [site.id, site]));
  const orderedIds = orderStops(sites.map(site => site.id));
  const chain = [depot, ...orderedIds, depot];
  const coordinates = [];
  let km = 0;
  let narrowStreets = 0;
  let trafficLights = 0;
  let gaps = 0;
  for (let index = 1; index < chain.length; index++) {
    let leg;
    try {
      leg = shortestRoad(chain[index - 1], chain[index]);
    } catch {
      leg = {
        km: 0,
        narrowStreets: 0,
        trafficLights: 0,
        geometry: { type: 'LineString', coordinates: [[]] },
      };
      gaps += 1;
    }
    km += leg.km;
    narrowStreets += leg.narrowStreets ?? 0;
    trafficLights += leg.trafficLights ?? 0;
    if (leg.geometry?.coordinates?.length) coordinates.push(leg.geometry.coordinates);
  }
  const routeId = {truck, wave: 1, trip: 1};
  let bins = 0;
  let kg = 0;
  orderedIds.forEach((node, index) => {
    const site = byNode.get(node);
    bins += site.bins;
    kg += site.kg;
    stopFeatures.push({
      type: 'Feature',
      geometry: site.geometry,
      properties: {...routeId, seq: index + 1, node: site.id, bins: site.bins, kg: site.kg},
    });
  });
  const stops = orderedIds.length;
  const driveMinutes = Math.ceil(km * SPEED_MIN_PER_KM);
  const collectionMinutes = stops * MIN_PER_STOP + bins * MIN_PER_BIN;
  const trips = Math.max(1, Math.ceil(kg / CAPACITY_KG));
  const minutes = Math.ceil(trips * (driveMinutes + UNLOAD_MIN) + collectionMinutes);
  routeFeatures.push({
    type: 'Feature',
    geometry: {type: 'MultiLineString', coordinates},
    properties: {
      ...routeId,
      km: Number(km.toFixed(3)),
      stops,
      bins,
      kg: Number(kg.toFixed(1)),
      driveMinutes,
      collectionMinutes,
      minutes,
      trips,
      narrowStreets,
      trafficLights,
      gaps,
      startNode: depot,
      endNode: depot,
      lastStopNode: orderedIds.at(-1) ?? depot,
      capacityKg: CAPACITY_KG,
      capacityBins: CAPACITY_BINS,
    },
  });
  totalKm += km;
  totalNarrow += narrowStreets;
  totalLights += trafficLights;
  totalGaps += gaps;
}

save('planned_routes', {type: 'FeatureCollection', features: routeFeatures});
save('planned_stops', {type: 'FeatureCollection', features: stopFeatures});
console.log(JSON.stringify({
  routes: routeFeatures.length,
  stops: stopFeatures.length,
  totalKm: Number(totalKm.toFixed(1)),
  narrowStreets: totalNarrow,
  trafficLights: totalLights,
  gaps: totalGaps,
  seconds: Math.round((Date.now() - started) / 1000),
}, null, 2));
