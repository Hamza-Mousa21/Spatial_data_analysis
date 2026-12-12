import {readFileSync, writeFileSync} from 'node:fs';
import {shortestRoad, roadDistances} from './local-routing.mjs';

const read = name => JSON.parse(readFileSync(new URL('./data/'+name+'.json',import.meta.url)));
const save = (name, value) => writeFileSync(new URL('./data/'+name+'.json',import.meta.url),JSON.stringify(value)+'\n');
const depot = String(read('depot').features[0].properties.node);
const sites = read('allocated_sites').features.map(({properties,geometry}) => ({
  id:String(properties.node), bins:properties.bins, kg:Math.round(properties.kg_day*10), geometry,
}));
if(new Set(sites.map(site=>site.id)).size!==sites.length)throw new Error('Duplicate sites');
const costs = new Map([depot,...sites.map(site=>site.id)].map(id=>[id,roadDistances(id)]));
const distance = (a,b) => costs.get(a).get(b) ?? Infinity;
const unassigned = sites.filter(site=>!Number.isFinite(distance(depot,site.id)) || site.bins>32 || site.kg>60000);
const groups = sites.filter(site=>!unassigned.includes(site)).map(site=>({stops:[site],bins:site.bins,kg:site.kg}));

// Merge the two open routes that give the greatest reduction in driving distance.
while(true){
  let best;
  for(const [first,a] of groups.entries()){
    for(const [second,b] of groups.entries()){
      if(first===second || a.bins+b.bins>32 || a.kg+b.kg>60000)continue;
      const start=b.stops[0].id;
      const savings=distance(depot,start)-distance(a.stops.at(-1).id,start);
      if(savings>0 && (!best || savings>best.savings))best={first,second,savings};
    }
  }
  if(!best)break;
  const a=groups[best.first], b=groups[best.second];
  groups[best.first]={stops:[...a.stops,...b.stops],bins:a.bins+b.bins,kg:a.kg+b.kg};
  groups.splice(best.second,1);
}

const routeFeatures=[], stopFeatures=[];
for(const [index,group] of groups.entries()){
  const routeId={truck:index+1,wave:1,trip:1};
  const coordinates=[];
  let current=depot, km=0;
  for(const [position,site] of group.stops.entries()){
    const leg=shortestRoad(current,site.id);
    coordinates.push(leg.geometry.coordinates);
    km+=leg.km;
    stopFeatures.push({type:'Feature',geometry:site.geometry,properties:{...routeId,seq:position+1,node:site.id,bins:site.bins,kg:site.kg/10}});
    current=site.id;
  }
  routeFeatures.push({type:'Feature',geometry:{type:'MultiLineString',coordinates},properties:{...routeId,km:Number(km.toFixed(3)),stops:group.stops.length,bins:group.bins,kg:group.kg/10}});
}
save('planned_routes',{type:'FeatureCollection',features:routeFeatures,unassigned:unassigned.map(site=>site.id)});
save('planned_stops',{type:'FeatureCollection',features:stopFeatures});
console.log({routes:groups.length,stops:stopFeatures.length,unassigned:unassigned.length});
