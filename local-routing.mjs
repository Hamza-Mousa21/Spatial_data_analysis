import {readFileSync} from 'node:fs';
const { nodes, edges } = JSON.parse(readFileSync(new URL('./data/drive-graph.json',import.meta.url)));
function distances(source, destination) {
  const shortest = new Map([[source, 0]]);
  const previous = new Map();
  const pending = new Set([source]);
  while (pending.size) {
    let current;
    for (const candidate of pending) {
      if (current === undefined || shortest.get(candidate) < shortest.get(current)) current = candidate;
    }
    if (current === destination) return {shortest, previous};
    pending.delete(current);
    for (const [to, length, shape] of edges[current] ?? []) {
      const distance = shortest.get(current) + length;
      if (distance >= (shortest.get(to) ?? Infinity)) continue;
      shortest.set(to, distance);
      previous.set(to, {from: current, shape});
      pending.add(to);
    }
  }
  return {shortest, previous};
}
export function roadDistances(from) {
  if (!Object.hasOwn(nodes, from)) throw new Error('الوقفة خارج شبكة طرق نابلس.');
  return distances(from).shortest;
}
export function shortestRoad(from, to) {
  if (!Object.hasOwn(nodes, from) || !Object.hasOwn(nodes, to)) throw new Error('الوقفة خارج شبكة طرق نابلس.');
  if (from === to) return {km:0,minutes:0,geometry:{type:'LineString',coordinates:[nodes[from],nodes[to]]}};
  const {shortest, previous} = distances(from,to);
  if (!previous.has(to)) throw new Error('ما في طريق متصل باتجاه السير بين الوقفتين على الشبكة الحالية.');
  const pieces = [];
  for (let at=to; at!==from;) {
    const edge = previous.get(at);
    pieces.push(edge.shape);
    at=edge.from;
  }
  return {
    km:shortest.get(to)/1000,
    minutes:null,
    geometry:{type:'LineString',coordinates:pieces.reverse().flatMap((piece,index)=>index ? piece.slice(1) : piece)},
  };
}
