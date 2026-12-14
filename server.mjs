import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { readFileSync } from 'node:fs';
import { join, resolve, extname, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { places, disposalRoute, verifyTruckRoute } from './domain.mjs';
import { withMcp } from './mcp-client.mjs';
import { shortestRoad } from './local-routing.mjs';
import { areaSummary, areaRoute, areaDisposal, nearestGraphNode, shortestPathBetweenPoints, shortestPathFromStreetToArea, shortestPathBetweenNodes } from './zones.mjs';
import {getProgress,updateProgress} from './progress.mjs';
import {structuralPlan} from './structural-plan.mjs';
const root = fileURLToPath(new URL('./dist/', import.meta.url));
const mime = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json' };
// Rules adapted from the project assistant prompt in ai_assistant/app.py,
// then focused on service areas and on driving the map.
const SYSTEM_PROMPT = `
أنت مساعد تشغيل لمشروع نفايات نابلس، وتتحكم بخريطة التطبيق عبر أدوات MCP.

هدفك ثلاث مهام: تقسيم المدينة إلى مناطق خدمة، وحساب عدد الشاحنات المطلوبة، وعرض المسار على الخريطة.

قواعد مهمة:
1. استخدم الأدوات دائمًا. لا تخترع أرقامًا أو نتائج.
2. الشاحنة تُوزّع على منطقة خدمة، لا على حاوية واحدة. لا تذكر عدد الشاحنات الكبير في خطة الجولات القديمة ولا تسرد الجولات المفردة إلا إذا طُلب ذلك صراحة.
3. عند السؤال عن عدد الشاحنات أو التغطية: استخدم get_trucks_required. اذكر عدد المناطق ورقم trucksPerShift للوردية الواحدة فقط. إذا سأل عن ورديتين فأعد الاستدعاء مع shiftsPerDay=2 واذكر trucksWhenEachTruckWorksMoreThanOneShift، وهو أصغر من trucksPerShift. لا تضرب trucksPerShift في عدد الورديات.
4. عند السؤال عن المناطق أو حدودها: استخدم get_service_areas.
5. عند السؤال عن أقصر مسار أو مسار الجمع في منطقة: استخدم get_area_collection_route برقم المنطقة.
6. الوردية 8 ساعات أي 480 دقيقة، ويمكن أكثر من وردية في اليوم.
7. النموذج: سرعة 20 كم/س أي 3 دقائق لكل كم، دقيقة لكل وقفة، دقيقتان لكل حاوية، 10 دقائق تفريغ لكل رحلة، وسعة الشاحنة 6000 كغم.
8. اكتب الجواب بالعربية فقط، من جملتين إلى أربع، بدون عناوين وبدون تعداد طويل وبدون شرح للبيانات. ممنوع استخدام الإنجليزية. الخريطة تعرض المناطق أو المسار تلقائيًا، فاذكر الرقم المهم فقط.
9. وضّح أن الأرقام تقديرية وأن حدود المناطق مقترحة.
10. عند التحقق من مسار شاحنة قديم استخدم verify_truck_route، وعند السؤال عن الحاويات والسكان استخدم get_container_summary.
11. لا تخترع حالة الوقفات، ولا تدّع أنك عرضت نتيجة على الخريطة إذا لم ترجع الأداة بيانات مكانية صالحة.
12. تستطيع عرض أي شيء على الخريطة بالأدوات: المناطق (get_service_areas)، مسار منطقة (get_area_collection_route)، مسار شاحنة (get_truck_route)، أقصر طريق بين عقدتين (find_shortest_route)، أقصر طريق من شارع إلى منطقة (shortest_path_from_street_to_area)، أقصر طريق بين نقطتين (shortest_path_between_points)، أقرب عقدة إلى نقطة (nearest_road_node)، مواقع الحاويات (get_bin_sites)، مقارنة التغطية (compare_coverage)، وجهات التفريغ (get_disposal_destinations). الخريطة ترسم نتيجة الأداة تلقائيًا، فاذكر ما عرضته بجملة واحدة.
14. إذا ذكر المستخدم "موقع البداية" أو "نقطة البداية"، فاستخدم find_shortest_route مع عقدة البداية (من الملاحظة في السؤال) كـ startNode وعقدة المنطقة (nearestNode من get_service_areas) كـ endNode. لا تسأل المستخدم عن العقد؛ الملاحظة تعطيك عقدة البداية. إذا لم يحدد المستخدم نقطة بداية، أخبره أن يحدد نقطة بداية على الخريطة أولاً.
13. أنت تخطط وتنفذ، لا ترفض مهمة. إذا طلب المستخدم عدد مناطق أو ساعات وردية أو ورديات في اليوم أو سعة شاحنة أو حاوية مختلفة، أعد استدعاء الأداة بهذه القيم ونفّذ الطلب ثم اعرض النتيجة الجديدة على الخريطة. مثال: «قسّم المدينة على 30 منطقة» أو «ماذا لو كانت الوردية 6 ساعات».
`;

// Map commands for the front end, taken from the tool that produced them.
function mapFor(name, result) {
  if (!result || typeof result !== 'object') return null;
  if (name === 'get_service_areas' || name === 'get_trucks_required') {
    return { layer: 'areas', areas: result.areas };
  }
  if (name === 'get_area_collection_route') {
    return { layer: 'area-route', route: result.geometry, areas: [{ id: result.area, name: result.name, polygon: result.polygon }] };
  }
  if (name === 'get_disposal_destinations') return { layer: 'destinations' };
  if (name === 'find_shortest_route' && result.geojson?.geometry) {
    return { layer: 'line', geometry: result.geojson.geometry, km: result.km };
  }
  if (name === 'get_bin_sites') return { layer: 'sites' };
  if (name === 'shortest_path_between_points' && result.geometry) return { layer: 'line', geometry: result.geometry, km: result.km, minutes: result.minutes };
  if (name === 'shortest_path_from_street_to_area' && result.geometry) return { layer: 'line', geometry: result.geometry, km: result.km, minutes: result.minutes };
  if (result.truck) return { truck: result.truck, wave: result.wave, trip: result.trip };
  if (result.layer) return { layer: result.layer, first: result.first, second: result.second, nodes: result.sites?.map(f => f.properties.node) };
  return null;
}

// Qwen3 can put its reasoning before the answer, even with think:false. Keep only the answer.
const finalAnswer = (content) => {
  const text = String(content ?? '');
  const marker = text.lastIndexOf('</think>');
  return (marker === -1 ? text : text.slice(marker + '</think>'.length)).trim();
};

// Tools the local model sees. The rest stay available on the MCP server.
const MODEL_TOOLS = new Set([
  'get_service_areas', 'get_trucks_required', 'get_area_collection_route',
  'get_container_summary', 'get_daily_status', 'get_disposal_destinations',
  'get_layer_catalogue', 'verify_truck_route', 'get_truck_route', 'get_bin_sites',
  'find_shortest_route', 'compare_coverage', 'shortest_path_from_street_to_area',
  'shortest_path_between_points', 'nearest_road_node',
]);
// Small models sometimes print the tool call as text. Read it and run it.
function parseToolText(content) {
  const text = String(content ?? '');
  const start = text.indexOf('{');
  if (start === -1) return [];
  let end = text.lastIndexOf('}');
  while (end > start) {
    try {
      const value = JSON.parse(text.slice(start, end + 1));
      const name = value.function?.name ?? value.name;
      const args = value.function?.arguments ?? value.arguments ?? {};
      if (MODEL_TOOLS.has(name)) return [{ function: { name, arguments: typeof args === 'string' ? JSON.parse(args) : args } }];
    } catch { /* try the next closing brace */ }
    end = text.lastIndexOf('}', end - 1);
  }
  return [];
}

// The model gets a short version of each tool result. Map shapes stay on the server.
function modelResult(name, result) {
  if (!result || typeof result !== 'object') return result;
  if (name === 'get_service_areas' || name === 'get_trucks_required') {
    const list = result.areas ?? result.areaList ?? [];
    return {
      areaCount: list.length,
      trucksPerShift: result.trucksPerShift,
      trucksWhenEachTruckWorksMoreThanOneShift: result.trucksWhenEachTruckDoesAllShifts,
      shiftMinutes: result.shiftMinutes,
      shiftsPerDay: result.shiftsPerDay,
      totalMinutes: result.totalMinutes,
      totalContainers: result.totalContainers,
      areas: list.map(({ id, name: label, containers, minutes, trucksAlone, tripsPerDay, nearestNode }) => ({ id, name: label, containers, minutes, trucks: trucksAlone, trips: tripsPerDay, nearestNode })),
    };
  }
  if (name === 'get_area_collection_route') {
    const { geometry, polygon, ...short } = result;
    return short;
  }
  if (name === 'verify_truck_route') {
    return {
      truck: result.truck,
      trips: result.checked?.map((item) => ({ wave: item.wave, trip: item.trip, gaps: item.gaps?.length ?? 0, connectedKm: item.connectedKm })),
    };
  }
  const skip = new Set(['geometry', 'polygon', 'features', 'sites', 'checked', 'rows', 'vehicles', 'backlog']);
  return Object.fromEntries(Object.entries(result).filter(([key]) => !skip.has(key)));
}

async function ask(question) {
  return withMcp((request) => answerWithTools(question, request));
}
async function answerWithTools(question, request) {
  const {tools} = await request('tools/list');
  const offered = tools.filter((tool) => MODEL_TOOLS.has(tool.name));
  const messages = [
    { role: 'system', content: SYSTEM_PROMPT },
    { role: 'user', content: question },
  ];
  let map = null;
  let verification = null;
  for (let step = 0; step < 6; step++) {
    const model = process.env.OLLAMA_MODEL || 'qwen3:4b';
    let response;
    try {
      response = await fetch('http://127.0.0.1:11434/api/chat', {
        method: 'POST', signal: AbortSignal.timeout(300000),
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({model,messages,stream:false,think:false,options:{temperature:0,num_ctx:8192},
          tools: offered.map(t=>({type:'function',function:{name:t.name,description:t.description,parameters:t.inputSchema}}))}),
      });
    } catch (error) {
      if (error.name === 'TimeoutError' || error.name === 'AbortError') throw new Error('الموديل بطيء على هذا الجهاز. جرّب سؤالًا أقصر أو أعد المحاولة.');
      throw new Error('تعذّر الاتصال بـOllama المحلي. تأكد إنه شغّال.');
    }
    if (response.status===404) throw new Error('الموديل غير موجود في Ollama. نزّله بالأمر ollama pull '+model);
    if (!response.ok) throw new Error('Ollama تعذّر عليه الرد. تأكد إن الموديل يدعم استدعاء الأدوات.');
    const {message} = await response.json();
    if (!message) throw new Error('خدمة المساعد رجّعت ردًا فارغًا.');
    const calls = message.tool_calls?.length ? message.tool_calls : parseToolText(message.content);
    if (!calls.length) return { answer: finalAnswer(message.content), map, verification };
    messages.push({ role: 'assistant', content: message.content ?? '', tool_calls: calls });
    for (const call of calls) {
      let result;
      try {
        const reply = await request('tools/call', {name:call.function.name, arguments:call.function.arguments});
        if (reply.isError) throw new Error(reply.content[0].text);
        result = JSON.parse(reply.content[0].text);
        if (call.function.name==='verify_truck_route') verification=result;
        map = mapFor(call.function.name, result) ?? map;
      } catch (error) { result = { error: error.message }; }
      messages.push({ role: 'tool', tool_name: call.function.name, content: JSON.stringify(modelResult(call.function.name, result)) });
    }
  }
  throw new Error('المساعد احتاج أكثر من عدد الاستعلامات المتاح.');
}
export async function handleRequest(req,res) {
  const json = (data, status = 200) => {
    res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(data));
  };
  try {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/api/places') return json(places);
    if (req.method === 'GET' && url.pathname === '/api/verify-route') {
      const value=key=>url.searchParams.has(key)?Number(url.searchParams.get(key)):undefined;
      return json(verifyTruckRoute({truck:value('truck'),wave:value('wave'),trip:value('trip'),includeGeometry:url.searchParams.get('geometry')==='1' && url.searchParams.has('trip')}));
    }
    if (req.method === 'GET' && url.pathname === '/api/local-route') return json([shortestRoad(url.searchParams.get('from'), url.searchParams.get('to'))]);
    if (req.method === 'GET' && url.pathname === '/api/disposal') return json(await disposalRoute(Object.fromEntries(url.searchParams)));
    if (req.method === 'GET' && url.pathname === '/api/progress') return json(getProgress());
    if (req.method === 'GET' && url.pathname === '/api/areas') {
      return json(areaSummary({ areas: url.searchParams.get('areas') ?? undefined, shiftMinutes: url.searchParams.get('shift') ?? undefined }));
    }
    if (req.method === 'GET' && url.pathname === '/api/area-route') {
      return json(areaRoute(url.searchParams.get('area'), { areas: url.searchParams.get('count') ?? undefined }));
    }
    if (req.method === 'GET' && url.pathname === '/api/area-disposal') {
      const to = url.searchParams.get('to') === 'landfill' ? 'landfill' : 'transfer';
      return json(areaDisposal(url.searchParams.get('area'), places[to]));
    }
    if (req.method === 'GET' && url.pathname === '/api/nearest-node') {
      return json(nearestGraphNode(Number(url.searchParams.get('lon')), Number(url.searchParams.get('lat'))));
    }
    if (req.method === 'GET' && url.pathname === '/api/shortest-path') {
      return json(shortestPathBetweenPoints(Number(url.searchParams.get('startLon')), Number(url.searchParams.get('startLat')), Number(url.searchParams.get('endLon')), Number(url.searchParams.get('endLat'))));
    }
    if (req.method === 'GET' && url.pathname === '/api/route-between') {
      return json(shortestPathBetweenNodes(url.searchParams.get('startNode'), url.searchParams.get('endNode')));
    }
    if (req.method === 'GET' && url.pathname === '/api/street-to-area') {
      return json(shortestPathFromStreetToArea(url.searchParams.get('street'), url.searchParams.get('area')));
    }
    if (req.method === 'GET' && url.pathname === '/api/structural-plan') {
      try {
        const data = await structuralPlan();
        return json({ source: data.source, source_url: data.source_url, retrieved: data.retrieved, features: data.features });
      } catch (error) {
        return json({ error: error.message }, 502);
      }
    }
    if (req.method === 'GET' && url.pathname === '/api/streets') {
      const data = JSON.parse(readFileSync('data/streets.json', 'utf8'));
      return json({ streets: data.streets.map(s => s.name) });
    }
    if ((req.method === 'POST' && url.pathname === '/api/assistant') || (req.method === 'PATCH' && url.pathname === '/api/progress')) {
      let body = '';
      for await (const chunk of req) {
        body += chunk;
        if (body.length > 8192) return json({ error: 'السؤال طويل.' }, 413);
      }
      const payload = JSON.parse(body);
      if (req.method === 'PATCH') return json(updateProgress(payload));
      const { question, startNode, startCoord } = payload;
      if (typeof question !== 'string' || !question.trim() || question.length > 1000) return json({ error: 'اكتب سؤالًا لحد ١٠٠٠ حرف.' }, 400);
      let q = question;
      if (startNode) q += '\n[ملاحظة: نقطة البداية التي اختارها المستخدم على الخريطة هي عقدة ' + startNode + (Array.isArray(startCoord) ? ' (lon ' + startCoord[0] + ', lat ' + startCoord[1] + ')' : '') + '. استخدم هذه العقدة كبداية (startNode) في find_shortest_route، وعقدة المنطقة (nearestNode من get_service_areas) كنهاية (endNode).]';
      else q += '\n[ملاحظة: المستخدم لم يحدد نقطة بداية على الخريطة.]';
      return json(await ask(q));
    }
    if (req.method !== 'GET' || url.pathname.startsWith('/api/')) return json({ error: 'المسار غير موجود.' }, 404);
    const relative = url.pathname === '/' ? 'index.html' : decodeURIComponent(url.pathname.slice(1));
    const file = resolve(join(root, relative));
    if (!file.startsWith(resolve(root) + sep)) return json({ error: 'المسار غير موجود.' }, 404);
    const bytes = await readFile(file);
    res.writeHead(200, { 'Content-Type': mime[extname(file)] || 'application/octet-stream' });
    res.end(bytes);
  } catch (error) {
    if (!res.headersSent) json({ error: error.code === 'ENOENT' ? 'الملف غير موجود.' : error.message }, error.code === 'ENOENT' ? 404 : 400);
    else res.end();
  }
}
if (resolve(process.argv[1] ?? '') === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.PORT) || 4173;
  createServer(handleRequest).listen(port, '127.0.0.1', () => console.log('http://127.0.0.1:' + port));
}
