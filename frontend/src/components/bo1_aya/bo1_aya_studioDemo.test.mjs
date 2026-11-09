import assert from 'node:assert/strict'
import {test} from 'node:test'
import {readFileSync} from 'node:fs'
import ts from 'typescript'

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
const policy=await import('data:text/javascript;base64,'+Buffer.from(ts.transpileModule(read('./bo1_aya_studio3dPolicy.ts'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)).toString('base64'))
const demo={available:true,name:'V9-X FINAL',kind:'reference_asset',model_url:'/api/bo1-aya/3d-studio/demo/model.glb',uv_available:true,embedded_texture:true,generated_from_upload:false}
test('demo is a distinct reference asset with a single server-owned URL',()=>{
 assert.equal(policy.bo1AyaStudioDemo(demo),demo)
 assert.throws(()=>policy.bo1AyaStudioDemo({...demo,generated_from_upload:true}))
 assert.throws(()=>policy.bo1AyaStudioDemo({...demo,model_url:'/api/bo1-aya/3d-studio/models/fake.glb'}))
 assert.equal(policy.bo1AyaStudioDemo({...demo,available:false,model_url:null}).available,false)
})
test('demo cannot silently replace failed generation or use TripoSR RGB conversion on textures',()=>{
 const ui=read('./bo1_aya_FashionStudio3D.tsx'),viewer=read('./bo1_aya_StudioShowroom.tsx')
 assert.match(ui,/const url = demo \?/);assert.match(ui,/View Sample/)
 assert.match(ui,/setDemo\(false\); setSending\(true\)/)
 assert.match(ui,/not a preview created from your photo/)
 assert.match(viewer,/if \(!authored\)/);assert.match(ui,/authored=\{demo \|\| selectedV9\}/)
 assert.match(ui,/const selectedV9 = selected\?\.model === "triposr-v9"/)
 assert.match(ui,/!demo && selected && baseUrl/)
})
test('creation is initial; Demo loads only on request and verified titles still depend on the actual buffer',()=>{
 const ui=read('./bo1_aya_FashionStudio3D.tsx')
 assert.match(ui,/\[demo, setDemo\] = useState\(false\)/)
 assert.match(ui,/if \(!active \|\| !demo\) return/)
 assert.match(ui,/aria-label="Studio preview mode"/)
 assert.match(ui,/provenance.sha256 === BO1_V9X_REFERENCE_SHA256 && provenance.uvTextures/)
 assert.match(ui,/expectedSha256=\{demo \? BO1_V9X_REFERENCE_SHA256/)
 assert.match(ui,/setCommand\(old => \(\{view: "reset", key: old.key \+ 1\}\)\)/)
 assert.match(ui,/displayedReady && <a className="bo1-studio3d-displayed-download" href=\{`\$\{url\}\?download=true`\}/)
 assert.equal(policy.BO1_V9X_REFERENCE_SHA256,'2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4')
})
test('progress labels only describe executable stages and never fake UV texturing',()=>{
 assert.equal(policy.BO1_STUDIO_STAGES.segmentation,"Preparing your item photo")
 assert.ok(policy.BO1_STUDIO_STAGES.postprocessing)
 assert.equal(policy.BO1_STUDIO_STAGES.texturing,undefined)
})
