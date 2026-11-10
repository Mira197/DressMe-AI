import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import ts from 'typescript'
import {Group,Vector3} from 'three'
const source=readFileSync(new URL('./bo1_aya_studioRotation.ts',import.meta.url),'utf8')
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText
const {bo1AyaRotationAngle:advance}=await import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'))

test('rotation covers 360 degrees in 20 seconds at different frame rates',()=>{
 for(const fps of [15,30,60,144]){
  let angle=0
  for(let n=0;n<fps*10;n++)angle=advance(angle,1/fps,true,false)
  assert(Math.abs(angle-Math.PI)<1e-10)
  for(let n=0;n<fps*10;n++)angle=advance(angle,1/fps,true,false)
  assert(Math.min(angle,Math.abs(angle-Math.PI*2))<1e-10)
 }
})
test('OFF and interaction pause freeze exactly; resuming continues from the same angle',()=>{
 const angle=advance(0,.5,true,false)
 assert.equal(advance(angle,3,false,false),angle)
 assert.equal(advance(angle,3,true,true),angle)
 assert(advance(angle,.5,true,false)>angle)
 for(const delta of [NaN,Infinity,-1,0])assert.equal(advance(angle,delta,true,false),angle)
})
test('parent Y rotation preserves asset offset and scale and the centered rotation axis',()=>{
 const pivot=new Group(),asset=new Group()
 asset.position.set(-.4,1.58,.7);asset.scale.setScalar(.75);pivot.add(asset)
 const position=asset.position.clone(),scale=asset.scale.clone()
 const localCenter=new Vector3(.4/.75,0,-.7/.75)
 for(let i=0;i<120;i++){
  pivot.rotation.y=advance(pivot.rotation.y,1/30,true,false);pivot.updateMatrixWorld(true)
  const center=asset.localToWorld(localCenter.clone())
  assert(Math.abs(center.x)<1e-12&&Math.abs(center.z)<1e-12)
  assert(asset.position.equals(position));assert(asset.scale.equals(scale))
 }
})
