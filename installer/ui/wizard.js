
const fragment=new URLSearchParams(location.hash.slice(1));
const token=fragment.get('token')||sessionStorage.getItem('masspanelSetupToken')||'';
if(token)sessionStorage.setItem('masspanelSetupToken',token);
history.replaceState(null,'',location.pathname);
const headers={'content-type':'application/json','authorization':'Bearer '+token};
const $=selector=>document.querySelector(selector);
const form=$('#setup'),err=$('#error'),pages=[...document.querySelectorAll('[data-page]')];
let pageIndex=0,submitting=false,installing=false;
function setStep(index,phase=''){
  const steps=$('.steps');steps.style.setProperty('--step',index);steps.classList.toggle('has-failed',phase==='failed');
  [...steps.children].forEach((step,i)=>{
    step.classList.toggle('active',i===index);step.classList.toggle('done',i<index||phase==='complete');step.classList.toggle('failed',i===index&&phase==='failed');
    if(i===index)step.setAttribute('aria-current','step');else step.removeAttribute('aria-current');
  });
  steps.children[3].textContent=phase==='complete'?'4. Complete':phase==='failed'?'4. Needs attention':'4. Install';
}
function showPage(index,focus=true){
  pageIndex=index;pages.forEach((page,i)=>page.hidden=i!==index);setStep(index);err.hidden=true;
  $('#back').hidden=index===0;$('#next').hidden=index===2;$('#install').hidden=index!==2;
  if(index===2)document.querySelectorAll('[data-review]').forEach(el=>el.textContent=form.elements[el.dataset.review].value);
  if(focus)pages[index].querySelector('h2').focus();
}
function validPage(index){
  const password=form.elements.admin_password,confirm=form.elements.confirm_password;
  confirm.setCustomValidity(password.value===confirm.value?'':'Passwords do not match.');
  for(const input of pages[index].querySelectorAll('input'))if(!input.checkValidity()){
    showPage(index,false);input.reportValidity();return false;
  }
  return true;
}
function next(){if(token&&!submitting&&!installing&&validPage(pageIndex))showPage(Math.min(pageIndex+1,2));}
$('#next').onclick=next;
$('#back').onclick=()=>{if(!submitting&&!installing)showPage(Math.max(pageIndex-1,0));};
function showError(message){const target=installing?$('#failed'):err;target.textContent=message;target.hidden=false;}
function showStatus(){
  if(!installing){installing=true;$('#form').hidden=true;$('#status').hidden=false;$('#title').focus();}
  setStep(3);
}
form.onsubmit=async e=>{
  e.preventDefault();if(!token||submitting||installing)return;
  if(pageIndex<2){next();return;}
  for(let i=0;i<pages.length;i++)if(!validPage(i))return;
  err.hidden=true;submitting=true;form.querySelectorAll('button').forEach(b=>b.disabled=true);$('#install').textContent='Starting…';
  const data=Object.fromEntries(new FormData(form));
  try{
    const r=await fetch('/api/start',{method:'POST',headers,body:JSON.stringify(data)}),j=await r.json();
    if(!r.ok)throw Error(j.error||'Unable to start installation.');
    form.reset();showStatus();poll();
  }catch(x){showError(x.message);}finally{
    submitting=false;if(!installing){form.querySelectorAll('button').forEach(b=>b.disabled=false);$('#install').textContent='Install everything';}
  }
};
const messages={core:'Installing the panel and core services…',web:'Installing website and database services…',dns:'Configuring DNS…',mail:'Installing Grommunio mail and groupware…',tools:'Installing hosting tools…','mail-security':'Configuring mail security…',security:'Configuring the firewall and server protection…',identity:'Applying your server details…',certificates:'Issuing panel and mail certificates…',health:'Checking the installed services…'};
async function poll(){
  try{
    const r=await fetch('/api/status',{headers,cache:'no-store'});
    if(!r.ok)throw Error('Setup token expired or service unavailable. Check installer status on the server.');
    const s=await r.json();if(s.phase==='ready')return;
    showStatus();setStep(3,s.phase);$('#message').textContent=messages[s.message]||s.message||s.phase;
    const progress=Math.max(0,Math.min(100,Number(s.progress)||0));
    $('#percent').textContent=progress+'%';$('#bar').style.width=progress+'%';$('.bar').setAttribute('aria-valuenow',progress);
    $('#log').textContent=(s.log||[]).join('\n');$('#log').scrollTop=$('#log').scrollHeight;
    if(s.phase==='complete'){$('#title').textContent='MassPanel is ready';$('#finish').hidden=false;$('#open').href=s.panel_url;sessionStorage.removeItem('masspanelSetupToken');return;}
    if(s.phase==='failed'){$('#title').textContent='Installation needs attention';showError(s.message);return;}
  }catch(e){showError(e.message);return;}
  setTimeout(poll,1500);
}
if(!token){showError('Open the SSH-tunnel setup URL printed by the server.');form.querySelectorAll('button').forEach(b=>b.disabled=true);}else{poll();}
