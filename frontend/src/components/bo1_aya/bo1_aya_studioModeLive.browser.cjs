/* Real localhost frontend/backend GETs and downloads; POST reconstruction is intercepted
 * solely to hydrate a pre-existing authorized job. No inference or server writes. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{createHash}=require('node:crypto');
(async()=>{
 const api='http://127.0.0.1:8761',expected='2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4';
 const root=path.resolve('ai/bo1_aya/.cache/bo1_aya_dev_api/bo1_aya_3d_studio');
 const manifests=fs.readdirSync(root,{recursive:true}).filter(f=>f.endsWith('bo1_aya_job.json')).map(f=>JSON.parse(fs.readFileSync(path.join(root,f),'utf8')));
 const imageRoot=path.resolve('ai/bo1_aya/.cache/bo1_aya_dev_api/bo1_aya_images');
 const photos=new Map(fs.readdirSync(imageRoot).map(f=>path.join(imageRoot,f)).filter(f=>fs.statSync(f).isFile()).map(f=>[createHash('sha256').update(fs.readFileSync(f)).digest('hex'),f]));
 const job=manifests.filter(j=>j.status==='completed'&&photos.has(j.source_sha256)).sort((a,b)=>b.created_at.localeCompare(a.created_at))[0];assert(job);
 const liveJob=await (await fetch(api+'/api/bo1-aya/3d-studio/jobs/'+job.job_id)).json();assert.equal(liveJob.status,'completed');
 const photo=photos.get(liveJob.source_sha256);assert(photo,'Exact source for existing job required');
 const run=path.resolve('ai/bo1_aya/.cache/bo1_aya_mode_live_'+Date.now());fs.mkdirSync(run);const downloads=path.join(run,'bo1_aya_downloads');fs.mkdirSync(downloads);
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+path.join(run,'bo1_aya_profile'),'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0,interceptedPosts=0;const pending=new Map(),errors=[],requests=[];
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),25000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Network.requestWillBeSent'&&m.params.request.url.includes('/3d-studio/'))requests.push({method:m.params.request.method,url:m.params.request.url});else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);else if(m.method==='Fetch.requestPaused'){
  if(m.params.request.method!=='POST'){send('Fetch.continueRequest',{requestId:m.params.requestId},m.sessionId).catch(e=>errors.push(e.message));return}
  interceptedPosts++;send('Fetch.fulfillRequest',{requestId:m.params.requestId,responseCode:202,responseHeaders:[{name:'Content-Type',value:'application/json'},{name:'Access-Control-Allow-Origin',value:'http://localhost:8443'}],body:Buffer.from(JSON.stringify({...liveJob,status:'queued',stage:'queued',model_url:null})).toString('base64')},m.sessionId).catch(e=>errors.push(e.message));
 }};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setCacheDisabled',{cacheDisabled:true});
  await send('Fetch.enable',{patterns:[{urlPattern:api+'/api/bo1-aya/3d-studio/reconstruct',requestStage:'Request'}]});
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads},null);
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1080,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  async function wait(expression){const start=Date.now();while(!await evaluate(expression)){if(Date.now()-start>30000)throw Error('UI timeout '+expression);await new Promise(r=>setTimeout(r,100))}}
  async function click(text){assert(await evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true})()`),text)}
  async function shot(name){await evaluate("document.querySelector('.bo1-studio3d-mode-selector').scrollIntoView({block:'start'})");await new Promise(r=>setTimeout(r,800));fs.writeFileSync(path.join(run,'bo1_aya_'+name+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'))}
  async function download(expectedHash){
   const before=new Set(fs.readdirSync(downloads));const url=await evaluate("document.querySelector('.bo1-studio3d-displayed-download').href");
   await evaluate("document.querySelector('.bo1-studio3d-displayed-download').click()");
   const start=Date.now();let file;
   while(!file){file=fs.readdirSync(downloads).find(f=>!before.has(f)&&f.endsWith('.glb'));if(Date.now()-start>20000)throw Error('Download timeout');if(!file)await new Promise(r=>setTimeout(r,100))}
   const data=fs.readFileSync(path.join(downloads,file)),hash=createHash('sha256').update(data).digest('hex');assert.equal(hash,expectedHash);return {url,file,bytes:data.length,sha256:hash};
  }
  await send('Page.navigate',{url:'http://localhost:8443/wardrobe'});await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");await click('3D Fashion Studio');
  await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'true');assert.equal(interceptedPosts,0);
  const demoDownload=await download(expected);await shot('v9x_default_live');
  await click('Generate 3D — TripoSR V5');await wait("!document.querySelector('.bo1-studio3d-upload input').disabled");
  const doc=await send('DOM.getDocument'),node=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'.bo1-studio3d-upload input'});await send('DOM.setFileInputFiles',{nodeId:node.nodeId,files:[photo]});
  await wait("!document.querySelector('.bo1-studio3d-primary').disabled");await evaluate("document.querySelector('.bo1-studio3d-primary').click()");await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Generated')");
  const generatedBytes=Buffer.from(await (await fetch(api+liveJob.model_url)).arrayBuffer()),generatedHash=createHash('sha256').update(generatedBytes).digest('hex');
  const generatedDownload=await download(generatedHash);assert.notEqual(generatedDownload.sha256,expected);await shot('v5_existing_live');
  await click('Dos');await new Promise(r=>setTimeout(r,1000));await click('V9-X FINAL — Best Model');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-displayed-download').href"),demoDownload.url);
  await click('Generate 3D — TripoSR V5');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Generated')");assert.equal(await evaluate("document.querySelector('.bo1-studio3d-displayed-download').href"),generatedDownload.url);
  await click('V9-X FINAL — Best Model');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);await shot('v9x_mobile_live');
  assert.equal(interceptedPosts,1);assert.deepEqual(errors,[]);
  const result={defaultMode:'V9-X FINAL',demoDownload,generatedDownload,existingJob:liveJob.job_id,realApiGetRequests:true,interceptedReconstructionPosts:interceptedPosts,newInferences:0,requests,browserErrors:errors};
  fs.writeFileSync(path.join(run,'bo1_aya_live_network_proof.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({run,...result}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
