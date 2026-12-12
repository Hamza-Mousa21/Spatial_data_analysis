import {mkdirSync,readFileSync,renameSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {loadLayer} from './plan-data.mjs';

const stops = loadLayer('planned_stops').features;
const planId = createHash('sha256').update(JSON.stringify(stops.map(stop=>stop.properties))).digest('hex').slice(0,16);
const file = process.env.PROGRESS_FILE || fileURLToPath(new URL('./runtime/progress-'+planId+'.json',import.meta.url));
const valid = new Set(stops.map(({properties:p})=>[p.truck,p.wave,p.trip,p.seq].join('-')));
export function getProgress(){
  try{return JSON.parse(readFileSync(file,'utf8'));}
  catch(error){if(error.code==='ENOENT')return {};throw error;}
}
export function updateProgress({id,status}){
  if (!valid.has(id) || !['done','blocked',null].includes(status)) throw new Error('الوقفة أو الحالة غير صالحة.');
  const progress = getProgress();
  if (status===null) delete progress[id];
  else progress[id]=status;
  mkdirSync(dirname(file),{recursive:true,mode:0o700});
  writeFileSync(file+'.tmp',JSON.stringify(progress),{mode:0o600});
  renameSync(file+'.tmp',file);
  return progress;
}
