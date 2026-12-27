'use strict';
const groups = {
  Overview:{dashboard:'Dashboard',home:'Today & alerts'},
  'Job intelligence':{discover:'Discover',sources:'Company boards'},
  'Application center':{applications:'Applications',advanced:'Agent Studio'},
  'Recruiter network':{contacts:'Recruiters',outreach:'Outreach',responses:'Reply assistant'},
  'Interview center':{interviews:'Calendar',practice:'Practice & voice'},
  'Career intelligence':{learning:'Learning plan',analytics:'Analytics'},
  System:{profile:'Candidate',privacy:'Data & privacy'}
};
const routes=new Map();
function action(label,handler){
  const button=el('button',label);
  button.type='button';
  button.onclick=handler;
  return button;
}
function jump(label,id){return action(label,()=>tab(id))}
for(const [group,items] of Object.entries(groups)){
  $('nav').append(el('small',group));
  for(const [id,label] of Object.entries(items)){
    const button=jump(label,id);
    button.dataset.id=id;
    $('nav').append(button);
    routes.set(id,{group,label,button});
  }
}
const narrow=matchMedia('(max-width: 900px)');
function menu(open){
  $('rail').hidden=!open;
  $('menu').setAttribute('aria-expanded',String(open));
  document.body.classList.toggle('wide',!open);
  if(narrow.matches && open) $('nav').querySelector('button').focus();
}
narrow.onchange=()=>menu(!narrow.matches);
menu(!narrow.matches);
$('menu').onclick=()=>menu($('rail').hidden);
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && !$('rail').hidden){menu(false);$('menu').focus()}
});
function theme(dark){
  document.body.classList.toggle('dark',dark);
  $('theme').textContent=dark?'Light mode':'Dark mode';
  $('theme').setAttribute('aria-pressed',String(dark));
}
theme(localStorage.cpTheme==='dark');
$('theme').onclick=()=>{
  localStorage.cpTheme=document.body.classList.contains('dark')?'light':'dark';
  theme(localStorage.cpTheme==='dark');
};
function tab(id){
  if(!routes.has(id))id='dashboard';
  if(current==='practice' && id!=='practice') discardRehearsal();
  current=id;
  const route=routes.get(id);
  for(const [key,item] of routes){
    $(key).hidden=key!==id;
    item.button.setAttribute('aria-current',key===id?'page':'false');
  }
  if(narrow.matches)menu(false);
  $('crumb').textContent=route.group+' / '+route.label;
  $('heading').textContent=route.label;
  $('heading').focus({preventScroll:true});
  history.replaceState(null,'','#'+id);
  window.scrollTo(0,0);
  if(id==='profile')updateSetupProgress();
  if(id==='analytics')summarize();
  if(id==='home')loadActions().catch(e=>notice(e.message));
}
const pending=['Saved','Preparing','Ready for review','Approved for application'];
const week=7*86400000;
function outcomes(rows){
  const submitted=rows.filter(a=>a.receipt?.trim());
  const interviewed=submitted.filter(a=>a.status==='Interview'||a.history.some(h=>h.stage==='Interview'));
  return {total:submitted.length,interviews:interviewed.length,
    rate:submitted.length?Math.round(interviewed.length*100/submitted.length)+'%':'—'};
}
// Demo only: open with the hard case, a decent score that hides the gaps the job cares about.
function renderDemoFit(jobs){
  const j=state.demo?jobs.filter(x=>x.fit?.key_gaps.length).sort((a,b)=>b.fit.total-a.fit.total)[0]:null,box=$('demoFit');
  box.hidden=!j;
  if(!j)return;
  const more=el('button','See every job explained →');
  more.className='secondary';more.type='button';more.onclick=()=>tab('discover');
  box.replaceChildren(el('h2','A good score can hide a weak match'),el('p',j.title+' · Match '+(j.score??'unknown')+' (sample job)'),...fitVerdict(j),
    el('p','You have: '+(j.matched.join(', ')||'none of them')),more);
}
function renderDesk(jobs,byId){
  renderDemoFit(jobs);
  $('accountLink').hidden=!state.account||state.demo;$('demoBanner').hidden=!state.demo;$('classicLink').hidden=Boolean(state.account);
  syncChoices();
  const apps=state.applications, queue=apps.filter(a=>pending.includes(a.status));
  const scheduled=state.interviews.filter(i=>i.status==='created' && Date.parse(i.start)>=Date.now());
  const due=queue.filter(a=>a.deadline && Date.parse(a.deadline+'T00:00:00')<=Date.now()+week);
  const good=state.scan.previous_matches_retained||['running','interrupted','failed','cancelled'].includes(state.scan_checkpoint?.status)?[]:jobs.filter(j=>j.score>=75 && !j.review_flags?.length && j.graduation_hint?.status!=='review');
  const result=outcomes(apps);
  const replies=[...state.outreach,...state.email_applications].filter(o=>o.provider_id && o.status==='replied');
  const follow=state.outreach.filter(o=>o.kind==='followup' && o.status==='draft');
  $('welcome').textContent=state.profile.name?'Welcome back, '+state.profile.name:'Your next move';
  const setup=!state.profile.boards.length||!state.profile.skills.length||!state.profile.role.trim();
  $('summary').textContent=setup?'Start with your resume and target role. We will help configure search sources and find suitable opportunities.':
    'Scheduled scans '+(state.profile.scheduled?'on':'off')+' · Last scan '+(state.scan.status||'not run')+' · Google '+(state.google?'connected':'disconnected');
  $('next').textContent=setup?'Start my job search →':'Discover jobs →';
  $('next').onclick=()=>tab(setup?'profile':'discover');
  $('metrics').replaceChildren();
  for(const [label,value,id,hint] of [
    [state.scan.previous_matches_retained?'Retained matches':'Latest matches',jobs.length,'discover',state.scan.previous_matches_retained?'Last successful shortlist; rescan before preparation':'Current scan shortlist'],
    ['Strong matches',good.length,'discover','Score ≥75 without a cohort flag. Verify eligibility.'],
    ['Awaiting review',queue.length,'applications','Saved through approval'],
    ['With receipt',result.total,'applications','Recorded confirmations including Gmail send IDs'],
    ['Detected replies',replies.length,'analytics','Provider-linked email records in snapshot. May include automated replies.'],
    ['Upcoming interviews',scheduled.length,'interviews','Future calendar entries'],
    ['Follow-up drafts',follow.length,'outreach','Unsent in latest 200 outreach records'],
    ['Interview rate',result.rate,'analytics','Recorded interview stages among applications with receipts']
  ]){
    const tile=jump('',id);
    tile.title=hint;
    tile.append(el('span',label),el('strong',value));
    $('metrics').append(tile);
  }
  $('recent').replaceChildren();
  for(const entry of state.audit.slice(0,4)){
    $('recent').append(el('p',entry.action+' · '+new Date(entry.at).toLocaleDateString()));
  }
  if(!state.audit.length)$('recent').append(el('p','Saved changes and scans will appear here.'));
  $('recent').append(jump('Activity log →','analytics'));
  const steps=$('nextSteps');
  steps.replaceChildren();
  for(const row of due.slice(0,3))steps.append(jump(row.deadline+' · '+(byId[row.job_id]?.title||'Review deadline'),'applications'));
  if(scheduled.length)steps.append(jump('Prepare for your next interview','practice'));
  if(queue.length)steps.append(jump('Review your pipeline','applications'));
  if(follow.length)steps.append(jump('Review follow-ups','outreach'));
  steps.append(jump('Today’s actions & system health →','home'),jump('Google connection →','outreach'));
  learningPlan(jobs);
  report(apps,byId);
  if(current==='analytics')summarize();
  $('assistant').onsubmit=e=>{
    e.preventDefault();
    const q=$('ask').value.toLowerCase();
    const best=[...jobs].sort((a,b)=>Number(Boolean(a.above_level))-Number(Boolean(b.above_level))||needsCheck(a)-needsCheck(b)||b.score-a.score)[0];
    if(/week|progress|summary/.test(q))return tab('analytics');
    if(/skill|learn|gap/.test(q))return tab('learning');
    if(/interview/.test(q))return tab('practice');
    if(/pending|application/.test(q))return tab('applications');
    if(/intern|discover|find/.test(q)){
      $('query').value=q.includes('intern')?'intern':'';
      $('mode').value='';
      $('scoreFilter').value='0';
      $('query').oninput();
      return tab('discover');
    }
    if(/resume|cover/.test(q))return tab('advanced');
    $('answer').textContent=/best|strong|why|match/.test(q)?
      best?best.title+' · '+best.company+' · '+(best.score??'Unscored')+' · '+(best.title_match_reason||'Title evidence unavailable')+' · Skills: '+(best.matched.join(', ')||'none detected'):'Scan your configured boards first.':
      'Try “strongest matches”, “find internships”, “pending applications”, “interview”, “resume”, “skills” or “weekly progress”.';
  };
}
function arrangement(job){
  const text=job.location+' '+job.title;
  return /\bhybrid\b/i.test(text)?'Hybrid':/\bremote\b/i.test(text)?'Remote':/\bon[- ]?site\b/i.test(text)?'On-site':'Unknown';
}
const UNKNOWN_SITE='Found only on lesser-known job sites. Confirm it on the company website before sharing personal details.';
function jobDetails(card,j){
  const more=el('details');
  more.append(el('summary','Match evidence & eligibility'));
  for(const p of [...card.querySelectorAll('p')].slice(1))more.append(p);
  more.append(el('p',j.title_match_reason||'Title evidence unavailable'));
  const deadline=j.deadline_hint||{};
  more.append(el('p',deadline.date?'Application deadline mentioned: '+deadline.date+' (verify employer timezone and live listing)':deadline.status==='ambiguous'?'Conflicting deadlines; check listing':'Application deadline not confirmed'));
  for(const evidence of deadline.evidence||[])more.append(el('p',evidence));
  if(j.target_priority?.coverage!=null)more.append(el('p','Preferred skill overlap: '+j.target_priority.coverage+'% · '+(j.target_priority.matches.join(', ')||'None')+' (ranking preference only)'));
  if(j.catalogue_source?.fetched_at)more.append(el('p',(j.catalogue_source.cached?'Cached public response: ':'Public response fetched: ')+new Date(j.catalogue_source.fetched_at).toLocaleString()+'. Verify live listing before applying.'));
  if(j.published_at)more.append(el('p','Provider publication timestamp: '+j.published_at));
  if(j.provider_updated_at)more.append(el('p','Provider update timestamp: '+j.provider_updated_at+' (not publication date)'));
  card.querySelector('p').after(el('p',arrangement(j)+' · Match '+(j.score??'unknown')),more);
  if(j.base_score!=null)more.append(el('p','Base '+j.base_score+' · +5 per matching skill in your evidence (max 10), then evidence and seniority caps. Evidence: '+(j.evidence_skills.join(', ')||'none')));
  if(j.above_level)more.append(el('p','Senior role: listed after early-career matches. Set your years of experience in Candidate to change this.'));
  if(j.source==='google'){
    more.append(el('p','Found through Google Jobs'+(j.posted_text?', posted '+j.posted_text:'')+'. Confirm that it is still open.'));
    for(const x of (j.apply_links||[]).slice(1))more.append(link('Also on '+x.title,x.url),document.createTextNode(' '));
    if(j.link_kind==='other')more.before(el('p',UNKNOWN_SITE));
  }
  for(const reason of j.eligibility_checks||[])more.before(el('p','Check eligibility: '+reason));
  for(const reason of j.review_flags||[])card.prepend(el('strong',reason));
  card.append(action('Prepare & apply',()=>openApplyKit(j)));
}
function filterJobRows(jobs,query,mode,minScore){
  const term=String(query||'').trim().toLowerCase();
  const threshold=Number(minScore)||0;
  return jobs.filter(job=>{
    const text=[job.title,job.company,job.location].join(' ').toLowerCase();
    return text.includes(term)&&(!mode||arrangement(job)===mode)&&
      (threshold===0||(Number.isFinite(job.score)&&job.score>=threshold));
  }).sort((a,b)=>{
    const flag=j=>Number(Boolean(j.review_flags?.length||j.graduation_hint?.status==='review'));
    const priority=j=>(j.score??-1)+(j.score!=null&&j.target_priority?.coverage!=null?0.15*j.target_priority.coverage:0);
    return flag(a)-flag(b)||Number(Boolean(a.above_level))-Number(Boolean(b.above_level))||needsCheck(a)-needsCheck(b)||priority(b)-priority(a)||(b.score??-1)-(a.score??-1)||String(a.id||'').localeCompare(String(b.id||''));
  });
}
function needsCheck(j){return Number(Boolean(j.eligibility_checks?.length))}
function parseSavedFilter(raw){
  try{
    const values=JSON.parse(raw);
    if(!Array.isArray(values)||typeof values[0]!=='string'||typeof values[1]!=='string')return null;
    const mode=['','Remote','Hybrid','On-site','Unknown'].includes(values[1])?values[1]:'';
    const score=['0','50','70','75','85'].includes(String(values[2]))?String(values[2]):'0';
    return [values[0],mode,score];
  }catch{return null}
}
let pageIndex=0,appPage=0,appRequest=0;
const appEdits=new Map();
window.addEventListener('beforeunload',e=>{if(appEdits.size){e.preventDefault();e.returnValue='';}});
function bindLists(jobs,listJobs,listApps,byId){
  function show(){
    const rows=filterJobRows(jobs,$('query').value,$('mode').value,$('scoreFilter').value);
    const size=10;
    pageIndex=Math.min(pageIndex,Math.max(0,Math.ceil(rows.length/size)-1));
    const start=size*pageIndex;
    const pager=$('pages');
    pager.replaceChildren(el('span',rows.length?(start+1)+'–'+Math.min(rows.length,start+size)+' of '+rows.length:'No matches. Check filters, boards and scan results.'));
    if(start)pager.append(action('Previous',()=>{pageIndex--;show()}));
    if(rows.length>start+size)pager.append(action('Next',()=>{pageIndex++;show()}));
    listJobs(rows.slice(start,start+size));
    showDeck(rows);
  }
  $('query').oninput=$('mode').onchange=$('scoreFilter').onchange=()=>{pageIndex=0;show()};
  $('rememberSearch').onclick=()=>{
    localStorage.cpFilter=JSON.stringify([$('query').value,$('mode').value,$('scoreFilter').value]);
    notice('Filter saved on this browser.');
  };
  $('restoreSearch').onclick=()=>{
    const filter=parseSavedFilter(localStorage.cpFilter);
    if(!filter)return notice('No valid saved filter. Save a new filter first.');
    [$('query').value,$('mode').value,$('scoreFilter').value]=filter;
    $('query').oninput();
  };
  show();
  const draw=async()=>{
    const generation=++appRequest,size=12,pager=$('appPages'),root=$('apps');
    const start=appPage*size;
    pager.textContent='Loading applications…';root.setAttribute('aria-busy','true');root.replaceChildren();
    try{
      const query='?q='+encodeURIComponent($('appQuery').value.trim())+'&stage='+encodeURIComponent($('stage').value)+'&offset='+start+'&limit='+size;
      const result=await api('/application-page'+query);
      if(generation!==appRequest)return;
      const last=Math.max(0,Math.ceil(result.total/size)-1);
      if(appPage>last){appPage=last;return draw()}
      for(const row of result.items)byId[row.job_id]=row.job;
      pager.replaceChildren(el('span',result.total?(start+1)+'–'+Math.min(start+size,result.total)+' of '+result.total:'No applications match'));
      if(start)pager.append(action('Previous applications',()=>{appPage--;draw()}));
      if(start+size<result.total)pager.append(action('Next applications',()=>{appPage++;draw()}));
      listApps(result.items);
      if(!result.items.length)root.append(el('p','No applications here. Save a discovery or adjust your filters.'));
    }catch(e){
      if(generation===appRequest){pager.replaceChildren(el('span','Cannot load applications: '+e.message),action('Retry applications',draw))}
    }finally{if(generation===appRequest)root.setAttribute('aria-busy','false')}
  };
  $('appQuery').oninput=$('stage').onchange=()=>{appPage=0;draw()};
  draw();
}
for(const stage of appStatus)$('stage').append(el('option',stage));
function applicationCard(card,a,select,receipt){
  let lane=$('lane'+appStatus.indexOf(a.status));
  if(!lane){
    lane=el('div');
    lane.id='lane'+appStatus.indexOf(a.status);
    lane.style.order=appStatus.indexOf(a.status);
    lane.append(el('h3',a.status));
    $('apps').append(lane);
  }
  const notes=el('textarea'),deadline=el('input'),journal=el('details');
  notes.maxLength=2000;
  notes.value=a.notes||'';
  deadline.type='date';
  deadline.value=a.deadline||'';
  journal.append(el('summary','Stage history'));
  for(const h of a.history)journal.append(el('p',new Date(h.at).toLocaleString()+' · '+h.stage));
  if(!a.history.length)journal.append(el('p','Earlier transitions were not recorded.'));
  for(const [name,input] of [['Stage',select],['Confirmation',receipt],['Deadline',deadline],['Private notes',notes]]){
    const label=el('label',name);
    label.append(input);
    card.append(label);
  }
  const saved={status:a.status,receipt:a.receipt||'',deadline:a.deadline||'',notes:a.notes||'',expected_updated:a.updated};
  const previous=appEdits.get(a.job_id);
  if(previous){select.value=previous.status;receipt.value=previous.receipt;deadline.value=previous.deadline;notes.value=previous.notes}
  const status=el('p');status.setAttribute('role','status');
  const discard=action('Discard unsaved edits',()=>{appEdits.delete(a.job_id);render()});
  const update=btn('Update status',async()=>{
    const draft=appEdits.get(a.job_id)||saved;
    if(draft.expected_updated!==a.updated)throw Error('Server record changed. Discard the local edits and review the latest record before editing again.');
    await api('/application','POST',{job_id:a.job_id,...draft});
    if(appEdits.get(a.job_id)===draft)appEdits.delete(a.job_id);
  });
  function indicate(){const draft=appEdits.get(a.job_id),conflict=!!draft&&draft.expected_updated!==a.updated;status.textContent=conflict?'Server record changed. Discard local edits and review the latest version.':draft?'Unsaved edits in this tab.':'';update.disabled=conflict;discard.hidden=!draft}
  for(const input of [select,receipt,deadline,notes])input.addEventListener('input',()=>{
    const draft={status:select.value,receipt:receipt.value,deadline:deadline.value,notes:notes.value,expected_updated:appEdits.get(a.job_id)?.expected_updated??a.updated};
    if(JSON.stringify(draft)===JSON.stringify(saved))appEdits.delete(a.job_id);else appEdits.set(a.job_id,draft);
    indicate();
  });
  indicate();card.append(update,discard,status,journal);
  lane.append(card);
}
$('cancel').onclick=async()=>{
  try{await api('/cancel-scan','POST',{});notice('Cancellation requested after the current batch.')}
  catch(e){notice(e.message)}
};
function learningPlan(jobs){
  const counts=new Map();
  for(const job of jobs)for(const skill of new Set(job.missing))counts.set(skill,(counts.get(skill)||0)+1);
  const root=$('goals');
  root.replaceChildren(el('p',counts.size?'Skills mentioned in the latest matches but absent from your profile. Pick one project this week. Progress stays in this browser.':'Scan for matches to identify missing skills.'));
  for(const [skill,n] of [...counts].sort((a,b)=>b[1]-a[1]).slice(0,8)){
    const d=card(), key='cpGoal:'+skill;
    d.append(el('h3',skill+' · '+n+' listings'),link('Search free Microsoft Learn resources','https://learn.microsoft.com/en-us/training/browse/?terms='+encodeURIComponent(skill)));
    for(const [i,task] of ['Review the fundamentals','Build a small demo for '+jobs.find(j=>j.missing.includes(skill)).title,'Document results before editing your resume'].entries()){
      const label=el('label'),box=el('input');
      box.type='checkbox';
      box.checked=localStorage[key+i]==='1';
      box.onchange=()=>localStorage[key+i]=box.checked?'1':'0';
      label.append(box,task);
      d.append(label);
    }
    root.append(d);
  }
}
function mockAnswer(d,q){
  const fields=['Situation','Task','Action','Result'].map(name=>{
    const label=el('label',name),input=el('textarea');
    label.append(input);d.append(label);
    return input;
  });
  const result=el('p'), attempts=el('ol');
  let lastCheck=null;
  result.role='status';
  d.append(action('Check STAR structure',()=>{
    lastCheck=fields.map(x=>x.value.trim().split(/\s+/).filter(Boolean).length>=5);
    const count=lastCheck.filter(Boolean).length;
    result.textContent=count+'/4 sections contain at least five words. Structure only. Check facts and evidence yourself. '+q.guidance;
    attempts.append(el('li',new Date().toLocaleTimeString()+' · '+count+'/4'));
  }),action('Save structure check privately',async()=>{
    if(!lastCheck)return result.textContent='Check STAR structure first.';
    const label=prompt('Label for this practice check (no private answers)', 'Interview practice');
    if(!label?.trim()||!confirm('Store only the label and four structure checks encrypted for 30 days?'))return;
    try{await api('/private-library/practice','POST',{label:label.trim(),sections:lastCheck,days:30,confirm:true});result.textContent='Structure check saved privately.'}catch(e){result.textContent=e.message}
  }),result,attempts);
}
function report(apps,byId){
  const root=$('report'),group=el('select'),rows=el('div');
  group.setAttribute('aria-label','Group outcomes by');
  group.append(el('option','Company'),el('option','Role'));
  const recent=apps.filter(a=>Date.parse(a.updated)>=Date.now()-week);
  root.replaceChildren(el('h3','Last seven days · '+recent.length+' applications updated'),
    el('p','Interview rate uses recorded interview stages among jobs with receipts. Older transitions may be missing. Gmail acceptance does not confirm employer receipt.'),group,rows);
  group.onchange=()=>{
    const buckets=new Map();
    rows.replaceChildren();
    for(const a of apps){
      const key=byId[a.job_id]?.[group.value==='Role'?'title':'company']||'Unknown';
      if(!buckets.has(key))buckets.set(key,[]);
      buckets.get(key).push(a);
    }
    for(const [name,records] of buckets){
      const r=outcomes(records),bar=el('progress');
      bar.max=records.length;bar.value=r.total;
      bar.setAttribute('aria-label','Receipt coverage for '+name);
      rows.append(el('p',name+' · '+r.total+'/'+records.length+' with receipts · '+r.interviews+' interviewed · '+r.rate),bar);
    }
  };
  group.onchange();
}
$('privacy').append(action('Clear browser filters and learning progress',()=>{
  for(const key of Object.keys(localStorage))if(key==='cpFilter'||key.startsWith('cpGoal:'))localStorage.removeItem(key);
  render();notice('Browser filters and goals cleared.');
}));
async function start(){
  try{await refresh();hydrate();notice('');tab(location.hash.slice(1))}
  catch(e){notice('Cannot load workspace. '+e.message);$('notice').append(action('Retry',start))}
}
start();

$('compare').onclick=async()=>{
  const button=$('compare'), root=$('comparison'),job=$('advancedJob').value;
  const files=[$('evidenceResume').files[0],$('alternate').files[0]];
  if(!job||files.some(f=>!f)){root.textContent='Choose a job and both resume files.';return}
  button.disabled=true;
  root.textContent='Checking both files…';
  try{
    const results=[];
    for(const file of files){
      const form=new FormData();
      form.append('resume',file);
      form.append('job_id',job);
      const response=await fetch('/api/workspace/resume-evidence',{method:'POST',headers:{'X-CareerPilot':'local'},body:form});
      const data=await response.json();
      if(!response.ok)throw Error(data.detail||'Check file format and size.');
      results.push(el('p',file.name+' · '+(data.coverage==null?'Unknown':data.coverage+'%')+' · Missing mentions: '+(data.missing.join(', ')||'none')));
    }
    root.replaceChildren(...results,el('p','Keyword heuristic only. Employers may assess resumes differently.'));
  }catch(e){root.textContent=e.message}finally{button.disabled=false}
};
$('addGitlab').onclick=()=>{
  const boards=new Set($('boards').value.split('\n').map(v=>v.trim()).filter(Boolean));
  boards.add('greenhouse:gitlab');
  if(boards.size>120)return notice('Remove a board first. Maximum 120.');
  $('boards').value=[...boards].join('\n');
  tab('profile');
  $('boards').focus();
  notice('Review boards and save settings before scanning.');
};

const summaryBox=el('article');
$('analytics').querySelector('h2').after(summaryBox);
let reportGeneration=0;
async function summarize(){
  const generation=++reportGeneration;
  summaryBox.textContent='Loading activity…';
  try{
    const data=await api('/progress');
    if(generation!==reportGeneration)return;
    const period=el('select'), lines=el('div');
    period.setAttribute('aria-label','Activity period');
    period.append(new Option('Last seven days','7'),new Option('Last 24 hours','1'));
    period.onchange=()=>{
      const p=data.periods[period.value];
      lines.replaceChildren(el('p',p.scan_reports+' scan reports · '+p.applications_touched+' applications updated · '+p.outreach_drafts_created+' outreach drafts created'),
        el('p',p.applied_with_receipt+' applied with receipt · '+p.interview_stage+' reached interview · '+p.offer_stage+' reached offer'));
    };
    period.onchange();
    summaryBox.replaceChildren(period,lines,action('Download activity JSON',()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const a=el('a');a.href=url;a.download='careerpilot-progress.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }));
  }catch(e){summaryBox.replaceChildren(el('p',e.message),action('Retry report',summarize))}
}

async function showPrivateLibrary(kind,root){
  root.textContent='Loading private records…';
  try{
    const result=await api('/private-library');
    root.replaceChildren(el('p',result.note));
    for(const record of result.items.filter(x=>x.kind===kind)){
      const row=card();
      row.append(el('h3',record.label||'Locked record'),el('p','Expires '+new Date(record.expires).toLocaleDateString()));
      if(record.sections)row.append(el('p',record.sections.filter(Boolean).length+'/4 structure checks — not answer quality'));
      if(kind==='resume'&&!record.locked)row.append(action('Download extracted TXT',async()=>{
        try{
          const response=await fetch('/api/workspace/private-library/'+encodeURIComponent(record.id)+'/download',{headers:{'X-CareerPilot':'local'}});
          if(!response.ok)throw Error('Cannot download version');
          const url=URL.createObjectURL(await response.blob());
          const a=el('a');a.href=url;a.download='careerpilot-resume-version.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
        }catch(e){notice(e.message)}
      }));
      row.append(action('Delete saved record',async()=>{
        if(!confirm('Delete this private record? Independent backups may retain copies.'))return;
        try{await api('/private-library/'+encodeURIComponent(record.id),'DELETE');await showPrivateLibrary(kind,root)}catch(e){notice(e.message)}
      }));root.append(row);
    }
    if(!result.items.some(x=>x.kind===kind))root.append(el('p','No saved records.'));
  }catch(e){root.textContent=e.message}
}
$('libraryRefresh').onclick=()=>showPrivateLibrary('resume',$('libraryVersions'));
$('practiceHistory').onclick=()=>showPrivateLibrary('practice',$('practiceRecords'));
$('librarySave').onclick=async()=>{
  const file=$('evidenceResume').files[0],label=$('libraryLabel').value.trim(),days=$('libraryDays').value,root=$('libraryVersions'),button=$('librarySave');
  if(!file||!label){root.textContent='Choose the current resume file and enter a label.';return}
  if(!confirm('Save extracted resume text encrypted for '+days+' days? Original formatting is not saved.'))return;
  button.disabled=true;
  try{
    const form=new FormData();form.append('resume',file);form.append('label',label);form.append('days',days);form.append('confirm','true');
    const response=await fetch('/api/workspace/private-library/resume',{method:'POST',headers:{'X-CareerPilot':'local'},body:form});
    const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Could not save private version');
    await showPrivateLibrary('resume',root);
  }catch(e){root.textContent=e.message}finally{button.disabled=false}
};

function updateSetupProgress(){
  const steps=[['1 · Resume & skills',split($('skills').value).length>0],['2 · Target role',!!$('role').value.trim()],['3 · Search sources',!!$('boards').value.trim()]];
  $('setupProgress').replaceChildren(...steps.map(([label,done])=>el('span',(done?'Done: ':'Pending: ')+label)));
}
for(const id of ['skills','role','boards'])$(id).addEventListener('input',updateSetupProgress);
async function setupSources(){
  if($('boards').value.trim())return;
  const place=$('location').value.trim();
  if(!place||/india/i.test(place)){
    const india=await api('/india-boards');
    if(!$('boards').value.trim())$('boards').value=india.map(x=>x.board).join('\n');
    updateSetupProgress();
    return;
  }
  const [starter,expanded,ashby]=await Promise.all([api('/board-directory'),api('/expanded-boards'),api('/ashby-boards')]);
  const groups=[starter,expanded.filter(x=>x.board.startsWith('greenhouse:')),expanded.filter(x=>x.board.startsWith('lever:')),ashby],selected=new Set();
  for(let i=0;i<Math.max(...groups.map(g=>g.length));i++)for(const g of groups)if(g[i]&&selected.size<120)selected.add(g[i].board);
  if(!$('boards').value.trim())$('boards').value=[...selected].join('\n');
  updateSetupProgress();
}
$('setupSources').onclick=async()=>{
  const b=$('setupSources');b.disabled=true;
  try{await setupSources();$('setupResult').textContent='Search sources ready. Review or edit them before scanning.'}
  catch(e){$('setupResult').textContent=e.message}finally{b.disabled=false}
};
$('indiaBoards').onclick=async()=>{
  const b=$('indiaBoards');b.disabled=true;
  try{
    const india=(await api('/india-boards')).map(x=>x.board),old=$('boards').value.split('\n').map(x=>x.trim()).filter(Boolean);
    const merged=[...new Set([...india,...old])],kept=merged.slice(0,120);
    $('boards').value=kept.join('\n');updateSetupProgress();
    $('setupResult').textContent=india.length+' companies with recent India openings added first. '+(merged.length>120?merged.length-120+' earlier boards were removed to stay within 120. ':'')+'Save to use them.';
  }catch(e){$('setupResult').textContent=e.message}finally{b.disabled=false}
};
function compareSkillMentions(skills,jd){
  const seen=new Set(),unique=[];
  for(const value of skills){const s=value.trim(),key=s.toLowerCase();if(s&&!seen.has(key)){seen.add(key);unique.push(s)}}
  const found=unique.filter(s=>new RegExp('(^|[^\\w+])'+s.replace(/[.*+?^\${}()|[\]\\]/g,'\\$&')+'(?=$|[^\\w+])','i').test(jd));
  return {found,other:unique.filter(s=>!found.includes(s))};
}
$('checkJD').onclick=()=>{
  const jd=$('setupJD').value.trim(),skills=split($('skills').value),root=$('jdResult');
  if(!jd||!skills.length){root.textContent='Add a job description and review your resume skills first.';return}
  const result=compareSkillMentions(skills,jd);
  root.replaceChildren(el('p','Your stated skills mentioned in this description: '+(result.found.join(', ')||'None detected')),el('p','Your other stated skills: '+(result.other.join(', ')||'None')),el('p','Literal mentions only; not verified eligibility or an ATS prediction.'));
};
$('useJD').onclick=()=>{
  const jd=$('setupJD').value.trim(),skills=split($('skills').value),root=$('jdResult');
  if(!jd||!skills.length){root.textContent='Add a job description and review your resume skills first.';return}
  const selected=compareSkillMentions(skills,jd).found.slice(0,30);
  if(!selected.length){root.textContent='No confirmed skill overlap. Existing preferences unchanged.';return}
  $('targetSkills').value=selected.join(', ');root.textContent='Preferred skills selected: '+selected.join(', ')+'. Save settings to use them for ranking.';
};
$('setupFind').onclick=async()=>{
  const b=$('setupFind'),result=$('setupResult');
  if(!split($('skills').value).length||!$('role').value.trim()){result.textContent='Review your resume skills and enter a target role first.';return}
  b.disabled=true;result.textContent='Saving your profile and preparing search sources…';
  try{await setupSources();await api('/profile','PUT',profileFromForm());await refresh();tab('discover');$('scan').click();result.textContent='Settings saved. Review scan progress in Discover.'}
  catch(e){result.textContent=e.message}finally{b.disabled=false}
};
