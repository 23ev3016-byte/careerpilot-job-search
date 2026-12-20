'use strict';
const $=id=>document.getElementById(id);
const HOSTS=new Set(['boards.greenhouse.io','job-boards.greenhouse.io','jobs.lever.co','jobs.eu.lever.co','jobs.ashbyhq.com']);
function canonical(url){
 const u=new URL(url);
 if(u.protocol!=='https:'||!HOSTS.has(u.hostname)||u.username||u.password||u.port)throw Error('Unsupported official ATS domain');
 const path=u.pathname.replace(/\/(?:apply|application)\/?$/,'').replace(/\/$/,'');
 if(path.split('/').filter(Boolean).length<2)throw Error('Specific job listing required');
 return u.origin+path+(u.searchParams.has('gh_jid')?'?gh_jid='+encodeURIComponent(u.searchParams.get('gh_jid')):'');
}
function readData(raw){
 const d=JSON.parse(raw);
 if(!d||typeof d!=='object'||Array.isArray(d)||typeof d.target_url!=='string')throw Error('Invalid CareerPilot data');
 canonical(d.target_url);
 const values={};
 for(const key of ['full_name','first_name','last_name','email','phone','portfolio']){
  if(typeof d[key]==='string'&&d[key].trim()&&d[key].length<=300)values[key]=d[key].trim();
 }
 if(values.portfolio){const u=new URL(values.portfolio);if(u.protocol!=='https:'||u.username||u.password)delete values.portfolio}
 return {target_url:d.target_url,values};
}
// Self-contained injected function: no access to extension storage or other tabs.
function inspectOrFill(values,expectedOriginPath,doFill){
 const current=new URL(location.href);
 const path=current.origin+current.pathname.replace(/\/(?:apply|application)\/?$/,'').replace(/\/$/,'')+(current.searchParams.has('gh_jid')?'?gh_jid='+encodeURIComponent(current.searchParams.get('gh_jid')):'');
 if(path!==expectedOriginPath)return {error:'Page changed. Check the official form again.'};
 const allowed={
  full_name:['name','full_name','fullname','candidate_name','applicant_name'],
  first_name:['first_name','firstname','given_name'],last_name:['last_name','lastname','family_name'],
  email:['email','email_address','candidate_email','applicant_email'],
  phone:['phone','phone_number','telephone','candidate_phone'],
  portfolio:['website','portfolio','portfolio_url','personal_website']
 };
 const autocomplete={full_name:['name'],first_name:['given-name'],last_name:['family-name'],email:['email'],phone:['tel'],portfolio:['url']};
 const types={full_name:['text'],first_name:['text'],last_name:['text'],email:['email','text'],phone:['tel','text'],portfolio:['url','text']};
 const inputs=[...document.querySelectorAll('input')].filter(e=>!e.disabled&&!e.readOnly&&!e.value&&e.getClientRects().length>0);
 const result=[];const used=new Set();
 for(const [key,value] of Object.entries(values)){
  const candidates=inputs.filter(e=>{
   if(used.has(e)||e.value||!types[key]?.includes(e.type))return false;
   const name=(e.name||'').toLowerCase(),id=(e.id||'').toLowerCase(),auto=(e.autocomplete||'').toLowerCase();
   return allowed[key]?.includes(name)||allowed[key]?.includes(id)||autocomplete[key]?.includes(auto);
  });
  if(candidates.length!==1){result.push({field:key,state:candidates.length?'ambiguous; skipped':'not found; skipped'});continue}
  const input=candidates[0];used.add(input);
  if(doFill){
   const setter=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value')?.set;
   if(!setter){result.push({field:key,state:'unsupported; skipped'});continue}
   setter.call(input,value);input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));
  }
  result.push({field:key,state:doFill?'filled; review manually':'ready'});
 }
 return {fields:result};
}
if(typeof module!=='undefined')module.exports={canonical,readData,inspectOrFill};
if(typeof document!=='undefined'){
 let preview=null;
 $('data').oninput=()=>{preview=null;$('fill').disabled=true};
 $('clear').onclick=()=>{$('data').value='';$('result').textContent='Cleared';preview=null;$('fill').disabled=true};
 async function run(fill){
  try{
   const data=readData($('data').value);
   const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
   const target=canonical(data.target_url);
   if(!tab?.id||canonical(tab.url)!==target)throw Error('Active tab does not match the copied official listing');
   const signature=JSON.stringify([tab.id,target,data.values]);
   if(fill&&preview!==signature)throw Error('Check fields again first');
   if(fill&&!confirm('Fill only the identified empty standard contact fields? Review the form manually. Nothing is submitted.'))return;
   const [out]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:inspectOrFill,args:[data.values,target,fill]});
   if(out.result?.error)throw Error(out.result.error);
   const rows=out.result?.fields||[];
   $('result').textContent=rows.map(x=>x.field+': '+x.state).join('\n')||'No candidate fields supplied';
   preview=fill?null:signature;$('fill').disabled=fill||!rows.some(x=>x.state==='ready');
   if(fill){$('data').value='';$('result').textContent+='\n\nCandidate data cleared from extension. Review and submit yourself if appropriate.'}
  }catch(e){$('result').textContent=e.message;preview=null;$('fill').disabled=true}
 }
 $('preview').onclick=()=>run(false);$('fill').onclick=()=>run(true);
}
