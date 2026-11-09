/* Chrome QA: synthetic triangle GLB and intercepted API ONLY. Not AI inference.
 * Vite preview must run at 127.0.0.1:8843. No production API access.
 */
const {spawn}=require('node:child_process'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),'bo1_aya_studio_qa_'));
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0,pending=new Map();
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error(method+' timeout'))},10000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject:e=>{clearTimeout(timer);reject(e)}});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 const id='11111111-1111-4111-8111-111111111111';let ready=false,generations=0,polls=0,models=0;const errors=[];
 const job={job_id:id,status:'queued',stage:'queued',model:'triposr-v5',source_sha256:'a'.repeat(64),created_at:'2026-10-28T12:00:00Z',model_url:null,error:null};
 const binary=Buffer.alloc(36);[0,0,0,1,0,0,0,1,0].forEach((v,i)=>binary.writeFloatLE(v,i*4));
 const scene={asset:{version:'2.0'},scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0}],meshes:[{primitives:[{attributes:{POSITION:0}}]}],buffers:[{byteLength:36}],bufferViews:[{buffer:0,byteLength:36}],accessors:[{bufferView:0,componentType:5126,count:3,type:'VEC3',min:[0,0,0],max:[1,1,0]}]};
 let json=Buffer.from(JSON.stringify(scene));json=Buffer.concat([json,Buffer.alloc((-json.length)&3,32)]);
 const header=Buffer.alloc(20);header.write('glTF');header.writeUInt32LE(2,4);header.writeUInt32LE(28+json.length+binary.length,8);header.writeUInt32LE(json.length,12);header.writeUInt32LE(0x4e4f534a,16);
 const binHeader=Buffer.alloc(8);binHeader.writeUInt32LE(36);binHeader.writeUInt32LE(0x004e4942,4);const glb=Buffer.concat([header,json,binHeader,binary]);
 async function intercept(event){const r=event.params,u=new URL(r.request.url);let result={},status=200,type='application/json',data;
  if(r.request.method==='OPTIONS')status=204;
  else if(u.pathname.endsWith('/garments'))result={items:[]};
  else if(u.pathname.endsWith('/3d-studio/status'))result={available:ready,device:'test',cuda_available:false,weights_found:true,missing:ready?[]:['Python: tsr (simulated missing dependency)'],warnings:[],model:'triposr-v5',downloads_enabled:false,loaded:false};
  else if(u.pathname.endsWith('/reconstruct')){generations++;result=job;}
  else if(u.pathname.includes('/jobs/')){polls++;result={...job,status:polls>1?'completed':'processing',stage:polls>1?'completed':'inference',model_url:polls>1?`/api/bo1-aya/3d-studio/models/${id}.glb`:null};}
  else if(u.pathname.endsWith('.glb')){models++;type='model/gltf-binary';data=glb;}
  else {status=503;result={detail:'Unrelated route disabled in QA'};}
  await send('Fetch.fulfillRequest',{requestId:r.requestId,responseCode:status,responseHeaders:[{name:'Content-Type',value:type},{name:'Access-Control-Allow-Origin',value:'*'},{name:'Access-Control-Allow-Headers',value:'Content-Type'},{name:'Access-Control-Allow-Methods',value:'GET, POST, OPTIONS'}],body:(data||Buffer.from(JSON.stringify(result))).toString('base64')},event.sessionId);
 }
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Fetch.requestPaused')intercept(m).catch(e=>errors.push(e.message));else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['https://*']});await send('Fetch.enable',{patterns:[{urlPattern:'http://127.0.0.1:8761/*',requestStage:'Request'}]});await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
  const wait=async expression=>{const start=Date.now();while(Date.now()-start<12000){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,60))}throw Error('UI timeout: '+expression)};
  const click=async text=>{assert.equal(await evaluate(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true})()`),true,text)};
  const screenshot=async name=>{const out=path.join(profile,'bo1_aya_'+name+'.png');fs.writeFileSync(out,Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));return out};
  await send('Page.navigate',{url:'http://127.0.0.1:8843/wardrobe'});await wait("[...document.querySelectorAll('button')].some(b=>b.textContent==='3D Fashion Studio')");await click('3D Fashion Studio');
  await wait("!!document.querySelector('.bo1-studio3d-setup') && !!document.querySelector('.bo1-studio3d canvas')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-primary').disabled"),true);
  ready=true;await click('Revérifier le serveur');await wait("!document.querySelector('.bo1-studio3d-setup')");
  const input=path.join(profile,'bo1_aya_upload.png');fs.writeFileSync(input,Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1QAAAAASUVORK5CYII=','base64'));
  const doc=await send('DOM.getDocument'),node=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'.bo1-studio3d-upload input'});await send('DOM.setFileInputFiles',{nodeId:node.nodeId,files:[input]});
  await wait("!document.querySelector('.bo1-studio3d-primary').disabled");await evaluate("document.querySelector('.bo1-studio3d-primary').click();document.querySelector('.bo1-studio3d-primary').click()");
  await wait("!!document.querySelector('.bo1-studio3d-loaded')");assert.equal(generations,1);assert.equal(models,1);
  for(const label of ['Face','Dos','Gauche','Droite','Réinitialiser','Rotation auto'])await click(label);
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-download').href.endsWith('/11111111-1111-4111-8111-111111111111.glb?download=true')"),true);
  const desktop=await screenshot('studio_desktop_fixture');
  ready=false;await evaluate("window.dispatchEvent(new Event('focus'))");await wait("!!document.querySelector('.bo1-studio3d-setup')");
  assert.equal(await evaluate("document.querySelector('.bo1-studio3d-primary').disabled"),true);
  ready=true;await click('Revérifier le serveur');await wait("!document.querySelector('.bo1-studio3d-primary').disabled");
  await click('My Fashion Rooms');await click('3D Fashion Studio');await wait("!!document.querySelector('.bo1-studio3d-loaded')");assert.equal(generations,1);
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);await evaluate("document.querySelector('.bo1-studio3d-showroom').scrollIntoView({block:'start'})");const mobile=await screenshot('studio_mobile_fixture');
  await send('DOM.setFileInputFiles',{nodeId:node.nodeId,files:[input]});await wait("!document.querySelector('.bo1-studio3d-download') && document.querySelector('.bo1-studio3d').textContent.includes('Aucun vêtement de démonstration')");
  assert.deepEqual(errors,[]);console.log(JSON.stringify({passed:true,simulatedApi:true,mesh:'synthetic triangle test fixture only',realInference:false,generations,models,desktop,mobile}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error.message);process.exitCode=1});
