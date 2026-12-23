'use strict';
const $=id=>document.getElementById(id);
let accountId=null;
document.body.classList.toggle('dark',localStorage.cpTheme==='dark');
function notice(text){$('notice').hidden=!text;$('notice').textContent=text}
function el(tag,text){const e=document.createElement(tag);e.textContent=text;return e}
// Saved filters and study checks belong to one account; keep only the theme.
function clearBrowserState(){for(const key of Object.keys(localStorage))if(key.startsWith('cp')&&key!=='cpTheme')localStorage.removeItem(key)}
async function call(path,method='GET',body){
  const headers={'Content-Type':'application/json','X-CareerPilot':'local'};
  if(accountId)headers['X-CareerPilot-Account']=accountId;
  const response=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
  if(response.status===401&&response.headers.get('X-CareerPilot-Login')){location.replace('/login');throw Error('Sign in required')}
  const data=await response.json();
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Check the entered values');
  return data;
}
function submit(id,handler){
  $(id).onsubmit=async event=>{
    event.preventDefault();
    const button=$(id).querySelector('button');
    button.disabled=true;notice('');
    try{await handler()}catch(error){notice(error.message)}finally{button.disabled=false}
  };
}
function click(id,handler){$(id).onclick=async()=>{$(id).disabled=true;notice('');try{await handler()}catch(error){notice(error.message)}finally{$(id).disabled=false}}}

if($('demo')){
  click('demo',async()=>{await call('/api/auth/demo','POST');clearBrowserState();location.replace('/workspace#dashboard')});
}else if($('login')){
  const show=id=>{
    for(const name of ['loginPanel','registerPanel','recoverPanel','codePanel'])$(name).hidden=name!==id;
    notice('');
    ($(id).querySelector('input')||$(id).querySelector('h1')).focus();
  };
  for(const button of document.querySelectorAll('[data-show]'))button.onclick=()=>show(button.dataset.show);
  let next=()=>location.replace('/workspace');
  $('continue').onclick=()=>next();
  submit('login',async()=>{
    await call('/api/auth/login','POST',{email:$('loginEmail').value,password:$('loginPassword').value});
    clearBrowserState();location.replace('/workspace');
  });
  submit('register',async()=>{
    const result=await call('/api/auth/register','POST',{email:$('registerEmail').value,invite:$('registerInvite').value,password:$('registerPassword').value});
    clearBrowserState();$('recoveryCode').textContent=result.recovery_code;show('codePanel');
  });
  submit('recover',async()=>{
    const result=await call('/api/auth/recover','POST',{email:$('recoverEmail').value,recovery:$('recoverCode').value,password:$('recoverPassword').value});
    next=()=>{$('recoveryCode').textContent='';show('loginPanel');notice('Password changed. Sign in with your new password.')};
    $('recoveryCode').textContent=result.recovery_code;show('codePanel');
  });
}else{
  const when=seconds=>new Date(seconds*1000).toLocaleString();
  const load=async()=>{
    const data=await call('/api/account');
    accountId=data.id;
    $('email').textContent=data.email;
    $('summary').textContent='Created '+when(data.created)+(data.role==='admin'?' · Administrator':'');
    $('verifyPanel').hidden=data.email_verified||!data.verification_available;
    $('verified').hidden=!data.email_verified;
    $('sessions').replaceChildren(...data.sessions.map(s=>el('li',(s.current?'This device':'Another device')+' · last active '+when(s.seen))));
    $('events').replaceChildren(...data.events.map(e=>el('li',e.event+' · '+when(e.at))));
    if(data.role==='admin')await loadUsers();
  };
  const loadUsers=async()=>{
    const data=await call('/api/admin/users');
    $('adminPanel').hidden=false;
    $('capacity').textContent=data.users.length+' of '+data.limit+' accounts used. Workspace content is never shown here.';
    $('users').replaceChildren(...data.users.map(user=>{
      const row=el('li',user.email+' · '+user.role+' · '+user.status+' ');
      if(user.role!=='admin'&&user.status!=='deleting'){
        const active=user.status==='active',button=el('button',active?'Disable':'Enable');
        button.setAttribute('aria-label',button.textContent+' '+user.email);
        button.onclick=async()=>{button.disabled=true;try{await call('/api/admin/users/'+user.id+'/status','POST',{active:!active});await loadUsers()}catch(error){button.disabled=false;notice(error.message)}};
        row.append(button);
      }
      return row;
    }));
  };
  click('logout',async()=>{await call('/api/auth/logout','POST');clearBrowserState();location.replace('/login')});
  click('revoke',async()=>{const r=await call('/api/account/sessions/revoke-others','POST');await load();notice(r.revoked+' other device(s) signed out.')});
  click('sendCode',async()=>{await call('/api/account/verification','POST');notice('Code sent to '+$('email').textContent+'. Check spam if it does not arrive.')});
  submit('verify',async()=>{await call('/api/account/verification/confirm','POST',{code:$('verifyCode').value});$('verify').reset();await load();notice('Email verified. You can now open your workspace.')});
  submit('password',async()=>{
    await call('/api/account/password','POST',{current:$('currentPassword').value,password:$('newPassword').value});
    $('password').reset();await load();notice('Password changed. Other devices were signed out.');
  });
  submit('invite',async()=>{
    const r=await call('/api/admin/invites','POST',{email:$('inviteEmail').value});
    $('inviteCode').hidden=false;$('inviteCode').textContent=r.code;
    notice('Share this code privately with '+$('inviteEmail').value+'. It works once and expires in '+r.expires_in_days+' days.');
  });
  submit('delete',async()=>{
    await call('/api/account/delete','POST',{password:$('deletePassword').value,confirm:$('deleteConfirm').checked});
    clearBrowserState();location.replace('/login');
  });
  load().catch(error=>notice(error.message));
}
