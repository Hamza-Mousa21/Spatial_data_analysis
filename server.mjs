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
import {newGarbageAreas} from './mining.mjs';
import {knowledgeContext, knowledgeCatalogue, searchKnowledge} from './knowledge.mjs';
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
15. عند السؤال عن مناطق النفايات الجديدة أو عن التنقيب بقواعد الاقتران، استخدم get_new_garbage_areas. اذكر أنها منطقتان لطمر النفايات وحرقها بشكل خاضع للرقابة داخل محافظة نابلس، اختيرتا بقواعد الاقتران وبشروط موثقة.
16. عند السؤال «لماذا اخترت هذه المنطقة» أو أي سؤال عن سبب الاختيار: استخدم get_new_garbage_areas، ثم اشرح 3 إلى 5 شروط بالقيم المقاسة الفعلية للمنطقة المختارة (مثل البعد عن الأبنية بالأمتار، والبعد عن الأودية والآبار والآثار والمحميات بالأمتار، والمسافة عن الطريق الرئيسي، والميل) مع ذكر الحد المطلوب والمصدر لكل شرط مثل «هلال 2022» أو «قانون البيئة 7/1999» أو «تقييم البنك الدولي 2012» أو «دراسة زهرة الفنجان 2017». اذكر القيم المقاسة وليس الحد الأدنى فقط. لا تخترع شروطًا أو أرقامًا غير موجودة في الأداة أو المقتطفات.
17. منطقة النفايات الكلية هي موقع طمر صحي وحرق خاضع للرقابة. الحرق المكشوف والعشوائي ممنوع، والحرق مسموح فقط في مواقع مرخصة وبشروط سلطة جودة البيئة (المادة 23 من قانون البيئة 7/1999). المشروع يحتاج تقييم أثر بيئي وموافقة بيئية قبل الترخيص.
18. لا تخلط بين حدود مدينة نابلس (13.9 كم²) ومحافظة نابلس. المنطقتان الجديدتان داخل محافظة نابلس، وبعيدتان عن المدينة لأن شرط الحرمة السكنية 1500 م يمنع موقعًا مناسبًا داخل المدينة المكتظة.
19. الأرقام العددية للحرمات (1500 م عن السكن، 100 م عن الأودية، 360 م عن الآبار والينابيع، 300 م عن الآثار، 500 م إلى 3 كم عن الطريق الرئيسي، الميل حتى 15%) هي شروط نموذج منشور في الضفة الغربية وليست قانونًا وطنيًا موحدًا؛ قل ذلك إذا سأل المستخدم عن مصدرها القانوني. الاعتماد النهائي يحتاج تقييم أثر بيئي وموافقة سلطة جودة البيئة.
20. إذا لم تجد المعلومة في مقتطفات قاعدة المعرفة أو في نتائج الأدوات، قل إنها غير متوفرة في قاعدة المعرفة الحالية.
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
  if (name === 'get_new_garbage_areas') return { layer: 'garbage', areas: result.areas };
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

// Qwen3 can put a long English reasoning before the Arabic answer, even with think:false.
// Keep the Arabic answer only.
function arabicRatio(text) {
  const letters = String(text).match(/\p{L}/gu) || [];
  if (!letters.length) return 0;
  return (String(text).match(/[\u0600-\u06FF]/g) || []).length / letters.length;
}
const finalAnswer = (content) => {
  let text = String(content ?? '').trim();
  const marker = text.lastIndexOf('</think>');
  if (marker !== -1) text = text.slice(marker + 8).trim();
  if (arabicRatio(text) >= 0.5) return text;
  // Longest suffix that is mostly Arabic (the final answer after English reasoning).
  const words = text.split(/\s+/);
  for (let start = 0; start < words.length; start++) {
    const suffix = words.slice(start).join(' ').trim();
    if (suffix.length > 40 && arabicRatio(suffix) >= 0.5) return suffix;
  }
  const matches = [...text.matchAll(/[\u0600-\u06FF][\u0600-\u06FF\s\d\p{P}\p{S}%]+/gu)];
  if (matches.length) return matches[matches.length - 1][0].trim();
  return text;
};

// Compact measured data of the two new areas, so the LLM can explain the choice.
function areasContext() {
  try {
    const data = newGarbageAreas();
    const metres = (value) => value >= 99999 ? 'أكثر من 10 كم' : (value >= 1000 ? value + ' م (' + (Math.round(value / 100) / 10) + ' كم)' : value + ' م');
    const lines = data.areas.map((area) => {
      return 'المنطقة ' + area.id + ': ' + area.name + '. المساحة ' + area.areaHectares +
        ' هكتار، تبعد ' + area.distanceToNablusKm + ' كم عن مدينة نابلس، داخل محافظة نابلس.\n' +
        'القيم المقاسة: البعد عن الأبنية والمناطق السكنية ' + metres(area.builtUpM) + ' (الحد 1500 م، هلال 2022)؛ ' +
        'البعد عن الأودية والمجاري ' + metres(area.waterwayM) + ' (الحد 100 م، هلال 2022)؛ ' +
        'البعد عن الآبار والينابيع ' + metres(area.wellSpringM) + ' (الحد 360 م، هلال 2022)؛ ' +
        'البعد عن الغابات والمحميات ' + metres(area.protectedM) + ' (الحد 100 م، هلال 2022)؛ ' +
        'البعد عن الآثار ' + metres(area.archaeologyM) + ' (الحد 300 م، هلال 2022)؛ ' +
        'المسافة عن الطريق الرئيسي ' + metres(area.mainRoadM) + ' (المفضل 1-2 كم، هلال 2022)؛ ' +
        'ميل الأرض ' + area.slopePercent + '% (حتى 15% ويفضل حتى 5%، هلال 2022؛ ورقة 2010)؛ ' +
        'استخدام الأرض: ' + area.landCoverArabic + '؛ البعد عن منشآت النفايات القائمة ' + metres(area.existingWasteM) + ' (حد المشروع 1000 م).';
    });
    return lines.join('\n\n') + '\nالحرق المكشوف ممنوع، والطمر والحرق مسموحان فقط في موقع مرخص وبموافقة سلطة جودة البيئة وتقييم أثر بيئي (قانون البيئة 7/1999 وسياسة تقييم الأثر البيئي 2000).';
  } catch { return ''; }
}

// Clean Arabic answer without tools, used if the main model leaks only reasoning.
async function plainAnswer(question, context) {
  const model = process.env.OLLAMA_FINAL_MODEL || 'qwen2.5:3b';
  const prompt = 'المعطيات:\n' + context + '\n\nالسؤال: ' + question + '\nأجب بالعربية في 3 إلى 5 جمل.';
  const response = await fetch('http://127.0.0.1:11434/api/chat', {
    method: 'POST', signal: AbortSignal.timeout(180000),
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, messages: [
      { role: 'system', content: 'أجب بالعربية فقط. لا تكتب أي نص إنجليزي. اذكر الأرقام كما هي واسم المصدر بين قوسين.' },
      { role: 'user', content: prompt },
    ], stream: false, think: false, options: { temperature: 0, num_ctx: 8192 } }),
  });
  if (!response.ok) return '';
  const { message } = await response.json();
  return finalAnswer(message?.content ?? '');
}

// Tools the local model sees. The rest stay available on the MCP server.
const MODEL_TOOLS = new Set([
  'get_service_areas', 'get_trucks_required', 'get_area_collection_route',
  'get_container_summary', 'get_daily_status', 'get_disposal_destinations',
  'get_layer_catalogue', 'verify_truck_route', 'get_truck_route', 'get_bin_sites',
  'find_shortest_route', 'compare_coverage', 'shortest_path_from_street_to_area',
  'shortest_path_between_points', 'nearest_road_node', 'get_new_garbage_areas',
  'search_waste_knowledge',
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
  if (name === 'get_new_garbage_areas') {
    return {
      ruleCount: result.ruleCount,
      hotspots: result.hotspots,
      rules: result.rules.slice(0, 6),
      sources: result.sources,
      areas: result.areas.map(({ polygon, cell, ...rest }) => rest),
    };
  }
  if (name === 'search_waste_knowledge') {
    return { query: result.query, matches: result.matches?.slice(0, 4) };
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
  const rag = knowledgeContext(question, 4);
  let autoMap = null;
  let extra = '';
  const wasteQuestion = /منطق|مكب|طمر|ردم|حرق|ترميد|اختيار|اخترت|اخترنا|لماذا|ليش|شروط|معايير|اشتراطات|نفايات|اقتران|تنقيب|garbage|landfill|waste|burning|incineration|why|criteria|mining/i.test(question);
  if (rag.text) {
    extra += '\n\nمقتطفات موثقة من قاعدة المعرفة (RAG) لهذا السؤال. استخدمها للإجابة عن الشروط والأسباب واذكر اسم المصدر:\n' + rag.text;
  }
  if (wasteQuestion) {
    const areas = areasContext();
    if (areas) {
      extra += '\n\nالقيم المقاسة للمنطقتين الجديدتين من المشروع (استخدم قيم المنطقة التي يسأل عنها المستخدم مع الحد المطلوب والمصدر):\n' + areas;
      autoMap = { layer: 'garbage', areas: newGarbageAreas().areas };
    }
  }
  // Waste-area questions use the local model directly with the RAG context.
  // This is faster than the tool loop and keeps the answer on the sources.
  if (wasteQuestion) {
    const context = extra;
    let answer = '';
    try {
      const model = process.env.OLLAMA_MODEL || 'qwen3:4b';
      const response = await fetch('http://127.0.0.1:11434/api/chat', {
        method: 'POST', signal: AbortSignal.timeout(240000),
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model, messages: [
          { role: 'system', content: 'أنت مساعد مشروع نفايات نابلس. أجب بالعربية فقط بثلاث إلى خمس جمل. اذكر القيم المقاسة للمنطقة مع الحد المطلوب واسم المصدر بين قوسين، مثل: البعد عن الأبنية 1720 م (الحد 1500 م، هلال 2022). لا تكتب أي نص إنجليزي ولا تخترع أرقامًا. الحرق المكشوف ممنوع، والطمر والحرق مسموحان فقط في موقع مرخص وبموافقة سلطة جودة البيئة وتقييم أثر بيئي. الأرقام العددية شروط نموذج منشور وليست قانونًا وطنيًا موحدًا. /no_think' },
          { role: 'user', content: context + '\n\nالسؤال: ' + question },
        ], stream: false, think: false, options: { temperature: 0, num_ctx: 8192 } }),
      });
      if (response.ok) {
        const { message } = await response.json();
        answer = finalAnswer(message?.content ?? '');
      }
    } catch { /* try the smaller fallback model */ }
    if (arabicRatio(answer) < 0.5) {
      try {
        const clean = await plainAnswer(question, context);
        if (clean && arabicRatio(clean) >= 0.5) answer = clean;
      } catch { /* keep the extracted answer */ }
    }
    return { answer, map: autoMap, verification: null };
  }
  const system = SYSTEM_PROMPT + extra;
  const messages = [
    { role: 'system', content: system },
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
        body: JSON.stringify({model,messages,stream:false,think:false,options:{temperature:0,num_ctx:16384},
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
    if (!calls.length) {
      let answer = finalAnswer(message.content);
      if (arabicRatio(answer) < 0.5) {
        const context = (rag.text ? rag.text + '\n\n' : '') + areasContext();
        try {
          const clean = await plainAnswer(question, context);
          if (clean && arabicRatio(clean) >= 0.5) answer = clean;
        } catch { /* keep the extracted answer */ }
      }
      return { answer, map: map ?? autoMap, verification };
    }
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
    if (req.method === 'GET' && url.pathname === '/api/garbage-areas') {
      return json(newGarbageAreas());
    }
    if (req.method === 'GET' && url.pathname === '/api/knowledge') {
      const q = url.searchParams.get('q');
      if (q === null) return json(knowledgeCatalogue());
      const limit = Math.min(10, Math.max(1, Number(url.searchParams.get('limit')) || 5));
      return json(searchKnowledge(q, limit));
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
