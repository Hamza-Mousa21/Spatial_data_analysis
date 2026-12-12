import { createInterface } from 'node:readline';
import { tools, callTool } from './domain.mjs';
const send = (value) => process.stdout.write(JSON.stringify(value) + '\n');
for await (const line of createInterface({ input: process.stdin })) {
  let request;
  try { request = JSON.parse(line); } catch {
    send({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } });
    continue;
  }
  if (!Object.hasOwn(request ?? {}, 'id')) continue;
  const reply = { jsonrpc: '2.0', id: request.id };
  const { method, params } = request;
  if (method === 'initialize') reply.result = {
    protocolVersion: '2025-11-25', capabilities: { tools: {} }, serverInfo: { name: 'nablus-bin', version: '0.1.0' },
  };
  else if (method === 'ping') reply.result = {};
  else if (method === 'tools/list') reply.result = { tools };
  else if (method === 'tools/call') {
    try {
      const data = callTool(params?.name, params?.arguments);
      reply.result = { content: [{ type: 'text', text: JSON.stringify(data) }] };
    } catch (error) {
      reply.result = { isError: true, content: [{ type: 'text', text: error.message }] };
    }
  } else reply.error = { code: -32601, message: 'Method not found' };
  send(reply);
}
