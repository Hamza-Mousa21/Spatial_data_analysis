import React, {useEffect, useMemo, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import boundary from './data/boundary.json';
import sites from './data/allocated_sites.json';
import containers from './data/containers.json';
import routes from './data/planned_routes.json';
import stops from './data/planned_stops.json';
import roads from './data/roads.json';
import depot from './data/depot.json';
import proposed from './data/planned_coverage.json';
import population from './data/pop_grid.json';
import governorate from './data/nablus_governorate.json';
import './style.css';

const initialPlaces = {transfer:{name:'محطة الصيرفي',point:[35.30566,32.23814]},landfill:{name:'مكب زهرة الفنجان',point:[35.207831,32.379858]}};
const trucks = [...new Set(routes.features.map(f => f.properties.truck))].sort((a,b)=>a-b);
const stopByNode = new Map(stops.features.map(f=>[String(f.properties.node),f.properties]));
const tripKey = p => [p.truck,p.wave,p.trip].join('-');
const number = n => Intl.NumberFormat('ar-PS',{maximumFractionDigits:1}).format(n);
const world=256*2**14;
const mercator=lat=>world*(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2;
const origin=[world*(35.2+180)/360,mercator(32.39)];
const xy=([lon,lat])=>[world*(lon+180)/360-origin[0],mercator(lat)-origin[1]];
const fromXY=([x,y])=>[ (x+origin[0])*360/world - 180, Math.atan(Math.sinh(Math.PI*(1 - 2*(y+origin[1])/world)))*180/Math.PI ];
function StreetMap({view}){
  const [x,y,w,h]=view;
  const z=Math.max(3,Math.min(19,Math.round(14+Math.log2(1000/w))));
  const size=256*2**(14-z), tiles=[];
  for(let col=Math.floor((x+origin[0])/size);col<=Math.floor((x+w+origin[0])/size);col++){
    for(let row=Math.floor((y+origin[1])/size);row<=Math.floor((y+h+origin[1])/size);row++){
      if(col<0||row<0||col>=2**z||row>=2**z)continue;
      tiles.push(<image key={z+'-'+col+'-'+row} x={col*size-origin[0]} y={row*size-origin[1]} width={size} height={size} href={'https://tile.openstreetmap.org/'+z+'/'+col+'/'+row+'.png'}/>);
    }
  }
  return tiles;
}
const line = coords => coords.map(p=>xy(p).join(',')).join(' ');
const pxLine = points => points.map(p=>p[0]+','+p[1]).join(' ');
const lines = g => g.type === 'LineString' ? [g.coordinates] : g.type === 'Polygon' || g.type === 'MultiLineString' ? g.coordinates : g.coordinates.flat();
// Direction arrows along a route, and a start and end marker.
function Arrows({geometry,step=45,className='route-arrow'}){
  const marks=[];
  for(const part of lines(geometry)){
    const points=part.map(xy);
    let carry=step*0.5;
    for(let i=1;i<points.length;i++){
      const [x1,y1]=points[i-1],[x2,y2]=points[i];
      const length=Math.hypot(x2-x1,y2-y1);
      if(!length)continue;
      let at=carry;
      while(at<length){
        const x=x1+(x2-x1)*at/length,y=y1+(y2-y1)*at/length;
        const angle=Math.atan2(y2-y1,x2-x1)*180/Math.PI;
        marks.push(<polygon key={marks.length} points="-4,-2.4 4,0 -4,2.4" transform={'translate('+x+' '+y+') rotate('+angle+')'} className={className}/>);
        at+=step;
      }
      carry=at-length;
    }
  }
  return <g>{marks}</g>;
}
function RouteEnds({geometry,endLabel}){
  const parts=lines(geometry).filter(part=>part.length);
  if(!parts.length)return null;
  const start=xy(parts[0][0]);
  const lastPart=parts[parts.length-1];
  const finish=xy(lastPart.at(-1));
  // The area route returns to the depot, so the last point equals the first.
  // In that case mark the last stop before the return.
  const loops=Math.hypot(finish[0]-start[0],finish[1]-start[1])<3 && lastPart.length>1;
  const end=loops?xy(lastPart[0]):finish;
  return <g>
    <circle cx={start[0]} cy={start[1]} r={13} className="route-start-halo"/>
    <circle cx={start[0]} cy={start[1]} r={7} className="route-start"><title>بداية المسار</title></circle>
    <text x={start[0]} y={start[1]-18} textAnchor="middle" className="route-end-label">بداية</text>
    <circle cx={end[0]} cy={end[1]} r={13} className="route-end-halo"/>
    <circle cx={end[0]} cy={end[1]} r={7} className="route-end"><title>نهاية المسار</title></circle>
    <text x={end[0]} y={end[1]-18} textAnchor="middle" className="route-end-label">{loops?(endLabel||'آخر وقفة'):(endLabel||'نهاية')}</text>
  </g>;
}
const initialView = extent([[35.210,32.198],[35.325,32.255]]);
const mapLayers = [
  ['governorate','حدود محافظة نابلس','#64748b'],
  ['boundary','حدود نابلس','#7a8a7c'],['structural','المخطط الهيكلي · استخدامات الأرض','#5b6f9c'],
  ['population','كثافة السكان التقديرية','#e19749'],
  ['roads','شبكة الطرق','#a2a89f'],['sites','الحاويات المقترحة','#247f72'],
  ['route','خط الجولة','#0b5f57'],['stops','وقفات الجمع','#017a91'],
  ['calculated','المسار المحسوب','#7946a4'],['destinations','وجهات التفريغ','#865825'],
  ['areas','مناطق الخدمة','#b4472b'],['area-route','مسار المنطقة','#0f766e'],
  ['garbage','مناطق النفايات الكلية الجديدة','#c2410c'],
];
const coverNames = {open_unmapped:'أرض مفتوحة',scrub:'شجيرات حرجية',quarry:'محجر',industrial:'صناعي',agriculture:'زراعي'};
function extent(points,pad=45){
  const coords=points.map(xy);
  if(!coords.length)return initialView;
  const xs=coords.map(p=>p[0]),ys=coords.map(p=>p[1]);
  return [Math.min(...xs)-pad,Math.min(...ys)-pad,Math.max(...xs)-Math.min(...xs)+2*pad,Math.max(...ys)-Math.min(...ys)+2*pad];
}
const statusText = {done:'تم الجمع',blocked:'تعذّر الوصول'};
const areaColors = ['#b4472b','#0f766e','#7c3aed','#b45309','#1d4ed8','#15803d'];
const areaColor = id => areaColors[(Number(id)-1) % areaColors.length];
// Structural plan classes, grouped from the GeoMOLG land use names.
const planGroups = [
  [/البلدة القديمة/,'البلدة القديمة'],[/سكن أ/,'سكن أ'],[/سكن ب/,'سكن ب'],[/سكن ج/,'سكن ج'],
  [/مركز تجاري/,'مركز تجاري رئيسي'],[/تجاري/,'تجاري'],[/صناع|حرفي|محاجر/,'صناعي وحرفي'],
  [/مباني عامة|سفارات|محطة تنقية|مواقف/,'مباني عامة وخدمات'],[/حدائق|حديقة|خضراء|حرم|واد/,'مناطق خضراء'],
  [/أثار|آثار/,'آثار'],[/مقابر/,'مقابر'],[/مخيمات/,'مخيمات'],[/زراعي|زراعية/,'زراعي'],
  [/شارع/,'شوارع'],[/اراضي دولة/,'أراضي دولة'],
];
const planColors = {'البلدة القديمة':'#8a4b2a','سكن أ':'#1f7a4d','سكن ب':'#4e9c6a','سكن ج':'#8cc39c',
  'مركز تجاري رئيسي':'#b02418','تجاري':'#e0723f','صناعي وحرفي':'#7c3aed','مباني عامة وخدمات':'#1d4ed8',
  'مناطق خضراء':'#3f9e4f','آثار':'#a16207','مقابر':'#6b7280','مخيمات':'#b91c1c','زراعي':'#a3a02c',
  'شوارع':'#8a8f87','أراضي دولة':'#0e7490','غير محدد':'#7a8a7c'};
const planClass = name => (planGroups.find(([re])=>re.test(name))||[null,'غير محدد'])[1];
const metresPerPixel = 360/world*111320*Math.cos(32.22*Math.PI/180);
async function api(path, options) {
  const response = await fetch('/api/'+path,options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
function App(){
  const [tab,setTab] = useState('planning');
  const [truck,setTruck] = useState(trucks[0]);
  const [trip,setTrip] = useState('');
  const [selected,setSelected] = useState(null);
  const [status,setStatus] = useState({});
  const [saving,setSaving] = useState(false);
  const [places,setPlaces] = useState(initialPlaces);
  const [disposal,setDisposal] = useState([]);
  const [alternative,setAlternative] = useState(0);
  const [view,setView] = useState(initialView);
  const drag = useRef(null);
  const moved = useRef(false);
  const [hidden,setHidden] = useState({population:true,roads:true,structural:true});
  const [info,setInfo] = useState(null);
  const [verification,setVerification] = useState(null);
  const [highlighted,setHighlighted] = useState([]);
  const [areas,setAreas] = useState([]);
  const [areaPath,setAreaPath] = useState(null);
  const [trackStep,setTrackStep] = useState(0);
  const [areaBusy,setAreaBusy] = useState(false);
  const [hiddenAreas,setHiddenAreas] = useState([]);
  const [areaPick,setAreaPick] = useState(null);
  const [areaInfo,setAreaInfo] = useState(null);
  const [disposalTo,setDisposalTo] = useState('transfer');
  const [disposalInfo,setDisposalInfo] = useState(null);
  const [startMode,setStartMode] = useState(false);
  const [startNode,setStartNode] = useState(null);
  const [startCoord,setStartCoord] = useState(null);
  const [pathTarget,setPathTarget] = useState(null);
  const [pathInfo,setPathInfo] = useState(null);
  const areaShown = id => !hiddenAreas.includes(id);
  const toggleArea = id => setHiddenAreas(previous => previous.includes(id) ? previous.filter(item=>item!==id) : [...previous,id]);
  const visible = id=>!hidden[id];
  const show = (...ids)=>setHidden(previous=>({...previous,...Object.fromEntries(ids.map(id=>[id,false]))}));
  const [problem,setProblem] = useState('');
  const [busy,setBusy] = useState(false);
  const [question,setQuestion] = useState('');
  const [answer,setAnswer] = useState('');
  const [layer,setLayer] = useState('sites');
  const [plan,setPlan] = useState(null);
  const [planBusy,setPlanBusy] = useState(false);
  const [planError,setPlanError] = useState('');
  const [planTry,setPlanTry] = useState(0);
  const [base,setBase] = useState(150);
  const [comparison,setComparison] = useState(200);
  const [waste,setWaste] = useState(null);
  const [wasteError,setWasteError] = useState('');
  useEffect(()=>{api('places').then(setPlaces).catch(()=>{});},[]);
  useEffect(()=>{api('areas').then(data=>setAreas(data.areas)).catch(()=>{});},[]);
  useEffect(()=>{api('garbage-areas').then(setWaste).catch(e=>setWasteError(e.message));},[]);
  useEffect(()=>{
    if(hidden.structural||plan||planBusy) return;
    setPlanBusy(true);setPlanError('');
    api('structural-plan').then(data=>{setPlan(data);setProblem('');}).catch(()=>setPlanError('تعذّر تحميل المخطط الهيكلي')).finally(()=>setPlanBusy(false));
  },[hidden.structural,planTry]);
  // Zones of the approved structural plan, with the shapes prepared for the map.
  const planZones = useMemo(()=>{
    if(!plan?.features) return null;
    return plan.features.map((f,i)=>{
      const name=f.properties?.land_use||'غير محدد';
      const outer=f.geometry?.coordinates?.[0];
      if(!outer||outer.length<4) return null;
      const ring=outer.map(xy);
      let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity,area=0;
      for(const [x,y] of ring){if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;}
      for(let k=0;k<ring.length;k++){const [ax,ay]=ring[k],[bx,by]=ring[(k+1)%ring.length];area+=ax*by-bx*ay;}
      const cls=planClass(name);
      return {id:i,name,cls,color:planColors[cls],ring,box:[x0,y0,x1,y1],dunum:Math.abs(area/2)*metresPerPixel**2/1000,
        year:f.properties?.approval_year||null};
    }).filter(Boolean);
  },[plan]);
  useEffect(()=>{
    if(saving) return;
    let disposed=false;
    const refresh=()=>api('progress').then(data=>{if(!disposed)setStatus(data);}).catch(()=>{});
    refresh();
    const timer=setInterval(refresh,5000);
    return ()=>{disposed=true;clearInterval(timer);};
  },[saving]);
  // Points to step through on the area route: depot start, each stop, depot end.
  const track = useMemo(()=>{
    if(!areaPath) return null;
    const parts=lines(areaPath).filter(part=>part.length);
    if(!parts.length) return null;
    const world=[xy(parts[0][0])];
    for(const part of parts) world.push(xy(part.at(-1)));
    return world;
  },[areaPath]);
  useEffect(()=>{ setTrackStep(0); },[track]);
  useEffect(()=>{
    if(!track||!track[trackStep]) return;
    const [tx,ty]=track[trackStep];
    setView(([x,y,w,h])=>[tx-w/2,ty-h/2,w,h]);
  },[trackStep,track]);
  const trackLabel = !track ? '' : trackStep<=0 ? 'نقطة الانطلاق' : trackStep>=track.length-1 ? 'نهاية المسار' : 'الوقفة '+number(trackStep)+' من '+number(track.length-2);
  const trips = routes.features.filter(f=>f.properties.truck===truck);
  const route = trips.find(f=>tripKey(f.properties)===trip)||trips[0];
  const key = tripKey(route.properties);
  const ordered = useMemo(()=>stops.features.filter(f=>tripKey(f.properties)===key).sort((a,b)=>a.properties.seq-b.properties.seq),[key]);
  const next = ordered.find(f=>!status[key+'-'+f.properties.seq]);
  const active = ordered.find(f=>f.properties.seq===selected)||next||ordered[0];
  const done = Object.values(status).filter(s=>s==='done').length;
  const blocked = Object.values(status).filter(s=>s==='blocked').length;
  function resetMap(mode){setInfo(null);setVerification(null);setHighlighted([]);setDisposal([]);setAlternative(0);setAreaPath(null);setAreaPick(null);setAreaInfo(null);setHiddenAreas([]);setView(mode==='transfer'?extent(Object.values(places).map(p=>p.point)):initialView);setProblem('');}
  function selectTruck(n, wave, tripNumber){
    setTruck(n);setTrip(wave && tripNumber ? tripKey({truck:n,wave,trip:tripNumber}) : '');setSelected(null);setTab('driver');resetMap();
  }
  async function changeStatus(seq,value){
    setSaving(true);setProblem('');
    try{
      const data=await api('progress',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:key+'-'+seq,status:value||null})});
      setStatus(data);setSelected(null);
    }catch(e){setProblem(e.message);}finally{setSaving(false);}
  }
  async function routeTo(mode, from, to) {
    setBusy(true);setProblem('');setDisposal([]);setAlternative(0);
    try{
      const options = mode === 'local'
        ? await api('local-route?'+new URLSearchParams({from,to}))
        : await api('disposal?'+new URLSearchParams({mode,from:from?.join(',')||''}));
      setDisposal(options);show('calculated');
      setView(extent(options.flatMap(o=>lines(o.geometry)).flat()));
    }catch(e){setProblem(e.message);}finally{setBusy(false);}
  }
  function routeFromLocation() {
    if (!navigator.geolocation) {setProblem('المتصفح ما بيدعم تحديد الموقع.');return;}
    setBusy(true);setProblem('');
    navigator.geolocation.getCurrentPosition(({coords})=>routeTo('transfer',[coords.longitude,coords.latitude]),()=>{setProblem('تعذّر تحديد الموقع. اختار وقفة على الخريطة لحساب الطريق منها.');setBusy(false);},{timeout:10000});
  }
  const areaPoints = list=>list.flatMap(a=>lines(a.polygon.geometry)).flat();
  async function showAreas(){
    setAreaBusy(true);setProblem('');
    try{
      const data=await api('areas');
      setTab('planning');resetMap();setAreas(data.areas);show('areas');setLayer('sites');
      setAnswer('عدد مناطق الخدمة '+number(data.areas.length)+'، وتحتاج '+number(data.trucksPerShift)+' شاحنة في الوردية الواحدة.');
      const points=areaPoints(data.areas);
      if(points.length)setView(extent(points));
    }catch(e){setProblem(e.message);}finally{setAreaBusy(false);}
  }
  async function pickArea(id){
    setAreaPick(id);setAreaInfo(null);setAreaPath(null);setDisposal([]);setDisposalInfo(null);setProblem('');
    if(!id){setHiddenAreas([]);setHidden(previous=>({...previous,sites:false}));return;}
    // Show only the chosen area, and zoom to it with its truck route.
    setHiddenAreas(areas.filter(a=>a.id!==id).map(a=>a.id));
    try{
      const data=await api('area-route?'+new URLSearchParams({area:id,count:areas.length}));
      setAreaInfo(data);setAreaPath(data.geometry);show('areas','area-route','roads');
      setHidden(previous=>({...previous,sites:true}));
      const found=areas.find(a=>a.id===id);
      const points=[...(found?lines(found.polygon.geometry).flat():[]),...lines(data.geometry).flat()];
      if(points.length)setView(extent(points,140));
      setInfo([found?.name||('منطقة '+id),number(data.containers)+' حاوية · '+number(data.minutes)+' دقيقة']);
    }catch(e){setProblem(e.message);}
  }
  async function showDisposal(){
    if(!areaPick)return;
    setAreaBusy(true);setProblem('');
    try{
      const data=await api('area-disposal?'+new URLSearchParams({area:areaPick,to:disposalTo}));
      setDisposalInfo(data);setDisposal([{geometry:data.geometry}]);setAlternative(0);show('calculated');
      const points=[...lines(data.geometry).flat(),...(areaPath?lines(areaPath).flat():[])];
      if(points.length)setView(extent(points,140));
    }catch(e){setProblem(e.message);}finally{setAreaBusy(false);}
  }
  async function computePath(){
    if(!startNode||!pathTarget)return;
    setAreaBusy(true);setProblem('');
    try{
      const area=areas.find(a=>a.id===pathTarget);
      const data=await api('route-between?'+new URLSearchParams({startNode,endNode:area?.nearestNode}));
      setPathInfo(data);setDisposal([{geometry:data.geometry}]);setAlternative(0);show('calculated');
      const points=lines(data.geometry).flat();
      if(points.length)setView(extent(points,120));
    }catch(e){setProblem(e.message);}finally{setAreaBusy(false);}
  }
  async function ask(e){
    e.preventDefault();
    return runAsk(question);
  }
  async function runAsk(text){
    setBusy(true);setAnswer('');
    try{
      const result=await api('assistant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:text,startNode,startCoord})});
      setAnswer(result.answer);
      if(result.map?.truck){
        selectTruck(result.map.truck,result.map.wave,result.map.trip);
        show('route','stops');
        const found=routes.features.filter(f=>f.properties.truck===result.map.truck &&
          (result.map.wave===undefined||f.properties.wave===result.map.wave) &&
          (result.map.trip===undefined||f.properties.trip===result.map.trip));
        setView(extent(found.flatMap(f=>lines(f.geometry)).flat()));
      } else if(result.map?.layer==='areas'){
        setTab('planning');resetMap();setAreas(result.map.areas||[]);show('areas');setLayer('sites');
        const points=areaPoints(result.map.areas||[]);
        if(points.length)setView(extent(points));
      } else if(result.map?.layer==='area-route'){
        setTab('planning');setAreaPath(null);setAreaInfo(null);setLayer('sites');show('areas','area-route');
        if(!areas.length&&result.map.areas?.length)setAreas(result.map.areas);
        const id=result.map.areas?.[0]?.id;
        if(id)await pickArea(id);
      } else if(result.map?.layer==='line'&&result.map.geometry){
        setTab('planning');resetMap();setDisposal([{geometry:result.map.geometry}]);show('calculated');
        const points=lines(result.map.geometry).flat();
        if(points.length)setView(extent(points,120));
      } else if(result.map?.layer==='destinations'){
        setTab('transfer');resetMap('transfer');show('destinations');
        setView(extent(Object.values(places).map(p=>p.point)));
      } else if(result.map?.layer==='garbage'){
        setTab('planning');show('garbage');
        const list=result.map.areas||[];
        if(list.length)setView(extent(list.flatMap(a=>lines(a.polygon).flat()),160));
      }
      else if(result.map?.layer){
        setTab('planning');setLayer(result.map.layer==='coverage'?'coverage':'sites');resetMap();
        show('sites');
        if(result.map.nodes?.length){
          setHighlighted(result.map.nodes);
          setView(extent(sites.features.filter(f=>result.map.nodes.includes(f.properties.node)).map(f=>f.geometry.coordinates)));
        }
        if(result.map.first&&result.map.second){setBase(result.map.first);setComparison(result.map.second);}
      }
      if(result.verification)setVerification(result.verification);
    }catch(e){setAnswer(e.message);}finally{setBusy(false);}
  }
  async function verifyCurrent(){
    setBusy(true);setProblem('');setVerification(null);
    try{
      const report=await api('verify-route?'+new URLSearchParams({truck,wave:route.properties.wave,trip:route.properties.trip,geometry:'1'}));
      setVerification(report);show('stops','route');setView(extent(lines(route.geometry).flat()));
    }catch(error){setProblem(error.message);}finally{setBusy(false);}
  }
  const checkedTrip=verification?.truck===truck&&verification.checked.find(item=>item.wave===route.properties.wave&&item.trip===route.properties.trip);
  const gapStops=new Set(checkedTrip ? checkedTrip.gaps.flatMap(gap=>[gap.from,gap.to]) : []);
  async function showCheckedTrip(item){
    const nextKey=tripKey({truck:verification.truck,wave:item.wave,trip:item.trip});
    const found=routes.features.find(f=>tripKey(f.properties)===nextKey);
    if(!found)return;
    setTruck(verification.truck);setTrip(nextKey);setTab('driver');setSelected(null);setInfo(null);
    setDisposal([]);setProblem('');show('route','stops');
    setView(extent(lines(found.geometry).flat()));
    if(item.geometry)return;
    try{
      const report=await api('verify-route?'+new URLSearchParams({truck:verification.truck,wave:item.wave,trip:item.trip,geometry:'1'}));
      setVerification(previous=>previous?.truck!==report.truck ? previous : {...previous,checked:previous.checked.map(entry=>entry.wave===item.wave&&entry.trip===item.trip?report.checked[0]:entry)});
    }catch(error){setProblem(error.message);}
  }
  const following = active && ordered.find(f=>f.properties.seq>active.properties.seq && !status[key+'-'+f.properties.seq]);
  const c = route.properties;
  const coveragePoints = proposed.features.filter(f=>f.properties.rank<=comparison);
  const percent = rank=>proposed.features.find(f=>f.properties.rank===rank)?.properties.cum_pct ?? 0;
  const progress = ordered.filter(f=>status[key+'-'+f.properties.seq]==='done').length;
  const mark = (f, cls, action, label, r=5) => {
    const [cx,cy]=xy(f.geometry.coordinates);
    return <circle key={label} cx={cx} cy={cy} r={r} className={cls} onClick={action}><title>{label}</title></circle>;
  };
  function zoom(factor){setView(([x,y,w,h])=>[x+w*(1-factor)/2,y+h*(1-factor)/2,w*factor,h*factor]);}
  function startPan(e){
    if(e.button!==0 || e.target.closest('[data-identify], circle')) return;
    if(e.target.closest('[data-area]')) return;
    moved.current=false;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current={x:e.clientX,y:e.clientY};
  }
  // The map pans with pointer capture, so a plain click can land on the svg.
  // Find the area under the pointer before the click is lost.
  function mapClick(e){
    if(moved.current) return;
    if(startMode){
      const svg=e.currentTarget;
      const rect=svg.getBoundingClientRect();
      const [vx,vy,vw,vh]=view;
      const x=vx+(e.clientX-rect.left)/rect.width*vw;
      const y=vy+(e.clientY-rect.top)/rect.height*vh;
      const [lon,lat]=fromXY([x,y]);
      api('nearest-node?'+new URLSearchParams({lon,lat})).then(d=>{setStartNode(d.id);setStartCoord([lon,lat]);}).catch(err=>setProblem(err.message));
      return;
    }
    if(e.target.closest('circle, [data-identify]')) return;
    const under=document.elementsFromPoint(e.clientX,e.clientY).find(el=>el.matches?.('polygon[data-area]'));
    if(under)pickArea(Number(under.getAttribute('data-area')));
  }
  function pan(e){
    if(!drag.current) return;
    const bounds=e.currentTarget.getBoundingClientRect();
    const dx=e.clientX-drag.current.x,dy=e.clientY-drag.current.y;
    if(Math.abs(dx)+Math.abs(dy)>3) moved.current=true;
    drag.current={x:e.clientX,y:e.clientY};
    setView(([x,y,w,h])=>{
      const scale=Math.max(w/bounds.width,h/bounds.height);
      return [x-dx*scale,y-dy*scale,w,h];
    });
  }
  return <main>
    <header><div className="brand"><span className="logo">ن</span><div><strong>نابلس</strong><small>إدارة جمع النفايات</small></div></div>
      <nav>{[['driver','جولات الجمع'],['planning','تخطيط الحاويات'],['supervisor','متابعة الجمع'],['transfer','الترحيل']].map(([id,label])=><button key={id} className={tab===id?'current':''} onClick={()=>{setTab(id);setSelected(null);resetMap(id);}}>{label}</button>)}</nav>
    </header>
    <section className="heading"><div><h1>{{driver:'جولات جمع النفايات',planning:'تخطيط مواقع الحاويات',supervisor:'متابعة الجولات',transfer:'مسار الترحيل النهائي'}[tab]}</h1><p>{tab==='planning'?'المواقع المقترحة بناءً على توزيع السكان في نابلس.':'الحاويات، ترتيب الوقفات، ووجهة التفريغ.'}</p></div>
      <span className="tag">بيانات تخطيطية</span>
    </section>
    <div className="layout">
      <section className="map" aria-label="خريطة حاويات ومسارات نابلس">
        <div className="map-head"><b>خريطة عمليات نابلس</b><span>WGS 84</span></div>
        <div className="map-workspace">
          <svg viewBox={view.join(' ')} aria-label="خريطة طبقات نابلس" onPointerDown={startPan} onPointerMove={pan} onClick={mapClick} onLostPointerCapture={()=>{drag.current=null;}}>
            <StreetMap view={view}/>
            {visible('governorate') && governorate.features.flatMap(f=>lines(f.geometry)).map((p,i)=><polygon key={'gov'+i} points={line(p)} className="governorate"/>)} 
            {visible('boundary') && boundary.features.flatMap(f=>lines(f.geometry)).map((p,i)=><polygon key={i} points={line(p)} className="boundary"/>)}
            {visible('population') && population.features.filter(f=>f.properties.pop>0).map(f=>{
              const count=f.properties.pop;
              return <polygon key={f.properties.cell_id} points={line(f.geometry.coordinates[0])} className="pop-cell"
                fillOpacity={Math.min(.76,.15+count/500)} data-identify=""
                onClick={()=>setInfo(['خلية السكان',number(count)+' ساكنًا تقديريًا'])}/>;
            })}
            {visible('roads') && roads.map((p,i)=><polyline key={i} points={line(p)} className="road"/>)}
            {visible('structural') && planZones && planZones.filter(z=>z.box[0]<view[0]+view[2]&&z.box[2]>view[0]&&z.box[1]<view[1]+view[3]&&z.box[3]>view[1]).map(z=><polygon key={'plan'+z.id} points={pxLine(z.ring)} data-identify="" className="plan-zone" style={{fill:z.color,stroke:z.color}}
              onClick={()=>setInfo([z.name, number(z.dunum)+' دونم'+(z.year?' · مصدق '+z.year:'')])}><title>{z.name}</title></polygon>)}
            {visible('garbage') && waste?.areas?.map(a=>lines(a.polygon).map((p,i)=><polygon key={'garbage'+a.id+'-'+i} points={line(p)} data-identify="" className="waste-area" onClick={()=>setInfo([a.name,number(a.servedPopulation)+' نسمة · '+number(a.servedWasteKgDay)+' كغم/يوم ضمن '+number(a.serviceRadiusM)+' م · '+a.landUse])}><title>{a.name}</title></polygon>))}
            {visible('garbage') && waste?.areas?.map(a=>{const [cx,cy]=xy(a.center);return <g key={'garbage-label'+a.id}><circle cx={cx} cy={cy} r={5} className="waste-dot"><title>{a.name}</title></circle><text x={cx} y={cy-7} textAnchor="middle" className="waste-label">منطقة نفايات {number(a.id)}</text></g>;})}
            {visible('areas') && areas.filter(a=>areaShown(a.id)).map(a=>lines(a.polygon.geometry).map((p,i)=><polygon key={'area'+a.id+'-'+i} points={line(p)} data-area={a.id} className={areaPick===a.id?'area picked':'area'} style={{fill:areaColor(a.id),stroke:areaColor(a.id)}} onClick={()=>pickArea(a.id)}><title>{a.name}</title></polygon>))}
            {visible('area-route') && areaPath && lines(areaPath).map((p,i)=><polyline key={'arc'+i} points={line(p)} className="area-route-casing"/>)}
            {visible('area-route') && areaPath && lines(areaPath).map((p,i)=><polyline key={'ar'+i} points={line(p)} className={track && i<trackStep?'area-route done':'area-route'}/>)}
            {visible('area-route') && areaPath && <Arrows geometry={areaPath}/>}
            {visible('area-route') && areaPath && <RouteEnds geometry={areaPath}/>}
            {visible('area-route') && areaPath && track && track[trackStep] && <g><circle cx={track[trackStep][0]} cy={track[trackStep][1]} r={16} className="track-pulse"/><circle cx={track[trackStep][0]} cy={track[trackStep][1]} r={7} className="track-dot"><title>موقع الشاحنة</title></circle></g>}
            {startCoord && <circle cx={xy(startCoord)[0]} cy={xy(startCoord)[1]} r={8} className="start-point"><title>نقطة البداية</title></circle>}
            {visible('calculated') && disposal[alternative] && <Arrows geometry={disposal[alternative].geometry} className="route-arrow disposal-arrow"/>}
            {visible('sites') && (layer==='coverage'?coveragePoints:layer==='containers'?containers.features:sites.features).map((f,i)=>{
              const p=f.properties;
              const result=highlighted.includes(p.node);
              const describe=()=>{if(tab==='planning')setSelected(f);setInfo(['موقع مقترح '+number(i+1),p.rank ? number(p.gain)+' ساكنًا إضافيًا' : number(p.bins??p.bins_here)+' حاويات · '+number(p.pop)+' ساكنًا تقديريًا']);};
              return mark(f,result?'site result-site':tab==='driver'?'site muted-site':'site',describe,String(i+1),result?7:layer==='containers'?1.6:4);
            })}
            {tab==='driver' && visible('route') && lines(route.geometry).map((p,i)=><polyline key={'rc'+i} points={line(p)} className="area-route-casing"/>)} 
            {tab==='driver' && visible('route') && lines(route.geometry).map((p,i)=><polyline key={'r'+i} points={line(p)} className="area-route"/>)} 
            {tab==='driver' && visible('route') && <Arrows geometry={route.geometry}/>} 
            {tab==='driver' && visible('route') && checkedTrip?.geometry && lines(checkedTrip.geometry).map((p,i)=><polyline key={'v'+i} points={line(p)} className="verified-route"/>)}
            {tab==='driver' && visible('stops') && ordered.map(f=>mark(f,gapStops.has(f.properties.seq)?'stop gap':active===f?'active':'stop '+(status[key+'-'+f.properties.seq]||''),()=>{setSelected(f.properties.seq);setInfo(['وقفة '+number(f.properties.seq),number(f.properties.bins)+' حاويات']);},'وقفة '+f.properties.seq,active===f?7:4))}
            {visible('calculated') && disposal[alternative] && lines(disposal[alternative].geometry).map((p,i)=><polyline key={'dc'+i} points={line(p)} className="disposal-casing"/>)}
            {visible('calculated') && disposal[alternative] && lines(disposal[alternative].geometry).map((p,i)=><polyline key={'d'+i} points={line(p)} className="disposal"/>)}
            {visible('destinations') && Object.values(places).map(({point,name})=>mark({geometry:{coordinates:point}},'destination',()=>setInfo([name,point[1].toFixed(5)+'° N · '+point[0].toFixed(5)+'° E']),name,7))}
            {visible('destinations') && Object.values(places).map(p=>{const [x,y]=xy(p.point);return <text key={p.name} x={x-11} y={y-12} textAnchor="end" direction="ltr" className="place-label">{p.name}</text>;})}
            {visible('structural') && !planZones && (planError
              ? <g className="plan-wait plan-error"><text x={view[0]+view[2]/2} y={view[1]+view[3]/2-7} textAnchor="middle">{planError}</text><text x={view[0]+view[2]/2} y={view[1]+view[3]/2+13} textAnchor="middle" className="plan-hint">تحقق من الاتصال وأعد المحاولة</text></g>
              : <text x={view[0]+view[2]/2} y={view[1]+view[3]/2} textAnchor="middle" className="plan-wait">جاري تحميل المخطط الهيكلي…</text>)}
            {visible('areas') && areas.filter(a=>areaShown(a.id)).map(a=>{
              const ring=lines(a.polygon.geometry)[0];
              const [cx,cy]=xy([ring.reduce((s,p)=>s+p[0],0)/ring.length,ring.reduce((s,p)=>s+p[1],0)/ring.length]);
              return <text key={'label'+a.id} x={cx} y={cy} textAnchor="middle" className="area-label" onClick={()=>pickArea(a.id)} style={{cursor:'pointer'}}>{a.id}</text>;
            })}
            {tab==='driver' && visible('route') && <RouteEnds geometry={route.geometry} endLabel="نهاية الجولة"/>}
          </svg>
          <details className="layer-panel"><summary>طبقات الخريطة</summary>
            {mapLayers.map(([id,label,color])=><label key={id}><input type="checkbox" checked={visible(id)} onChange={()=>setHidden(previous=>({...previous,[id]:!previous[id]}))}/><i style={{background:color}}/>{label}</label>)}
            {visible('structural') && <details className="area-list"><summary>فئات المخطط الهيكلي</summary>
              {planZones
                ? <>
                  {[...new Set(planZones.map(z=>z.cls))].map(cls=>{
                    const count=planZones.filter(z=>z.cls===cls).length;
                    return <label key={cls}><i style={{background:planColors[cls]}}/>{cls} ({number(count)})</label>;
                  })}
                  <small>المصدر: المخططات الهيكلية المصدقة، وزارة الحكم المحلي (GeoMOLG).</small>
                </>
                : <>{planError
                  ? <><small className="plan-error-text">{planError}. تحقق من الاتصال بالإنترنت.</small><button className="plan-retry" onClick={()=>{setPlanError('');setPlanTry(n=>n+1);}}>إعادة المحاولة</button></>
                  : <small>{planBusy?'جاري تحميل المخطط الهيكلي…':'المخطط الهيكلي غير محمّل.'}</small>}</>}
            </details>}
            {areas.length>0&&<details className="area-list"><summary>مناطق الخدمة ({number(areas.length)})</summary>
              <div className="area-actions"><button onClick={()=>setHiddenAreas(areas.map(a=>a.id))}>إخفاء الكل</button><button onClick={()=>setHiddenAreas([])}>إظهار الكل</button></div>
              {areas.map(a=><label key={'area-toggle-'+a.id}><input type="checkbox" checked={areaShown(a.id)} onChange={()=>toggleArea(a.id)}/><i style={{background:areaColor(a.id)}}/>{a.id}. {a.name}</label>)}
            </details>}
          </details>
          {visible('area-route') && areaPath && <div className="route-legend"><span><i className="legend-start"/>بداية</span><span><i className="legend-end"/>آخر وقفة</span><span><i className="legend-line"/>المسار</span></div>}
          {tab==='driver' && visible('route') && <div className="route-legend"><span><i className="legend-start"/>بداية</span><span><i className="legend-end"/>نهاية الجولة</span><span><i className="legend-line"/>المسار</span></div>}
          {visible('area-route') && areaPath && track && <div className="track-panel"><button onClick={()=>setTrackStep(s=>Math.max(0,s-1))} disabled={trackStep<=0}>السابق</button><span>{trackLabel}</span><button onClick={()=>setTrackStep(s=>Math.min(track.length-1,s+1))} disabled={trackStep>=track.length-1}>التالي</button></div>}
          <div className="zoom"><button onClick={()=>zoom(.8)} aria-label="تكبير">+</button><button onClick={()=>zoom(1.25)} aria-label="تصغير">−</button><button onClick={()=>setView(tab==='transfer'?extent(Object.values(places).map(p=>p.point)):initialView)} aria-label="إعادة ضبط الخريطة">⌂</button></div>
          {info&&<div className="feature-info"><button onClick={()=>setInfo(null)} aria-label="إغلاق التفاصيل">×</button><b>{info[0]}</b><small>{info[1]}</small></div>}
        </div>
        <footer className="map-foot"><span>{visible('population')?'تدرّج برتقالي حسب تقدير السكان':'اضغط على نقطة لعرض تفاصيلها'}</span><a dir="ltr" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a></footer>
      </section>
      <aside>
        {tab==='driver' && <section className="card"><h2>جولات التوزيع الحالي</h2><p>{number(routes.features.length)} جولة مقترحة. رقم الشاحنة هون معرّف تخطيطي للجولة.</p><div className="fields"><label>الشاحنة<select value={truck} onChange={e=>selectTruck(Number(e.target.value))}>{trucks.map(n=><option key={n} value={n}>شاحنة {number(n)}</option>)}</select></label>
          <label>الجولة<select value={key} onChange={e=>{setTrip(e.target.value);setSelected(null);resetMap();}}>{trips.map(({properties:p})=><option key={tripKey(p)} value={tripKey(p)}>موجة {number(p.wave)} • رحلة {number(p.trip)}</option>)}</select></label></div>
          <div className="metrics"><div><b>{number(ordered.length)}</b><small>وقفة</small></div><div><b>{number(c.km)}</b><small>كم مخططة</small></div><div><b>{number(progress)}</b><small>تم جمعها</small></div></div>
          <p>{number(c.bins)} حاوية · {number(c.kg)} كغم تقديريًا · قيادة {number(c.driveMinutes ?? Math.ceil(c.km*3))} دقيقة · جمع {number(c.collectionMinutes ?? (ordered.length+2*c.bins))} دقيقة · المجموع {number(c.minutes ?? Math.ceil(c.km*3+10+ordered.length+2*c.bins))} دقيقة.</p>
          <p>نقطة البداية: مستودع بلدية نابلس · نقطة النهاية: آخر وقفة (وقفة {number(ordered.at(-1)?.properties.seq ?? ordered.length)}) ثم العودة إلى المستودع.</p>
          <p>وصلات ضيقة {number(c.narrowStreets ?? 0)} · إشارات مرور {number(c.trafficLights ?? 0)}. يتجنّبها المسار إذا وجد طريقًا بديلًا.</p>
          {active && <div className="next"><small>{active===next?'الوقفة التالية':'الوقفة المحددة'}</small><h3>وقفة {number(active.properties.seq)}</h3><p>{number(active.properties.bins)} حاويات · {statusText[status[key+'-'+active.properties.seq]]||'بانتظار الجمع'}</p>
          <div className="actions"><button disabled={saving} className="primary" onClick={()=>changeStatus(active.properties.seq,'done')}>تم الجمع</button><button disabled={saving} onClick={()=>changeStatus(active.properties.seq,'blocked')}>تعذّر الوصول</button>{status[key+'-'+active.properties.seq]&&<button disabled={saving} onClick={()=>changeStatus(active.properties.seq,'')}>إعادة فتح</button>}</div></div>}
          <details><summary>الوقفات بالترتيب</summary><ol>{ordered.map(f=><li key={f.properties.seq}><button onClick={()=>setSelected(f.properties.seq)}>وقفة {number(f.properties.seq)} · {statusText[status[key+'-'+f.properties.seq]]||'بانتظار الجمع'}</button></li>)}</ol></details>
          <button className="wide" disabled={busy} onClick={verifyCurrent}>تحقّق من اتصال مسار الجولة</button>
          <button className="wide" disabled={busy||!following} onClick={()=>routeTo('local',active.properties.node,following.properties.node)}>أقصر طريق للوقفة التالية</button>
          <button className="wide" disabled={busy||!active} onClick={()=>routeTo('transfer',active.geometry.coordinates)}>احسب طريق التفريغ من الوقفة إلى الصيرفي</button>
          <button className="wide" disabled={busy} onClick={routeFromLocation}>طريق التفريغ من موقعي</button>
          {ordered.length>0&&<p><a target="_blank" rel="noreferrer" href={'https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route='+encodeURIComponent([ordered.at(-1).geometry.coordinates,places.transfer.point].map(([lon,lat])=>lat+','+lon).join(';'))}>اتجاهات سيارة من آخر وقفة للصيرفي على OpenStreetMap</a></p>}
        </section>}
        {tab==='planning' && <section className="card"><h2>مواقع الحاويات</h2>{layer==='sites'&&<p>{number(sites.features.length)} موقعًا يخدم {number(sites.served)} ساكنًا تقديريًا. خارج نطاق الخدمة {number(sites.unserved)}.</p>}<label>الطبقة<select value={layer} onChange={e=>{setLayer(e.target.value);setSelected(null);}}><option value="sites">توزيع حسب السكان ضمن ١٥٠ مترًا</option><option value="containers">سيناريو المباني السابق</option><option value="coverage">مقارنة تغطية التوزيع الحالي</option></select></label>
          {layer==='coverage' && <div><div className="fields"><label>السيناريو الأول · {number(base)} موقع<input type="range" min="1" max={proposed.features.length} value={base} onChange={e=>setBase(Number(e.target.value))}/></label><label>السيناريو الثاني · {number(comparison)} موقع<input type="range" min="1" max={proposed.features.length} value={comparison} onChange={e=>{setSelected(null);setComparison(Number(e.target.value));}}/></label></div><p>{number(percent(base))}٪ ← {number(percent(comparison))}٪ · فرق {number(percent(comparison)-percent(base))} نقطة مئوية.</p><small>التغطية التقديرية ضمن ١٥٠ مترًا على شبكة الطرق الحالية. الخريطة تعرض السيناريو الثاني.</small></div>}
          {selected?.properties && layer==='coverage' && <div className="next"><p>الموقع {number(selected.properties.rank)} · يخدم {number(selected.properties.gain)} ساكنًا إضافيًا حسب النموذج.</p></div>}
          {layer==='sites'&&selected?.properties&&stopByNode.has(String(selected.properties.node))&&<button className="wide" onClick={()=>{
            const assigned=stopByNode.get(String(selected.properties.node));
            selectTruck(assigned.truck,assigned.wave,assigned.trip);setSelected(assigned.seq);show('route','stops');
            const assignedRoute=routes.features.find(f=>tripKey(f.properties)===tripKey(assigned));
            setView(extent(lines(assignedRoute.geometry).flat()));
          }}>افتح جولة الموقع المختار</button>}
          <div className="next waste-panel">
            <h3>مناطق النفايات الكلية الجديدة (طمر وحرق مرخص)</h3>
            {waste ? <>
              <p>{number(waste.areas.length)} مناطق داخل محافظة نابلس، اختيرت بقواعد الاقتران (Apriori) وبشروط من مصادر فلسطينية ومنشورة. الموقع للطمر الصحي والحرق الخاضع للرقابة، والحرق المكشوف ممنوع.</p>
              {waste.areas.map(a=><div key={a.id} className="waste-item">
                <b>{a.name}</b>
                <small>{number(a.distanceToNablusKm)} كم من مدينة نابلس · {coverNames[a.landCover]||a.landCover} · الميل {number(a.slopePercent)}٪ · البعد عن السكن {number(a.builtUpM)} م · عن الطريق الرئيسي {number(a.mainRoadM)} م · الأرض {number(a.areaHectares)} هكتار</small>
                <details><summary>الشروط المقاسة والمصادر</summary>
                  <ul className="criteria-list">{a.criteria.map(c=><li key={c.id} className={c.pass?'pass':'fail'}>{c.pass?'✓':'✗'} {c.label}: {c.measured} {c.unit} — المطلوب {c.requirement} <small>({c.sourceShort})</small></li>)}</ul>
                  {a.matchedRules?.length>0&&<small>قواعد الاقتران المطابقة: {a.matchedRules.join('؛ ')}</small>}
                </details>
                <button className="why-btn" onClick={()=>{const q='لماذا اخترت '+a.name+'؟';setQuestion(q);runAsk(q);}} disabled={busy}>اسأل المساعد: لماذا هذه المنطقة؟</button>
              </div>)}
              <button className="wide" onClick={()=>{show('garbage','governorate');setView(extent([...waste.areas.flatMap(a=>lines(a.polygon).flat()),...governorate.features.flatMap(f=>lines(f.geometry)).flat()],60));}}>أظهر المنطقتين وحدود المحافظة</button>
              <details><summary>أهم قواعد الاقتران (من {number(waste.ruleCount)})</summary>
                <ol>{waste.rules.slice(0,6).map((r,i)=><li key={i}><small>{r.antecedent.join(' + ')} ← {r.consequent.join(' + ')} · ثقة {number(r.confidencePercent)}٪ · رفع {number(r.lift)}</small></li>)}</ol>
                <small>الثقة = احتمال النتيجة عند تحقق الشرط. الرفع = قوة الارتباط. طرق Apriori على الخلايا المرشحة ({number(waste.transactions)} خلية ٥٠٠ م). الخلايا عالية الأولوية: {number(waste.highPriority?.cells ?? 0)}.</small>
              </details>
              <details><summary>المصادر والشروط القانونية</summary>
                <ul className="criteria-list">{waste.sources.map(s=><li key={s.id}><a href={s.url} target="_blank" rel="noreferrer">{s.short}</a> — {s.org} ({s.year}) <small>{s.type}</small></li>)}</ul>
                <small>الأرقام العددية (1500 م عن السكن، 100 م عن الأودية، 360 م عن الآبار والينابيع، 300 م عن الآثار، 500 م إلى 3 كم عن الطريق الرئيسي، الميل حتى 15٪) شروط نموذج منشور في الضفة الغربية وليست قانونًا وطنيًا موحدًا. المشروع يحتاج تقييم أثر بيئي وموافقة سلطة جودة البيئة. لا يوجد موقع مناسب داخل حدود مدينة نابلس (13.9 كم²) لأن أبعد أرض مفتوحة فيها تبعد 200 م فقط عن الأبنية.</small>
              </details>
              <small>المصدر: OpenStreetMap (المباني والطرق والأودية والآبار والينابيع والمحميات والآثار واستخدام الأرض)، حدود محافظة نابلس من OSM، الارتفاع والميل من Open-Meteo/Copernicus DEM، والشروط من المصادر المذكورة. النطاق التخطيطي دائرة نصف قطرها {number(waste.parameters?.planningRadiusM ?? 400)} م داخل المحافظة.</small>
            </> : <small>{wasteError||'جاري حساب مناطق النفايات…'}</small>}
          </div>
          <button className="wide" disabled={areaBusy} onClick={showAreas}>{areaBusy?'جاري التقسيم…':'قسّم المدينة إلى مناطق خدمة'}</button>
          {areas.length>0&&<p>{number(areas.length)} منطقة خدمة · {number(areas.reduce((s,a)=>s+(a.containers||0),0))} حاوية · {number(areas.reduce((s,a)=>s+(a.trucksAlone||0),0))} شاحنة إذا كان لكل منطقة شاحنة.</p>}
          {areas.length>0&&<div className="next">
            <label>اختار منطقة خدمة<select value={areaPick??''} onChange={e=>pickArea(Number(e.target.value)||null)}><option value="">—</option>{areas.map(a=><option key={a.id} value={a.id}>{a.id}. {a.name}</option>)}</select></label>
            {areaInfo?<div>
              <div className="metrics"><div><b>{number(areaInfo.containers)}</b><small>حاوية</small></div><div><b>{number(areaInfo.stops)}</b><small>وقفة</small></div><div><b>{number(areaInfo.tripsPerDay)}</b><small>رحلة</small></div></div>
              <p>{number(areaInfo.km)} كم · قيادة {number(areaInfo.driveMinutes)} دقيقة · جمع {number(areaInfo.collectionMinutes)} دقيقة · المجموع {number(areaInfo.minutes)} دقيقة.</p>
              <p>سعة الشاحنة {number(areaInfo.capacityKg)} كغم (نحو {number(areaInfo.capacityBins)} حاوية) · الوردية {number(areaInfo.shiftMinutes)} دقيقة · {number(areaInfo.trucksAlone)} شاحنة.</p>
              <p>{number(areaInfo.kg)} كغم يوميًا. الخط المتقطع على الخريطة هو مسار الشاحنة.</p>
              <p>وصلات ضيقة {number(areaInfo.narrowStreets)} · إشارات مرور {number(areaInfo.trafficLights)}. يتجنّبها المسار إذا وجد طريقًا بديلًا.</p>
              <div className="fields"><label>وجهة التفريغ<select value={disposalTo} onChange={e=>setDisposalTo(e.target.value)}><option value="transfer">محطة الصيرفي</option><option value="landfill">مكب زهرة الفنجان</option></select></label></div>
              <button className="wide" disabled={areaBusy} onClick={showDisposal}>طريق التفريغ من المنطقة</button>
              {disposalInfo&&<p>{number(disposalInfo.km)} كم · {number(disposalInfo.minutes)} دقيقة إلى {disposalInfo.destination}. كل المسار على الطرق، وينتهي عند أقرب نقطة من البوابة ({number(disposalInfo.gateMetres)} م).</p>}
              <div className="next">
                <button className="wide" onClick={()=>setStartMode(m=>!m)}>{startMode?'إلغاء تحديد البداية':'حدد نقطة البداية على الخريطة'}</button>
                {startMode&&<small>اضغط على الخريطة لتحديد نقطة البداية.</small>}
                {startNode&&<p>عقدة البداية: {startNode}</p>}
                {startNode&&areas.length>0&&<>
                  <label>المنطقة المستهدفة<select value={pathTarget??''} onChange={e=>setPathTarget(Number(e.target.value)||null)}><option value="">—</option>{areas.map(a=><option key={a.id} value={a.id}>{a.id}. {a.name}</option>)}</select></label>
                  <button className="wide" disabled={areaBusy||!pathTarget} onClick={computePath}>أقصر طريق من البداية إلى المنطقة</button>
                </>}
                {pathInfo&&<p>{number(pathInfo.km)} كم · {number(pathInfo.minutes)} دقيقة.</p>}
                {startNode&&<button className="wide" onClick={()=>{setStartNode(null);setStartCoord(null);setPathInfo(null);}}>مسح نقطة البداية</button>}
              </div>
            </div>:<p>اختار منطقة من القائمة أو اضغط على الخريطة لعرض مسار شاحنتها.</p>}
          </div>}
          {layer!=='coverage' && (selected?.properties ? <div className="next"><h3>الموقع المحدد</h3><p>{number(selected.properties.bins??selected.properties.bins_here)} حاويات · {number(selected.properties.pop)} ساكنًا تقديريًا</p></div>:<p>اختار نقطة من الخريطة لعرض عدد الحاويات والسكان المقدّر خدمتهم.</p>)}</section>}
        {tab==='supervisor' && <section className="card"><h2>حالة الوقفات المسجّلة</h2><div className="metrics"><div><b>{number(done)}</b><small>تم الجمع</small></div><div><b>{number(blocked)}</b><small>تعذّر الوصول</small></div><div><b>{number(stops.features.length-done-blocked)}</b><small>قيد الانتظار</small></div></div>
          <ul className="supervisor">{Object.entries(status).map(([id,state])=>{const [t,w,r,s]=id.split('-').map(Number);return <li key={id}><button onClick={()=>{selectTruck(t,w,r);setSelected(s);}}>شاحنة {number(t)} · وقفة {number(s)} · {statusText[state]}</button></li>;})}</ul></section>}
        {tab==='transfer' && <section className="card"><h2>من الصيرفي إلى زهرة الفنجان</h2><p>المواقع المبيّنة بإحداثيات منشورة تقريبية. مدخل الشاحنات قابل للتعديل من الخادم.</p><small>المسار على طرق المشروع حتى أقرب نقطة من بوابة المكب.</small><button className="primary wide" disabled={busy} onClick={()=>routeTo('landfill')}>احسب مسار الترحيل</button></section>}
        {verification&&<section className="card verification"><h2>فحص مسار الشاحنة {number(verification.truck)}</h2>
          {checkedTrip?.geometry&&<p className="verified-key">الخط الفيروزي يبيّن الوصلات المحسوبة على شبكة الطرق.</p>}
          <small>اتصال نقطة الانطلاق والوقفات باتجاه السير على شبكة المشروع. الفحص ما بيشمل طريق التفريغ أو القيود الميدانية للشاحنات.</small>
          <ul>{verification.checked.map(item=><li key={item.wave+'-'+item.trip}>
            <button onClick={()=>showCheckedTrip(item)}>موجة {number(item.wave)} · رحلة {number(item.trip)}</button> — {item.segments ? number(item.segments-item.gaps.length)+' من '+number(item.segments)+' وصلة متصلة' : 'لا توجد وصلات بين وقفتين للفحص'}
            {item.gaps.length>0&&<small>الوصلات المتعذّرة {item.gaps.map(g=>'من '+number(g.from)+' إلى '+number(g.to)).join('، ')}</small>}
          </li>)}</ul></section>}
        {problem&&<p role="alert" className="notice">{problem}</p>}
        {disposal.length>0&&<section className="card"><h2>طرق متاحة</h2><label>المسار<select value={alternative} onChange={e=>setAlternative(Number(e.target.value))}>{disposal.map((r,i)=><option value={i} key={i}>{i===0?'الأقصر بين الخيارات':'بديل '+number(i)} · {number(r.km)} كم {r.minutes!==null&&'· '+number(r.minutes)+' دقيقة'}</option>)}</select></label></section>}
        <section className="card assistant"><h2>المساعد بالعربي <span className="local-label">Ollama محلي</span></h2><form onSubmit={ask}><input aria-label="سؤال للمساعد" value={question} onChange={e=>setQuestion(e.target.value)} placeholder="تأكّد من مسار الشاحنة ٧" maxLength={1000}/><button className="primary" disabled={busy||!question.trim()}>اسأل</button></form>{answer&&<p aria-live="polite">{answer}</p>}</section>
      </aside>
    </div>
  </main>;
}
createRoot(document.getElementById('root')).render(<App/>);
