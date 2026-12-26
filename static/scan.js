import {getDocument,GlobalWorkerOptions} from './vendor/pdf.min.mjs'
const base=location.origin+'/static/vendor/'
GlobalWorkerOptions.workerSrc=base+'pdf.worker.min.mjs'
async function startWorker(){
  if(!window.Tesseract) await new Promise((resolve,reject)=>{
    const script=document.createElement('script')
    script.src=base+'tesseract.min.js'
    script.onload=resolve
    script.onerror=()=>reject(Error('OCR could not load. Check your connection.'))
    document.head.append(script)
  })
  return window.Tesseract.createWorker('eng+hin',1,{
    workerBlobURL:false,workerPath:base+'worker.min.js',langPath:base.slice(0,-1),corePath:base
  })
}
async function recognize(worker,page){
  const size=page.getViewport({scale:1})
  const viewport=page.getViewport({scale:Math.min(3,1950/Math.max(size.width,size.height))})
  const canvas=document.createElement('canvas')
  canvas.width=Math.ceil(viewport.width)
  canvas.height=Math.ceil(viewport.height)
  await page.render({canvasContext:canvas.getContext('2d'),viewport}).promise
  const result=await worker.recognize(canvas)
  canvas.width=canvas.height=0
  return result.data.text
}
export async function extract(files,scan,notify){
  let worker,count=0,chars=0
  const out=[]
  try{
    for(const file of files){
      const task=getDocument({data:await file.arrayBuffer(),isEvalSupported:false,
        maxImageSize:24000000,standardFontDataUrl:base+'standard_fonts/',wasmUrl:base+'wasm/'})
      try{
        const pdf=await task.promise
        count+=pdf.numPages
        if(pdf.numPages>300||count>360)throw Error('Limit of 300 pages per PDF and 360 per analysis. Split your documents.')
        const pages=[]
        for(let i=1;i<=pdf.numPages;i++){
          notify((scan?'Recognizing English and Hindi':'Reading')+' · '+file.name+' · Page '+i+' of '+pdf.numPages)
          const page=await pdf.getPage(i)
          let text
          if(scan){
            worker??=await startWorker()
            text=await recognize(worker,page)
          }else{
            const content=await page.getTextContent()
            text=content.items.map(t=>(t.str||'')+(t.hasEOL?'\n':' ')).join('')
          }
          page.cleanup()
          if((chars+=text.length)>1200000)throw Error('Text exceeds 1.2 million characters. Split your PDFs.')
          pages.push(text)
        }
        out.push({name:file.name,pages,ocr:scan})
      }finally{await task.destroy()}
    }
  }finally{await worker?.terminate()}
  return out
}
