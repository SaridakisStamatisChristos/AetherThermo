'use strict';
const $=id=>document.getElementById(id);
let snapshot='',selectedState=0,comparison=null,viewGeneration=0,renderGeneration=0,compareGeneration=0,refinement=null,playTimer=null;
let nonce='',templates={},invalidTemplates={},running=false,editing=false,revision=-1,projectId='',runId=null,job=null,lastResult=null,history=[],undo=[],redo=[];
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
    label.textContent=key+' (SI where dimensional)';input.type=typeof val==='number'?'number':'text';input.step='any';input.value=val;input.id='param-'+key;label.htmlFor=input.id;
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
  if(projectId!==pid){clearView();history=[];$('history').replaceChildren();$('compare-run').replaceChildren();}
  revision=data.revision;projectId=pid;$('revision').textContent='Saved revision '+revision;return data;
}
async function poll(jid){
  for(;;){const x=await api('jobs/'+jid);if(x.state!=='running')return x;await new Promise(r=>setTimeout(r,200))}
}
async function draw(format='svg',download=false){
  const generation=viewGeneration,renderTicket=download?renderGeneration:++renderGeneration;
  if(!runId)throw Error('Run an experiment first');
  const current=runId;
  const x=await api('runs/'+current+'/exports','POST',{format,scene:{kind:$('scene').value,width:$('layout').value==='portrait'?1080:1600,height:$('layout').value==='portrait'?1920:900,transparent:$('transparent').checked,theme:document.body.classList.contains('light')?'light':'dark',log_pressure:$('logp').checked,...(lastResult?.model_id==='slab'&&$('scene').value==='profile'?{frame:Number($('sample').value)}:{})},fps:30,seconds:2});
  const j=await poll(x.job_id);if(j.state!=='completed')throw Error(j.message||j.state);
  const url='/api/v1/artifacts/'+x.artifact_id;
  if(download){const a=document.createElement('a');a.href=url;a.download=x.artifact_id;a.click()}
  else if(current===runId&&generation===viewGeneration&&renderTicket===renderGeneration){$('figure').src=url;$('figure').hidden=false}
}
async function showRun(id){const generation=++viewGeneration;const value=await api('runs/'+id);if(generation!==viewGeneration)return;runId=id;lastResult=value;comparison=null;refinement=null;++compareGeneration;$('comparison-note').textContent='';$('result').textContent=JSON.stringify(lastResult,null,2);status(lastResult.status+(lastResult.project?.revision!==undefined&&lastResult.project.revision!==revision?' · frozen older revision':''));$('figure').hidden=true;selectedState=0;showInteractive(true);if(lastResult.values&&['VALID','VALID_WITH_WARNINGS','PARTIAL_DOMAIN'].includes(lastResult.status))await draw()}
async function run(){
  if(running||editing)throw Error('Another project operation is already running');
  running=true;lockProject(true);status('Saving run input…');
  try{const saved=await save();const pid=projectId;
    const x=await api('projects/'+encodeURIComponent(pid)+'/runs','POST',{revision:saved.revision});job=x.job_id;$('cancel').disabled=false;status('Running revision '+revision+'…');
    const j=await poll(job);if(j.state!=='completed'){status(j.state+': '+(j.message||''));return}
    addHistory(x.run_id,x.revision);$('history').value=x.run_id;await showRun(x.run_id);
  }finally{job=null;running=false;$('cancel').disabled=true;lockProject(false)}
}
function bind(id,fn){$(id).addEventListener('click',async()=>{try{await fn()}catch(e){status(e.message)}})}
function lockProject(locked){
  for(const id of ['run','save','open','pid','history'])$(id).disabled=locked;
}
async function projectOperation(fn){
  if(running||editing)throw Error('Another project operation is already running');
  editing=true;lockProject(true);
  try{await fn()}finally{editing=false;lockProject(false)}
}
function clearView(){
  ++viewGeneration;++compareGeneration;runId=null;lastResult=null;comparison=null;refinement=null;
  $('figure').hidden=true;$('result').textContent='';$('comparison-note').textContent='';$('interactive').hidden=true;
}
bind('load',selectTemplate);
bind('save',()=>projectOperation(async()=>{await save();status('Saved.')}));
bind('open',()=>projectOperation(async()=>{
  const pid=$('pid').value;
  const [p,rows]=await Promise.all([api('projects/'+encodeURIComponent(pid)),api('projects/'+encodeURIComponent(pid)+'/runs')]);
  clearView();projectId=pid;revision=p.revision;setDraft(p.experiment);
  $('revision').textContent='Saved revision '+revision;history=[];$('history').replaceChildren();$('compare-run').replaceChildren();
  for(const x of rows)addHistory(x.run_id,x.revision);
  if(history.length){$('history').value=history.at(-1);await showRun(history.at(-1))}else status('Saved project has no runs.');
}));
bind('run',run);bind('cancel',async()=>{if(job)await api('jobs/'+job+'/cancel','POST',{})});bind('render',()=>{showInteractive();return draw()});
for(const f of ['svg','png','mp4','csv','npz'])bind(f,()=>draw(f,true));
bind('json',()=>{if(!lastResult)throw Error('No result');const url=URL.createObjectURL(new Blob([JSON.stringify(lastResult,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='result.json';a.click();URL.revokeObjectURL(url)});
bind('theme',()=>document.body.classList.toggle('light'));bind('undo',()=>{if(undo.length){redo.push($('draft').value);setDraft(JSON.parse(undo.pop()),false)}});bind('redo',()=>{if(redo.length){undo.push($('draft').value);setDraft(JSON.parse(redo.pop()),false)}});
bind('compare',async()=>{
  if(history.length<2||!lastResult)throw Error('Two runs required');
  const generation=viewGeneration,ticket=++compareGeneration,current=runId,other=$('compare-run').value||history.filter(x=>x!==current).at(-1);
  if(!other||other===current)throw Error('Select a different run');
  const mode=$('model-difference').checked?'model_difference':'strict';
  const [detail,prior]=await Promise.all([api('compare/'+other+'/'+current+'?policy='+mode),api('runs/'+other)]);
  if(current!==runId||generation!==viewGeneration||ticket!==compareGeneration)return;
  comparison=prior;
  $('comparison-note').textContent='Overlay: current (cyan) / comparison (violet). '+detail.warnings.join(' ');
  $('result').textContent=JSON.stringify(detail,null,2);showInteractive();
});
bind('clear-comparison',()=>{++compareGeneration;comparison=null;$('comparison-note').textContent='';if(lastResult)$('result').textContent=JSON.stringify(lastResult,null,2);showInteractive()});
bind('play',()=>{
  if(playTimer){clearInterval(playTimer);playTimer=null;$('play').textContent='Play samples';return}
  if(!lastResult?.values?.times)throw Error('No physical timeline');
  $('play').textContent='Pause';playTimer=setInterval(()=>{
    if(!lastResult?.values?.times||$('timebar').hidden){clearInterval(playTimer);playTimer=null;$('play').textContent='Play samples';return}
    const s=$('sample');s.value=(Number(s.value)+1)%(Number(s.max)+1);showInteractive();
  },200)
});
bind('invalid-load',()=>{const name=$('invalid-template').value;if(!invalidTemplates[name])throw Error('Diagnostic fixtures not ready');setDraft(invalidTemplates[name]);status('Intentional invalid example; run to inspect its diagnostic.')});
$('history').addEventListener('change',()=>showRun($('history').value).catch(e=>status(e.message)));
$('draft').addEventListener('change',()=>{try{if(snapshot!==$('draft').value){undo.push(snapshot);redo=[];snapshot=$('draft').value}fields(draft());status('Draft changed; old result is frozen.')}catch(e){status(e.message)}});
(async()=>{try{nonce=(await api('session')).nonce;templates=await api('examples');for(const name of Object.keys(templates)){const o=document.createElement('option');o.value=name;o.textContent=name;$('template').append(o)}selectTemplate();invalidTemplates=await api('invalid-examples');for(const name of Object.keys(invalidTemplates)){const o=document.createElement('option');o.value=name;o.textContent=name;$('invalid-template').append(o)}$('invalid-load').disabled=false;const caps=await api('capabilities');$('ready').textContent='CPU · '+(caps.real_fluid_ready?'Real fluids ready':'Real fluids unavailable')+' · '+(caps.video_ready?'Video ready':'Video unavailable')}catch(e){status(e.message)}})();

function addHistory(id,rev){history.push(id);const o=document.createElement('option');o.value=id;o.textContent='Revision '+rev+' · '+id.slice(0,8);$('history').append(o);$('compare-run').append(o.cloneNode(true))}
const fmt=x=>typeof x==='number'?Number(x.toPrecision(7)).toString():x??'—';
function table(host,headers,rows,click){
  host.replaceChildren();const t=document.createElement('table'),head=t.createTHead().insertRow();
  for(const name of headers){const th=document.createElement('th');th.textContent=name;head.append(th)}
  const body=t.createTBody();rows.forEach((row,i)=>{const tr=body.insertRow();row.forEach(x=>{const td=tr.insertCell();td.textContent=fmt(x)});if(click){tr.tabIndex=0;tr.setAttribute('aria-selected',String(i===selectedState));tr.addEventListener('click',()=>click(i));tr.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();click(i)}})}});host.append(t)
}
function showInteractive(reset=false){
  const v=lastResult?.values;$('interactive').hidden=!lastResult;if(!lastResult)return;
  const other=comparison?.values;
  $('refine').hidden=lastResult.model_id!=='slab'||!v;
  $('convergence-plot').replaceChildren();
  $('schematic').replaceChildren();$('residual-plot').replaceChildren();$('model-diagnostics').replaceChildren();
  $('liveplot').replaceChildren();$('state-table').replaceChildren();$('balance-table').replaceChildren();$('timebar').hidden=true;
  if(!v){diagnosticLinks(lastResult.diagnostics);return;}
  const states=v.states??(v.inlet&&v.outlet?[v.inlet,v.outlet]:[]);
  if(states.length){
    const select=i=>{selectedState=i;showInteractive()};
    table($('state-table'),['State','T (K)','p (Pa)','v (m³/kg)','h (J/kg)','s (J/kg K)','Phase'],states.map((x,i)=>['S'+(i+1),x.T,x.p,x.v,x.h,x.s,x.phase]),select);
    const axes={'cycle-pv':['v','p','v (m³/kg)','p (Pa)'],'cycle-ph':['h','p','h (J/kg)','p (Pa)'],'cycle-ts':['s','T','s (J/kg K)','T (K)']};
    const [x,y,xl,yl]=axes[$('scene').value]??axes['cycle-ts'];
    const getPaths=(z,color)=>z?.legs?.map(l=>({points:l.path??[l.inlet,l.outlet],dash:!l.path,color}))??(z?.path?[{points:z.path,dash:false,color}]:[]);
    const paths=[...getPaths(v,'#42b8d5'),...getPaths(other,'#a997f5')];
    chart(paths,states,x,y,xl,yl,select,$('logp').checked&&y==='p');
    if(v.legs){schematic(v);table($('balance-table'),['Leg','Process','Heat (J/kg)','Work (J/kg)','Path'],v.legs.map((l,i)=>[i+1,l.kind,l.heat,l.work,l.path_type]));}
  }else if(lastResult.model_id==='slab'||lastResult.model_id==='lumped'){
    $('timebar').hidden=false;$('sample').max=v.times.length-1;if(reset)$('sample').value=0;
    const i=Number($('sample').value);$('sample-label').textContent='t = '+fmt(v.times[i])+' s';
    if(lastResult.model_id==='slab'){
      const paths=[{points:v.x.map((x,j)=>({x,T:v.T[i][j]})),dash:false}];
      if(other?.x){const j=other.times.indexOf(v.times[i]);if(j>=0)paths.push({points:other.x.map((x,k)=>({x,T:other.T[j][k]})),dash:true,color:'#a997f5'})}
      chart(paths,[],'x','T','Cell center (m)','T (K)');
      table($('state-table'),['Cell center (m)','T (K)'],v.x.map((x,j)=>[x,v.T[i][j]]));
      const d=document.createElement('p');d.textContent='Solver '+v.method+' · actual max Δt '+fmt(v.actual_max_dt)+' s · explicit limit '+fmt(v.explicit_stability_limit_s)+' s · steps '+v.steps+' · inward boundary flux (W): '+v.boundary_inward_W[i].map(fmt).join(', ');$('model-diagnostics').append(d);
      if(refinement){chart([{points:refinement.times.map((t,j)=>({t,e:refinement.l2_K[j]}))},{points:refinement.times.map((t,j)=>({t,e:refinement.max_abs_K[j]})),dash:true,color:'#f6a96b'}],[],'t','e','Time (s)','Grid sensitivity (K)',null,false,$('convergence-plot'));const note=document.createElement('p');note.textContent=refinement.interpretation+' · '+refinement.coarse_N+' → '+refinement.fine_N+' cells';$('model-diagnostics').append(note)}
    }else{
      chart([{points:v.times.slice(0,i+1).map((t,j)=>({t,T:v.T[j]})),dash:false}],[],'t','T','Time (s)','T (K)');
      table($('state-table'),['Time (s)','Temperature (K)','Heat (J)','Storage (J)'],[[v.times[i],v.T[i],v.heat[i],v.storage[i]]]);
    }
  }else if(lastResult.model_id==='sweep'||lastResult.model_id==='saturation'){
    const sat=lastResult.model_id==='saturation';const getPaths=(z,color)=>!z?[]:(sat?[z.liquid,z.vapor]:[z]).map((g,i)=>({points:g.rows.map(r=>r.valid?{x:sat?r.state.s:r.coordinate,y:sat?r.state.T:r.state.h}:{x:null,y:null}),dash:!!i,color}));
    chart([...getPaths(v,'#42b8d5'),...getPaths(other,'#a997f5')],[],'x','y',sat?'Entropy (J/kg K)':'Sweep coordinate (SI)',sat?'Temperature (K)':'Enthalpy (J/kg)');
    const rows=sat?[...v.liquid.rows,...v.vapor.rows]:v.rows;
    table($('state-table'),['Coordinate','Valid','Phase / status'],rows.map(r=>[r.coordinate,r.valid,r.valid?r.state.phase:r.status]));
  }else if(lastResult.model_id==='exchanger'&&v.profile){
    const getPaths=(z,alt)=>!z?.profile?[]:['hot_K','cold_K'].map((k,i)=>({points:z.profile.coordinate.map((x,j)=>({x,T:z.profile[k][j]})),dash:alt,color:alt?'#a997f5':i?'#42b8d5':'#f6a96b'}));
    chart([...getPaths(v,false),...getPaths(other,true)],[],'x','T','Normalized conductance','Temperature (K)');
    table($('state-table'),['Heat rate (W)','Hot outlet (K)','Cold outlet (K)','Terminal ΔT 1 (K)','Terminal ΔT 2 (K)'],[[v.heat_rate,v.T_hot_out,v.T_cold_out,...v.terminal_differences]]);$('model-diagnostics').textContent=v.configuration==='counterflow'?'Hot → / cold ←; terminal pairs: hot inlet − cold outlet, hot outlet − cold inlet.':'Hot → / cold →; terminal pairs: inlet − inlet, outlet − outlet.';
  }else if(lastResult.model_id==='resistance'){
    chart([{points:v.temperatures.map((T,x)=>({x,T})),dash:false}],[],'x','T','Interface index (schematic)','Temperature (K)');
    const arrow=v.heat_rate>0?'→':v.heat_rate<0?'←':'—';$('model-diagnostics').textContent='Heat flow '+arrow+' '+fmt(Math.abs(v.heat_rate))+' W (positive to right)';
    table($('state-table'),['Resistance','K/W','Inward-side flux (W/m²)','Outward-side flux (W/m²)'],v.resistances.map((x,i)=>[v.resistance_labels[i],x,...v.heat_flux[i]]));
  }
  diagnosticLinks(lastResult.diagnostics);
  if(v.residuals?.length){const d=document.createElement('div');$('balance-table').append(d);table(d,['Residual','Value','Tolerance','Units','Pass'],v.residuals.map(x=>[x.name,x.value,x.tolerance,x.units,x.passed]));const points=v.residuals.map((r,i)=>({x:v.times?.length===v.residuals.length?v.times[i]:i+1,y:Math.abs(r.value)/r.tolerance}));chart([{points,dash:false,color:'#f6a96b'},{points:[{x:points[0].x,y:1},{x:points.at(-1).x,y:1}],dash:true,color:'#a997f5'}],[],'x','y',v.times?.length===v.residuals.length?'Time (s)':'Residual index','|Residual| / tolerance',null,false,$('residual-plot'))}
}
function chart(paths,states,x,y,xl,yl,select,log=false,host=$('liveplot')){
  const transform=a=>Number.isFinite(a)&&(!log||a>0)?(log?Math.log10(a):a):NaN;
  const all=[...paths.flatMap(p=>p.points),...states].filter(p=>Number.isFinite(p[x])&&Number.isFinite(transform(p[y])));
  if(!all.length)return;let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
  for(const p of all){xmin=Math.min(xmin,p[x]);xmax=Math.max(xmax,p[x]);ymin=Math.min(ymin,transform(p[y]));ymax=Math.max(ymax,transform(p[y]))}
  const dx=xmax-xmin||1,dy=ymax-ymin||1;const X=a=>65+510*(a-xmin)/dx,Y=a=>240-200*(transform(a)-ymin)/dy;
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 640 290');svg.setAttribute('role','img');svg.setAttribute('aria-label',xl+' versus '+yl);
  function node(tag,attrs,txt){const el=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))el.setAttribute(k,String(v));if(txt!==undefined)el.textContent=txt;svg.append(el);return el}
  for(let i=0;i<=4;i++){const xx=65+i*510/4,yy=240-i*200/4;node('line',{x1:xx,x2:xx,y1:40,y2:240,stroke:'currentColor',opacity:.12});node('line',{x1:65,x2:575,y1:yy,y2:yy,stroke:'currentColor',opacity:.12});node('text',{x:xx,y:257,'text-anchor':'middle',fill:'currentColor','font-size':12},fmt(xmin+i*dx/4));node('text',{x:59,y:yy+3,'text-anchor':'end',fill:'currentColor','font-size':12},fmt(log?10**(ymin+i*dy/4):ymin+i*dy/4))}
  node('text',{x:320,y:280,'text-anchor':'middle',fill:'currentColor','font-size':12},xl);node('text',{x:65,y:22,fill:'currentColor','font-size':12},yl+(log?' · log':''));
  for(const p of paths){let segment=[];const flush=()=>{if(segment.length===1){const [cx,cy]=segment[0].split(',');node('circle',{cx,cy,r:3,fill:p.color??'#42b8d5'})}else if(segment.length>1)node('polyline',{points:segment.join(' '),fill:'none',stroke:p.color??'#42b8d5','stroke-width':2.5,'stroke-dasharray':p.dash?'7 5':'none'});segment=[]};for(const q of p.points){if(Number.isFinite(q[x])&&Number.isFinite(transform(q[y])))segment.push(X(q[x])+','+Y(q[y]));else flush()}flush()}
  states.forEach((p,i)=>{if(!Number.isFinite(p[x])||!Number.isFinite(transform(p[y])))return;const c=node('circle',{cx:X(p[x]),cy:Y(p[y]),r:i===selectedState?7:4,fill:'#f6a96b',stroke:'currentColor',tabindex:0,role:'button','aria-label':'Select state S'+(i+1)});c.addEventListener('click',()=>select(i));c.addEventListener('keydown',e=>{if(e.key==='Enter')select(i)});node('text',{x:X(p[x])+8,y:Y(p[y])-8,fill:'currentColor','font-size':11},'S'+(i+1))});
  host.append(svg);
}
$('sample').addEventListener('input',()=>showInteractive());
$('scene').addEventListener('change',()=>showInteractive());
$('logp').addEventListener('change',()=>showInteractive());

function schematic(v){
  const host=$('schematic');const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 640 150');svg.setAttribute('role','img');svg.setAttribute('aria-label','Ordered cycle components with signed heat and work');
  const node=(tag,attrs,txt)=>{const el=document.createElementNS(ns,tag);for(const [k,val] of Object.entries(attrs))el.setAttribute(k,String(val));if(txt!==undefined)el.textContent=txt;svg.append(el);return el};
  const n=v.legs.length,dx=580/n;
  v.legs.forEach((l,i)=>{
    const x=30+i*dx;
    const box=node('rect',{x,y:30,width:dx-12,height:42,rx:5,fill:'none',stroke:l.from_state==='S'+(selectedState+1)?'#f6a96b':'#42b8d5',tabindex:0,role:'button','aria-label':'Select '+l.from_state});box.addEventListener('click',()=>{selectedState=i;showInteractive()});box.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();selectedState=i;showInteractive()}});
    node('text',{x:x+(dx-12)/2,y:48,'text-anchor':'middle',fill:'currentColor','font-size':11},l.kind);
    node('text',{x:x+(dx-12)/2,y:62,'text-anchor':'middle',fill:'currentColor','font-size':10},l.from_state+' → '+l.to_state);
    node('text',{x:x+(dx-12)/2,y:88,'text-anchor':'middle',fill:'#f6a96b','font-size':10},'q '+fmt(l.heat/1000)+' kJ/kg');
    node('text',{x:x+(dx-12)/2,y:102,'text-anchor':'middle',fill:'currentColor','font-size':10},'w '+fmt(l.work/1000)+' kJ/kg');
    if(i<n-1)node('text',{x:x+dx-9,y:55,fill:'currentColor','font-size':12},'→');
  });
  node('path',{d:'M 605 74 V 125 H 24 V 52 H 30',stroke:'currentColor',fill:'none','stroke-dasharray':'4 4'});
  node('text',{x:320,y:143,'text-anchor':'middle',fill:'currentColor','font-size':10},'Ordered topology (schematic); q into fluid, w out of fluid');
  host.append(svg)
}

function diagnosticLinks(diagnostics){
  for(const d of diagnostics??[]){
    const row=document.createElement('p');row.textContent=d.code+': '+d.message+' ';
    const params=lastResult?.input?.parameters??{};
    const key=/unstable|time.step|timestep/i.test(d.message)&&'dt' in params?'dt':Object.keys(params).find(k=>d.message.includes(k)&&k.length>2);
    const target=key&&$('param-'+key)?'param-'+key:'draft';
    const button=document.createElement('button');button.type='button';button.textContent=target==='draft'?'Inspect input JSON':'Inspect '+key;button.addEventListener('click',()=>{$(target).focus();$(target).scrollIntoView({block:'nearest'})});row.append(button);$('model-diagnostics').append(row)
  }
}
bind('refine',async()=>{
  if(lastResult?.model_id!=='slab'||!lastResult.qualified)throw Error('Run a valid slab first');
  const current=runId,generation=viewGeneration;
  $('refine').disabled=true;
  try{
    const x=await api('runs/'+current+'/refinement','POST',{});
    const j=await poll(x.job_id);if(j.state!=='completed')throw Error(j.message||j.state);
    const res=await fetch('/api/v1/artifacts/'+x.artifact_id);
    if(!res.ok)throw Error('Refinement artifact unavailable');
    const data=await res.json();
    if(current===runId&&generation===viewGeneration&&data.input_sha256===lastResult.input_sha256){refinement=data.values;showInteractive()}
  }finally{$('refine').disabled=false}
});
