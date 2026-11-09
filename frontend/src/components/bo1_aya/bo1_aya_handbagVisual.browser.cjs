/* Real handbag GLBs; simulated HTTP UI transport, authentic API copy tested separately. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const run=path.resolve(process.argv[2]),comparison=JSON.parse(fs.readFileSync(path.join(run,'bo1_aya_handbag_comparison.json'),'utf8'));
 const profile=path.join(run,'bo1_aya_handbag_chrome_profile');
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0;const pending=new Map(),errors=[],aborted=new Set(),cancelled=[];let smoothCalls=0,generations=0;
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),25000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 const job={job_id:comparison.job_id,status:'completed',stage:'completed',model:'triposr-v5',source_sha256:comparison.source_sha256,created_at:'2026-10-31T20:00:00Z',model_url:`/api/bo1-aya/3d-studio/models/${comparison.job_id}.glb`,error:null};
 async function intercept(event){const {requestId,request}=event.params,u=new URL(request.url);let result={},status=200,type='application/json',data;
  if(request.method==='OPTIONS')status=204;
  else if(u.pathname.endsWith('/garments'))result={items:[]};
  else if(u.pathname.endsWith('/3d-studio/status'))result={available:true,device:'cpu',cuda_available:false,weights_found:true,missing:[],warnings:[],model:'triposr-v5',downloads_enabled:false,loaded:true};
  else if(u.pathname.endsWith('/reconstruct')){generations++;result={...job,status:'queued',stage:'queued',model_url:null};}
  else if(u.pathname.endsWith('/smooth')){smoothCalls++;await new Promise(r=>setTimeout(r,300));result=comparison;}
  else if(u.pathname.endsWith('/smoothed.glb')){type='model/gltf-binary';data=fs.readFileSync(path.join(run,'bo1_aya_current_handbag_smoothed.glb'));}
  else if(u.pathname.endsWith('.glb')){type='model/gltf-binary';data=fs.readFileSync(path.join(run,'bo1_aya_current_handbag_original.glb'));}
  else if(u.pathname.includes('/jobs/'))result=job;
  else {status=503;result={detail:'Unrelated route disabled in browser QA'};}
  await send('Fetch.fulfillRequest',{requestId,responseCode:status,responseHeaders:[{name:'Content-Type',value:type},{name:'Access-Control-Allow-Origin',value:'*'},{name:'Access-Control-Allow-Headers',value:'Content-Type'},{name:'Access-Control-Allow-Methods',value:'GET, POST, OPTIONS'}],body:(data||Buffer.from(JSON.stringify(result))).toString('base64')},event.sessionId);
 }
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Network.loadingFailed'&&(m.params.canceled||m.params.errorText==='net::ERR_ABORTED'))aborted.add(m.params.requestId);else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);else if(m.method==='Fetch.requestPaused')intercept(m).catch(async e=>{await new Promise(r=>setTimeout(r,100));if(e.message==='Invalid InterceptionId.'&&aborted.has(m.params.networkId))cancelled.push(m.params.networkId);else errors.push(e.message)})};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['https://*']});
  await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1080,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  async function wait(expression){const start=Date.now();while(!await evaluate(expression)){if(Date.now()-start>20000)throw Error('UI timeout '+expression);await new Promise(r=>setTimeout(r,100))}}
  async function shot(name){await evaluate("(innerWidth<760?document.querySelector('.bo1-studio3d-showroom'):document.querySelector('.bo1-studio3d-layout'))?.scrollIntoView({block:'start'})");await new Promise(r=>setTimeout(r,1300));fs.writeFileSync(path.join(run,'bo1_aya_'+name+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'))}
  await send('Page.navigate',{url:'http://127.0.0.1:8845/src/components/bo1_aya/bo1_aya_3DQualityLab.html'});
  await wait("document.querySelector('select')?.options.length>=10");
  const colors=await evaluate("(async()=>{const {bo1AyaProbeModelColors}=await import('/src/components/bo1_aya/bo1_aya_StudioColorProbe.ts');return bo1AyaProbeModelColors(await (await fetch('/bo1-quality-assets/bo1_aya_color_samples.json')).json())})()");
  const error=(key)=>colors.flatMap(c=>c.stored_rgb.map((v,i)=>Math.abs(v-c[key][i])));
  assert(Math.max(...error('after_rgb'))<=1);
  const colorReport={samples:colors,before_mae:error('before_rgb').reduce((a,b)=>a+b,0)/24,after_mae:error('after_rgb').reduce((a,b)=>a+b,0)/24,max_error_after:Math.max(...error('after_rgb')),note:'Actual handbag RGB swatches rendered unlit; display transfer error, not reconstruction accuracy.'};
  fs.writeFileSync(path.join(run,'bo1_aya_color_probe.json'),JSON.stringify(colorReport,null,2));
  const records=JSON.parse(fs.readFileSync(path.join(run,'bo1_aya_results.json'),'utf8')).records;
  await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='left').click();document.querySelector('#bo1-neutral-studio').click()");
  for(const variant of ['handbag_baseline_85_r128','handbag_clean_75_r128','handbag_clean_85_r128','handbag_clean_90_r128']){
   const i=records.findIndex(r=>r.variant===variant);
   await evaluate(`(()=>{const s=document.querySelector('select');s.value=${i};s.dispatchEvent(new Event('change',{bubbles:true}))})()`);
   await shot('preprocessing_'+variant);
  }
  await send('Fetch.enable',{patterns:[{urlPattern:'http://127.0.0.1:8761/*',requestStage:'Request'}]});
  await send('Page.navigate',{url:'http://127.0.0.1:8845/wardrobe'});
  await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");
  await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='3D Fashion Studio').click()");
  await wait("!!document.querySelector('.bo1-studio3d-upload input')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-controls select').value"),'neutral');
  const doc=await send('DOM.getDocument'),node=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'.bo1-studio3d-upload input'});
  await send('DOM.setFileInputFiles',{nodeId:node.nodeId,files:[path.join(run,'bo1_aya_handbag_source.png')]});
  await wait("!document.querySelector('.bo1-studio3d-primary').disabled");await evaluate("document.querySelector('.bo1-studio3d-primary').click()");
  await wait("!!document.querySelector('.bo1-studio3d-loaded')");
  await evaluate("[...document.querySelectorAll('.bo1-studio3d-controls button')].find(b=>b.textContent==='Gauche').click()");
  await shot('handbag_original_neutral');
  await evaluate("(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.textContent==='Comparer avec un lissage léger');b.click();b.click()})()");
  await wait("!![...document.querySelectorAll('button')].find(b=>b.textContent==='Après · lissage léger'&&b.getAttribute('aria-pressed')==='true')");await wait("!!document.querySelector('.bo1-studio3d-loaded')");
  await shot('handbag_smoothed_neutral');
  await evaluate("[...document.querySelectorAll('button')].find(b=>b.textContent==='Avant · original').click()");await wait("!!document.querySelector('.bo1-studio3d-loaded')");
  await evaluate("(()=>{const s=document.querySelector('.bo1-studio3d-controls select');s.value='warm';s.dispatchEvent(new Event('change',{bubbles:true}))})()");await shot('handbag_original_champagne');
  await evaluate("(()=>{const s=document.querySelector('.bo1-studio3d-controls select');s.value='neutral';s.dispatchEvent(new Event('change',{bubbles:true}))})()");
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);await shot('handbag_mobile');
  assert.equal(smoothCalls,1);assert.equal(generations,1);assert.deepEqual(errors,[]);
  console.log(JSON.stringify({colorReport,smoothCalls,generations,realGlbs:true,simulatedUiTransport:true,browserErrors:errors,abortedStaleRequests:cancelled.length}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
