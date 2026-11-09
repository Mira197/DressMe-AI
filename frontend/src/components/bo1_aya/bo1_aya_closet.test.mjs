import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import ts from 'typescript'
const source = readFileSync(new URL('./bo1_aya_closetPolicy.ts',import.meta.url),'utf8')
const policy = await import('data:text/javascript;base64,'+Buffer.from(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64'))
test('closet groups saved categories without rewriting them',()=>{
 for(const [name,section] of [['dress','clothes'],['jeans','clothes'],['boots','shoes'],['handbag','bags'],['necklace','accessories'],['custom-category','other']]) assert.equal(policy.closetSection(name),section)
})
test('walking is bounded and swept movement cannot tunnel through island',()=>{
 assert.equal(policy.closetWalkable(0,0),false)
 assert.equal(policy.closetWalkable(0,2),false)
 assert.equal(policy.closetWalkable(0,5),true)
 assert.equal(policy.closetWalkable(5,0),false)
 const [x,z] = policy.closetMove(0,4,0,-20)
 assert.equal(x,0);assert(z>2.7)
 for(const pose of Object.values(policy.CLOSET_POSES))assert(policy.closetWalkable(pose.position[0],pose.position[2]))
})
test('placement is finite and repeats only across explicitly paginated groups',()=>{
 for(const section of ['clothes','shoes','bags','accessories','other']) {
  const positions = Array.from({length:6},(_,index)=>policy.closetPlacement(section,index))
  assert.equal(new Set(positions.map(p=>p.position.join(','))).size,6)
  assert(positions.every(p=>p.position.every(Number.isFinite)))
 }
})
test('preview links accept only generated job paths, not demos or external models',()=>{
 const id='11111111-1111-4111-8111-111111111111'
 assert.equal(policy.closetJobId('/api/bo1-aya/3d-studio/models/'+id+'.glb'),id)
 assert.equal(policy.closetJobId('http://127.0.0.1:8761/api/bo1-aya/3d-studio/models/'+id+'.glb'),id)
 for(const url of ['https://evil.test/model.glb','/api/bo1-aya/3d-studio/demo/model.glb','../secret','/api/bo1-aya/3d-studio/models/'+'-'.repeat(36)+'.glb'])assert.equal(policy.closetJobId(url),null)
})
test('new route is lazy and preview loading does not trigger inference',()=>{
 const app=readFileSync(new URL('../../App.tsx',import.meta.url),'utf8')
 const page=readFileSync(new URL('../../pages/bo1_aya_My3DClosetPage.tsx',import.meta.url),'utf8')
 assert(app.includes('lazy(() => import("./pages/bo1_aya_My3DClosetPage"))'))
 assert(app.includes('value === "my-3d-closet"'))
 assert(!app.includes('id: "my-3d-closet"'))
 assert(page.includes('digest !== job.source_sha256'))
 assert(!/studioGenerate|confirmAdd|fashionDecide/.test(page))
 assert(page.includes('onBack'))
})
