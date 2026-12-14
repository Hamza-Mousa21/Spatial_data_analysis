// The approved Nablus structural plan (المخطط الهيكلي) land-use zones.
//
// The zones come from GeoMOLG, the Palestinian Ministry of Local Government
// geoportal: service UrbanMasterPlans_Approved_03, layer 1.
// The data is kept in data/structural_plan.json. If that file is missing or
// broken, this module downloads it once from GeoMOLG and saves it.
import { readFile, writeFile, mkdir, stat } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const FILE = fileURLToPath(new URL('./data/structural_plan.json', import.meta.url));
// GEOMOLG_SITE and GEOMOLG_SERVICE are only for local tests.
const SITE = process.env.GEOMOLG_SITE || 'https://geomolg.ps/Geocortex/Essentials/REST/sites/A3/map/mapservices/287?f=json';
const SERVICE = process.env.GEOMOLG_SERVICE || 'https://orthophotos.geomolg.ps/adaptor/rest/services/UrbanMasterPlans_Approved_03/MapServer';
const LAYER = '1';
const COMMUNITY = 'نابلس';
const BBOX = '35.19,32.19,35.31,32.27'; // xmin,ymin,xmax,ymax in WGS 84
const PAGE = 1000;

let pending = null;

async function getJSON(url) {
  const response = await fetch(url, { headers: { 'User-Agent': 'nablus-bin/0.1' }, signal: AbortSignal.timeout(120000) });
  if (!response.ok) throw new Error('GeoMOLG returned HTTP ' + response.status + '.');
  return response.json();
}

async function download() {
  const site = await getJSON(SITE);
  const token = String(site.connectionString || '').split('token=')[1];
  if (!token) throw new Error('GeoMOLG did not give a token.');
  const base = {
    token, f: 'json',
    where: "CommunityName_Arabic = '" + COMMUNITY + "'",
    geometry: BBOX, geometryType: 'esriGeometryEnvelope', inSR: '4326',
    spatialRel: 'esriSpatialRelIntersects', outSR: '4326',
  };
  const query = params => getJSON(SERVICE + '/' + LAYER + '/query?' + new URLSearchParams({ ...base, ...params }));
  const count = (await query({ returnCountOnly: 'true' })).count;
  if (!count) throw new Error('GeoMOLG returned no zones for نابلس.');
  const rows = [];
  let offset = 0;
  while (offset < count) {
    const page = await query({
      outFields: 'LandUse_Arabic,CommunityName_Arabic,ApprovalYear,Type_Arabic,Status_Arabic,ProjectArea_Donum',
      returnGeometry: 'true', resultOffset: offset, resultRecordCount: PAGE,
    });
    const features = page.features || [];
    if (!features.length) break;
    rows.push(...features);
    offset += features.length;
  }
  // 5 decimals is about one metre on the ground.
  const zones = [];
  for (const row of rows) {
    const rings = (row.geometry?.rings || []).map(ring => ring.map(([x, y]) => [Math.round(x * 1e5) / 1e5, Math.round(y * 1e5) / 1e5]));
    if (!rings.length) continue;
    const a = row.attributes || {};
    zones.push({
      type: 'Feature',
      properties: {
        land_use: (a.LandUse_Arabic || 'غير محدد').trim(),
        community: a.CommunityName_Arabic,
        approval_year: a.ApprovalYear,
        plan_type: a.Type_Arabic,
        status: a.Status_Arabic,
        plan_area_donum: a.ProjectArea_Donum,
      },
      geometry: { type: 'Polygon', coordinates: rings },
    });
  }
  if (!zones.length) throw new Error('GeoMOLG returned no shapes for نابلس.');
  const document = {
    type: 'FeatureCollection',
    name: 'structural_plan',
    source: 'GeoMOLG - Palestinian Ministry of Local Government, Approved Urban Master Plans - Thematic',
    source_url: 'https://geomolg.ps',
    service: SERVICE + '/' + LAYER,
    retrieved: new Date().toISOString().slice(0, 10),
    community: COMMUNITY,
    crs: { type: 'name', properties: { name: 'urn:ogc:def:crs:OGC:1.3:CRS84' } },
    features: zones,
  };
  await mkdir(dirname(FILE), { recursive: true });
  await writeFile(FILE, JSON.stringify(document), 'utf8');
  console.log('structural plan downloaded:', zones.length, 'zones ->', FILE);
  return document;
}

async function local() {
  const data = JSON.parse(await readFile(FILE, 'utf8'));
  if (!Array.isArray(data.features) || !data.features.length) throw new Error('الملف بلا مناطق.');
  return data;
}

export async function structuralPlan() {
  try {
    return await local();
  } catch (error) {
    console.warn('structural plan file is not usable (' + error.message + '), downloading it.');
  }
  if (!pending) {
    pending = refresh().finally(() => { pending = null; });
  }
  return pending;
}

// Download the zones again, even when the file is there.
// The command line entry and the Python wrapper call this, so there is one downloader.
export async function refresh() {
  try {
    return await download();
  } catch (error) {
    console.warn('structural plan download failed:', error.message);
    throw new Error('تعذّر تنزيل المخطط الهيكلي من GeoMOLG. تحقق من الاتصال بالإنترنت، أو شغّل python tools/fetch-structural-plan.py.');
  }
}

// node structural-plan.mjs   (the Python wrapper runs this)
if (resolve(process.argv[1] ?? '') === fileURLToPath(import.meta.url)) {
  refresh().then(async document => {
    console.log('polygons for', COMMUNITY + ':', document.features.length);
    console.log('saved', document.features.length, 'zones to', FILE);
    console.log('size KB:', Math.round((await stat(FILE)).size / 1024));
    const classes = new Map();
    for (const zone of document.features) {
      const name = zone.properties.land_use;
      classes.set(name, (classes.get(name) || 0) + 1);
    }
    for (const [name, total] of [...classes].sort((a, b) => b[1] - a[1])) console.log(' ', total, name);
  }).catch(error => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
