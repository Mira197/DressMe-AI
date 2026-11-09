/* Real reference GLB only. Reconstruction is blocked defensively, never invoked. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{createHash}=require('node:crypto');
(async()=>{
 const expected='2ae670db6103df16857f37ce0dbf120d6ec332f1ea837cf2e36fd4fcd5e280a4';
 const run=path.resolve('ai/bo1_aya/.cache/bo1_aya_reference_stable_'+Date.now());fs.mkdirSync(run);
 const downloads=path.join(run,'bo1_aya_downloads');fs.mkdirSync(downloads);
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+path.join(run,'bo1_aya_profile'),'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome startup timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0,blockedGenerations=0;const pending=new Map(),errors=[],requests=[];
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),30000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Network.requestWillBeSent'&&m.params.request.url.includes('/3d-studio/'))requests.push({method:m.params.request.method,url:m.params.request.url});else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);else if(m.method==='Fetch.requestPaused'){blockedGenerations++;send('Fetch.failRequest',{requestId:m.params.requestId,errorReason:'BlockedByClient'},m.sessionId).catch(e=>errors.push(e.message));}};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setCacheDisabled',{cacheDisabled:true});
  await send('Fetch.enable',{patterns:[{urlPattern:'*/3d-studio/reconstruct*',requestStage:'Request'}]});
  await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads},null);
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1080,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  async function wait(expression){const start=Date.now();while(!await evaluate(expression)){if(Date.now()-start>40000)throw Error('UI timeout '+expression);await new Promise(r=>setTimeout(r,150))}}
  await send('Page.navigate',{url:'http://localhost:8443/wardrobe'});
  await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");
  await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='3D Fashion Studio').click()");
  await wait("document.querySelector('.bo1-studio3d-loaded')?.textContent.includes('Textured Reference')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'true');
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-upload input').disabled"),true);
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-primary').disabled"),true);
  assert(await evaluate("document.querySelector('.bo1-studio3d').textContent.includes('Mode stable : référence V9-X FINAL')"));
  assert(await evaluate(`document.querySelector('.bo1-studio3d-provenance').textContent.includes('${expected}')`));
  assert(await evaluate("document.querySelector('.bo1-studio3d-provenance').textContent.includes('Textures UV : oui')"));
  await evaluate("(()=>{const d=new DataTransfer();d.items.add(new File(['not an inference input'],'bo1_aya_test.png',{type:'image/png'}));document.querySelector('.bo1-studio3d-upload').dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:d}));document.querySelector('.bo1-studio3d-primary').click()})()");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-demo').getAttribute('aria-pressed')"),'true');
  const url=await evaluate("document.querySelector('.bo1-studio3d-displayed-download').href");
  assert(url.endsWith('/api/bo1-aya/3d-studio/demo/model.glb?download=true'));
  await evaluate("document.querySelector('.bo1-studio3d-displayed-download').click()");
  let file;const start=Date.now();
  while(!file){file=fs.readdirSync(downloads).find(f=>f.endsWith('.glb'));if(Date.now()-start>30000)throw Error('Download timeout');if(!file)await new Promise(r=>setTimeout(r,100))}
  const bytes=fs.readFileSync(path.join(downloads,file)),sha=createHash('sha256').update(bytes).digest('hex');assert.equal(sha,expected);
  await evaluate("document.querySelector('.bo1-studio3d-mode-selector').scrollIntoView({block:'start'})");
  await new Promise(r=>setTimeout(r,800));fs.writeFileSync(path.join(run,'bo1_aya_reference_desktop.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
  assert.equal(blockedGenerations,0);assert.equal(requests.filter(r=>r.method==='POST').length,0);
  assert.equal(requests.filter(r=>r.url.endsWith('/status')).length,0);assert.deepEqual(errors,[]);
  const result={mode:'reference-only',realChrome:true,downloadUrl:url,downloadSha256:sha,bytes:bytes.length,reconstructionRequests:0,engineStatusRequests:0,requests,errors};
  fs.writeFileSync(path.join(run,'bo1_aya_stable_reference_result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({run,...result}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
