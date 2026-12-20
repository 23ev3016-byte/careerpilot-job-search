'use strict';
const $=id=>document.getElementById(id), split=s=>s.split(',').map(x=>x.trim()).filter(Boolean);
let state=null,current='profile';
function el(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e}
function notice(t){$('notice').textContent=t}
async function api(path,method='GET',body){const r=await fetch('/api/workspace'+path,{method,headers:{'Content-Type':'application/json','X-CareerPilot':'local'},body:body===undefined?undefined:JSON.stringify(body)});const j=await r.json();if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));return j}
async function perform(fn){try{await fn();await refresh();notice('Saved / completed. Review the activity log.');window.scrollTo({top:0,behavior:'smooth'})}catch(e){notice(e.message);try{await refresh()}catch{}}}
function btn(text,fn){const b=el('button',text);b.className='secondary';b.type='button';b.onclick=()=>perform(fn);return b}
function link(text,url){const a=el('a',text);try{const u=new URL(url);if(u.protocol==='https:')a.href=u.href}catch{}a.target='_blank';a.rel='noopener noreferrer';return a}
function card(){const d=el('article');d.className='job';return d}
function tab(id){current=id;document.querySelectorAll('.panel').forEach(x=>x.hidden=x.id!==id);document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.id===id))}
for(const [id,label] of Object.entries({home:'Today',profile:'Candidate',discover:'Discover',applications:'Applications',contacts:'Recruiters',outreach:'Outreach',interviews:'Interviews',analytics:'Analytics'})){const b=el('button',label);b.dataset.id=id;b.onclick=()=>{tab(id);if(id==='home')loadActions().catch(e=>notice(e.message))};$('nav').append(b)}
function hydrate(){const p=state.profile;renderPortalLinks(p);for(const k of ['name','role','location','evidence','level'])$(k).value=p[k];$('skills').value=p.skills.join(', ');$('boards').value=p.boards.join('\n');$('salary').value=p.min_monthly_inr;$('interval').value=p.interval_hours;$('scheduled').checked=p.scheduled;$('experienceYears').value=p.experience_years??'';$('graduationYear').value=p.graduation_year??'';$('minimumMatch').value=p.minimum_match??0;$('autoPrepare').checked=!!p.auto_prepare}
function options(id,items,placeholder){const node=$(id),old=node.value;node.replaceChildren();const empty=el('option',placeholder);empty.value='';node.append(empty);for(const [v,t] of items){const o=el('option',t);o.value=v;node.append(o)}if(items.some(x=>x[0]===old))node.value=old}
const appStatus=['Saved','Approved for application','Applied','Recruiter replied','Interview','Offer','Rejected','Withdrawn'];
function render(){
 const latest=new Set(state.latest_job_ids||[]), currentJobs=state.jobs.filter(j=>latest.has(j.id));const savedIds=new Set(state.applications.map(a=>a.job_id));options('coachJob',state.jobs.filter(j=>latest.has(j.id)||savedIds.has(j.id)).map(j=>[j.id,j.company+' — '+j.title]),'Choose a job'); const byId=Object.fromEntries(state.jobs.map(j=>[j.id,j]));const metrics=$('metrics');metrics.replaceChildren();for(const [label,n] of [['Latest scan matches',currentJobs.length],['Tracked applications',state.applications.length],['Recruiter replies',state.outreach.filter(x=>x.status==='replied').length+(state.email_applications||[]).filter(x=>x.status==='replied').length]]){const d=el('article');d.append(el('span',label),el('strong',String(n)));metrics.append(d)}
 $('scanreport').textContent=state.scan.at?('Fetched: '+state.scan.fetched+' · Showing: '+currentJobs.length+' · Eligible before limit: '+(state.scan.eligible_matches??'not recorded')+' · Boards responding: '+(state.scan.boards_succeeded??'?')+'/'+(state.scan.boards_attempted??'?')+' · Board errors: '+state.scan.errors.length+'\n'+state.scan.errors.map(e=>e.board+': '+e.error).join('\n')+'\nLast scan: '+new Date(state.scan.at).toLocaleString()):'No scan yet.';
 $('respondingBoards').textContent=(state.scan.responding_boards||[]).join(' · ')||'No responding-board details recorded yet.';
 const counts={};for(const j of currentJobs)counts[j.company]=(counts[j.company]||0)+1;$('companies').textContent=Object.entries(counts).map(([c,n])=>c+': '+n+' matched listings').join(' · ');
 $('jobs').replaceChildren();for(const j of [...currentJobs].sort((a,b)=>(b.score??-1)-(a.score??-1))){const d=card();d.append(el('h3',j.title),el('p',j.company+' · '+j.location+' · last seen '+new Date(j.seen).toLocaleString()),el('p','Heuristic match: '+(j.score??'unknown')+' · Level hint: '+j.level_hint+' · Minimum experience mentioned: '+(j.experience_minimum==null?'unconfirmed':j.experience_minimum+' years')),el('p','Graduation cohort mentioned: '+(j.graduation_hint?.years?.join(', ')||'Unconfirmed')+(j.graduation_hint?.status==='review'?' (review eligibility)':'')),el('p','Matching skills: '+(j.matched.join(', ')||'None')),el('p','Other mentioned skills: '+(j.missing.join(', ')||'None')),el('p',j.salary?'Salary evidence: '+j.salary.evidence:'Salary unconfirmed'),link('Official listing',j.url),btn('Save job',()=>api('/application','POST',{job_id:j.id,status:'Saved'})),btn('Prepare outreach',async()=>{tab('outreach');$('jobselect').value=j.id}));$('jobs').append(d)}
 $('apps').replaceChildren();for(const a of state.applications){const j=byId[a.job_id];if(!j)continue;const d=card();d.append(el('h3',j.title),el('p',j.company+' · '+a.status),link('Open official application',j.url),btn('Prepare official form',()=>openForm(j.id)));const select=el('select');for(const s of appStatus){const o=el('option',s);o.value=s;select.append(o)}select.value=a.status;const receipt=el('input');receipt.placeholder='Actual confirmation / receipt';receipt.value=a.receipt;d.append(select,receipt,btn('Update status',()=>api('/application','POST',{job_id:j.id,status:select.value,receipt:receipt.value})));$('apps').append(d)}
 $('directory').replaceChildren();for(const c of state.contacts){const d=card();d.append(el('h3',c.name+' · '+c.company),el('p',c.email+(c.optout?' · Opted out':'')),link('Source evidence',c.source));if(!c.optout)d.append(btn('Do not contact',async()=>{if(confirm('Block further outreach to this contact?'))await api('/contact/'+encodeURIComponent(c.email)+'/optout','POST',{})}));$('directory').append(d)}
 $('selfTest').disabled=!state.google;$('calendarTest').disabled=!state.google;$('calendarCleanup').disabled=!state.google; $('googleStatus').textContent=state.google?'Google connected for this server session.':state.google_configured?'Google not connected.':'Google OAuth credentials not configured; local drafts still work.';
 options('jobselect',currentJobs.map(j=>[j.id,j.company+' — '+j.title]),'Choose a job');options('contactselect',state.contacts.filter(c=>!c.optout).map(c=>[c.email,c.company+' — '+c.email]),'Choose a contact');
 $('drafts').replaceChildren();for(const x of state.outreach){const d=card();d.append(el('h3',x.kind+' · '+x.status),el('p','To: '+x.email));const subj=el('input');subj.value=x.subject;const body=el('textarea');body.value=x.body;subj.readOnly=body.readOnly=x.status!=='draft';d.append(subj,body);if(x.status==='draft'){d.append(btn('Save edits',()=>api('/outreach/'+x.id,'PUT',{subject:subj.value,body:body.value})),btn('Approve & send',async()=>{if(subj.value!==x.subject||body.value!==x.body)throw Error('Save edits first');if(confirm('Send this exact message to '+x.email+'?'))await api('/outreach/'+x.id+'/send','POST',{confirm:true,revision:x.revision})}),btn('Cancel draft',()=>api('/outreach/'+x.id+'/cancel','POST',{})))}if(x.reply)d.append(el('pre',JSON.stringify(JSON.parse(x.reply),null,2)));$('drafts').append(d)}
 $('events').replaceChildren();for(const x of state.interviews){const d=card();d.append(el('h3',x.title),el('p',x.start+' — '+x.end+' · '+x.status));if(x.link)d.append(link('Open Google Calendar',x.link));$('events').append(d)}
 $('funnel').replaceChildren();for(const s of appStatus){$('funnel').append(el('p',s+': '+state.applications.filter(a=>a.status===s).length))}const sent=state.outreach.filter(o=>['sent','replied'].includes(o.status)).length;const replies=state.outreach.filter(o=>o.status==='replied').length;$('funnel').append(el('p','Tracked email reply rate: '+(sent?Math.round(100*replies/sent)+'% ('+replies+'/'+sent+')':'Not enough data')+'; descriptive, not predictive.'));
 $('audit').replaceChildren();for(const a of state.audit)$('audit').append(el('p',a.at+' · '+a.action+' · '+a.detail))
}
async function refresh(){state=await api('');render()}
$('upload').onsubmit=e=>{e.preventDefault();perform(async()=>{const f=new FormData();f.append('file',$('cv').files[0]);const r=await fetch('/api/resume',{method:'POST',body:f});const j=await r.json();if(!r.ok)throw Error(j.detail);$('skills').value=j.skills.join(', ');notice('Review extracted skills then save settings.')})}
$('save').onclick=()=>perform(()=>api('/profile','PUT',{name:$('name').value,skills:split($('skills').value),role:$('role').value,location:$('location').value,boards:$('boards').value.split('\n').map(s=>s.trim().toLowerCase()).filter(Boolean),min_monthly_inr:Number($('salary').value||0),experience_years:$('experienceYears').value===''?null:Number($('experienceYears').value),graduation_year:$('graduationYear').value===''?null:Number($('graduationYear').value),minimum_match:Number($('minimumMatch').value||0),level:$('level').value,scheduled:$('scheduled').checked,auto_prepare:$('autoPrepare').checked,interval_hours:Number($('interval').value||6),evidence:$('evidence').value}));
$('scan').onclick=async()=>{const button=$('scan');button.disabled=true;notice('Scanning public job boards…');$('scanProgress').textContent='Starting scan…';const timer=setInterval(async()=>{try{const p=await api('/scan-progress');if(p.running)$('scanProgress').textContent=p.completed+' / '+p.total+' boards processed'}catch{}},1000);try{await api('/scan','POST',{});await refresh();notice('Scan completed. Review current matches.');$('scanProgress').textContent='Scan complete.'}catch(e){notice(e.message);$('scanProgress').textContent='Scan did not complete.'}finally{clearInterval(timer);button.disabled=false}};
$('contactform').onsubmit=e=>{e.preventDefault();perform(()=>api('/contact','POST',{email:$('email').value,name:$('contactname').value||'Hiring Team',company:$('company').value,source:$('source').value}))};
$('draftform').onsubmit=e=>{e.preventDefault();perform(()=>api('/outreach','POST',{email:$('contactselect').value,job_id:$('jobselect').value,evidence:$('draftEvidence').value}))};
$('connect').onclick=()=>perform(async()=>{const r=await api('/google/connect?remember='+$('rememberGoogle').checked,'POST',{});location.href=r.url});
$('disconnect').onclick=()=>perform(async()=>{const r=await api('/google/disconnect','POST',{});if(r.forgotten===false)throw Error('Disconnected, but saved credential removal failed. Use Forget saved connection.')});$('replies').onclick=async()=>{try{const r=await api('/replies','POST',{});await refresh();notice(r.replies+' new replies detected · '+r.errors+' checks failed. Read originals in Gmail.')}catch(e){notice(e.message)}};$('followups').onclick=()=>perform(()=>api('/followups','POST',{}));
$('interviewform').onsubmit=e=>{e.preventDefault();perform(async()=>{const start=new Date($('start').value),end=new Date($('end').value);if(confirm('Add '+$('title').value+' to your calendar at '+start.toLocaleString()+'?'))await api('/interview','POST',{title:$('title').value,start:start.toISOString(),end:end.toISOString(),confirm:true})})};
$('export').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));const a=el('a');a.href=url;a.download='careerpilot-workspace.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
$('clear').onclick=()=>perform(async()=>{if(confirm('Delete all local workspace records and disconnect Google?')){await api('/clear','POST',{confirm:true});await refresh();hydrate()}});
refresh().then(()=>{hydrate();tab('profile')}).catch(e=>notice(e.message));

$('selfTest').onclick=async()=>{if(!state?.google)return;if(!confirm('Send one diagnostic email to your connected Google mailbox only?'))return;const button=$('selfTest');button.disabled=true;try{const r=await api('/google/self-test','POST',{confirm:true});$('selfTestResult').textContent='Gmail accepted test message to '+r.recipient+'. Check your Inbox or Sent.';await refresh()}catch(e){$('selfTestResult').textContent=e.message}finally{button.disabled=!state?.google}};

$('shortlist').onclick=()=>perform(async()=>{const r=await api('/shortlist','POST',{threshold:50,limit:10});$('queueResult').textContent=r.added+' jobs saved for review. No application submitted.'});

$('prepareReview').onclick=()=>perform(async()=>{const r=await api('/prepare-review','POST',{});$('queueResult').textContent=r.saved+' jobs saved · '+r.drafts+' review drafts · nothing sent or submitted.'});
$('restoreGoogle').onclick=()=>perform(()=>api('/google/restore','POST',{confirm:true}));
$('forgetGoogle').onclick=()=>perform(async()=>{if(confirm('Remove the remembered Google credential from this workspace?'))await api('/google/forget','POST',{confirm:true})});

let formJob='',formTarget='';
async function openForm(id){
 formJob='';formTarget='';$('formAssist').hidden=false;$('formRequirements').textContent='Checking the official listing…';$('preparedAnswers').value='';
 for(const id of ['answerEmail','answerPhone','answerPortfolio','answerAvailability','answerExperience','answerEducation','answerCover'])$(id).value='';
 $('answerName').value=state.profile.name||'';
 const info=await api('/form-checklist?job_id='+encodeURIComponent(id));
 formJob=id;formTarget=info.url;const root=$('formRequirements');root.replaceChildren(el('h4',info.title),el('p',info.mode),link('Open current official form',info.url),el('p',info.note));
 for(const q of info.questions)root.append(el('p',(q.required?'Required: ':'Optional: ')+q.label+' ('+q.fields.map(f=>f.type).join(', ')+')'));
 $('formAssist').scrollIntoView({behavior:'smooth'});
}
$('prepareAnswers').onclick=async()=>{try{if(!formJob)throw Error('First prepare a current official form');const answers={full_name:$('answerName').value,email:$('answerEmail').value,phone:$('answerPhone').value,portfolio:$('answerPortfolio').value,availability:$('answerAvailability').value,experience:$('answerExperience').value,education:$('answerEducation').value,cover_note:$('answerCover').value};const r=await api('/form-preparation','POST',{job_id:formJob,answers});$('preparedAnswers').value=r.title+' — '+r.company+'\n\n'+Object.entries(r.answers).map(([k,v])=>k.replaceAll('_',' ')+': '+v).join('\n\n')+'\n\n'+r.note}catch(e){notice(e.message)}};

$('suggestContacts').onclick=()=>perform(async()=>{
 const r=await api('/contact-suggestions');const root=$('suggestedContacts');root.replaceChildren(el('p',r.note));
 if(!r.contacts.length)root.append(el('p','No new role-based hiring contacts found in current high-scoring jobs.'));
 for(const item of r.contacts){
  const d=card();d.append(el('h3',item.title),el('p',item.email),el('p',item.evidence),link('Official listing',item.source));
  d.append(btn('Recheck and save',async()=>{
   const fresh=await api('/hiring-contacts?job_id='+encodeURIComponent(item.job_id));
   const verified=fresh.contacts.find(x=>x.email===item.email);
   if(!verified)throw Error('Address no longer supported by the current listing');
   if(confirm('Review this hiring instruction before saving '+verified.email+':\n\n'+verified.evidence))await api('/contact','POST',{email:verified.email,name:'Hiring Team',company:verified.company,source:verified.source});
  }));root.append(d)
 }
});

$('checkReadiness').onclick=async()=>{
 const b=$('checkReadiness'),root=$('readinessResults');b.disabled=true;root.textContent='Checking saved applications against official sources…';
 try{
  const result=await api('/application-readiness');root.replaceChildren(el('p',result.note));
  for(const item of result.items){
   const d=card();d.append(el('h3',item.title+' — '+item.company),el('p',item.route),el('p',item.note));
   if(item.url)d.append(link('Open current official listing',item.url));
   for(const option of item.email_options)d.append(el('p',option.email+' — '+option.evidence));
   if(item.url)d.append(btn('Prepare official form',()=>openForm(item.job_id)));
   root.append(d);
  }
 }catch(e){root.textContent=e.message}finally{b.disabled=false}
};

async function loadActions(){
 const data=await api('/action-center');const root=$('actionItems');root.replaceChildren(el('p',data.note),el('p','Scheduled scans: '+(data.scheduled?'on':'off')+' · Auto-prepare: '+(data.auto_prepare?'on':'off')));
 if(!data.items.length)root.append(el('p','No outstanding actions detected.'));
 for(const item of data.items){const d=card();d.append(el('h3',item.label+(item.count===null?'':' ('+item.count+')')),btn('Open section',async()=>tab(item.tab)));root.append(d)}
}
$('refreshActions').onclick=()=>perform(loadActions);
$('makeCoach').onclick=()=>perform(async()=>{if(!$('coachJob').value)throw Error('Choose a job');const data=await api('/interview-prep','POST',{job_id:$('coachJob').value});const root=$('coachResult');root.replaceChildren(el('h3',data.title+' — '+data.company),el('p',data.note));for(const step of data.schedule)root.append(el('p',step));for(const q of data.questions){const d=card();d.append(el('h4',q.question),el('p',q.guidance));root.append(d)}if(data.evidence)root.append(el('p','Your saved evidence: '+data.evidence));});

$('decisionBrief').onclick=()=>perform(async()=>{const data=await api('/decision-brief');const root=$('decisionResults');root.replaceChildren(el('p',data.note));for(const item of data.items){const d=card();d.append(el('h3',item.title+' — '+item.company),el('p',item.action+' · Match '+item.score+'%'));for(const reason of item.reasons)d.append(el('p',reason));for(const warning of item.warnings)d.append(el('p','Review: '+warning));root.append(d)}});
$('alignResume').onclick=()=>perform(async()=>{const job=$('advancedJob').value,file=$('evidenceResume').files[0];if(!job||!file)throw Error('Select a job and resume');const form=new FormData();form.append('job_id',job);form.append('resume',file);const response=await fetch('/api/workspace/resume-evidence',{method:'POST',headers:{'X-CareerPilot':'local'},body:form});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Resume analysis failed');const root=$('resumeAlignment');root.replaceChildren(el('h3',data.title+' — '+data.company),el('p','Keyword evidence coverage: '+(data.coverage===null?'Unknown':data.coverage+'%')),el('p',data.note));for(const item of data.evidence){const d=card();d.append(el('h4',item.skill));for(const quote of item.quotes)d.append(el('p',quote));root.append(d)}root.append(el('p','Review missing keyword mentions: '+(data.missing.join(', ')||'None detected')));});
$('outcomeMetrics').onclick=()=>perform(async()=>{const data=await api('/outcome-metrics');const root=$('outcomeResults');root.replaceChildren(el('p',data.note));for(const [label,metrics] of [['Email applications',data.email_applications],['Outreach',data.outreach]]){const d=card();d.append(el('h3',label),el('p','Gmail accepted: '+metrics.accepted_by_gmail),el('p','Detected replies: '+metrics.detected_replies),el('p','Reply rate: '+(metrics.reply_rate===null?'Not enough data':metrics.reply_rate+'%')));if(metrics.uncertain!==undefined)d.append(el('p','Uncertain attempts: '+metrics.uncertain));root.append(d)}});

$('calendarTest').onclick=async()=>{if(!confirm('Create, read and delete one private temporary event on your connected calendar? No guests or notifications.'))return;const b=$('calendarTest');b.disabled=true;try{await api('/google/calendar-self-test','POST',{confirm:true});$('calendarTestResult').textContent='Verified: Calendar event created, read and deleted successfully.'}catch(e){$('calendarTestResult').textContent=e.message}finally{b.disabled=!state?.google}};
$('calendarCleanup').onclick=async()=>{if(!confirm('Remove only the pending CareerPilot diagnostic event?'))return;try{const data=await api('/google/calendar-test-cleanup','POST',{confirm:true});$('calendarTestResult').textContent=data.note}catch(e){$('calendarTestResult').textContent=e.message}};

$('downloadResume').onclick=async()=>{const button=$('downloadResume');try{const job=$('advancedJob').value,file=$('evidenceResume').files[0];if(!job||!file)throw Error('Select a job and resume');button.disabled=true;const form=new FormData();form.append('job_id',job);form.append('resume',file);const response=await fetch('/api/workspace/resume-docx',{method:'POST',headers:{'X-CareerPilot':'local'},body:form});if(!response.ok){const data=await response.json();throw Error(typeof data.detail==='string'?data.detail:'Document generation failed')}const url=URL.createObjectURL(await response.blob());const a=document.createElement('a');a.href=url;a.download='CareerPilot-resume-draft.docx';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);notice('Draft downloaded. Verify extracted text and formatting before applying.')}catch(e){notice(e.message)}finally{button.disabled=false}};
$('runCycle').onclick=async()=>{const b=$('runCycle'),result=$('cycleResult');b.disabled=true;result.textContent='Scanning and preparing review queue…';const timer=setInterval(async()=>{try{const p=await api('/scan-progress');if(p.running)result.textContent=p.completed+' / '+p.total+' boards processed'}catch{}},1000);try{const data=await api('/run-review-cycle','POST',{});await refresh();await loadActions();const p=data.prepared||{};result.textContent=data.note+' '+(p.error||((p.saved||0)+' jobs saved · '+(p.drafts||0)+' drafts prepared.'))}catch(e){result.textContent=e.message}finally{clearInterval(timer);b.disabled=false}};

function renderPortalLinks(p){
 const root=$('portalLinks');root.replaceChildren();
 const role=encodeURIComponent(p.role||'Graduate Engineer'),loc=encodeURIComponent(p.location||'India');
 for(const [label,url] of [['LinkedIn Jobs','https://www.linkedin.com/jobs/search/?keywords='+role+'&location='+loc],['Indeed','https://in.indeed.com/jobs?q='+role+'&l='+loc],['Naukri','https://www.naukri.com/']])root.append(link(label,url));
}
$('copyFormAssist').onclick=async()=>{try{if(!formJob||!formTarget)throw Error('Prepare a current official form first');const full=$('answerName').value.trim();const data={target_url:formTarget,full_name:full,email:$('answerEmail').value.trim(),phone:$('answerPhone').value.trim(),portfolio:$('answerPortfolio').value.trim()};await navigator.clipboard.writeText(JSON.stringify(data));notice('Standard fields copied. Paste into the optional CareerPilot extension on the matching official form. Clear clipboard afterward.')}catch(e){notice(e.message)}};
