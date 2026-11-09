/* Fresh creation -> native chooser -> configured real engine -> GLB. No mocked requests. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{createHash}=require('node:crypto');
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
(async()=>{
 const api='http://127.0.0.1:8761',prefix='/api/bo1-aya/3d-studio',reference='2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4';
 const response=await fetch(api+prefix+'/status'),status=await response.json();
 assert(response.ok&&status.available&&status.loaded&&['triposr-v5','triposr-v9'].includes(status.model),'A genuinely ready configured backend is mandatory');
 const photo=path.resolve(process.argv[2]);assert(fs.statSync(photo).isFile());
 const sourceHash=hash(fs.readFileSync(photo));
 const run=path.resolve('ai/bo1_aya/.cache/bo1_aya_upload_live_'+Date.now());fs.mkdirSync(run);
 const downloads=path.join(run,'bo1_aya_downloads');fs.mkdirSync(downloads);
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+path.join(run,'bo1_aya_profile'),'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome startup timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0,chooserNode=null;const pending=new Map(),errors=[],requests=[],responses=[];
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),30000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Page.fileChooserOpened')chooserNode=m.params.backendNodeId;else if(m.method==='Network.requestWillBeSent'&&m.params.request.url.includes(prefix))requests.push({method:m.params.request.method,url:m.params.request.url});else if(m.method==='Network.responseReceived'&&m.params.response.url.includes(prefix))responses.push({status:m.params.response.status,url:m.params.response.url});else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setCacheDisabled',{cacheDisabled:true});
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads},null);
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1080,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  async function wait(expression,timeout=30000){const start=Date.now();while(!await evaluate(expression)){if(Date.now()-start>timeout)throw Error('UI timeout '+expression);await new Promise(r=>setTimeout(r,150))}}
  async function click(text){assert(await evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true})()`),text)}
  async function shot(name){await evaluate("document.querySelector('.bo1-studio3d-mode-selector').scrollIntoView({block:'start'})");await new Promise(r=>setTimeout(r,1200));fs.writeFileSync(path.join(run,'bo1_aya_'+name+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'))}
  await send('Page.navigate',{url:'http://localhost:8443/wardrobe'});
  await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");await click('3D Fashion Studio');
  await wait("!!document.querySelector('.bo1-studio3d-canvas canvas')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-upload input').disabled"),false);
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-primary').disabled"),true);
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'false');
  assert.equal(requests.some(r=>r.url.includes('/demo')||r.url.includes('/models/')),false,'No demo or previous GLB may load automatically');
  assert.equal(await evaluate("!!document.querySelector('.bo1-studio3d-loaded')"),false);
  await shot('empty_initial');
  if(process.argv.includes('--empty-only')){
   assert.equal(requests.some(r=>r.url.includes('/demo')||r.method==='POST'),false);
   console.log(JSON.stringify({run,initialShowroomEmpty:true,newInferences:0,requests,browserErrors:errors}));return;
  }
  // Invalid drop leaves the empty creation unchanged.
  await evaluate(`(()=>{const data=new DataTransfer();data.items.add(new File(['invalid'],'invalid.txt',{type:'text/plain'}));document.querySelector('.bo1-studio3d-upload').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:data}))})()`);
  await wait("document.querySelector('.bo1-studio3d-error')?.textContent.includes('Choisissez')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'false');
  // Real pointer click on the label must open the native file chooser.
  await send('Page.setInterceptFileChooserDialog',{enabled:true});
  await evaluate("document.querySelector('.bo1-studio3d-upload').scrollIntoView({block:'center'})");
  const point=await evaluate("(()=>{const r=document.querySelector('.bo1-studio3d-upload strong').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
  await send('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...point});
  await send('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...point});
  const chooserStarted=Date.now();while(chooserNode===null){if(Date.now()-chooserStarted>10000)throw Error('Click did not open native file chooser');await new Promise(r=>setTimeout(r,100))}
  await send('DOM.setFileInputFiles',{backendNodeId:chooserNode,files:[photo]});
  await wait("!document.querySelector('.bo1-studio3d-primary').disabled&&!!document.querySelector('.bo1-studio3d-upload img')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'false');
  const started=Date.now();await evaluate("document.querySelector('.bo1-studio3d-primary').click()");
  await wait("!!document.querySelector('.bo1-studio3d-processing')");
  await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Generated')",300000);
  const jobUrl=requests.find(r=>r.method==='GET'&&r.url.includes('/jobs/'))?.url;assert(jobUrl);
  const job=await(await fetch(jobUrl)).json();assert.equal(job.status,'completed');assert.equal(job.model,status.model);assert.equal(job.source_sha256,sourceHash);
  assert.equal(requests.filter(r=>r.method==='POST').length,1,'Never duplicate inference');
  const glb=Buffer.from(await(await fetch(api+job.model_url)).arrayBuffer()),glbHash=hash(glb);assert.notEqual(glbHash,reference);
  assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes('${job.model==='triposr-v9'?'Textures UV : oui':'vertex colors : oui'}')`));
  assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes(${JSON.stringify(glbHash)})`));
  assert(await evaluate(`document.querySelector('.bo1-studio3d-loaded').textContent.includes('${job.model==='triposr-v9'?'V9':'V5'}')`));
  await shot('v9_generated');
  await evaluate("document.querySelector('.bo1-studio3d-displayed-download').click()");
  const downloadStart=Date.now();let file;
  while(!file){file=fs.readdirSync(downloads).find(f=>f.endsWith('.glb'));if(Date.now()-downloadStart>30000)throw Error('Download timeout');if(!file)await new Promise(r=>setTimeout(r,100))}
  assert.equal(hash(fs.readFileSync(path.join(downloads,file))),glbHash);
  await click('View Demo — V9-X FINAL');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes('${reference}')`));
  await click('Revenir à ma création');await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Generated')");
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);await shot('v9_mobile');
  // A valid drop while Demo is open also returns to creation, without auto-generation.
  await click('View Demo — V9-X FINAL');
  await evaluate(`(async()=>{const img=document.querySelector('.bo1-studio3d-upload img');const blob=await(await fetch(img.src)).blob();const dt=new DataTransfer();dt.items.add(new File([blob],'bo1_aya_upload.png',{type:'image/png'}));document.querySelector('.bo1-studio3d-upload').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:dt}))})()`);
  await wait("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')==='false'&&!document.querySelector('.bo1-studio3d-primary').disabled");
  assert.equal(requests.filter(r=>r.method==='POST').length,1);
  assert.deepEqual(errors,[]);
  const result={initialShowroomEmpty:true,nativeChooserClickVerified:true,validDropVerified:true,realBrowser:true,realInference:true,mockedRequests:0,model:job.model,jobId:job.job_id,sourceSha256:sourceHash,glbSha256:glbHash,bytes:glb.length,download:file,seconds:(Date.now()-started)/1000,requests,responses,browserErrors:errors};
  fs.writeFileSync(path.join(run,'bo1_aya_upload_result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({run,...result}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
