import {cpSync,mkdirSync} from 'node:fs'
const dir='static/vendor/'
mkdirSync(dir,{recursive:true})
function asset(src,name=src.split('/').pop()){
  cpSync('node_modules/'+src,dir+name,{recursive:true})
}
asset('@fontsource-variable/plus-jakarta-sans/files/plus-jakarta-sans-latin-wght-normal.woff2','jakarta.woff2')
asset('@fontsource-variable/plus-jakarta-sans/LICENSE','font-license.txt')
asset('pdfjs-dist/build/pdf.min.mjs')
asset('pdfjs-dist/build/pdf.worker.min.mjs')
asset('pdfjs-dist/LICENSE','pdf-license.txt')
asset('pdfjs-dist/standard_fonts')
asset('pdfjs-dist/wasm')
asset('tesseract.js/dist/tesseract.min.js')
asset('tesseract.js/dist/worker.min.js')
asset('tesseract.js-core/tesseract-core-lstm.wasm.js')
asset('tesseract.js-core/tesseract-core-simd-lstm.wasm.js')
asset('tesseract.js-core/LICENSE','ocr-license.txt')
asset('@tesseract.js-data/eng/4.0.0/eng.traineddata.gz')
asset('@tesseract.js-data/hin/4.0.0/hin.traineddata.gz')
mkdirSync('public',{recursive:true})
cpSync('index.html','public/index.html')
cpSync('static','public/static',{recursive:true})
