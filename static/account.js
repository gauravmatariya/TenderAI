import {renderReview} from './review.js'
const $=s=>document.querySelector(s)
const account=$('#account'), root=$('#review')
const modal=document.createElement('dialog')
modal.className='ac'
document.body.append(modal)
let user=null,cleanup=null
const safe=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
function setUser(value){
  user=value
  account.textContent=user?'History & teams':'Sign in'
  cleanup?.authChanged?.()
}
async function api(action,params={}){
  const res=await fetch('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-TenderAI':'workspace'},
    body:JSON.stringify({action,...params}),signal:AbortSignal.timeout(45000)})
  const data=await res.json().catch(()=>null)
  if(res.status===401)setUser(null)
  if(!res.ok||!data)throw Error(data?.detail||'Service unavailable. Please retry.')
  return data
}
function panel(title,html,wide=false){
  modal.classList.toggle('ac-wide',wide)
  modal.innerHTML='<button class="ac-x" aria-label="Close">×</button><h2>'+safe(title)+'</h2>'+html+'<p role="alert" class="ac-error"></p>'
  modal.querySelector('.ac-x').onclick=()=>modal.close()
  if(!modal.open)modal.showModal()
}
function error(e){
  if(modal.open)modal.querySelector('.ac-error').textContent=e.message
  else alert(e.message)
}
function handle(selector,fn){
  const el=modal.querySelector(selector)
  if(!el)return
  el[el.tagName==='FORM'?'onsubmit':'onclick']=async e=>{
    e.preventDefault()
    const button=el.tagName==='FORM'?el.querySelector('[type=submit]'):el
    if(button)button.disabled=true
    try{await fn(el)}catch(e){error(e)}finally{if(button)button.disabled=false}
  }
}
function auth(mode='login'){
  const title={login:'Sign in',register:'Create account',recover:'Reset password'}[mode]
  panel(title,`<p>Save reviews, work with teammates and ask questions about your tender.</p>
  <form><label>Username<input name="username" required minlength="3" maxlength="32" autocomplete="username" placeholder="e.g. gaurav.m"></label>
  ${mode==='recover'?'<label>Recovery code<input name="code" required></label>':''}
  <label>${mode==='recover'?'New password':'Password'}<input name="password" type="password" required minlength="10" maxlength="128" placeholder="At least 10 characters" autocomplete="${mode==='login'?'current-password':'new-password'}"></label>
  <button type="submit" class="ac-primary">${title}</button></form>
  <div class="ac-row"><button id="switch">${mode==='login'?'Create account':'Back to sign in'}</button>
  ${mode==='login'?'<button id="recover">Forgot password?</button>':''}</div>`)
  handle('#switch',()=>auth(mode==='login'?'register':'login'))
  handle('#recover',()=>auth('recover'))
  handle('form',async form=>{
    const result=await api(mode,Object.fromEntries(new FormData(form)))
    setUser(result.user)
    if(!result.recovery)return modal.close()
    panel('Save your recovery code',`<p>Store this one-time code in your password manager. You will need it to reset your password. It will not be shown again.</p>
    <code>${safe(result.recovery)}</code><button class="ac-primary" id="ok">I’ve saved my code</button>`)
    handle('#ok',()=>modal.close())
  })
}
function discard(){
  return !cleanup?.isDirty?.()||confirm('Discard unsaved edits? Export or save them first if needed.')
}
async function dashboard(tab='history'){
  const {reviews,teams}=await api('dashboard')
  const team=id=>teams.find(t=>t.id===id)
  const isHistory=tab==='history'
  panel('Your workspace',`<div class="ac-row"><strong>@${safe(user)}</strong><button id="logout">Sign out</button></div>
  <div class="ac-tabs"><button aria-pressed="${isHistory}" id="history">Saved reviews (${reviews.length})</button>
  <button aria-pressed="${!isHistory}" id="teams">Teams (${teams.length})</button></div>
  ${isHistory?`
  ${reviews.length?'<input type="search" aria-label="Search saved reviews" placeholder="Search by name, team or editor">':'<p>Choose Save review after an analysis to keep your findings and notes here.</p>'}
  ${reviews.map(r=>`<div class="ac-saved"><button data-open="${r.id}"><strong>${safe(r.title)}</strong><small>${safe(team(r.team)?.name||'Private')} · v${r.version} · @${safe(r.editor)} · ${safe(new Date(r.updated).toLocaleDateString())}</small></button>
  ${r.owner===user||team(r.team)?.owner===user?`<button data-del="${r.id}">Delete</button>`:''}</div>`).join('')}`:`
  <form class="ac-row" id="create"><input name="name" aria-label="Team name" placeholder="Team name" required maxlength="70"><button type="submit">Create team</button></form>
  <form class="ac-row" id="join"><input name="code" aria-label="Invite code" placeholder="One-time invite code" required><button type="submit">Join team</button></form>
  <p>Members can read, edit and comment on team reviews. Share invite codes privately.</p>
  ${teams.map(t=>`<section class="ac-team"><h3>${safe(t.name)}</h3>
  ${t.members.map(m=>`<div class="ac-row"><span>@${safe(m)}</span>${m===t.owner?'Owner':t.owner===user?`<button data-remove="${t.id}" data-name="${safe(m)}">Remove</button>`:''}</div>`).join('')}
  ${t.owner===user?`<div class="ac-row"><button data-invite="${t.id}">New invite</button><button data-revoke="${t.id}">Revoke invite</button></div><div class="ac-code"></div>`:`<button data-leave="${t.id}">Leave team</button>`}</section>`).join('')}`}`,true)
  handle('#history',()=>dashboard())
  handle('#teams',()=>dashboard('teams'))
  handle('#logout',async()=>{
    if(!discard())return
    await api('logout');cleanup?.();location.reload()
  })
  const search=modal.querySelector('[type=search]')
  if(search)search.oninput=()=>modal.querySelectorAll('.ac-saved').forEach(el=>el.hidden=!el.textContent.toLowerCase().includes(search.value.toLowerCase()))
  for(const action of ['create','join'])handle('#'+action,async form=>{
    await api(action,Object.fromEntries(new FormData(form)))
    await dashboard('teams')
  })
  for(const button of modal.querySelectorAll('[data-open],[data-del],[data-invite],[data-remove],[data-leave],[data-revoke]')){
    const d=button.dataset
    button.onclick=async()=>{
      button.disabled=true
      try{
        if(d.open){
          if(!discard())return
          const r=await api('open',{id:d.open})
          const content=r.content
          for(const item of content.items)item.comments=r.comments.filter(c=>c.item===item.id)
          modal.close()
          openReview(content,content.names.map(name=>({name})),r)
        }else if(d.del){
          if(!confirm('Permanently delete this saved review and its comments for everyone?'))return
          await api('delete',{id:d.del});await dashboard()
        }else if(d.invite){
          const {code}=await api('invite',{team:d.invite})
          button.closest('section').querySelector('.ac-code').innerHTML='<p>Valid once for 24 hours. Previous invite cancelled.</p><code>'+safe(code)+'</code>'
        }else{
          const action=d.leave?'leave':d.remove?'remove':'revoke'
          if(!confirm(button.textContent+'?'))return
          await api(action,{team:d[action],username:d.name})
          await dashboard('teams')
        }
      }catch(e){error(e)}finally{button.disabled=false}
    }
  }
}
function chooseSave(teams,name){
  return new Promise(resolve=>{
    panel('Save review',`<form><label>Review name<input name="title" maxlength="120" value="${safe(name.slice(0,120))}" required></label>
      <label>Access<select name="team"><option value="">Private · Only me</option>${teams.map(t=>`<option value="${t.id}">${safe(t.name)} · Team members</option>`).join('')}</select></label>
      <p>Stores findings, source filenames and notes. Original PDF files stay out of history. Team members can edit shared reviews.</p>
      <button class="ac-primary" type="submit">Save to history</button></form>`)
    modal.addEventListener('close',()=>resolve(null),{once:true})
    handle('form',form=>{resolve(Object.fromEntries(new FormData(form)));modal.close()})
  })
}
export function openReview(result,files,record=null){
  cleanup?.()
  root.hidden=false
  $('#start').hidden=true
  const names=files.map(f=>f.name)
  const content={names,warnings:result.warnings,items:result.items}
  const original=result.items.map(i=>({...i,comments:undefined,note:''}))
  let id=record?.id, version=record?.version
  const close=()=>{
    cleanup=null
    root.hidden=true;root.replaceChildren();$('#start').hidden=false
    window.scrollTo(0,0)
  }
  cleanup=renderReview(root,result,files,close,{
    get user(){return user},saved:!!id,onLogin:()=>auth(),
    ai:(language,question)=>api('ai',{names,items:original,language,question,consent:true}),
    onComment:(item,text)=>api('comment',{id,item,text}),
    async onSave(items){
      const details=id?{}:await chooseSave((await api('dashboard')).teams,names[0])
      if(!details)return false
      const saved=await api('save',{...content,...details,id,version,items:items.map(i=>({...i,comments:undefined}))})
      id=saved.id;version=saved.version
      return true
    }
  })
  if(record){
    const info=document.createElement('p')
    info.className='ac-banner'
    info.textContent=record.title+' · Saved snapshot · Source PDFs are not stored. Reopen from History for new comments.'
    root.prepend(info)
  }
  window.scrollTo(0,0)
}
account.onclick=()=>user?dashboard().catch(error):auth()
api('session').then(x=>{if(!user)setUser(x.user)}).catch(()=>{})
