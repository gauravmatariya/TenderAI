import {renderReview} from './review.js'

const $ = s => document.querySelector(s)
const primary = $('#primary'), extras = $('#more'), run = $('#run')
const message = $('#message'), start = $('#start'), review = $('#review')
let tender, amendments = [], busy = false
function notify(text='',error=false) {
  message.hidden=!text
  message.textContent=text
  message.classList.toggle('error',error)
}
function draw() {
  $('#clear').hidden=!tender && !amendments.length
  for(const [i,zone] of [...document.querySelectorAll('.zone')].entries()) {
    const list = zone.querySelector('.files')
    list.replaceChildren()
    const group=i?amendments:tender?[tender]:[]
    zone.querySelector('.drop').classList.toggle('compact',!!group.length)
    for(const [n,file] of group.entries()){
      const row=document.createElement('div'), title=document.createElement('strong')
      title.textContent=(i?(n+1)+'. ':'')+file.name
      row.append(title)
      function control(icon,label,action){
        const button=document.createElement('button')
        button.textContent=icon
        button.setAttribute('aria-label',label+' '+file.name)
        button.onclick=()=>{ action(); notify(); draw() }
        row.append(button)
      }
      if(n>0) control('↑','Move earlier',()=>group.splice(n-1,0,...group.splice(n,1)))
      if(n<group.length-1) control('↓','Move later',()=>group.splice(n+1,0,...group.splice(n,1)))
      control('×','Remove',()=>i?amendments.splice(n,1):tender=null)
      list.append(row)
    }
  }
  if(amendments.length>1)notify('Check amendment order. Place the earliest revision first.')
}
function clear(){
  tender=null; amendments=[]; $('#ocr').checked=false; notify(); draw()
}
$('#clear').onclick=clear
function add(fileList,isExtra){
  if(busy||!fileList.length)return
  const files=[...fileList]
  if(files.some(f=>!f.size||f.size>20*1024*1024||!f.name.toLowerCase().endsWith('.pdf')))
    return notify('Choose non-empty PDF files up to 20 MB each.',true)
  if(!isExtra&&files.length>1)return notify('Choose just one original tender.',true)
  if(isExtra&&amendments.length+files.length>5)return notify('Choose up to five amendments.',true)
  if(isExtra) amendments.push(...files)
  else tender=files[0]
  notify(); draw()
}
for(const [button,input] of [[$('#base'),primary],[$('#extras'),extras]]){
  input.onchange=()=>{add(input.files,input===extras);input.value=''}
  button.onclick=()=>input.click()
  button.ondragover=e=>{e.preventDefault();button.classList.add('over')}
  button.ondragleave=()=>button.classList.remove('over')
  button.ondrop=e=>{e.preventDefault();button.classList.remove('over');add(e.dataTransfer.files,input===extras)}
}
for(const name of ['dragover','drop'])window.addEventListener(name,e=>e.preventDefault())
for(const button of document.querySelectorAll('[data-info]')){
  button.onclick=()=>{
    for(const article of document.querySelectorAll('dialog article'))article.hidden=article.id!==button.dataset.info
    $('dialog').showModal()
  }
}
async function sample(name){
  const r=await fetch('/static/'+name+'.pdf')
  if(!r.ok)throw Error('Sample unavailable. Try again later.')
  return new File([await r.blob()],name+'.pdf',{type:'application/pdf'})
}
async function encode(file){
  const bytes=new Uint8Array(await file.arrayBuffer())
  let s=''
  for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384))
  return {name:file.name,pdf:btoa(s)}
}
async function analyze(example){
  if(busy)return
  if(!example&&!tender){notify('Please select the original tender PDF first.',true);$('#base').focus();return}
  busy=true
  const controls=start.querySelectorAll('input,button')
  controls.forEach(x=>x.disabled=true)
  run.textContent='Analyzing…'
  const cancel=document.createElement('button')
  cancel.textContent='Cancel'
  cancel.onclick=()=>{ if(confirm('Cancel analysis and clear the selected files?')) location.reload() }
  run.before(cancel)
  try{
    notify(example?'Loading sample documents…':'Reading documents…')
    const files=example?await Promise.all([sample('tender'),sample('amendment')]):
      [tender,...amendments].map(f=>new File([f],f.name,{type:'application/pdf'}))
    const scan=!example&&$('#ocr').checked
    const local=scan||files.reduce((sum,f)=>sum+f.size,0)>3000000
    const data=local?await (await import('./scan.js')).extract(files,scan,notify):await Promise.all(files.map(encode))
    const body=JSON.stringify({files:data})
    if(new Blob([body]).size>4200000)throw Error('Too much text for one analysis. Split the documents into smaller sections.')
    notify('Checking requirements and comparing revisions…')
    const res=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body,signal:AbortSignal.timeout(65000)})
    const result=await res.json().catch(()=>null)
    if(!res.ok||!result?.items)throw Error(result?.detail||'Analysis unavailable. Try fewer pages or retry shortly.')
    notify()
    review.hidden=false
    renderReview(review,result,files,()=>{
      review.hidden=true; review.replaceChildren(); start.hidden=false
      window.scrollTo(0,0); $('#base').focus({preventScroll:true})
    })
    start.hidden=true
    window.scrollTo(0,0)
  }catch(error){
    notify(error.name==='TimeoutError'?'Request timed out. Try a smaller PDF.':error.message||'Could not process these documents.',true)
  }finally{
    cancel.remove()
    busy=false;controls.forEach(x=>x.disabled=false)
    run.innerHTML='Analyze tender <svg><use href="#arrow"/></svg>'
  }
}
$('#example').onclick=()=>analyze(true)
run.onclick=()=>analyze(false)
