// One road graph for the whole app: the Nablus city network plus the real
// roads to the two disposal places.
//
// data/drive-graph.json holds the city roads. data/corridor-graph.json holds the
// roads that reach Al-Sairafi transfer station and Zahrat al-Finjan landfill;
// tools/build-corridor-graph.mjs builds it from OpenStreetMap. The two graphs
// use OpenStreetMap node ids, so they join at the city edge.
import { readFileSync } from 'node:fs';

function load(name) {
  try {
    return JSON.parse(readFileSync(new URL('./data/' + name + '.json', import.meta.url), 'utf8'));
  } catch {
    return null;
  }
}

const city = load('drive-graph');
const extra = load('corridor-graph');

const edges = { ...city.edges };
for (const [from, list] of Object.entries(extra?.edges ?? {})) {
  edges[from] = [...(edges[from] ?? []), ...list];
}

export const graph = { nodes: { ...city.nodes, ...(extra?.nodes ?? {}) }, edges };

// Null when data/corridor-graph.json is missing. Disposal routes then stop at
// the last city road node.
export const corridorInfo = extra
  ? { source: extra.source, source_url: extra.source_url, retrieved: extra.retrieved, ways: extra.ways }
  : null;
