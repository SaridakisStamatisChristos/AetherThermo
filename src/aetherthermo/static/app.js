'use strict';
const $=id=>document.getElementById(id);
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
  $('draft').value=JSON.stringify(exp,null,2);$('title').textContent=exp.title;fields(exp);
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
  const x=await api('runs/'+current+'/exports','POST',{format,scene:{kind:$('scene').value,width:1600,height:900,theme:document.body.classList.contains('light')?'light':'dark'},fps:30,seconds:2});
  const j=await poll(x.job_id);if(j.state!=='completed')throw Error(j.message||j.state);
  const url='/api/v1/artifacts/'+x.artifact_id;
  if(download){const a=document.createElement('a');a.href=url;a.download=x.artifact_id;a.click()}
  else if(current===runId){$('figure').src=url;$('figure').hidden=false}
}
async function showRun(id){runId=id;lastResult=await api('runs/'+id);$('result').textContent=JSON.stringify(lastResult,null,2);status(lastResult.status);$('figure').hidden=true;if(lastResult.values)await draw()}
async function run(){
  if(job)throw Error('A job is already running');
  await save();
  const x=await api('projects/'+encodeURIComponent(projectId)+'/runs','POST',{revision});job=x.job_id;$('cancel').disabled=false;$('run').disabled=true;status('Running revision '+revision+'…');
  try{const j=await poll(job);if(j.state!=='completed'){status(j.state+': '+(j.message||''));return}
    history.push(x.run_id);const o=document.createElement('option');o.value=x.run_id;o.textContent='Revision '+x.revision+' · '+x.run_id.slice(0,8);$('history').append(o);$('history').value=x.run_id;await showRun(x.run_id);
  }finally{job=null;$('cancel').disabled=true;$('run').disabled=false}
}
function bind(id,fn){$(id).addEventListener('click',async()=>{try{await fn()}catch(e){status(e.message)}})}
bind('load',selectTemplate);bind('save',async()=>{await save();status('Saved.')});bind('open',async()=>{const p=await api('projects/'+encodeURIComponent($('pid').value));projectId=$('pid').value;revision=p.revision;setDraft(p.experiment);$('revision').textContent='Saved revision '+revision});
bind('run',run);bind('cancel',async()=>{if(job)await api('jobs/'+job+'/cancel','POST',{})});bind('render',()=>draw());
for(const f of ['svg','png','mp4'])bind(f,()=>draw(f,true));
bind('json',()=>{if(!lastResult)throw Error('No result');const url=URL.createObjectURL(new Blob([JSON.stringify(lastResult,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='result.json';a.click();URL.revokeObjectURL(url)});
bind('theme',()=>document.body.classList.toggle('light'));bind('undo',()=>{if(undo.length){redo.push($('draft').value);setDraft(JSON.parse(undo.pop()),false)}});bind('redo',()=>{if(redo.length){undo.push($('draft').value);setDraft(JSON.parse(redo.pop()),false)}});
bind('compare',async()=>{if(history.length<2)throw Error('Two runs required');$('result').textContent=JSON.stringify(await api('compare/'+history.at(-2)+'/'+history.at(-1)),null,2)});
$('history').addEventListener('change',()=>showRun($('history').value).catch(e=>status(e.message)));
$('draft').addEventListener('change',()=>{try{fields(draft());status('Draft changed; old result is frozen.')}catch(e){status(e.message)}});
(async()=>{try{nonce=(await api('session')).nonce;templates=await api('examples');for(const name of Object.keys(templates)){const o=document.createElement('option');o.value=name;o.textContent=name;$('template').append(o)}selectTemplate();const caps=await api('capabilities');$('ready').textContent='CPU · '+(caps.real_fluid_ready?'Real fluids ready':'Real fluids unavailable')+' · '+(caps.video_ready?'Video ready':'Video unavailable')}catch(e){status(e.message)}})();
