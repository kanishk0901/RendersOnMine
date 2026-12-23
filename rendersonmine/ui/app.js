'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
 upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',
 external:'M14 4h6v6M20 4 10 14M10 5H4v15h15v-6',
 right:'m9 6 6 6-6 6',arrow:'M4 12h16m-6-6 6 6-6 6',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3',
 cpu:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 ram:'M2 6h20v11H2zM6 10v3m4-3v3m4-3v3m4-3v3M6 17v2m4-2v2m4-2v2m4-2v2',
 disk:'M3 13 6 5h12l3 8v6H3zM3 13h18m-4 3h1m-12 0h4',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 refresh:'M20 10a8 8 0 1 0-1 6m1-12v6h-6'
};
const icon=k=>'<i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[k]+'"/></svg></i>';
document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon));
const fact=(k,v,s='')=>'<div class="fact"><span>'+(s?icon(s):'')+esc(k)+'</span><strong>'+esc(v??'Unknown')+'</strong></div>';
const options=(a,selected)=>a.map(x=>'<option '+(x===selected?'selected':'')+' value="'+esc(x)+'">'+esc(x||'Any precision')+'</option>').join('');
const unit=v=>v==null?'Unknown':v+' GiB';
const num=v=>v.toLocaleString('en-US');
const time=r=>r.seconds==null?'—':Number(r.seconds.toFixed(2))+' s';
const pretty=s=>(s||'').replace('NVIDIA GeForce ','').replace(/ GPU$/,'').replaceAll('(R)','').replaceAll('(TM)','');
let api,info,system,profile,manual=false,active=0,page=0,searchId=0,requestId=0,current,noticeTimer,queryTimer;
const drop=$('drop');
function toast(message){
 $('toast').textContent=message;$('toast').hidden=false;clearTimeout(noticeTimer);
 noticeTimer=setTimeout(()=>$('toast').hidden=true,5000);
}
window.addEventListener('unhandledrejection',()=>{toast('Could not complete this action. Please try again.');$('workspace').classList.remove('busy')});
document.addEventListener('pointerdown',e=>{
 const b=e.target.closest('button:not(.plain):not(:disabled)');
 if(!b||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 const box=b.getBoundingClientRect(),w=2*Math.hypot(box.width,box.height),wave=document.createElement('i');
 wave.className='wave';Object.assign(wave.style,{width:w+'px',height:w+'px',left:e.clientX-box.left-w/2+'px',top:e.clientY-box.top-w/2+'px'});
 b.append(wave);setTimeout(()=>wave.remove(),550)
});
function show(tab){
 for(const el of document.querySelectorAll('.view'))el.hidden=el.id!==tab;
 for(const b of document.querySelectorAll('nav button')){
  b.classList.toggle('active',b.dataset.tab===tab);
  if(b.dataset.tab===tab)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')
 }
 if(tab==='bench'){search();$('query').focus()}
 if(tab==='system')editSystem();
 window.scrollTo(0,0);
}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>show(b.dataset.tab));
$('advanced').onclick=async()=>{await api.advanced();toast('Opening the advanced editor…')};
function modal(title,html){
 $('content').innerHTML='<div class="line"><h2 id="modalTitle">'+esc(title)+'</h2><button class="close" aria-label="Close" onclick="document.getElementById(\'dialog\').close()">×</button></div>'+html;
 $('dialog').setAttribute('aria-labelledby','modalTitle');$('dialog').showModal()
}
$('dialog').onclick=e=>{
 if(e.target===$('dialog')){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close()}
};
function landscape(i){
 const palette=[['#ffc584','#fa8843','#bb4024','#62261e'],['#dfdfad','#91aa79','#46765e','#183b35'],['#c4d5dc','#83a8b9','#476b83','#243b4e']][i];
 let svg='<svg viewBox="0 0 80 80" aria-hidden="true"><rect width="80" height="80" fill="'+palette[0]+'"/><circle cx="'+[55,27,51][i]+'" cy="23" r="13" fill="#fff6d9"/>';
 for(let j=1;j<4;j++){
  let line='M-1 85';
  for(let x=-1;x<=81;x++)line+=' L'+x+' '+(23+j*12+Math.sin(x*.08+i+j*2)*7+Math.cos(x*.14+2*j)*4+(i===2?Math.sin(x*.33)*3:0)).toFixed(1);
  svg+='<path fill="'+palette[j]+'" d="'+line+' L81 85Z"/>'
 }
 return svg+'</svg>'
}
function tiles(){
 const list=[['FLUX.1 Schnell','Image generation'],['Z-Image Turbo','Image generation'],['MiniMax H3','Video generation']];
 $('tiles').innerHTML=list.map(([name,task],i)=>'<button class="tile" data-model="'+name+'">'+landscape(i)+'<span>'+name+'<small>'+task+'</small></span>'+icon('arrow')+'</button>').join('');
 $('tiles').querySelectorAll('button').forEach(b=>b.onclick=()=>check({request:{model:b.dataset.model}}));
}
function summary(){
 $('gpu').innerHTML=esc(pretty(profile.name)||'Select a GPU')+'<small>'+unit(profile.vram)+' VRAM'+(manual?' · Edited':'')+'</small>';
 const drive=system.drives[0];
 $('specs').innerHTML=fact('CPU',pretty(system.cpu).replace(/^\d+th Gen Intel Core /,'Intel Core '),'cpu')+fact('RAM',unit(profile.ram),'ram')+fact(drive?'Free on '+drive.name:'Storage',unit(drive?.free),'disk');
}
async function scan(){
 $('scan').disabled=true;$('scan').classList.add('spinning');
 try{
  system=await api.system();
  active=system.gpus.length?0:-1;manual=false;
  profile={...(system.gpus[0]||{}),ram:system.ram};
  summary();editSystem();
 }finally{$('scan').disabled=false;$('scan').classList.remove('spinning')}
}
function editSystem(){
 if(!system)return;
 const hardware=system.gpus.map((g,i)=>'<option value="'+i+'" '+(active===i?'selected':'')+'>'+esc(g.name)+' · '+unit(g.vram)+'</option>').join('');
 $('profile').innerHTML='<div class="columns"><form id="config" class="panel"><h2>Check against</h2><div class="form"><label class="wide">Detected adapter<select id="adapter">'+hardware+'<option value="-1" '+(active<0?'selected':'')+'>Enter manually</option></select></label>'+
 '<label class="wide">GPU name<input required maxlength="120" id="card" placeholder="NVIDIA GeForce RTX 4070" value="'+esc(profile.name)+'"></label>'+
 field('vram','Dedicated VRAM (GiB)',profile.vram,'0.01')+field('ram','System RAM (GiB)',profile.ram,'0.01')+
 '</div><div class="actions"><button class="primary">Apply &amp; check</button><button class="secondary" id="cancel" type="button">Cancel</button></div></form>'+
 '<div class="panel"><h2>Detected hardware</h2>'+fact('OS',system.os)+fact('CPU',pretty(system.cpu))+fact('Logical CPUs',system.threads)+fact('RAM available',unit(system.available))+
 system.gpus.map(g=>fact(g.method,pretty(g.name)+' · '+unit(g.vram))+(g.driver?fact('Driver',g.driver):'')+(g.free!=null?fact('VRAM free',unit(g.free)):'')).join('')+
 system.drives.map(d=>fact(d.name,unit(d.free)+' free of '+unit(d.total))).join('')+'<p>Free space is a snapshot. The checker does not scan model folders or calculate download sizes.</p></div></div>';
 $('adapter').onchange=()=>{
  const g=system.gpus[+$('adapter').value]||{};
  $('card').value=g.name||'';$('vram').value=g.vram||'';
 };
 $('config').onsubmit=e=>{
  e.preventDefault();active=+$('adapter').value;
  const g=system.gpus[active]||{},name=$('card').value.trim(),vram=+$('vram').value,ram=+$('ram').value;
  if(!name)return toast('Enter the graphics card name.');
  manual=name!==g.name||vram!==g.vram||ram!==system.ram;
  profile={name,vram,ram,free:manual?null:g.free};summary();show('check');
  if(current)check({request:current});else toast('System settings applied.');
 };
 $('cancel').onclick=()=>show('check')
}
function field(id,title,value,step=1){
 return '<label>'+esc(title)+'<input type="number" '+(step===1?'':'required')+' id="'+id+'" step="'+step+'" min="'+step+'" max="100000" placeholder="Any" value="'+esc(value)+'"></label>'
}
$('scan').onclick=async()=>{await scan();if(current)await check({request:current},false);toast('Hardware refreshed. Manual changes cleared.')};
function refine(req={}){
 const precision=['','FP16','FP8','BF16','INT8','NVFP4','NF4','W4A8','Q2','Q3','Q4','Q5','Q6','Q8'];
 modal('Check a model','<form id="refine"><div class="form"><label class="wide">Model family<select id="model">'+options(info.models,req.model)+'</select></label>'+
 '<label class="wide">Precision or quantization<select id="precision">'+options(precision,req.precision)+'</select></label>'+
 field('width','Width (px)',req.width)+field('height','Height (px)',req.height)+field('batch','Batch size',req.batch)+field('frames','Video frames',req.frames)+
 '</div><p>Leave optional settings blank for a broader comparison. Q4 covers the Q4 variants.</p><p class="error" role="alert" id="invalid"></p><div class="actions"><button class="primary">Check compatibility</button></div></form>');
 $('refine').onsubmit=e=>{
  e.preventDefault();
  if(!!$('width').value!==!!$('height').value){$('invalid').textContent='Enter both dimensions or clear both.';return}
  const r={};
  for(const k of ['model','precision','width','height','frames','batch'])r[k]=$(k).value;
  $('dialog').close();check({request:r})
 }
}
$('allModels').onclick=()=>refine();
function reset(){
 requestId++;current=null;$('workspace').replaceChildren(drop);$('workspace').classList.remove('busy');$('choose').focus()
}
async function check(payload,focus=true){
 if(!profile)return toast('Waiting for hardware detection.');
 const id=++requestId;
 $('workspace').classList.add('busy');
 let reply;
 try{reply=await api.check(JSON.stringify({...payload,profile}))}
 finally{if(id===requestId)$('workspace').classList.remove('busy')}
 if(id!==requestId)return;
 if(reply.error)return toast(reply.error);
 const {result:r,request:q}=reply;current=q;
 const description=[q.model||q.checkpoint||'Workflow',q.precision,q.width?q.width+' × '+q.height:'',q.batch?'batch '+q.batch:'',q.frames?q.frames+' frames':''].filter(Boolean).join(' · ');
 $('workspace').innerHTML='<article class="panel result enter"><div class="line"><span>'+esc(description)+'</span><button class="plain link" id="reset">Reset</button></div>'+
 '<h2 id="resultTitle" class="'+r.tone+'" tabindex="-1">'+esc(r.title)+'</h2><p>'+esc(r.reason)+'</p>'+
 (r.notes.length?'<p>'+esc(r.notes[0])+'</p>':'')+
 '<div class="actions"><button class="primary" id="adjust">Adjust model</button><button class="secondary" id="another">Open workflow</button></div>'+
 '<details><summary>How this was estimated'+(r.groups?' · '+r.groups+' comparison group'+(r.groups===1?'':'s'):'')+'</summary>'+
 '<p>This is a hardware estimate. It cannot verify nodes, installed models or runtime support.</p>'+
 (q.checkpoint?'<p>'+esc(q.checkpoint)+'</p>':'')+
 '<ul>'+[...r.notes.slice(1),...(q.issues||[])].map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul>'+
 (r.groups?'<p>One example per source, GPU and outcome. Showing '+r.evidence.length+' of '+r.groups+'.</p>':'')+
 r.evidence.map((row,i)=>'<button class="row" data-index="'+i+'"><span>'+esc(pretty(row.gpu))+'<br><small>'+esc(row.model)+'</small></span><span>'+esc(row.status)+' · '+esc(row.peak||'no peak')+'</span>'+icon('right')+'</button>').join('')+'</details></article>';
 $('reset').onclick=reset;$('another').onclick=()=>$('file').click();$('adjust').onclick=()=>refine(q);
 $('workspace').querySelectorAll('[data-index]').forEach(b=>b.onclick=()=>details(r.evidence[+b.dataset.index]));
 if(focus){show('check');$('resultTitle').focus({preventScroll:true})}
}
async function openFile(file){
 if(!file)return;
 if(!/\.json$/i.test(file.name)||file.size>8388608)return toast('Choose a ComfyUI JSON file up to 8 MB.');
 try{await check({raw:await file.text()})}catch{toast('Unable to read this file. Check the JSON and try again.')}
}
$('file').onchange=e=>{openFile(e.target.files[0]);e.target.value=''};
$('choose').onclick=()=>$('file').click();
document.addEventListener('dragover',e=>{e.preventDefault();if(drop.isConnected)drop.classList.add('over')});
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)drop.classList.remove('over')});
document.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('over');if(!$('dialog').open&&!$('check').hidden)openFile(e.dataTransfer.files[0])});
function details(r){
 const d=r.detail||{};
 modal('Benchmark details','<div class="detail">'+fact('GPU',r.gpu)+fact('Model',r.model)+fact('Outcome',r.status)+fact('Duration',time(r))+
 fact('Peak VRAM',r.peak||'Not recorded')+(d.config_peak_mib?fact('Shared config peak',d.config_peak_mib+' MiB'):'')+
 (r.width?fact('Dimensions',r.width+' × '+r.height):'')+
 ['batch','frames','steps'].map(k=>r[k]?fact(k,r[k]):'').join('')+
 [['peak_ram_gb','RAM peak (GB)'],['failure_seconds','Time to failure (s)'],['evidence','Evidence'],['series','Series'],['attribution','Contributor'],['location','Location']].map(([k,t])=>d[k]?fact(t,d[k]):'').join('')+
 fact('Local record',r.source)+'<p>'+esc(r.context)+'</p>'+
 (d.source?'<span class="url">'+esc(d.source)+'</span><p>'+esc(d.data_terms)+'</p>':'<p>See the README for the original dataset and terms.</p>')+'</div>')
}
async function search(){
 if(!api)return;
 const id=++searchId;
 const q=await api.search($('query').value,$('filter').value,$('omit').checked,page);
 if(id!==searchId)return;
 const start=page*q.size;
 $('count').textContent=q.total?num(start+1)+'–'+num(start+q.rows.length)+' of '+num(q.total)+' records':'No records';
 $('prev').disabled=page===0;$('next').disabled=start+q.size>=q.total;
 $('rows').innerHTML=q.rows.map((r,i)=>'<button class="record" data-index="'+i+'">'+[pretty(r.gpu),r.model,r.status,time(r),r.peak||'—'].map(s=>'<span>'+esc(s)+'</span>').join('')+icon('right')+'</button>').join('')||'<p class="empty">No matches. Try fewer terms or change the filter.</p>';
 $('rows').querySelectorAll('button').forEach(b=>b.onclick=()=>details(q.rows[+b.dataset.index]))
}
function restart(){page=0;searchId++;clearTimeout(queryTimer);queryTimer=setTimeout(search,110)}
$('query').oninput=restart;$('filter').onchange=restart;$('omit').onchange=restart;
function pageBy(n){
 $('prev').disabled=$('next').disabled=true;
 page=Math.max(0,page+n);search()
}
$('prev').onclick=()=>pageBy(-1);$('next').onclick=()=>pageBy(1);
async function init(){
 if(api)return;
 api=window.pywebview.api;
 info=await api.info();tiles();
 if(!$('bench').hidden)search();
 $('subtitle').textContent=num(info.count)+' local records. Select a row to see its settings and source.';
 await scan();document.body.dataset.ready='yes'
}
if(window.pywebview?.api)init();else window.addEventListener('pywebviewready',init);
