const $ = selector => document.querySelector(selector);
const player = $('#player'), statusText = $('#status'), changes = new Map();
const stamp = ms => new Date(ms).toISOString().slice(ms >= 3600000 ? 11 : 14,23);
let state, active, noteTime;
let windowEnd, skip, frame, playback;
function cancelWindow(){
  cancelAnimationFrame(frame);
  windowEnd=undefined;
  playback=undefined;
  skip=undefined;
  $('#continuous').hidden=true;
}
function checkWindow(){
  cancelAnimationFrame(frame);
  if(windowEnd===undefined || player.seeking) return;
  if(skip && player.currentTime>=skip.start){
    if(player.currentTime<skip.end) player.currentTime=skip.end;
    skip=undefined;
  }
  if(player.currentTime>=windowEnd){
    player.pause();
    cancelWindow();
  } else if(!player.paused) frame=requestAnimationFrame(checkWindow);
}
function seek(ms){
  cancelWindow();
  player.currentTime=ms/1000;
}
function playWindow(w, splice){
  seek(w.inicio_ms);
  windowEnd=w.fim_ms/1000;
  skip=splice;
  $('#continuous').hidden=false;
  const request=player.play();
  playback=request;
  request.then(checkWindow).catch(e=>{
    if(playback!==request) return;
    cancelWindow();
    warn(e);
  });
}
$('#continuous').onclick=cancelWindow;
$('#phone').onclick=() => {
  const enabled=player.classList.toggle('phone');
  $('#phone').setAttribute('aria-pressed',String(enabled));
};
let reviewTrack;
$('#captions').onclick=() => {
  if(!reviewTrack){
    reviewTrack=player.addTextTrack('subtitles','Revisão');
    for(const [a,b,text] of state.cues){
      const escaped=text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
      reviewTrack.addCue(new VTTCue(a/1000,b/1000,escaped));
    }
  }
  const enabled=reviewTrack.mode!=='showing';
  if(enabled){
    for(const track of player.textTracks){
      if(['subtitles','captions'].includes(track.kind)) track.mode='disabled';
    }
  }
  reviewTrack.mode=enabled ? 'showing' : 'disabled';
};
player.textTracks.onchange=() => {
  $('#captions').setAttribute('aria-pressed',String(reviewTrack?.mode==='showing'));
};
player.onplaying=checkWindow;
player.onseeked=checkWindow;
player.onended=cancelWindow;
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
  button.onclick = () => seek(ms);
  return button;
}
function marker(ms, label, fx=false) {
  const el = add($('#marks'),'button');
  el.title = stamp(ms)+' · '+label;
  el.setAttribute('aria-label',el.title);
  if (fx) el.className='fx';
  el.style.left = Math.min(100, ms/10/player.duration)+'%';
  el.onclick = () => seek(ms);
}
function markers(){
  if (!state || !player.duration) return;
  $('#marks').replaceChildren();
  state.itens.forEach((x,i) => {
    if(x.decisao==='cortar' || x.decisao==='pendente') marker(state.tempos[i],x.tipo);
  });
  state.efeitos.forEach(([ms,label]) => marker(ms,label,true));
}
function notes(){
  $('#notes').replaceChildren();
  for (const n of state.notas) jump($('#notes'),n.ms,n.texto);
  if (!state.notas.length) add($('#notes'),'p','Nenhuma nota nesta revisão.');
}
function draw(){
  $('#mode').textContent = state.montada ? 'Montagem · tempo após cortes' : 'Fonte · tempo original';
  $('#captions').hidden=!state.montada || !state.cues.length || !window.VTTCue;
  for(const [a,,text] of state.cues) jump($('#transcript'),a,text);
  for(const [ms,label] of state.efeitos) jump($('#fx'),ms,label);
  if(!state.efeitos.length) add($('#fx'),'p','Nenhum efeito planejado.');
  $('#save').disabled = !state.editavel;
  if(state.recuperacao.length){
    const details=add($('#cuts'),'details');
    const pending=state.recuperacao.filter(r=>r.estado!=='proposta').length;
    add(details,'summary','Transcrição inicial · '+state.recuperacao.length+' tentativas, '+pending+' sem proposta');
    add(details,'small','Confira todos os trechos no áudio. Este histórico permanece após a correção.');
    for(const r of state.recuperacao){
      const btn=add(details,'button','▶ '+stamp(r.inicio_ms)+' – '+stamp(r.fim_ms)+' · '+r.estado);
      btn.onclick=()=>playWindow({inicio_ms:Math.max(0,r.inicio_ms-state.contexto_ms),
                                 fim_ms:r.fim_ms+state.contexto_ms});
    }
  }
  add($('#cuts'),'p',state.itens.length+' decisões em '+state.janelas.length+' trechos · '+stamp(state.agrupado_ms)+' de reprodução');
  add($('#cuts'),'small','N para anotar. Com uma decisão em foco, C para cortar ou P para preservar. A junção na fonte simula apenas esse corte.');
  for(const w of state.janelas){
    const group=add($('#cuts'),'div');
    const button=add(group,'button','▶ Ouvir '+stamp(w.inicio_ms)+' – '+stamp(w.fim_ms));
    button.className='primary';
    button.onclick=()=>playWindow(w);
    for(const i of w.ids) decision(group,i);
  }
  function decision(group,i){
    const x=state.itens[i];
    const card = add(group,'article');
    jump(card,state.tempos[i],'#'+(i+1)+' · '+x.tipo+' · '+x.decisao);
    add(card,'small',stamp(x.inicio_ms)+' – '+stamp(x.fim_ms)+' na fonte · '+x.motivo);
    if(x.tipo==='atenuação') return;
    if(!state.montada || x.decisao==='cortar'){
      const splice=add(card,'button','Ouvir junção');
      splice.onclick=()=>playWindow({
        inicio_ms:Math.max(0,state.tempos[i]-state.contexto_ms),
        fim_ms:(state.montada ? state.tempos[i] : x.fim_ms)+state.contexto_ms
      },state.montada ? undefined : {start:x.inicio_ms/1000,end:x.fim_ms/1000});
    }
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
    card.onkeydown=e=>{
      if(e.target===input || e.altKey || e.ctrlKey || e.metaKey) return;
      const choice={c:'cortar',p:'preservar'}[e.key.toLowerCase()];
      if(!choice) return;
      e.preventDefault();
      if(select.value!==choice){
        select.value=choice;
        select.onchange();
      }
      input.focus();
    };
    function update(){
      if(select.value===x.decisao && input.value===x.justificativa) changes.delete(i);
      else changes.set(i,{id:i,decisao:select.value,justificativa:input.value});
    }
    input.oninput=update;
  }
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
document.addEventListener('keydown',e=>{
  if(e.ctrlKey || e.metaKey || e.altKey || e.target.matches('input,textarea')) return;
  if(e.key.toLowerCase()==='n'){
    e.preventDefault();
    $('#note').focus();
  }
});
player.ontimeupdate=()=>{
  if(player.currentTime>=windowEnd) checkWindow();
  sync();
};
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
