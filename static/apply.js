'use strict';
// One place to prepare and record an application. The user opens the employer's page and submits it there.
const kit={job:null,turn:0};
async function kitForm(path,extra={}){
  const file=$('kitFile').files[0],saved=$('kitSaved').value;
  if(!file&&!saved)throw Error('Choose a saved resume or a file first.');
  const form=new FormData();
  form.append('job_id',kit.job.id);
  if(file)form.append('resume',file);else form.append('library_id',saved);
  for(const [k,v] of Object.entries(extra))form.append(k,v);
  const r=await fetch('/api/workspace'+path,{method:'POST',body:form});
  if(!r.ok){const data=await r.json().catch(()=>({}));throw Error(typeof data.detail==='string'?data.detail:'Could not read this resume')}
  return r;
}
function kitAction(id,run){
  $(id).onclick=async()=>{
    const button=$(id);button.disabled=true;$('kitStatus').textContent='';
    try{await run()}catch(e){$('kitStatus').textContent=e.message}finally{button.disabled=false}
  };
}
async function kitResumes(turn){
  let rows=[];
  try{rows=(await api('/private-library')).items.filter(x=>x.kind==='resume'&&!x.locked)}catch{}
  if(turn!==kit.turn)return;
  const none=el('option',rows.length?'Choose a saved resume':'No saved resume');none.value='';
  $('kitSaved').replaceChildren(none,...rows.map(x=>{const o=el('option',x.label);o.value=x.id;return o}));
  if(rows.length)$('kitSaved').value=rows[0].id;
}
async function kitLinks(j,turn){
  let url=j.url,note='';
  try{const live=await api('/form-checklist?job_id='+encodeURIComponent(j.id));url=live.url||url;note=j.source==='google'?live.note:'The listing is still on the employer board.'}
  catch(e){note='Could not confirm that this job is still open: '+e.message}
  if(turn!==kit.turn)return;
  const open=link(j.source==='google'?listingLabel(j):'Open the official application',url);
  $('kitLinks').replaceChildren(open,document.createTextNode(' '),...(j.apply_links||[]).slice(1).flatMap(x=>[link('Also on '+x.title,x.url),document.createTextNode(' ')]),el('span',note));
}
function openApplyKit(j){
  const turn=++kit.turn;kit.job=j;
  $('kitTitle').textContent=j.title;$('kitCompany').textContent=j.company+' · '+j.location;
  const warnings=[...(j.review_flags||[]),...(j.eligibility_checks||[]).map(x=>'Check eligibility: '+x)];
  if(j.link_kind==='other')warnings.push(UNKNOWN_SITE);
  $('kitChecks').replaceChildren(...warnings.map(x=>el('p',x)));
  $('kitEvidence').replaceChildren();$('kitFile').value='';$('kitReceipt').value='';$('kitStatus').textContent='';$('kitNote').value='';
  $('kitLinks').textContent='Checking the listing…';
  const tracked=state.applications.find(a=>a.job_id===j.id);
  if(tracked)$('kitStatus').textContent='Current stage: '+tracked.status;
  $('applyKit').showModal();
  kitResumes(turn);kitLinks(j,turn);
  api('/cover-note?job_id='+encodeURIComponent(j.id)).then(r=>{if(turn===kit.turn&&!$('kitNote').value)$('kitNote').value=r.text}).catch(e=>{if(turn===kit.turn)$('kitStatus').textContent=e.message});
}
kitAction('kitResume',async()=>{
  const job=kit.job,r=await kitForm('/resume-docx',{skills_line:'true'});
  const url=URL.createObjectURL(await r.blob()),a=el('a');
  a.href=url;a.download=('Resume '+job.company+' '+job.title).replace(/[^\p{L}\p{N}]+/gu,'-').slice(0,80).replace(/-$/,'')+'.docx';
  a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  $('kitStatus').textContent='Resume draft downloaded. Read it once before you upload it.';
});
kitAction('kitCompare',async()=>{
  const turn=kit.turn,data=await (await kitForm('/resume-evidence')).json();
  if(turn!==kit.turn)return;
  $('kitEvidence').replaceChildren(el('p','In your resume: '+(data.evidence.map(x=>x.skill).join(', ')||'none of the skills this job mentions')),
    el('p','Not found in your resume: '+(data.missing.join(', ')||'nothing')+'. Add a skill only if you really have it.'));
});
kitAction('kitCopy',async()=>{await navigator.clipboard.writeText($('kitNote').value);$('kitStatus').textContent='Note copied.'});
kitAction('kitApplied',async()=>{
  const receipt=$('kitReceipt').value.trim();
  if(!receipt)throw Error('Enter the confirmation number or message shown after you submitted.');
  await api('/application','POST',{job_id:kit.job.id,status:'Applied',receipt});
  await refresh();$('kitStatus').textContent='Recorded as applied.';
});
$('kitClose').onclick=()=>$('applyKit').close();
$('applyKit').addEventListener('close',()=>{kit.turn++;$('kitFile').value='';$('kitNote').value=''});
