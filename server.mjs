import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { join, resolve, extname, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { places, disposalRoute, verifyTruckRoute } from './domain.mjs';
import { withMcp } from './mcp-client.mjs';
import { shortestRoad } from './local-routing.mjs';
import {getProgress,updateProgress} from './progress.mjs';
const root = fileURLToPath(new URL('./dist/', import.meta.url));
const mime = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json' };
// Rules adapted from the project assistant prompt in ai_assistant/app.py.
const SYSTEM_PROMPT = `
أنت مساعد تشغيل لمشروع نفايات نابلس. أجب بالعربية وبأسلوب واضح ومختصر.

قواعد مهمة:
1. استخدم الأدوات للحصول على بيانات المشروع الحقيقية. لا تخترع أرقامًا أو نتائج.
2. اذكر المسافة والوحدات عند توفرها (كم، م، دقيقة).
3. عند السؤال عن التحقق من مسار شاحنة، استخدم verify_truck_route قبل تأكيد أي شيء.
4. عند السؤال عن جولات شاحنة معينة، استخدم get_truck_route.
5. عند السؤال عن مواقع الحاويات أو تغطيتها، استخدم get_bin_sites أو compare_coverage.
6. عند السؤال عن وجهات التفريغ، استخدم get_disposal_destinations.
7. عند السؤال عن بيانات المشروع أو طبقاته أو حقوله، استخدم get_layer_catalogue.
8. عند السؤال عن إجمالي الحاويات أو السكان أو النفايات اليومية، استخدم get_container_summary. وعن ملخص الخطة، استخدم get_route_summary.
9. عند السؤال عن حالة وقفات اليوم، استخدم get_daily_status. وعن جدولة الشاحنات أو الوردية، استخدم schedule_trips.
10. عند السؤال عن مسافة أو طريق بين عقدتين على الشبكة، استخدم find_shortest_route.
11. وضّح أن المواقع والمسارات مقترحة، وأن التحقق يخص الاتصال بين الوقفات على شبكة المشروع، ولا يتحقق من قيود الشاحنات الميدانية أو طريق التفريغ.
12. لا تخترع حالة الوقفات، ولا تدّع أنك عرضت نتيجة على الخريطة إذا لم ترجع الأداة بيانات مكانية صالحة.
13. إذا كان المطلوب غير محدد، اطلب رقم الشاحنة أو رقم الجولة.

نموذج مدة الرحلة المنشور في المشروع (ai_assistant/build_shift_estimates.py): سرعة 20 كم/س، دقيقة لكل وقفة، دقيقتان لكل حاوية، زائد دقائق التفريغ. اذكر أنه تقدير ولا تحسبه إلا إذا طُلب.
`;

// Qwen3 can put its reasoning before the answer, even with think:false. Keep only the answer.
const finalAnswer = (content) => {
  const text = String(content ?? '');
  const marker = text.lastIndexOf('</think>');
  return (marker === -1 ? text : text.slice(marker + '</think>'.length)).trim();
};

async function ask(question) {
  return withMcp((request) => answerWithTools(question, request));
}
async function answerWithTools(question, request) {
  const {tools} = await request('tools/list');
  const messages = [
    { role: 'system', content: SYSTEM_PROMPT },
    { role: 'user', content: question },
  ];
  let map = null;
  let verification = null;
  for (let step = 0; step < 4; step++) {
    const model = process.env.OLLAMA_MODEL || 'qwen3:4b';
    let response;
    try {
      response = await fetch('http://127.0.0.1:11434/api/chat', {
        method: 'POST', signal: AbortSignal.timeout(120000),
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({model,messages,stream:false,think:false,
          tools: tools.map(t=>({type:'function',function:{name:t.name,description:t.description,parameters:t.inputSchema}}))}),
      });
    } catch {
      throw new Error('تعذّر الاتصال بـOllama المحلي. تأكد إنه شغّال.');
    }
    if (response.status===404) throw new Error('الموديل غير موجود في Ollama. نزّله بالأمر ollama pull '+model);
    if (!response.ok) throw new Error('Ollama تعذّر عليه الرد. تأكد إن الموديل يدعم استدعاء الأدوات.');
    const {message} = await response.json();
    if (!message) throw new Error('خدمة المساعد رجّعت ردًا فارغًا.');
    if (!message.tool_calls?.length) return { answer: finalAnswer(message.content), map, verification };
    messages.push(message);
    for (const call of message.tool_calls) {
      let result;
      try {
        const reply = await request('tools/call', {name:call.function.name, arguments:call.function.arguments});
        if (reply.isError) throw new Error(reply.content[0].text);
        result = JSON.parse(reply.content[0].text);
        if (call.function.name==='verify_truck_route') verification=result;
        if (call.function.name==='get_disposal_destinations') map={layer:'destinations'};
        if (result.truck) map = { truck: result.truck, wave: result.wave, trip: result.trip };
        if (result.layer) map = { layer: result.layer, first:result.first, second:result.second, nodes:result.sites?.map(f=>f.properties.node) };
      } catch (error) { result = { error: error.message }; }
      messages.push({ role: 'tool', tool_name: call.function.name, content: JSON.stringify(result) });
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
    if ((req.method === 'POST' && url.pathname === '/api/assistant') || (req.method === 'PATCH' && url.pathname === '/api/progress')) {
      let body = '';
      for await (const chunk of req) {
        body += chunk;
        if (body.length > 8192) return json({ error: 'السؤال طويل.' }, 413);
      }
      const payload = JSON.parse(body);
      if (req.method === 'PATCH') return json(updateProgress(payload));
      const { question } = payload;
      if (typeof question !== 'string' || !question.trim() || question.length > 1000) return json({ error: 'اكتب سؤالًا لحد ١٠٠٠ حرف.' }, 400);
      return json(await ask(question));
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
