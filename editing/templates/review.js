const $ = selector => document.querySelector(selector);
const player = $('#player'), statusText = $('#status'), changes = new Map();
const stamp = ms => new Date(ms).toISOString().slice(ms >= 3600000 ? 11 : 14,23);
let state, active, noteTime;
function add(parent, tag, text = '') {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}
function jump(parent, ms, label) {
  const button = add(parent,'button');
  button.className = 'jump';
  add(button,'time',stamp(ms));
  add(button,'span',label);
  button.onclick = () => { player.currentTime = ms/1000; };
  return button;
}
function marker(ms, label, fx=false) {
  const el = add($('#marks'),'button');
  el.title = stamp(ms)+' · '+label;
  el.setAttribute('aria-label',el.title);
  if (fx) el.className='fx';
  el.style.left = Math.min(100, ms/10/player.duration)+'%';
  el.onclick = () => { player.currentTime = ms/1000; };
}
function markers(){
  if (!state || !player.duration) return;
  $('#marks').replaceChildren();
  state.itens.forEach((x,i) => { if(x.decisao==='cortar') marker(state.tempos[i],x.tipo); });
  state.efeitos.forEach(([ms,label]) => marker(ms,label,true));
}
function notes(){
  $('#notes').replaceChildren();
  for (const n of state.notas) jump($('#notes'),n.ms,n.texto);
  if (!state.notas.length) add($('#notes'),'p','Nenhuma nota nesta revisão.');
}
function draw(){
  $('#mode').textContent = state.montada ? 'Montagem · tempo após cortes' : 'Fonte · tempo original';
  for(const [a,,text] of state.cues) jump($('#transcript'),a,text);
  for(const [ms,label] of state.efeitos) jump($('#fx'),ms,label);
  if(!state.efeitos.length) add($('#fx'),'p','Nenhum efeito planejado.');
  $('#save').disabled = !state.editavel;
  state.itens.forEach((x,i) => {
    const card = add($('#cuts'),'article');
    jump(card,state.tempos[i],x.tipo+' · '+x.decisao);
    add(card,'small',stamp(x.inicio_ms)+' – '+stamp(x.fim_ms)+' na fonte · '+x.motivo);
    if(x.tipo==='atenuação') return;
    const select=add(card,'select'), input=add(card,'input');
    select.setAttribute('aria-label','Decisão '+(i+1));
    for (const value of ['pendente','cortar','preservar']) {
      const o=add(select,'option',value);
      o.disabled=value==='pendente' && x.decisao!=='pendente';
    }
    select.value=x.decisao;
    input.value=x.justificativa;
    input.placeholder='Justificativa';
    input.setAttribute('aria-label','Justificativa '+(i+1));
    select.onchange=() => {input.value=select.value===x.decisao ? x.justificativa : ''; update();};
    function update(){
      if(select.value===x.decisao && input.value===x.justificativa) changes.delete(i);
      else changes.set(i,{id:i,decisao:select.value,justificativa:input.value});
    }
    input.oninput=update;
  });
  notes();
  markers();
  sync();
}
function sync(){
  if(!state) return;
  const ms=Math.round(player.currentTime*1000);
  $('#clock').textContent=stamp(noteTime ?? ms);
  const i=state.cues.findIndex(([a,b])=>ms>=a && ms<b);
  const el=$('#transcript').children[i];
  if(el===active) return;
  active?.classList.remove('active');
  active=el;
  if(el){
    el.classList.add('active');
    const panel=$('#transcript');
    panel.scrollTop=el.offsetTop-panel.clientHeight/3;
  }
}
async function request(data){
  const res=await fetch('state',data ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)} : {});
  const result=await res.json();
  if(!res.ok) throw Error(result.erro);
  return result;
}
function warn(e){statusText.textContent=e.message;}
for(const btn of document.querySelectorAll('nav button')) btn.onclick=()=>{
  $('nav .active').classList.remove('active');
  btn.classList.add('active');
  for(const el of document.querySelectorAll('.panel')) el.hidden=el.id!==btn.dataset.tab;
  $('#changes').hidden=btn.dataset.tab!=='cuts';
  active?.classList.remove('active');
  active=null;
  sync();
};
player.onloadedmetadata=markers;
player.ontimeupdate=sync;
$('#note').onfocus=()=>player.pause();
$('#note').oninput=()=>{
  if ($('#note').value) noteTime ??= Math.round(player.currentTime*1000);
  else noteTime=undefined;
  sync();
};
$('form').onsubmit=async e=>{
  e.preventDefault();
  try{
    const ms=noteTime ?? Math.round(player.currentTime*1000);
    const result=await request({ms,nota:$('#note').value});
    state.notas=result.notas;
    notes();
    $('#note').value='';
    $('#note').blur();
    noteTime=undefined;
    statusText.textContent='Nota salva em '+stamp(ms);
    sync();
  }catch(e){warn(e);}
};
$('#save').onclick=async()=>{
  if(!changes.size) return;
  try{
    state=await request({versao:state.versao,mudancas:[...changes.values()]});
    changes.clear();
    $('#cuts').replaceChildren();
    $('#transcript').replaceChildren();
    $('#fx').replaceChildren();
    draw();
    statusText.textContent='Decisões salvas. Gere um novo plano com editor.py plano.';
  }catch(e){warn(e);}
};
$('#export').onclick=()=>{
  const items=state.itens.map((x,i)=>changes.has(i) ? {...x,decisao:changes.get(i).decisao,justificativa:changes.get(i).justificativa} : x);
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(items,null,2)],{type:'application/json'}));
  link.download='decisoes.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
request().then(data=>{state=data; draw();}).catch(warn);
