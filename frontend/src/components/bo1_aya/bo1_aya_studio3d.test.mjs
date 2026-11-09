import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { test } from 'node:test'
import ts from 'typescript'

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
const require=createRequire(import.meta.url),read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
const compile=source=>ts.transpileModule(source,{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const url=text=>'data:text/javascript;base64,'+Buffer.from(text).toString('base64')
const policyUrl=url(compile(read('./bo1_aya_studio3dPolicy.ts'))),policy=await import(policyUrl)
const apiUrl=url(compile(read('../../services/bo1_aya_wardrobeApi.ts'))
 .replace('../components/bo1_aya/bo1_aya_studio3dPolicy',policyUrl)
 .replace('./bo1_aya_insightsPolicy',url(compile(read('../../services/bo1_aya_insightsPolicy.ts')))))
const {bo1AyaWardrobeApi:api}=await import(apiUrl)
const id='11111111-1111-4111-8111-111111111111'
const job={job_id:id,status:'completed',stage:'completed',model:'triposr-v5',source_sha256:'a'.repeat(64),created_at:'2026-10-28T12:00:00Z',model_url:`/api/bo1-aya/3d-studio/models/${id}.glb`,error:null}

test('artifact label uses verified job strategy and leaves historical strategy unknown',()=>{
 const recorded={...job,model:'triposr-v9',provenance_verified:true,texture_strategy:'visible_harmonized'}
 assert.match(policy.bo1AyaArtifactLabel(recorded),/visible_harmonized/)
 assert.doesNotMatch(policy.bo1AyaArtifactLabel({...recorded,provenance_verified:false}),/visible_harmonized/)
 assert.match(policy.bo1AyaArtifactLabel(job),/TripoSR V5/)
})

test('camera views respect a verified +X front without rotating demo or untraced jobs',()=>{
 const recorded={...job,provenance_verified:true,front_axis:'+X raw TSR'}
 assert.equal(policy.bo1AyaArtifactView('front',recorded),'right')
 assert.equal(policy.bo1AyaArtifactView('back',recorded),'left')
 assert.equal(policy.bo1AyaArtifactView('front',null),'front')
 assert.equal(policy.bo1AyaArtifactView('front',{...recorded,provenance_verified:false}),'front')
})

test('V9 generated jobs retain their own URL and never impersonate the demo or V5',()=>{
 const generated={...job,model:'triposr-v9'}
 assert.equal(policy.bo1AyaStudioJob(generated).model,'triposr-v9')
 assert.throws(()=>policy.bo1AyaStudioJob({...generated,model_url:'/api/bo1-aya/3d-studio/demo/model.glb'}))
 assert.throws(()=>policy.bo1AyaStudioJob({...generated,model:'unknown-v9'}))
 assert.equal(policy.bo1AyaStudioStatus({available:true,model:'triposr-v9',downloads_enabled:false,missing:[],warnings:[]}).model,'triposr-v9')
})

test('only the generated job GLB URL is accepted, never arbitrary/sample URLs',()=>{
 assert.equal(policy.bo1AyaStudioJob(job).model_url,job.model_url)
 for(const model_url of ['https://elsewhere/model.glb','/sample-glb','/api/bo1-aya/3d-studio/models/other.glb'])assert.throws(()=>policy.bo1AyaStudioJob({...job,model_url}))
 assert.throws(()=>policy.bo1AyaStudioJob({...job,status:'queued'}))
 assert.throws(()=>policy.bo1AyaStudioJob({...job,source_sha256:'bad'}))
})
test('status explicitly reports missing setup and disallows hidden downloads',()=>{
 const status={available:false,model:'triposr-v5',missing:['Python: tsr'],warnings:[],downloads_enabled:false}
 assert.equal(policy.bo1AyaStudioStatus(status).available,false)
 assert.throws(()=>policy.bo1AyaStudioStatus({...status,downloads_enabled:true}))
})
test('upload is raw binary on existing BO1 API, then GET job status, never a second backend',async()=>{
 const calls=[]
 globalThis.fetch=async(path,init={})=>{calls.push({path,init});return Response.json(path.endsWith('/status')?{available:true,model:'triposr-v5',missing:[],warnings:[],downloads_enabled:false}:job)}
 const file=new File(['fake-test-image'],'bo1_aya_photo.png',{type:'image/png'})
 await api.studioStatus();await api.studioGenerate(file);await api.studioJob(id)
 assert.equal(calls[1].init.body,file);assert.equal(calls[1].init.method,'POST')
 assert.equal(calls[1].init.headers['Content-Type'],'image/png')
 assert.ok(calls.every(call=>call.path.startsWith('http://127.0.0.1:8761/api/bo1-aya/3d-studio/')))
 assert.equal(calls[2].init.method,undefined)
})
test('inference error is surfaced without retrying or substituting a GLB',async()=>{
 let calls=0
 globalThis.fetch=async()=>{calls++;return Response.json({detail:'TripoSR setup missing'},{status:503})}
 await assert.rejects(api.studioGenerate(new File(['x'],'bo1_aya.png',{type:'image/png'})),/temporarily unavailable/)
 assert.equal(calls,1)
})
test('camera presets cover four directions and reset independently',()=>{
 assert.equal(policy.BO1_STUDIO_VIEWS.front[2],-policy.BO1_STUDIO_VIEWS.back[2])
 assert.equal(policy.BO1_STUDIO_VIEWS.left[0],-policy.BO1_STUDIO_VIEWS.right[0])
 assert.ok(policy.BO1_STUDIO_VIEWS.reset.every(Number.isFinite))
})
const loadStudio=async(targetPolicy=policyUrl)=>(await import(url(compile(read('./bo1_aya_FashionStudio3D.tsx'))
 .replace('"react"',JSON.stringify(pathToFileURL(require.resolve('react')).href))
 .replace('"react/jsx-runtime"',JSON.stringify(pathToFileURL(require.resolve('react/jsx-runtime')).href))
 .replace('"../../services/bo1_aya_wardrobeApi"',JSON.stringify(apiUrl))
 .replace('"./bo1_aya_studio3dPolicy"',JSON.stringify(targetPolicy))
 .replace('"./bo1_aya_StudioShowroom"',JSON.stringify(url('export default function Scene(){return null}')))
 .replace(/import\s+["'][^"']+\.css["'];?/g,'')))).default
const Studio=await loadStudio()
test('real React rendering starts empty with creation selected and generation disabled until upload/readiness',()=>{
 const html=renderToStaticMarkup(React.createElement(Studio,{active:true}))
 assert.match(html,/Create My 3D Item/);assert.match(html,/disabled=""/);assert.match(html,/image\/jpeg,image\/png,image\/webp/)
 for(const label of ["Front","Back","Left","Right","Auto Rotate","Fullscreen"])assert.ok(html.includes(label))
 assert.doesNotMatch(html,/sample-glb|comparison_v5/)
 assert.match(html,/Your 3D item will appear here/)
 assert.match(html,/View Sample/)
 assert.doesNotMatch(html,/Sample 3D Preview/)
})

test('normal creation configuration keeps the native image chooser enabled immediately',async()=>{
 const experimentalPolicy=url(compile(read('./bo1_aya_studio3dPolicy.ts').replace('BO1_STUDIO_REFERENCE_ONLY = true','BO1_STUDIO_REFERENCE_ONLY = false')))
 const ExperimentalStudio=await loadStudio(experimentalPolicy)
 const html=renderToStaticMarkup(React.createElement(ExperimentalStudio,{active:true}))
 const input=html.match(/<input[^>]*type="file"[^>]*>/)?.[0]
 assert.ok(input)
 assert.doesNotMatch(input,/disabled/)
 assert.match(input,/accept="image\/jpeg,image\/png,image\/webp"/)
 assert.match(html,/<button[^>]*class="bo1-studio3d-primary"[^>]*disabled/)
 assert.match(html,/View Sample/)
})

test('creation is default; optional reference-only configuration still preserves prior rollback',async()=>{
 assert.equal(policy.BO1_STUDIO_REFERENCE_ONLY,false)
 const referencePolicy=url(compile(read('./bo1_aya_studio3dPolicy.ts').replace('BO1_STUDIO_REFERENCE_ONLY = false','BO1_STUDIO_REFERENCE_ONLY = true')))
 const ReferenceStudio=await loadStudio(referencePolicy)
 const html=renderToStaticMarkup(React.createElement(ReferenceStudio,{active:true}))
 assert.match(html.match(/<input[^>]*type="file"[^>]*>/)[0],/disabled/)
 assert.match(html,/sample preview is available/)
 assert.match(html,/Creation is temporarily unavailable/)
 assert.match(html,/<button[^>]*class="bo1-studio3d-primary"[^>]*disabled/)
})
test('studio styles are scoped, responsive and reduced-motion aware; old modes are preserved',()=>{
 const css=read('./bo1_aya_FashionStudio3D.css'),page=read('../../pages/bo1_aya_WardrobePage.tsx'),nav=read('./bo1_aya_WardrobeNavigation.tsx')
 assert.match(css,/max-width:760px/);assert.match(css,/prefers-reduced-motion/);assert.match(css,/focus-visible/)
 assert.doesNotMatch(css,/(^|\n)(body|html|:root|\.sidebar)\s*\{/)
 for(const label of ["My Wardrobe",'My Fashion Rooms','3D Fashion Studio'])assert.ok(nav.includes(label))
 for(const name of ['BO1AyaAIWardrobeGallery','BO1AyaFashionUniverse','BO1AyaImmersiveWardrobe3D'])assert.ok(page.includes(name))
})
