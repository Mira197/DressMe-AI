import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {test} from 'node:test'
import ts from 'typescript'
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
const copy=await import('data:text/javascript;base64,'+Buffer.from(ts.transpileModule(read('./bo1_aya_englishCopy.ts'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64'))

test('status-specific English messages do not expose server implementation details',()=>{
 const messages=[0,403,404,409,410,413,415,422,429,503].map(copy.englishError)
 assert.equal(new Set(messages).size,messages.length)
 assert(messages.every(m=>!/(Qdrant|SQLite|TripoSR|checkpoint|FastAPI|VRAM)/i.test(m)))
 assert.match(copy.englishError(409),/status/)
 assert.match(copy.englishError(422),/confirmation/)
})
test('foreign-language dynamic prose receives an honest fallback, not a fabricated translation',()=>{
 assert.equal(copy.customerText('Votre pièce est enregistrée.','Check your wardrobe.'),'Check your wardrobe.')
 assert.equal(copy.customerText('You have 3 jackets.'),'You have 3 jackets.')
 assert.equal(copy.customerText('Here is your wardrobe:\n| Vêtement / Description | Color |\n| Blue jeans | Blue |','Reply unavailable.'),'Reply unavailable.')
 assert.equal(copy.customerText('Here is your wardrobe:\n| Garment / Description | Color |\n| Blue jeans | Blue |'),'Here is your wardrobe:\n| Garment / Description | Color |\n| Blue jeans | Blue |')
 assert.equal(copy.customerText('TripoSR V9 GLB is ready.'),'3D creation 3D model is ready.')
 assert.equal(copy.developerCopyEnabled(),false)
})
test('normal Studio copy excludes developer provenance but keeps it behind explicit opt-in',()=>{
 const studio=read('../components/bo1_aya/bo1_aya_FashionStudio3D.tsx')
 assert.match(studio,/developer && provenance/)
 assert.match(studio,/englishCopy.studio.preview/)
 assert.doesNotMatch(studio,/status\.warnings\.join/)
 assert.doesNotMatch(studio,/status\.missing\.map/)
 assert.match(studio,/expectedSha256=/) // Integrity check retained.
 assert.match(studio,/onClick=\{\(\) => void generate\(\)\}/)
})
test('French interface phrases do not remain in BO1-owned production JSX or accessibility strings',()=>{
 const root=new URL('../',import.meta.url),failures=[]
 function walk(folder){
  for(const entry of readdirSync(folder,{withFileTypes:true})){
   const f=new URL(entry.name+(entry.isDirectory()?'/':''),folder)
   if(entry.isDirectory())walk(f)
   else if(entry.name.startsWith('bo1_aya_')&&/\.(tsx|ts)$/.test(entry.name)&&!entry.name.includes('.test.')&&entry.name!=='bo1_aya_englishCopy.ts'){
    const source=readFileSync(f,'utf8'),a=ts.createSourceFile(f.pathname,source,ts.ScriptTarget.Latest,true)
    function visit(n){
     if((ts.isJsxText(n)||ts.isStringLiteral(n)||ts.isTemplateHead(n)||ts.isTemplateTail(n))&&
        /\b(?:votre|vos|veuillez|aucun|aucune|réessayer|chargement|vêtements|confirmer|enregistrée|couleur|saison|fermeture)\b/i.test(n.text))
       failures.push(entry.name+': '+n.text.trim())
     ts.forEachChild(n,visit)
    }visit(a)
   }
  }
 }walk(root);assert.deepEqual(failures,[])
})
