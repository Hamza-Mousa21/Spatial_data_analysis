"""Allocate each populated grid cell once to its nearest candidate on the road network."""
import heapq
import json
import math
from pathlib import Path

data = Path(__file__).parent / 'data'
def read(name):
    return json.loads((data / (name + '.json')).read_text())

graph = read('drive-graph')
budget = len(read('bin_sites')['features'])
neighbors = {node: [] for node in graph['nodes']}
for node, edges in graph['edges'].items():
    for other, length, _ in edges:
        neighbors[node].append((other, length))
        neighbors[other].append((node, length))
demand = []
for cell in read('pop_grid')['features']:
    pop = cell['properties']['pop']
    if pop <= 0:
        continue
    ring = cell['geometry']['coordinates'][0][:-1]
    x, y = (sum(p[i] for p in ring)/len(ring) for i in (0,1))
    def offset(node):
        lon, lat = graph['nodes'][node]
        return math.hypot((lon-x)*94200,(lat-y)*111100)
    node = min(graph['nodes'], key=offset)
    demand.append((node,offset(node),pop))

# Explore only the road segments within the walking allowance of each cell.
eligible = {}
for index,(start,access,pop) in enumerate(demand):
    queue = [(access,start)]
    visited = set()
    while queue:
        distance,node = heapq.heappop(queue)
        if distance > 150:
            break
        if node in visited:
            continue
        visited.add(node)
        eligible.setdefault(node,{})[index] = distance
        for other,length in neighbors[node]:
            if other not in visited:
                heapq.heappush(queue,(distance+length,other))

# Select road nodes by additional residents served, then assign each cell once.
uncovered = set(range(len(demand)))
chosen = []
coverage = []
total_population = sum(item[2] for item in demand)
covered_population = 0
for _ in range(budget):
    best = max(eligible,key=lambda node:sum(demand[i][2] for i in eligible[node] if i in uncovered))
    newly_served = uncovered.intersection(eligible[best])
    if not newly_served:
        break
    chosen.append((best,eligible.pop(best)))
    uncovered.difference_update(newly_served)
    gain = sum(demand[i][2] for i in newly_served)
    covered_population += gain
    coverage.append({
        'type':'Feature',
        'geometry':{'type':'Point','coordinates':graph['nodes'][best]},
        'properties':{'rank':len(chosen),'node':int(best),'gain':round(gain,1),
                      'cum_pct':round(100*covered_population/total_population,1)}
    })
assignments = {}
for site,group in chosen:
    for index,distance in group.items():
        assignments[index] = min((distance,site),assignments.get(index,(math.inf,'')))
totals = {}
for index,(_,site) in assignments.items():
    totals[site] = totals.get(site,0)+demand[index][2]
unserved = sum(demand[i][2] for i in uncovered)
features = []
for site,pop in totals.items():
    kg = pop*1.4*.947*1.15
    features.append({'type':'Feature','geometry':{'type':'Point','coordinates':graph['nodes'][site]},'properties':{'node':int(site),'pop':round(pop,1),'kg_day':round(kg,1),'bins':math.ceil(kg/184)}})
assert math.isclose(sum(totals.values())+unserved,sum(d[2] for d in demand))
(data / 'allocated_sites.json').write_text(json.dumps({'type':'FeatureCollection','features':features,'unserved':round(unserved),'served':round(sum(totals.values()))}))
print(len(features),round(sum(totals.values())),round(unserved))
(data / 'planned_coverage.json').write_text(json.dumps({'type':'FeatureCollection','features':coverage}))
