import assert from 'node:assert/strict'
import {test} from 'node:test'
import {readFileSync} from 'node:fs'
import ts from 'typescript'

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const source=readFileSync(new URL('./bo1_aya_studio3dPolicy.ts',import.meta.url),'utf8')
const {bo1AyaStudioRefinement:parse}=await import('data:text/javascript;base64,'+Buffer.from(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)).toString('base64'))
const id='11111111-1111-4111-8111-111111111111'
const value={job_id:id,source_sha256:'a'.repeat(64),original_sha256:'b'.repeat(64),seconds:.1,model_url:`/api/bo1-aya/3d-studio/jobs/${id}/smoothed.glb`,metrics:{roughness_before:.003,roughness_after:.0028,max_displacement_over_diagonal:.0008,vertex_colors_preserved:true,topology_preserved:true,accuracy_improvement_established:false}}
test('only a copy tied to the selected job is accepted',()=>{
 assert.equal(parse(value,id),value)
 assert.throws(()=>parse({...value,job_id:'22222222-2222-4222-8222-222222222222'},id))
 assert.throws(()=>parse({...value,model_url:'https://example.com/unrelated.glb'},id))
 for(const metrics of [{...value.metrics,vertex_colors_preserved:false},{...value.metrics,topology_preserved:false},{...value.metrics,max_displacement_over_diagonal:.1},{...value.metrics,accuracy_improvement_established:true}])assert.throws(()=>parse({...value,metrics},id))
})
test('comparison shares camera, lighting and original alignment; smoothing is explicit',()=>{
 const ui=readFileSync(new URL('./bo1_aya_FashionStudio3D.tsx',import.meta.url),'utf8')
 assert.match(ui,/alignmentKey=\{demo \? url : baseUrl\}/);assert.match(ui,/Before · original/);assert.match(ui,/After · softer finish/)
 assert.match(ui,/refinementLock\.current/);assert.match(ui,/value\.source_sha256 !== target\.source_sha256/)
 assert.match(ui,/studioSmooth\(target.job_id\)/);assert.match(ui,/href=\{`\$\{baseUrl\}\?download=true`\}/)
})
