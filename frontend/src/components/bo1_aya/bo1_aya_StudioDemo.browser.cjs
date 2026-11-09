/* Real V9-X and real CPU-produced GLB. HTTP transport simulated; never calls Groq. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
(async()=>{
 const run=path.resolve(process.argv[2]),report=JSON.parse(fs.readFileSync(path.join(run,'bo1_aya_real_result.json'),'utf8'));
 const files=fs.readdirSync(run,{recursive:true}),generated=fs.readFileSync(path.join(run,files.find(f=>f.endsWith('bo1_aya_model.glb'))));
 const reference=fs.readFileSync('ai/bo1_aya/bo1_aya_models/BO1_AYA_COMPLETE_MODEL/v9x_final.glb');
 const referenceSha=createHash('sha256').update(reference).digest('hex');
 const imageRoot=path.resolve('ai/bo1_aya/.cache/bo1_aya_dev_api/bo1_aya_images');
 const photo=fs.readdirSync(imageRoot).map(f=>path.join(imageRoot,f)).find(f=>fs.statSync(f).isFile()&&createHash('sha256').update(fs.readFileSync(f)).digest('hex')===report.job.source_sha256);assert(photo,'Exact source photo must match job hash');
 const profile=path.join(run,'bo1_aya_demo_chrome_profile');
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0,ready=false,generations=0,demos=0;const pending=new Map(),errors=[];
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),25000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 async function intercept(event){const r=event.params,u=new URL(r.request.url);let value={},status=200,type='application/json',data;
  if(r.request.method==='OPTIONS')status=204;
  else if(u.pathname.endsWith('/garments'))value={items:[]};
  else if(u.pathname.endsWith('/demo'))value={available:true,name:'V9-X FINAL',kind:'reference_asset',model_url:'/api/bo1-aya/3d-studio/demo/model.glb',uv_available:true,embedded_texture:true,generated_from_upload:false,filename:'v9x_final.glb',sha256:referenceSha,byte_length:reference.length};
  else if(u.pathname.endsWith('/demo/model.glb')){demos++;type='model/gltf-binary';data=reference;}
  else if(u.pathname.endsWith('/status'))value={available:ready,device:'cpu',cuda_available:false,weights_found:true,missing:ready?[]:['Runtime disabled for browser transport test'],warnings:[],model:'triposr-v5',downloads_enabled:false,loaded:ready};
  else if(u.pathname.endsWith('/reconstruct')){generations++;value={...report.job,job_id:generations===1?'00000000-0000-4000-8000-000000000001':report.job.job_id,status:'queued',stage:'queued',model_url:null};}
  else if(u.pathname.includes('/jobs/'))value=generations===1?{...report.job,job_id:'00000000-0000-4000-8000-000000000001',status:'failed',stage:'failed',model_url:null,error:'Explicit simulated inference failure'}:report.job;
  else if(u.pathname.endsWith('.glb')){type='model/gltf-binary';data=generated;}
  else {status=503;value={detail:'Unrelated API disabled in QA'};}
  await send('Fetch.fulfillRequest',{requestId:r.requestId,responseCode:status,responseHeaders:[{name:'Content-Type',value:type},{name:'Access-Control-Allow-Origin',value:'*'},{name:'Access-Control-Allow-Headers',value:'Content-Type'},{name:'Access-Control-Allow-Methods',value:'GET, POST, OPTIONS'}],body:(data||Buffer.from(JSON.stringify(value))).toString('base64')},event.sessionId);
 }
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);else if(m.method==='Fetch.requestPaused')intercept(m).catch(e=>errors.push(e.message))};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['https://*']});await send('Fetch.enable',{patterns:[{urlPattern:'http://127.0.0.1:8761/*',requestStage:'Request'}]});
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  async function wait(expression){const start=Date.now();while(!await evaluate(expression)){if(Date.now()-start>20000)throw Error('UI timeout '+expression);await new Promise(r=>setTimeout(r,100))}}
  async function click(text){assert(await evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true})()`),text)}
  async function shot(name){await evaluate("document.querySelector('.bo1-studio3d-showroom').scrollIntoView({block:'start'})");await new Promise(r=>setTimeout(r,1200));fs.writeFileSync(path.join(run,'bo1_aya_'+name+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'))}
  await send('Page.navigate',{url:'http://127.0.0.1:8851/wardrobe'});await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");await click('3D Fashion Studio');
  await wait("!!document.querySelector('.bo1-studio3d-demo')&&!document.querySelector('.bo1-studio3d-demo').disabled");assert.equal(await evaluate("document.querySelector('.bo1-studio3d-primary').disabled"),true);
  await click('View Demo — V9-X FINAL');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");assert.equal(generations,0);await shot('v9x_reference_desktop');
  assert(await evaluate("document.querySelector('.bo1-studio3d-provenance')?.textContent.includes('Textures UV : oui')"));
  assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes(${JSON.stringify(referenceSha)})`));
  await click('Revenir à ma création');assert.equal(await evaluate("!!document.querySelector('.bo1-studio3d-download')"),false);
  ready=true;await click('Revérifier le serveur');await wait("!document.querySelector('.bo1-studio3d-setup')");
  const doc=await send('DOM.getDocument'),node=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'.bo1-studio3d-upload input'});
  await send('DOM.setFileInputFiles',{nodeId:node.nodeId,files:[photo]});
  const beforeFailureDemoRequests=demos;await wait("!document.querySelector('.bo1-studio3d-primary').disabled");await evaluate("document.querySelector('.bo1-studio3d-primary').click()");await wait("document.querySelector('.bo1-studio3d-error')?.textContent.includes('Explicit simulated')");
  assert.equal(demos,beforeFailureDemoRequests);assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'false');
  await wait("!document.querySelector('.bo1-studio3d-primary').disabled");await evaluate("document.querySelector('.bo1-studio3d-primary').click()");await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('géométrie et couleurs')");
  assert(await evaluate("document.querySelector('.bo1-studio3d-provenance')?.textContent.includes('vertex colors : oui')"));
  if(report.job.checkpoint)assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes(${JSON.stringify(report.job.checkpoint.resource)})`));
  await shot('new_cpu_generated_model');
  await click('View Demo — V9-X FINAL');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);await shot('v9x_reference_mobile');
  await click('Revenir à ma création');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('géométrie et couleurs')");
  assert.deepEqual(errors,[]);console.log(JSON.stringify({passed:true,realDemoBytes:reference.length,realGeneratedBytes:generated.length,simulatedHttpTransport:true,simulatedFailureNoDemoFallback:true,generations,demos,browserErrors:errors}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
