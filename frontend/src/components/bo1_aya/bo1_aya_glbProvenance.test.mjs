import assert from 'node:assert/strict'
import {test} from 'node:test'
import {readFileSync} from 'node:fs'
import * as THREE from 'three'
import ts from 'typescript'

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const read=n=>readFileSync(new URL(n,import.meta.url),'utf8')
const compiled=ts.transpileModule(read('./bo1_aya_glbProvenance.ts'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace('from "three"',`from "${import.meta.resolve('three')}"`)
const {bo1AyaGlbProvenance:inspect}=await import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'))
test('actual loaded geometry distinguishes vertex colors and UV materials',async()=>{
 const root=new THREE.Group(),geometry=new THREE.BufferGeometry()
 geometry.setAttribute('position',new THREE.Float32BufferAttribute([0,0,0,1,0,0,0,1,0],3));geometry.setIndex([0,1,2])
 geometry.setAttribute('color',new THREE.Float32BufferAttribute([1,0,0,0,1,0,0,0,1],3))
 const material=new THREE.MeshStandardMaterial();root.add(new THREE.Mesh(geometry,material))
 const bytes=new Uint8Array([1,2,3]).buffer
 const a=await inspect('http://localhost/generated.glb',bytes,root)
 assert.equal(a.bytes,3);assert.equal(a.faces,1);assert.equal(a.vertices,3);assert.equal(a.vertexColors,true);assert.equal(a.uvTextures,false)
 assert.equal(a.sha256,'039058c6f2c0cb492c533b0a4d14ef77cc0f78abccced5287d84a1a2011cfb81')
 geometry.deleteAttribute('color');geometry.setAttribute('uv',new THREE.Float32BufferAttribute([0,0,1,0,0,1],2));material.map=new THREE.Texture()
 const b=await inspect('http://localhost/demo.glb',bytes,root)
 assert.equal(b.vertexColors,false);assert.equal(b.uvTextures,true)
})
test('provenance is tied to downloaded URL and job checkpoint, never inferred from current runtime for history',()=>{
 const ui=read('./bo1_aya_FashionStudio3D.tsx')
 assert.match(ui,/provenance.url === url/);assert.match(ui,/Not recorded for this older creation/)
 assert.match(ui,/Sample 3D Preview/);assert.match(ui,/Create My 3D Item/)
})
