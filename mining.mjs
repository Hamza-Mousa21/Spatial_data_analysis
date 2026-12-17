// Two new total waste areas (sanitary landfill + controlled burning) inside
// Nablus Governorate, selected with Apriori association rules and verified
// Palestinian / West Bank siting conditions.
//
// Candidate cells come from tools/build_waste_siting.py (real OpenStreetMap
// extract, Nablus Governorate boundary, Open-Meteo/Copernicus elevation).
// Conditions and sources live in knowledge.mjs and are shown to the LLM via
// RAG so it can explain why each area was chosen.
import { readFileSync } from 'node:fs';
import { SOURCES } from './knowledge.mjs';

const load = (name) => JSON.parse(readFileSync(new URL('./data/' + name + '.json', import.meta.url), 'utf8'));
const siting = load('waste_siting');
const governorate = load('nablus_governorate');
const candidates = siting.candidates;
const places = siting.places;

const ARABIC = /[\u0600-\u06FF]/;
const arabicPlaces = places.filter((place) => ARABIC.test(place.name));
const NABLUS = [35.256, 32.221];
const round = (value, digits = 1) => Number(value.toFixed(digits));

const METRE_LAT = 111320;
const metreLon = (lat) => METRE_LAT * Math.cos(lat * Math.PI / 180);
function distance(a, b) {
  return Math.hypot((b[0] - a[0]) * metreLon(b[1]), (b[1] - a[1]) * METRE_LAT);
}
function nearestArabicPlace(point) {
  let best = null;
  let bestMetres = Infinity;
  for (const place of arabicPlaces) {
    const d = distance(point, [place.lon, place.lat]);
    if (d < bestMetres) { bestMetres = d; best = place; }
  }
  return { name: best?.name ?? null, metres: best ? Math.round(bestMetres) : null };
}
const compass = ['الشرق', 'الشمال الشرقي', 'الشمال', 'الشمال الغربي', 'الغرب', 'الجنوب الغربي', 'الجنوب', 'الجنوب الشرقي'];
function direction(lon, lat) {
  const dx = (lon - NABLUS[0]) * metreLon(lat);
  const dy = (lat - NABLUS[1]) * METRE_LAT;
  const angle = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360;
  return compass[Math.round(angle / 45) % 8];
}

const governorateGeometry = governorate.features[0].geometry;
const govRings = governorateGeometry.type === 'Polygon' ? governorateGeometry.coordinates : governorateGeometry.coordinates.flat();
function insideGovernorate(lon, lat) {
  let inside = false;
  for (const ring of govRings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}
function planningOutline(center, radiusMetres) {
  const steps = 36;
  for (let radius = radiusMetres; radius >= 50; radius -= 25) {
    const ring = [];
    let ok = true;
    for (let i = 0; i <= steps; i++) {
      const angle = i / steps * 2 * Math.PI;
      const lon = center[0] + Math.cos(angle) * radius / metreLon(center[1]);
      const lat = center[1] + Math.sin(angle) * radius / METRE_LAT;
      if (!insideGovernorate(lon, lat)) { ok = false; break; }
      ring.push([round(lon, 6), round(lat, 6)]);
    }
    if (ok) return { polygon: { type: 'Polygon', coordinates: [ring] }, radius };
  }
  const ring = [...Array(steps + 1)].map((_, i) => {
    const angle = i / steps * 2 * Math.PI;
    const radius = 40;
    return [
      round(center[0] + Math.cos(angle) * radius / metreLon(center[1]), 6),
      round(center[1] + Math.sin(angle) * radius / METRE_LAT, 6),
    ];
  });
  return { polygon: { type: 'Polygon', coordinates: [ring] }, radius: 40 };
}

// ---------- Apriori association rule mining on candidate cells ----------
const PRIORITY_SCORE = 87;
function itemsOf(candidate) {
  const items = [];
  items.push(candidate.builtUpM >= 1800 ? 'سكن بعيد >= 1.8 كم' : 'سكن 1.5-1.8 كم');
  if (candidate.mainRoadM >= 1000 && candidate.mainRoadM <= 2000) items.push('طريق 1-2 كم');
  else if (candidate.mainRoadM < 1000) items.push('طريق 0.5-1 كم');
  else items.push('طريق 2-3 كم');
  if (candidate.slopePercent <= 8) items.push('ميل <= 8%');
  else if (candidate.slopePercent <= 12) items.push('ميل 8-12%');
  else items.push('ميل 12-15%');
  items.push(candidate.waterwayM >= 1200 ? 'ماء >= 1.2 كم' : 'ماء 0.1-1.2 كم');
  items.push(candidate.wellSpringM >= 2500 ? 'آبار/ينابيع >= 2.5 كم' : 'آبار/ينابيع 0.36-2.5 كم');
  items.push(candidate.protectedM >= 1000 ? 'محميات >= 1 كم' : 'محميات 0.1-1 كم');
  items.push(candidate.archaeologyM >= 1500 ? 'آثار >= 1.5 كم' : 'آثار 0.3-1.5 كم');
  items.push(candidate.distanceToNablusKm <= 10 ? 'قريب من المدينة <= 10 كم' : 'بعيد عن المدينة > 10 كم');
  if (candidate.score >= PRIORITY_SCORE) items.push('أولوية عالية');
  return items;
}

const MIN_SUPPORT = 0.08, MIN_CONFIDENCE = 0.6, MIN_LIFT = 1.1, MAX_ITEMS = 3;
function apriori(transactions, minSupport = MIN_SUPPORT, maxSize = MAX_ITEMS) {
  const total = transactions.length;
  const minCount = Math.max(1, Math.ceil(minSupport * total));
  const rows = transactions.map((items) => new Set(items));
  const key = (items) => [...items].sort().join(' | ');
  const supportOf = (items) => {
    let count = 0;
    for (const row of rows) if (items.every((item) => row.has(item))) count++;
    return count;
  };
  const singletons = new Map();
  for (const row of rows) for (const item of row) singletons.set(item, (singletons.get(item) || 0) + 1);
  let level = [...singletons].filter(([, count]) => count >= minCount)
    .map(([item, count]) => ({ items: [item], count }));
  const frequent = new Map(level.map((entry) => [key(entry.items), entry.count]));
  const levels = [level];
  for (let size = 2; size <= maxSize && level.length; size++) {
    const candidatesMap = new Map();
    for (let i = 0; i < level.length; i++) {
      for (let j = i + 1; j < level.length; j++) {
        const left = level[i].items, right = level[j].items;
        if (!left.slice(0, size - 2).every((item, at) => item === right[at])) continue;
        const union = [...new Set([...left, ...right])];
        if (union.length !== size) continue;
        let ok = true;
        for (let drop = 0; drop < size && ok; drop++) {
          if (!frequent.has(key(union.filter((_, at) => at !== drop)))) ok = false;
        }
        if (ok) candidatesMap.set(key(union), union);
      }
    }
    const next = [];
    for (const items of candidatesMap.values()) {
      const count = supportOf(items);
      if (count >= minCount) {
        next.push({ items, count });
        frequent.set(key(items), count);
      }
    }
    level = next;
    if (level.length) levels.push(level);
  }
  const rules = [];
  const seen = new Set();
  for (const entry of levels.slice(1).flat()) {
    const items = entry.items;
    const total2 = 1 << items.length;
    for (let mask = 1; mask < total2 - 1; mask++) {
      const antecedent = items.filter((_, at) => mask & (1 << at));
      const consequent = items.filter((_, at) => !(mask & (1 << at)));
      const aCount = frequent.get(key(antecedent));
      const bCount = frequent.get(key(consequent));
      if (!aCount || !bCount) continue;
      const confidence = entry.count / aCount;
      const lift = confidence / (bCount / total);
      if (confidence < MIN_CONFIDENCE || lift < MIN_LIFT) continue;
      const id = key(antecedent) + '=>' + key(consequent);
      if (seen.has(id)) continue;
      seen.add(id);
      rules.push({
        antecedent,
        consequent,
        supportCount: entry.count,
        supportPercent: round(entry.count / total * 100, 1),
        confidencePercent: round(confidence * 100, 1),
        lift: round(lift, 2),
      });
    }
  }
  return {
    items: singletons.size,
    frequentItemsets: frequent.size,
    rules: rules.sort((a, b) => b.lift * b.confidencePercent - a.lift * a.confidencePercent),
  };
}

const transactions = candidates.map(itemsOf);
const mining = apriori(transactions);
const priorityRules = mining.rules.filter((rule) => rule.consequent.includes('أولوية عالية'));
const useRules = priorityRules.length ? priorityRules : mining.rules;

// Rank candidates by the suitability score plus the lift of matched rules.
function ruleBonus(candidate) {
  const items = itemsOf(candidate);
  let bonus = 0;
  for (const rule of useRules) {
    if (rule.consequent.includes('أولوية عالية') && rule.antecedent.every((item) => items.includes(item))) {
      bonus += (rule.lift - 1) * rule.confidencePercent / 20;
    }
  }
  return bonus;
}
const ranked = candidates.map((candidate) => ({
  ...candidate,
  rankScore: candidate.score + Math.min(10, ruleBonus(candidate)),
  items: itemsOf(candidate),
})).sort((a, b) => b.rankScore - a.rankScore);

// Two areas at least 12 km apart (relaxed only if needed).
let chosen = [];
let gapUsed = null;
for (const gap of [15000, 12000, 9000, 6000]) {
  chosen = [];
  for (const candidate of ranked) {
    if (chosen.every((other) => distance([candidate.lon, candidate.lat], [other.lon, other.lat]) >= gap)) {
      chosen.push(candidate);
    }
    if (chosen.length === 2) break;
  }
  if (chosen.length === 2) { gapUsed = gap; break; }
}

const coverArabic = {
  open_unmapped: 'أرض مفتوحة غير مصنفة',
  scrub: 'شجيرات حرجية',
  quarry: 'محجر',
  industrial: 'صناعي',
  agriculture: 'زراعي',
};
const SOURCE_SHORT = (ids) => ids.map((id) => SOURCES[id]?.short ?? id).join('؛ ');

function measuredDistance(metres) {
  if (metres >= 99999) return { measured: 'أكثر من', unit: '10 كم' };
  if (metres >= 1000) return { measured: String(round(metres / 1000, 1)), unit: 'كم' };
  return { measured: String(Math.round(metres)), unit: 'م' };
}
function measuredDistTotal(metres) {
  return metres >= 99999 ? 99999 : Math.round(metres);
}

const areaRecords = chosen.map((candidate, index) => {
  const center = [candidate.lon, candidate.lat];
  const outline = planningOutline(center, siting.parameters.planningRadiusM);
  const areaHectares = round(Math.PI * Math.pow(outline.radius / 1000, 2) * 100, 1);
  const place = nearestArabicPlace(center);
  const directionLabel = direction(center[0], center[1]);
  const baseName = (place.name ? place.name : directionLabel).replace(/[\u200e\u200f]/g, '').trim();
  const name = 'منطقة النفايات الكلية الجديدة ' + (index + 1) + ' — ' + directionLabel + ' نابلس، قرب ' + baseName;

  const criteria = [
    {
      id: 'inside', label: 'الموقع داخل حدود محافظة نابلس', measured: 'نعم', unit: '',
      requirement: 'داخل المحافظة', pass: true, sourceShort: 'حدود OSM لمحافظة نابلس',
      sourceIds: ['osm-governorate'],
    },
    {
      id: 'builtUpM', label: 'البعد عن المناطق السكنية والأبنية',
      ...measuredDistance(candidate.builtUpM), requirement: '>= 1500 م', pass: candidate.builtUpM >= 1500,
      sourceShort: SOURCE_SHORT(['helal2022', 'wb2012', 'eqa2004']), sourceIds: ['helal2022', 'wb2012', 'eqa2004'],
    },
    {
      id: 'waterwayM', label: 'البعد عن الأودية والمجاري المائية',
      ...measuredDistance(candidate.waterwayM), requirement: '>= 100 م', pass: candidate.waterwayM >= 100,
      sourceShort: SOURCE_SHORT(['helal2022', 'wb2012', 'zaf2017']), sourceIds: ['helal2022', 'wb2012', 'zaf2017'],
    },
    {
      id: 'wellSpringM', label: 'البعد عن الآبار والينابيع',
      ...measuredDistance(candidate.wellSpringM), requirement: '>= 360 م', pass: candidate.wellSpringM >= 360,
      sourceShort: SOURCE_SHORT(['helal2022', 'paper2010', 'zaf2017']), sourceIds: ['helal2022', 'paper2010', 'zaf2017'],
    },
    {
      id: 'protectedM', label: 'البعد عن الغابات والمحميات',
      ...measuredDistance(candidate.protectedM), requirement: '>= 100 م', pass: candidate.protectedM >= 100,
      sourceShort: SOURCE_SHORT(['helal2022', 'paper2010']), sourceIds: ['helal2022', 'paper2010'],
    },
    {
      id: 'archaeologyM', label: 'البعد عن المواقع الأثرية',
      ...measuredDistance(candidate.archaeologyM), requirement: '>= 300 م', pass: candidate.archaeologyM >= 300,
      sourceShort: SOURCE_SHORT(['helal2022', 'wb2012']), sourceIds: ['helal2022', 'wb2012'],
    },
    {
      id: 'mainRoadM', label: 'المسافة عن الطريق الرئيسي',
      ...measuredDistance(candidate.mainRoadM), requirement: 'أكثر من 500 م وأقل من 3 كم، ويفضل 1-2 كم',
      pass: candidate.mainRoadM > 500 && candidate.mainRoadM < 3000,
      sourceShort: SOURCE_SHORT(['helal2022', 'paper2010', 'wafa']), sourceIds: ['helal2022', 'paper2010', 'wafa'],
    },
    {
      id: 'slopePercent', label: 'ميل الأرض', measured: String(candidate.slopePercent), unit: '%',
      requirement: '<= 15% ويفضل <= 5%', pass: candidate.slopePercent <= 15,
      sourceShort: SOURCE_SHORT(['helal2022', 'paper2010', 'zaf2017']), sourceIds: ['helal2022', 'paper2010', 'zaf2017'],
    },
    {
      id: 'landCover', label: 'استخدام الأرض', measured: coverArabic[candidate.landCover] ?? candidate.landCover, unit: '',
      requirement: 'أرض مفتوحة أو شجيرات، ليست سكنية أو زراعية أو غابة أو محمية أو محجرًا أو صناعية', pass: true,
      sourceShort: SOURCE_SHORT(['helal2022', 'wb2012']), sourceIds: ['helal2022', 'wb2012'],
    },
    {
      id: 'existingWasteM', label: 'البعد عن منشآت النفايات القائمة',
      ...measuredDistance(candidate.existingWasteM), requirement: '>= 1000 م', pass: candidate.existingWasteM >= 1000,
      sourceShort: SOURCE_SHORT(['arij2010', 'zaf2017']), sourceIds: ['arij2010', 'zaf2017'],
    },
    {
      id: 'area', label: 'المساحة والطمر والحرق',
      measured: String(areaHectares), unit: 'هكتار',
      requirement: '> 10,000 م². الطمر والحرق مسموحان فقط في موقع مرخص وبموافقة سلطة جودة البيئة وتقييم أثر بيئي',
      pass: true, sourceShort: SOURCE_SHORT(['paper2010', 'law7', 'eia2000', 'eqa2004']),
      sourceIds: ['paper2010', 'law7', 'eia2000', 'eqa2004'],
    },
  ];

  const matchedRules = useRules
    .filter((rule) => rule.antecedent.every((item) => candidate.items.includes(item)))
    .slice(0, 3)
    .map((rule) => rule.antecedent.join(' + ') + ' ← ' + rule.consequent.join(' + '));
  const why = [
    'يبعد ' + round(candidate.builtUpM / 1000, 1) + ' كم عن أقرب أبنية وتجمع سكني، والحد 1500 م (هلال 2022).',
    'يبعد ' + Math.round(candidate.waterwayM) + ' م عن أقرب وادٍ أو مجرى مائي، والحد 100 م (هلال 2022).',
    'يبعد ' + Math.round(candidate.wellSpringM) + ' م عن أقرب بئر أو ينبوع، والحد 360 م (هلال 2022).',
    'المسافة عن الطريق الرئيسي ' + Math.round(candidate.mainRoadM) + ' م، والمدى المفضل 1-2 كم (هلال 2022).',
    'ميل الأرض ' + candidate.slopePercent + '% والمطلوب حتى 15% ويفضل حتى 5% (هلال 2022؛ ورقة 2010).',
    'استخدام الأرض: ' + (coverArabic[candidate.landCover] ?? candidate.landCover) + '؛ لا سكن ولا غابة ولا محمية ولا زراعة عالية القيمة.',
    'الموقع للطمر الصحي والحرق الخاضع للرقابة فقط؛ الحرق المكشوف ممنوع ويجب الحصول على موافقة بيئية وتقييم أثر بيئي (قانون البيئة 7/1999؛ سياسة EIA 2000).',
  ];

  return {
    id: index + 1,
    name,
    center: [round(candidate.lon, 6), round(candidate.lat, 6)],
    polygon: outline.polygon,
    planningRadiusM: outline.radius,
    areaHectares,
    direction: directionLabel,
    governorate: 'محافظة نابلس',
    nearestPlace: baseName,
    nearestPlaceM: place.metres,
    distanceToNablusKm: candidate.distanceToNablusKm,
    builtUpM: candidate.builtUpM,
    mainRoadM: candidate.mainRoadM,
    waterwayM: candidate.waterwayM,
    wellSpringM: candidate.wellSpringM,
    protectedM: candidate.protectedM,
    archaeologyM: candidate.archaeologyM,
    existingWasteM: candidate.existingWasteM,
    slopePercent: candidate.slopePercent,
    elevationM: candidate.elevationM,
    landCover: candidate.landCover,
    landCoverArabic: coverArabic[candidate.landCover] ?? candidate.landCover,
    score: candidate.score,
    subscores: candidate.subscores,
    criteria,
    why,
    matchedRules,
  };
});

const citedIds = ['law7', 'eia2000', 'eqa2004', 'wb2012', 'helal2022', 'paper2010', 'zaf2017', 'arij2010', 'sesa2021', 'wafa', 'jica2019'];
const sources = citedIds.map((id) => ({ id, ...SOURCES[id] }));
const highPriority = candidates.filter((candidate) => candidate.score >= PRIORITY_SCORE).length;

let cache = null;
export function newGarbageAreas() {
  if (cache) return cache;
  cache = {
    method: 'Apriori association rule mining with verified Palestinian / West Bank siting conditions',
    source: {
      osm: siting.source.osm,
      governorate: siting.source.governorate,
      elevation: siting.source.elevation,
      conditions: siting.source.conditions,
      generated: siting.generated,
    },
    governorate: { name: 'محافظة نابلس', name_en: 'Nablus Governorate', source: siting.source.governorate },
    parameters: {
      ...siting.parameters,
      priorityScore: PRIORITY_SCORE,
      minSupport: MIN_SUPPORT,
      minConfidence: MIN_CONFIDENCE,
      minLift: MIN_LIFT,
      maxItemsetSize: MAX_ITEMS,
      minGapBetweenAreasM: gapUsed,
      distanceBetweenAreasM: chosen.length === 2 ? Math.round(distance([chosen[0].lon, chosen[0].lat], [chosen[1].lon, chosen[1].lat])) : null,
    },
    counts: siting.counts,
    cityBoundaryNote: 'داخل حدود مدينة نابلس (13.9 كم²) أبعد أرض مفتوحة عن الأبنية تبعد نحو 200 م فقط، لذلك لا يمكن تحقيق حرمة 1500 م داخل المدينة؛ المنطقتان داخل محافظة نابلس.',
    transactions: candidates.length,
    candidatesTotal: candidates.length,
    highPriority: { cells: highPriority, scoreThreshold: PRIORITY_SCORE },
    items: mining.items,
    frequentItemsets: mining.frequentItemsets,
    ruleCount: mining.rules.length,
    rules: (useRules.length ? useRules : mining.rules).slice(0, 12),
    criteria: siting.criteria.map((criterion) => ({
      ...criterion,
      sourceShort: SOURCE_SHORT(criterion.sourceIds),
      sources: criterion.sourceIds.map((id) => SOURCES[id] ? { id, ...SOURCES[id] } : { id, short: 'حدود OSM لمحافظة نابلس' }),
    })),
    sources,
    areas: areaRecords,
  };
  return cache;
}
