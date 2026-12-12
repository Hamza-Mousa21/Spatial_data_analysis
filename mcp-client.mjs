import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';

export async function withMcp(operation) {
  const processPath = fileURLToPath(new URL('./mcp.mjs', import.meta.url));
  const child = spawn(process.execPath, [processPath], {stdio:['pipe','pipe','ignore']});
  const pending = new Map();
  let nextId = 0;
  const fail = error => {
    for (const reject of pending.values()) reject(error);
    pending.clear();
  };
  child.on('error', fail);
  child.stdin.on('error', fail);
  child.on('exit', () => fail(new Error('خادم MCP غير متاح.')));
  createInterface({input:child.stdout}).on('line', line => {
    const response = JSON.parse(line);
    pending.get(response.id)?.(response.error ? new Error(response.error.message) : response.result);
  });
  function send(method,params,id){
    child.stdin.write(JSON.stringify({jsonrpc:'2.0',id,method,params})+'\n');
  }
  function request(method,params){
    return new Promise((resolve,reject) => {
      const id = ++nextId;
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error('انتهت مهلة خادم MCP.'));
      }, 5000);
      pending.set(id,result=>{
        clearTimeout(timeout);
        pending.delete(id);
        if (result instanceof Error) reject(result);
        else resolve(result);
      });
      send(method,params,id);
    });
  }
  try{
    await request('initialize',{protocolVersion:'2025-11-25',capabilities:{},clientInfo:{name:'nablus-bin-web',version:'0.1.0'}});
    send('notifications/initialized');
    return await operation(request);
  }finally{
    child.stdin.end();
    child.kill();
  }
}
