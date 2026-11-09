/* Real experimental GLBs, local lab only. Never calls wardrobe/Groq APIs. */
const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const run=path.resolve(process.argv[2]);assert(fs.existsSync(path.join(run,'bo1_aya_results.json')));
 const profile=path.join(run,'bo1_aya_chrome_profile');
 const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',['--headless=new','--no-first-run','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:['ignore','ignore','pipe']});
 const endpoint=await new Promise((resolve,reject)=>{let out='';const timer=setTimeout(()=>reject(Error('Chrome timeout')),15000);chrome.on('error',reject);chrome.stderr.on('data',chunk=>{out+=chunk;const m=out.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}})});
 const ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let sid,seq=0;const pending=new Map(),errors=[];
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>reject(Error(method+' timeout')),20000);pending.set(id,{resolve:r=>{clearTimeout(timer);resolve(r)},reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)};
 try{
  const target=await send('Target.createTarget',{url:'about:blank'},null);sid=(await send('Target.attachToTarget',{targetId:target.targetId,flatten:true},null)).sessionId;
  await send('Page.enable');await send('Runtime.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['https://*','http://127.0.0.1:8761/*']});
  await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1080,deviceScaleFactor:1,mobile:false});
  async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
  await send('Page.navigate',{url:'http://127.0.0.1:8845/src/components/bo1_aya/bo1_aya_3DQualityLab.html'});
  const start=Date.now();while(!(await evaluate("document.querySelector('select')?.options.length>=24 && document.querySelectorAll('canvas').length===2"))){if(Date.now()-start>20000)throw Error('Lab load timeout');await new Promise(r=>setTimeout(r,100))}
  const records=JSON.parse(fs.readFileSync(path.join(run,'bo1_aya_results.json'),'utf8')).records;
  for(const [i,record] of records.entries()){
   await evaluate(`(()=>{const s=document.querySelector('select');s.value=${i};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
   await new Promise(r=>setTimeout(r,1100));
   const capture=await send('Page.captureScreenshot',{format:'png'});
   fs.writeFileSync(path.join(run,'bo1_aya_view_'+record.variant+'.png'),Buffer.from(capture.data,'base64'));
  }
  let extra=0;
  for(const image of ['shirt','jacket','cardigan']){
   const i=records.findIndex(r=>r.variant===image+'_baseline_85_r128');
   await evaluate(`(()=>{const s=document.querySelector('select');s.value=${i};s.dispatchEvent(new Event('change',{bubbles:true}));document.querySelector('#bo1-neutral-studio').click()})()`);
   await new Promise(r=>setTimeout(r,1200));
   fs.writeFileSync(path.join(run,'bo1_aya_neutral_'+image+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));extra++;
   await evaluate("document.querySelector('#bo1-neutral-studio').click()");
   for(const view of ['front','back','left']){
    await evaluate(`([...document.querySelectorAll('button')].find(b=>b.textContent===${JSON.stringify(view)})).click()`);await new Promise(r=>setTimeout(r,900));
    fs.writeFileSync(path.join(run,'bo1_aya_angle_'+image+'_'+view+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));extra++;
   }
   await evaluate("([...document.querySelectorAll('button')].find(b=>b.textContent==='right')).click()");
  }
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({realMeshes:true,networkInference:false,variants:records.length,browserExceptions:errors,screenshots:records.length+extra}));
 }finally{try{await send('Browser.close',{},null)}catch{}ws.close();chrome.kill();}
})().catch(error=>{console.error(error);process.exitCode=1});
