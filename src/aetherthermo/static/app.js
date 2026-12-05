'use strict';
const $=id=>document.getElementById(id);
let snapshot='',selectedState=0;
let nonce='',templates={},revision=-1,projectId='',runId=null,job=null,lastResult=null,history=[],undo=[],redo=[];
const status=s=>{$('status').textContent=s};
async function api(path,method='GET',data){
  const res=await fetch('/api/v1/'+path,{method,headers:{'Content-Type':'application/json','X-Thermo-Nonce':nonce},...(data===undefined?{}:{body:JSON.stringify(data)})});
  const obj=await res.json();
  if(!res.ok)throw Error(obj.message||obj.error||JSON.stringify(obj.detail));return obj;
}
function draft(){return JSON.parse($('draft').value)}
function setDraft(exp,remember=true){
  if(remember&&$('draft').value){undo.push($('draft').value);if(undo.length>50)undo.shift();redo=[]}
  $('draft').value=JSON.stringify(exp,null,2);snapshot=$('draft').value;$('title').textContent=exp.title;fields(exp);
}
function fields(exp){
  const box=$('fields');box.replaceChildren();
  for(const [key,val] of Object.entries(exp.parameters)){
    if(typeof val!=='number'&&typeof val!=='string')continue;
    const label=document.createElement('label'),input=document.createElement('input');
    label.textContent=key+' (SI where dimensional)';input.type=typeof val==='number'?'number':'text';input.step='any';input.value=val;
    input.addEventListener('change',()=>{try{const next=draft();next.parameters[key]=typeof val==='number'?Number(input.value):input.value;setDraft(next);status('Draft changed; run to update frozen result.')}catch(e){status(e.message)}});
    label.append(input);box.append(label);
  }
}
function selectTemplate(){
  setDraft(templates[$('template').value]);status('Template loaded; save or run.');
}
async function save(){
  const pid=$('pid').value;const exp=draft();
  const data=pid===projectId&&revision>=0?await api('projects/'+encodeURIComponent(pid),'PUT',{expected_revision:revision,experiment:exp}):await api('projects','POST',{id:pid,experiment:exp});
  revision=data.revision;projectId=pid;$('revision').textContent='Saved revision '+revision;return data;
}
async function poll(jid){
  for(;;){const x=await api('jobs/'+jid);if(x.state!=='running')return x;await new Promise(r=>setTimeout(r,200))}
}
async function draw(format='svg',download=false){
  if(!runId)throw Error('Run an experiment first');
  const current=runId;
  const x=await api('runs/'+current+'/exports','POST',{format,scene:{kind:$('scene').value,width:1600,height:900,theme:document.body.classList.contains('light')?'light':'dark',log_pressure:$('logp').checked,...(lastResult?.model_id==='slab'&&$('scene').value==='profile'?{frame:Number($('sample').value)}:{})},fps:30,seconds:2});
  const j=await poll(x.job_id);if(j.state!=='completed')throw Error(j.message||j.state);
  const url='/api/v1/artifacts/'+x.artifact_id;
  if(download){const a=document.createElement('a');a.href=url;a.download=x.artifact_id;a.click()}
  else if(current===runId){$('figure').src=url;$('figure').hidden=false}
}
async function showRun(id){runId=id;lastResult=await api('runs/'+id);$('result').textContent=JSON.stringify(lastResult,null,2);status(lastResult.status);$('figure').hidden=true;selectedState=0;showInteractive(true);if(lastResult.values)await draw()}
async function run(){
  if(job)throw Error('A job is already running');
  await save();
  const x=await api('projects/'+encodeURIComponent(projectId)+'/runs','POST',{revision});job=x.job_id;$('cancel').disabled=false;$('run').disabled=true;status('Running revision '+revision+'…');
  try{const j=await poll(job);if(j.state!=='completed'){status(j.state+': '+(j.message||''));return}
    addHistory(x.run_id,x.revision);$('history').value=x.run_id;await showRun(x.run_id);
  }finally{job=null;$('cancel').disabled=true;$('run').disabled=false}
}
function bind(id,fn){$(id).addEventListener('click',async()=>{try{await fn()}catch(e){status(e.message)}})}
bind('load',selectTemplate);bind('save',async()=>{await save();status('Saved.')});bind('open',async()=>{const p=await api('projects/'+encodeURIComponent($('pid').value));projectId=$('pid').value;revision=p.revision;setDraft(p.experiment);$('revision').textContent='Saved revision '+revision;history=[];$('history').replaceChildren();for(const x of await api('projects/'+encodeURIComponent(projectId)+'/runs'))addHistory(x.run_id,x.revision);if(history.length){$('history').value=history.at(-1);await showRun(history.at(-1))}});
bind('run',run);bind('cancel',async()=>{if(job)await api('jobs/'+job+'/cancel','POST',{})});bind('render',()=>{showInteractive();return draw()});
for(const f of ['svg','png','mp4','csv','npz'])bind(f,()=>draw(f,true));
bind('json',()=>{if(!lastResult)throw Error('No result');const url=URL.createObjectURL(new Blob([JSON.stringify(lastResult,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='result.json';a.click();URL.revokeObjectURL(url)});
bind('theme',()=>document.body.classList.toggle('light'));bind('undo',()=>{if(undo.length){redo.push($('draft').value);setDraft(JSON.parse(undo.pop()),false)}});bind('redo',()=>{if(redo.length){undo.push($('draft').value);setDraft(JSON.parse(redo.pop()),false)}});
bind('compare',async()=>{if(history.length<2)throw Error('Two runs required');$('result').textContent=JSON.stringify(await api('compare/'+history.at(-2)+'/'+history.at(-1)),null,2)});
$('history').addEventListener('change',()=>showRun($('history').value).catch(e=>status(e.message)));
$('draft').addEventListener('change',()=>{try{if(snapshot!==$('draft').value){undo.push(snapshot);redo=[];snapshot=$('draft').value}fields(draft());status('Draft changed; old result is frozen.')}catch(e){status(e.message)}});
(async()=>{try{nonce=(await api('session')).nonce;templates=await api('examples');for(const name of Object.keys(templates)){const o=document.createElement('option');o.value=name;o.textContent=name;$('template').append(o)}selectTemplate();const caps=await api('capabilities');$('ready').textContent='CPU · '+(caps.real_fluid_ready?'Real fluids ready':'Real fluids unavailable')+' · '+(caps.video_ready?'Video ready':'Video unavailable')}catch(e){status(e.message)}})();

function addHistory(id,rev){history.push(id);const o=document.createElement('option');o.value=id;o.textContent='Revision '+rev+' · '+id.slice(0,8);$('history').append(o)}
const fmt=x=>typeof x==='number'?Number(x.toPrecision(7)).toString():x??'—';
function table(host,headers,rows,click){
  host.replaceChildren();const t=document.createElement('table'),head=t.createTHead().insertRow();
  for(const name of headers){const th=document.createElement('th');th.textContent=name;head.append(th)}
  const body=t.createTBody();rows.forEach((row,i)=>{const tr=body.insertRow();row.forEach(x=>{const td=tr.insertCell();td.textContent=fmt(x)});if(click){tr.tabIndex=0;tr.setAttribute('aria-selected',String(i===selectedState));tr.addEventListener('click',()=>click(i));tr.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();click(i)}})}});host.append(t)
}
function showInteractive(reset=false){
  const v=lastResult?.values;$('interactive').hidden=!v;if(!v)return;
  $('liveplot').replaceChildren();$('state-table').replaceChildren();$('balance-table').replaceChildren();$('timebar').hidden=true;
  const states=v.states??(v.inlet&&v.outlet?[v.inlet,v.outlet]:[]);
  if(states.length){
    const select=i=>{selectedState=i;showInteractive()};
    table($('state-table'),['State','T (K)','p (Pa)','v (m³/kg)','h (J/kg)','s (J/kg K)','Phase'],states.map((x,i)=>['S'+(i+1),x.T,x.p,x.v,x.h,x.s,x.phase]),select);
    const axes={'cycle-pv':['v','p','v (m³/kg)','p (Pa)'],'cycle-ph':['h','p','h (J/kg)','p (Pa)'],'cycle-ts':['s','T','s (J/kg K)','T (K)']};
    const [x,y,xl,yl]=axes[$('scene').value]??axes['cycle-ts'];
    const paths=v.legs?.map(l=>({points:l.path??[l.inlet,l.outlet],dash:!l.path}))??(v.path?[{points:v.path,dash:false}]:[]);
    chart(paths,states,x,y,xl,yl,select,$('logp').checked&&y==='p');
    if(v.legs)table($('balance-table'),['Leg','Process','Heat (J/kg)','Work (J/kg)','Path'],v.legs.map((l,i)=>[i+1,l.kind,l.heat,l.work,l.path_type]));
  }else if(lastResult.model_id==='slab'){
    $('timebar').hidden=false;$('sample').max=v.times.length-1;if(reset)$('sample').value=0;
    const i=Number($('sample').value);$('sample-label').textContent='t = '+fmt(v.times[i])+' s';
    chart([{points:v.x.map((x,j)=>({x,T:v.T[i][j]})),dash:false}],[],'x','T','Cell center (m)','T (K)');
    table($('state-table'),['Cell center (m)','T (K)'],v.x.map((x,j)=>[x,v.T[i][j]]));
  }
  if(v.residuals?.length){const d=document.createElement('div');$('balance-table').append(d);table(d,['Residual','Value','Tolerance','Units','Pass'],v.residuals.map(x=>[x.name,x.value,x.tolerance,x.units,x.passed]))}
}
function chart(paths,states,x,y,xl,yl,select,log=false){
  const transform=a=>log?Math.log10(a):a;
  const all=[...paths.flatMap(p=>p.points),...states].filter(p=>Number.isFinite(p[x])&&Number.isFinite(transform(p[y])));
  if(!all.length)return;let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
  for(const p of all){xmin=Math.min(xmin,p[x]);xmax=Math.max(xmax,p[x]);ymin=Math.min(ymin,transform(p[y]));ymax=Math.max(ymax,transform(p[y]))}
  const dx=xmax-xmin||1,dy=ymax-ymin||1;const X=a=>65+510*(a-xmin)/dx,Y=a=>240-200*(transform(a)-ymin)/dy;
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 640 290');svg.setAttribute('role','img');svg.setAttribute('aria-label',xl+' versus '+yl);
  function node(tag,attrs,txt){const el=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))el.setAttribute(k,String(v));if(txt!==undefined)el.textContent=txt;svg.append(el);return el}
  for(let i=0;i<=4;i++){const xx=65+i*510/4,yy=240-i*200/4;node('line',{x1:xx,x2:xx,y1:40,y2:240,stroke:'currentColor',opacity:.12});node('line',{x1:65,x2:575,y1:yy,y2:yy,stroke:'currentColor',opacity:.12});node('text',{x:xx,y:257,'text-anchor':'middle',fill:'currentColor','font-size':10},fmt(xmin+i*dx/4));node('text',{x:59,y:yy+3,'text-anchor':'end',fill:'currentColor','font-size':10},fmt(log?10**(ymin+i*dy/4):ymin+i*dy/4))}
  node('text',{x:320,y:280,'text-anchor':'middle',fill:'currentColor','font-size':12},xl);node('text',{x:65,y:22,fill:'currentColor','font-size':12},yl+(log?' · log':''));
  for(const p of paths){let segment=[];const flush=()=>{if(segment.length>1)node('polyline',{points:segment.join(' '),fill:'none',stroke:'#42b8d5','stroke-width':2.5,'stroke-dasharray':p.dash?'7 5':'none'});segment=[]};for(const q of p.points){if(Number.isFinite(q[x])&&Number.isFinite(transform(q[y])))segment.push(X(q[x])+','+Y(q[y]));else flush()}flush()}
  states.forEach((p,i)=>{if(!Number.isFinite(p[x])||!Number.isFinite(transform(p[y])))return;const c=node('circle',{cx:X(p[x]),cy:Y(p[y]),r:i===selectedState?7:4,fill:'#f6a96b',stroke:'currentColor',tabindex:0,role:'button','aria-label':'Select state S'+(i+1)});c.addEventListener('click',()=>select(i));c.addEventListener('keydown',e=>{if(e.key==='Enter')select(i)});node('text',{x:X(p[x])+8,y:Y(p[y])-8,fill:'currentColor','font-size':11},'S'+(i+1))});
  $('liveplot').append(svg);
}
$('sample').addEventListener('input',()=>showInteractive());
$('scene').addEventListener('change',()=>showInteractive());
$('logp').addEventListener('change',()=>showInteractive());
