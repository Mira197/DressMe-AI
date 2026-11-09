import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as THREE from 'three'
import ts from 'typescript'

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const source=readFileSync(new URL('./bo1_aya_studioAppearance.ts',import.meta.url),'utf8')
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace('from "three"',`from "${import.meta.resolve('three')}"`)
const {bo1AyaStudioAppearance:configure}=await import('data:text/javascript;base64,'+Buffer.from(compiled).toString('base64'))
function fixture(){const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute([0,0,0,1,0,0,0,1,0],3));geometry.setIndex([0,1,2]);geometry.setAttribute('color',new THREE.Float32BufferAttribute([.2,.3,.4,.5,.6,.7,.8,.9,1],3));return new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({metalness:1,roughness:1,flatShading:true,vertexColors:true}))}
test('neutral removes artificial metal/flat shading without changing geometry or colors',()=>{
 const mesh=fixture(),positions=mesh.geometry.attributes.position.array.slice(),colors=mesh.geometry.attributes.color.array.slice(),indices=mesh.geometry.index.array.slice()
 configure(mesh,true)
 assert.equal(mesh.material.metalness,0);assert.equal(mesh.material.flatShading,false);assert.ok(mesh.geometry.attributes.normal)
 assert.deepEqual(mesh.geometry.attributes.position.array,positions);assert.deepEqual(mesh.geometry.attributes.color.array,colors);assert.deepEqual(mesh.geometry.index.array,indices)
})
test('switching back restores original material and normal availability',()=>{
 const mesh=fixture();configure(mesh,true);configure(mesh,false);configure(mesh,false)
 assert.equal(mesh.material.metalness,1);assert.equal(mesh.material.flatShading,true);assert.equal(mesh.geometry.attributes.normal,undefined)
})
test('provided normals and custom material properties are preserved across repeated toggles',()=>{
 const mesh=fixture();mesh.geometry.computeVertexNormals();const normals=mesh.geometry.attributes.normal.array.slice();mesh.material.metalness=.4;mesh.material.roughness=.6;mesh.material.flatShading=false
 for(let i=0;i<3;i++){configure(mesh,true);configure(mesh,false)}
 assert.deepEqual(mesh.geometry.attributes.normal.array,normals);assert.equal(mesh.material.metalness,.4);assert.equal(mesh.material.roughness,.6);assert.equal(mesh.material.flatShading,false)
})
test('neutral is the default and Champagne remains selectable',()=>{
 const ui=readFileSync(new URL('./bo1_aya_FashionStudio3D.tsx',import.meta.url),'utf8')
 assert.match(ui,/>\("neutral"\)/);assert.match(ui,/value="warm"/)
})
test('model RGB is decoded once on a separate attribute and restored exactly',()=>{
 const mesh=fixture(),original=mesh.geometry.attributes.color,raw=original.array.slice()
 configure(mesh,true,true)
 const linear=mesh.geometry.attributes.color
 assert.notEqual(linear,original)
 const expected=new THREE.Color(.2,.3,.4).convertSRGBToLinear()
 assert.ok(Math.abs(linear.getX(0)-expected.r)<1e-6)
 configure(mesh,true,true);assert.equal(mesh.geometry.attributes.color,linear)
 configure(mesh,false,false);assert.equal(mesh.geometry.attributes.color,original)
 assert.deepEqual(original.array,raw)
})
