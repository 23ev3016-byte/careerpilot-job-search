'use strict';
(()=>{
const pages={home:['Dashboard','Your next steps, in one place.'],discover:['Discover jobs','Find and review evidence-backed opportunities.'],applications:['Applications','Prepare and track each application.'],contacts:['Recruiters','Research verified hiring contacts.'],outreach:['Outreach','Review messages and manage replies.'],interviews:['Interviews','Prepare, rehearse and schedule.'],analytics:['Analytics','Measure actual progress and outcomes.'],advanced:['Agent Studio','Specialized research and preparation tools.'],profile:['Candidate settings','Manage your profile, preferences and automation.']};
const groups=[['Workspace',['home','discover','applications']],['Communication',['contacts','outreach','interviews']],['Intelligence',['analytics','advanced']],['Preferences',['profile']]];
const nav=document.getElementById('nav');
const buttons=new Map([...nav.querySelectorAll('button[data-id]')].map(b=>[b.dataset.id,b]));
for(const [title,ids] of groups){
 const group=el('div');group.className='nav-group';
 const label=el('div',title);label.className='nav-caption';group.append(label);
 for(const id of ids){const button=buttons.get(id);if(!button)continue;button.textContent=pages[id][0];button.type='button';group.append(button)}
 nav.append(group);
}
const sidebar=$('workspaceSidebar'),menu=$('menuToggle');
function closeMenu(){sidebar.classList.remove('is-open');menu.setAttribute('aria-expanded','false')}
menu.onclick=()=>{const open=sidebar.classList.toggle('is-open');menu.setAttribute('aria-expanded',String(open))};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&sidebar.classList.contains('is-open')){closeMenu();menu.focus()}});
document.addEventListener('click',e=>{if(sidebar.classList.contains('is-open')&&!sidebar.contains(e.target)&&!menu.contains(e.target))closeMenu()});
let theme='light';try{theme=localStorage.getItem('careerpilot-theme')==='dark'?'dark':'light'}catch{}
function setTheme(){document.documentElement.dataset.theme=theme;$('themeToggle').textContent=theme==='dark'?'Light mode':'Dark mode';$('themeToggle').setAttribute('aria-pressed',String(theme==='dark'));try{localStorage.setItem('careerpilot-theme',theme)}catch{}}
$('themeToggle').onclick=()=>{theme=theme==='dark'?'light':'dark';setTheme()};setTheme();
function showPage(id){const page=pages[id];if(!page)return;$('pageTitle').textContent=page[0];$('pageSubtitle').textContent=page[1];$('metrics').hidden=id!=='home';closeMenu();document.title=page[0]+' · CareerPilot AI';try{history.replaceState(null,'','#'+id)}catch{}}
document.addEventListener('career:navigate',e=>showPage(e.detail));
function installFilter({list,query,choice,count,more,match}){
 let limit=12;
 const input=$(query),select=$(choice),root=$(list),button=$(more);
 function update(){const term=input.value.trim().toLowerCase();const value=select.value;const items=[...root.children].filter(x=>x.classList.contains('job'));let n=0;for(const item of items){const fits=(!term||(item.dataset.search||'').includes(term))&&match(item,value);if(fits)n++;item.hidden=!fits||n>limit}$(count).textContent=n?('Showing '+Math.min(n,limit)+' of '+n):'No matching records';button.hidden=n<=limit}
 input.oninput=select.onchange=()=>{limit=12;update()};button.onclick=()=>{limit+=12;update()};document.addEventListener('career:render',update);update()
}
installFilter({list:'jobs',query:'jobFilter',choice:'jobScoreFilter',count:'jobFilterCount',more:'moreJobs',match:(item,value)=>value==='0'||Number(item.dataset.score)>=Number(value)});
installFilter({list:'apps',query:'appFilter',choice:'appStageFilter',count:'appFilterCount',more:'moreApps',match:(item,value)=>!value||item.dataset.stage===value});
const initial=location.hash.slice(1);if(pages[initial]&&buttons.has(initial))buttons.get(initial).click();else tab('home');
})();
