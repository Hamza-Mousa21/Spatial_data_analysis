import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// Layer descriptions taken from the project catalogue in ai_assistant/layer_catalogue.py.
export const LAYER_DESCRIPTIONS = {
  allocated_sites: 'Final allocated container sites used by the current plan.',
  bin_sites: 'Selected container sites.',
  boundary: 'Nablus study area boundary.',
  buildings: 'Building footprints.',
  buildings_full: 'Complete building footprints dataset.',
  buildings_pop: 'Buildings with estimated population and waste data.',
  collection_routes: 'Truck collection routes and trip information.',
  containers: 'Container locations and estimated waste information.',
  depot: 'Main truck depot.',
  osm_levels: 'Building height and floor information.',
  planned_coverage: 'Cumulative coverage results of the current plan at 150 metres.',
  planned_routes: 'Planned collection trips of the current plan.',
  planned_stops: 'Planned collection stops of the current plan, with sequence.',
  pop_grid: 'Population grid cells.',
  proposed_bins: 'Proposed container locations.',
  roads: 'Road network of the study area.',
  route_stops: 'Truck route stops and their sequence.',
  sairafi_station: 'Al-Sairafi waste transfer station.',
  structural_plan: 'Approved Nablus structural plan (المخطط الهيكلي) land use zones, from the MoLG GeoMOLG portal.',
};

const DATA_DIRECTORY = new URL('./data/', import.meta.url);
const IGNORED_FILES = new Set(['drive-graph.json']);

export function layerCatalogue() {
  return readdirSync(fileURLToPath(DATA_DIRECTORY))
    .filter((file) => file.endsWith('.json') && !IGNORED_FILES.has(file))
    .sort()
    .map((file) => {
      const name = file.slice(0, -'.json'.length);
      const features = JSON.parse(readFileSync(new URL('./data/' + file, import.meta.url))).features ?? [];
      return {
        name,
        description: LAYER_DESCRIPTIONS[name] ?? 'Project GIS layer.',
        features: features.length,
        fields: features.length ? Object.keys(features[0].properties ?? {}) : [],
      };
    });
}
