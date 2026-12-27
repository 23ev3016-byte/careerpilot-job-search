'use strict';
// Swipe review: right saves a listing for review, left hides it. Neither contacts an employer.
const deck={open:false,rows:[],decided:new Map(),last:null,chain:Promise.resolve(),waiting:0,timer:0};
const SWIPE_DISTANCE=90;
function deckRows(){
  const tracked=new Set(state.applications.map(a=>a.job_id)),skipped=new Set(state.skipped_job_ids||[]);
  return deck.rows.filter(j=>!deck.decided.has(j.id)&&!tracked.has(j.id)&&!skipped.has(j.id));
}
function deckCard(j){
  const d=el('article');
  d.className='swipe-card';d.dataset.job=j.id;
  const badge=el('span');badge.className='swipe-badge';badge.setAttribute('aria-hidden','true');
  d.append(badge);
  for(const reason of j.review_flags||[])d.append(el('strong',reason));
  for(const reason of j.eligibility_checks||[])d.append(el('p','Check eligibility: '+reason));
  if(j.link_kind==='other')d.append(el('p',UNKNOWN_SITE));
  const deadline=j.deadline_hint?.date;
  d.append(el('h3',j.title),el('p',j.company+' · '+j.location),el('p',(arrangement(j)==='Unknown'?'Work arrangement not stated':arrangement(j))+' · Match '+(j.score??'unknown')),
    ...fitVerdict(j),el('p','Matching skills: '+(j.matched.join(', ')||'None')),...skillGaps(j),
    el('p',j.salary?'Salary evidence: '+j.salary.evidence:'Salary unconfirmed'),
    ...(deadline?[el('p','Application deadline mentioned: '+deadline)]:[]),link(listingLabel(j),j.url));
  let start=null,shift=0;
  const settle=()=>{start=null;shift=0;d.style.transform='';d.classList.remove('dragging');badge.textContent=''};
  d.onpointerdown=e=>{
    if(e.button||!e.isPrimary||e.target.closest('a'))return;
    start=e.clientX;d.setPointerCapture(e.pointerId);d.classList.add('dragging');
  };
  d.onpointermove=e=>{
    if(start===null)return;
    shift=e.clientX-start;
    d.style.transform='translateX('+shift+'px) rotate('+shift/30+'deg)';
    badge.textContent=Math.abs(shift)<SWIPE_DISTANCE?'':shift>0?'Save':'Skip';
  };
  d.onpointerup=()=>{const moved=start===null?0:shift;settle();if(Math.abs(moved)>=SWIPE_DISTANCE)decide(moved>0?'save':'skip',j.id)};
  d.onpointercancel=settle;
  return d;
}
function drawDeck(){
  $('swipe').hidden=!deck.open;$('jobs').hidden=$('pages').hidden=deck.open;
  $('swipeOpen').setAttribute('aria-expanded',String(deck.open));
  $('swipeOpen').textContent=deck.open?'Back to list':'Swipe review';
  if(!deck.open)return;
  const rows=deckRows(),shown=$('swipeCard').firstElementChild;
  if(!rows.length)$('swipeCard').replaceChildren(el('p','No more listings to review here. Change the filters or run a scan.'));
  else if(shown?.dataset.job!==rows[0].id)$('swipeCard').replaceChildren(deckCard(rows[0]));
  $('swipeCount').textContent=rows.length?rows.length+' left to review':'';
  $('swipeSkip').disabled=$('swipeSave').disabled=!rows.length;
  $('swipeUndo').disabled=!deck.last;
}
function drawSkipped(){
  const ids=new Set(state.skipped_job_ids||[]),latest=new Set(state.latest_job_ids||[]);
  const rows=state.jobs.filter(j=>ids.has(j.id)&&latest.has(j.id));
  $('skippedBox').hidden=!rows.length;
  $('skippedTitle').textContent='Skipped listings ('+rows.length+')';
  $('skippedList').replaceChildren(...rows.map(j=>{
    const p=el('p',j.title+' · '+j.company+' ');
    p.append(btn('Restore',async()=>{await api('/skip','POST',{job_id:j.id,skipped:false});deck.decided.delete(j.id);if(deck.last?.id===j.id)deck.last=null}));
    return p;
  }));
}
function showDeck(rows){deck.rows=rows;drawDeck();drawSkipped()}
// Requests run in order, so a quick undo cannot overtake the save or skip it reverses.
function send(work,failed){
  deck.waiting++;clearTimeout(deck.timer);
  deck.chain=deck.chain.then(work).catch(e=>{failed();notice('Not saved: '+e.message)}).then(()=>{
    deck.waiting--;drawDeck();
    clearTimeout(deck.timer);
    deck.timer=setTimeout(()=>{if(!deck.waiting)refresh().catch(e=>notice(e.message))},700);
  });
}
function decide(kind,id){
  const job=deckRows()[0];
  if(!job||(id&&job.id!==id))return;
  const step={id:job.id,kind};
  deck.decided.set(job.id,kind);deck.last=step;
  $('swipeStatus').textContent=(kind==='save'?'Saved: ':'Skipped: ')+job.title;
  drawDeck();
  send(()=>kind==='save'?api('/application','POST',{job_id:job.id,status:'Saved'}):api('/skip','POST',{job_id:job.id,skipped:true}),
    ()=>{deck.decided.delete(job.id);if(deck.last===step)deck.last=null;$('swipeStatus').textContent=''});
}
function undoSwipe(){
  const step=deck.last;
  if(!step)return;
  deck.last=null;$('swipeUndo').disabled=true;
  send(async()=>{
    await (step.kind==='save'?api('/unsave','POST',{job_id:step.id}):api('/skip','POST',{job_id:step.id,skipped:false}));
    // Drop the local copy too: the full reload follows after a short pause.
    state.applications=state.applications.filter(a=>a.job_id!==step.id);
    state.skipped_job_ids=(state.skipped_job_ids||[]).filter(id=>id!==step.id);
    deck.decided.delete(step.id);
    if(!deck.rows.some(j=>j.id===step.id)){const job=state.jobs.find(j=>j.id===step.id);if(job)deck.rows.unshift(job)}
    $('swipeStatus').textContent='Undone';
  },()=>{});
}
$('swipeOpen').onclick=()=>{deck.open=!deck.open;$('swipeStatus').textContent='';drawDeck();if(deck.open){$('swipe').focus({preventScroll:true});$('swipe').scrollIntoView({block:'center'})}};
$('swipeSkip').onclick=()=>decide('skip');
$('swipeSave').onclick=()=>decide('save');
$('swipeUndo').onclick=undoSwipe;
$('swipe').onkeydown=e=>{
  if(e.repeat||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();decide(e.key==='ArrowRight'?'save':'skip')}
};
