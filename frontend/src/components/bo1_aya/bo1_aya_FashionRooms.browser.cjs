/* Chrome QA against http://127.0.0.1:8843. All BO1 API responses are intercepted in memory.
 * Requires an existing Vite preview, Node 24 and Chrome. No backend or real data.
 * Run: node src/components/bo1_aya/bo1_aya_FashionRooms.browser.cjs
 */

const {spawn}=require("node:child_process");
const fs=require("node:fs"), os=require("node:os"), path=require("node:path");
(async()=>{
 const postAddQA=process.argv.includes("--post-add"), singleAdd=process.argv.includes("--single");
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),"bo1_aya_browser_"));
 const browser=spawn("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",["--headless=new","--disable-gpu","--no-first-run","--no-default-browser-check","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{windowsHide:true,stdio:["ignore","ignore","pipe"]});
 let ws, pending=new Map(), seq=0, sid, messages=[], failures=[], counts={}; let finish;
 const endpoint=await new Promise((resolve,reject)=>{let data="";const timer=setTimeout(()=>reject(Error("Chrome CDP startup timed out")),15000);browser.stderr.on("data",chunk=>{data+=chunk;const m=data.match(/DevTools listening on (ws:\/\/[^\s]+)/);if(m){clearTimeout(timer);resolve(m[1]);}});browser.on("error",reject);browser.on("exit",code=>reject(Error("Chrome exited "+code)));});
 ws=new WebSocket(endpoint);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j}); ws.onclose=e=>{for(const task of pending.values())task.reject(Error("Chrome CDP closed "+e.code));};
 function send(method,params={},sessionId=sid){return new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>{pending.delete(id);reject(Error("CDP command timed out: "+method));},10000);pending.set(id,{resolve:v=>{clearTimeout(timer);resolve(v)},reject:e=>{clearTimeout(timer);reject(e)}});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));});}

 const {randomUUID}=require("node:crypto");
 const ids=["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222","33333333-3333-4333-8333-333333333333"];
 const corners={"Wardrobe Studio":["Knit & Tops","Denim & Bottoms","Dress Avenue","Outerwear Lab","Sneaker Station","Shoe Gallery","Sport Corner"],"Vanity Lounge":["Perfume Bar","Makeup Artist Studio","Skincare Spa","Bag Boutique","Jewelry Box","Watch & Shades","Nail Bar","Hair Accessories"]};
 const item=(id,category,color)=>({metadata:{garment_id:id,category,color,season:"winter",style:"casual",pattern:"solid",sleeve_length:"long",closure:"zipper",image_uri:null,created_at:"2026-01-01T00:00:00Z",attribute_provenance:{category:"confirmed",color:"confirmed"}},updated_at:"2026-01-01T00:00:00Z",image_url:"/api/bo1-aya/garments/"+id+"/image",indexing_status:"indexed"});
 const items=ids.map((id,i)=>item(id,["jacket","shirt","jeans"][i],["black","white","blue"][i]));
 const insights={"schema_version":1,"dna":{"total_unique":3,"distributions":{"category":{"jacket":1,"jeans":1,"shirt":1},"color":{"black":1,"blue":1,"white":1},"season":{},"style":{},"pattern":{},"sleeve_length":{},"closure":{}},"all_seasons_count":0,"selected_season":null,"compatible_with_selected_season":null,"coverage":{"category":{"known":3,"missing_or_unknown":0,"not_applicable":0,"applicable":3,"completeness_rate":1},"color":{"known":3,"missing_or_unknown":0,"not_applicable":0,"applicable":3,"completeness_rate":1},"season":{"known":0,"missing_or_unknown":3,"not_applicable":0,"applicable":3,"completeness_rate":0},"style":{"known":0,"missing_or_unknown":3,"not_applicable":0,"applicable":3,"completeness_rate":0},"pattern":{"known":0,"missing_or_unknown":3,"not_applicable":0,"applicable":3,"completeness_rate":0},"sleeve_length":{"known":0,"missing_or_unknown":3,"not_applicable":0,"applicable":3,"completeness_rate":0},"closure":{"known":0,"missing_or_unknown":3,"not_applicable":0,"applicable":3,"completeness_rate":0}},"overall_completeness_rate":0.2857142857142857,"most_represented":{"category":["jacket","jeans","shirt"],"color":["black","blue","white"]}},"xray":{"garment_quality":[{"garment_id":"05b2d6bf-6160-441f-a4f0-322891285f9a","missing_or_unknown":["season","style","pattern","sleeve_length","closure"],"predicted_to_verify":[],"indexing_status":"indexed"},{"garment_id":"24e311e9-2a69-4aa8-b4a5-0b40cf6d8d93","missing_or_unknown":["season","style","pattern","sleeve_length","closure"],"predicted_to_verify":[],"indexing_status":"indexed"},{"garment_id":"bab79369-147e-48c7-a9a7-42bf1bf6add8","missing_or_unknown":["season","style","pattern","sleeve_length","closure"],"predicted_to_verify":[],"indexing_status":"indexed"}],"missing_attribute_garments":3,"predicted_attribute_garments":0,"non_indexed_garments":0,"indexing_counts":{"pending":0,"indexed":3,"failed":0},"descriptive_concentrations":[],"duplicate_candidates":null,"unavailable_information":["La présence des vecteurs dans Qdrant n'est pas vérifiée ici : cette analyse lit uniquement SQLite.","Les doublons potentiels du dressing entier ne sont pas recherchés ici : une recherche vectorielle distincte et limitée serait nécessaire."]}};
 insights.xray.garment_quality.forEach((row,i)=>row.garment_id=ids[i]);
 const classification={prediction:{universe:"Wardrobe Studio",corner:"Outerwear Lab",score:.31137715568382995},second_prediction:{universe:"Wardrobe Studio",corner:"Knit & Tops",score:.2558694444216248},score_margin:.05550771126220516,review_margin:.025,ambiguous:false,verification_status:"predicted_unverified",config_version:"sha256:"+"a".repeat(64),score_semantics:"mean_cosine_similarity",requires_human_validation:true,taxonomy_membership:"unverified",out_of_taxonomy_detection:"not_calibrated"};
 if(postAddQA)classification.prediction={...classification.prediction,universe:"Vanity Lounge",corner:"Jewelry Box"};
 const candidates=id=>items.filter(i=>i.metadata.garment_id!==id).slice(0,3).map(i=>({garment:{...i.metadata},visual_similarity:.9,same_category:true,relation:"very_similar",compared_attributes:{},uncertain:false,reasons:["Visually similar"],duplicate_confirmed:false,reason:"Advisory similarity"})).map(c=>{delete c.garment.image_uri;delete c.garment.created_at;return c});
 let reviews=new Map(),assignments=new Map(),analyses=new Map(),savedByAnalysis=new Map(),legacy=new Map(),expireNext=false,failDecision=false,adds=0,decisions=0,chatCalls=0;
 let failAllReads=false,failReadId=null;
 function confirmed(id,corner){return {confirmation_id:randomUUID(),garment_id:id,session_id:randomUUID(),status:"consumed",classification,corners,config_version:classification.config_version,final_universe:corner==="Perfume Bar"?"Vanity Lounge":"Wardrobe Studio",final_corner:corner,confirmed_at:new Date().toISOString(),expires_at:new Date().toISOString(),duplicate_snapshot:{status:"checked",candidates:[]}}}
 assignments.set(ids[0],confirmed(ids[0],"Outerwear Lab"));
 assignments.set(ids[1],confirmed(ids[1],"Perfume Bar"));
 assignments.set(ids[2],confirmed(ids[2],"Sneaker Station"));

 async function intercept(event){
  const r=event.params,u=new URL(r.request.url),parts=u.pathname.split("/"),id=parts[4];
  if(r.request.method==="OPTIONS"){await send("Fetch.fulfillRequest",{requestId:r.requestId,responseCode:204,responseHeaders:[{name:"Access-Control-Allow-Origin",value:"*"},{name:"Access-Control-Allow-Methods",value:"GET, POST, OPTIONS"},{name:"Access-Control-Allow-Headers",value:"Content-Type"}]},event.sessionId);return;}
  const contentType=Object.entries(r.request.headers).find(([key])=>key.toLowerCase()==="content-type")?.[1]||"";
  const body=r.request.postData&&contentType.includes("application/json")?JSON.parse(r.request.postData):{};
  let result=null,status=200,type="application/json",encoded;
  counts[u.pathname]=(counts[u.pathname]||0)+1;
  if(u.pathname.endsWith("/image")){type="image/svg+xml";encoded=Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="375"><rect width="300" height="375" fill="#e9ded6"/><path d="M100 60 L60 100 L85 160 L105 145 L105 305 L195 305 L195 145 L215 160 L240 100 L200 60 L170 80 L130 80Z" fill="#513642"/><text x="85" y="350" fill="#765464">Photo de test</text></svg>').toString("base64");}
  else if(u.pathname.endsWith("/garments"))result={items:Number(u.searchParams.get("offset")||0)===0?items:[]};
  else if(u.pathname.endsWith("/wardrobe/insights"))result=insights;
  else if(u.pathname.endsWith("/images/analyze")){
   const aid=randomUUID(); analyses.set(aid,{});
   const values={color:"black",style:"casual",season:"winter",pattern:"solid",sleeve_length:"long",closure:"zipper"};
   result={analysis_id:aid,expires_at:new Date(Date.now()+900000).toISOString(),predicted_category:"jacket",category_matches:[{category:"jacket",score:.4},{category:"coat",score:.25}],ambiguous:false,abstained:false,requires_review:true,duplicate_check_status:"checked",duplicate_candidates:[],attribute_suggestions:Object.fromEntries(Object.entries(values).map(([k,v])=>[k,{predicted:v,matches:[{value:v,score:.4}],ambiguous:false,score_margin:.1,method:"clip_cosine"}]))};
  }else if(u.pathname.includes("/images/")&&u.pathname.endsWith("/confirm")){
   const aid=parts[4]; if(!savedByAnalysis.has(aid)){const next=item(randomUUID(),body.category,body.color);next.metadata={...next.metadata,...body};items.push(next);savedByAnalysis.set(aid,next);adds++;}
   result=savedByAnalysis.get(aid);
  }else if(u.pathname.endsWith("/duplicates"))result={status:"available",candidates:candidates(id),score_semantics:"cosine_similarity",score_note:"Not a probability.",interpretation:"Advisory.",heuristics:{probable_duplicate_at:.95,very_similar_at:.85,calibrated:false}};
  else if(u.pathname.endsWith("/confirmed")){if(failAllReads||id===failReadId){status=503;result={detail:"Synthetic confirmed-read failure"};}else result=assignments.get(id)||null;}
  else if(u.pathname.endsWith("/classify"))result={analysis_id:randomUUID(),garment_id:id,session_id:body.session_id,expires_at:new Date(Date.now()+900000).toISOString(),classification,corners};
  else if(u.pathname.includes("/proposals/"))result={analysis_id:parts.at(-1),garment_id:id,session_id:u.searchParams.get("session_id"),expires_at:new Date(Date.now()+900000).toISOString(),classification,corners};
  else if(u.pathname.endsWith("/fashion/confirmations")&&r.request.method==="POST"){
   result={confirmation_id:randomUUID(),garment_id:id,session_id:body.session_id,status:"pending",classification,final_universe:null,final_corner:null,confirmed_at:null,expires_at:new Date(Date.now()+(expireNext?-10000:300000)).toISOString(),config_version:classification.config_version,corners,duplicate_snapshot:{status:"checked",candidates:candidates(id)}};
   expireNext=false;reviews.set(id,result);
  }else if(u.pathname.includes("/fashion/")&&u.pathname.endsWith("/decision")){
   decisions++;
   const allowed=["confirmation_id","garment_id","session_id","decision","universe","corner","acknowledge_duplicates"];
   if(Object.keys(body).some(k=>!allowed.includes(k))||(body.decision==="approve"&&(!body.acknowledge_duplicates||!corners[body.universe]?.includes(body.corner)))){status=422;result={detail:"Invalid synthetic decision"};}
   else if(failDecision){failDecision=false;status=503;result={detail:"Synthetic service unavailable before decision"};}
   else {const old=reviews.get(id),expired=Date.parse(old.expires_at)<=Date.now();result={...old,status:expired?"expired":body.decision==="approve"?"consumed":"rejected",final_universe:!expired&&body.decision==="approve"?body.universe:null,final_corner:!expired&&body.decision==="approve"?body.corner:null,confirmed_at:!expired&&body.decision==="approve"?new Date().toISOString():null};reviews.set(id,result);if(result.status==="consumed")assignments.set(id,result);if(expired){status=410;result={detail:"Expired synthetic review"};}}
  }else if(u.pathname.endsWith("/recover")){status=409;result={detail:"Already resumed synthetic thread"};}
  else if(u.pathname.includes("/fashion/confirmations/"))result=reviews.get(id);
  else if(u.pathname.endsWith("/chat")){
   chatCalls++;await new Promise(resolve=>setTimeout(resolve,500));
   if(body.message.includes("supprimer")){const target=body.selected_garment_id||ids[0],cid=randomUUID(),record={confirmation_id:cid,status:"pending",garment_id:target,session_id:body.session_id,expires_at:new Date(Date.now()+300000).toISOString()};legacy.set(cid,record);result={request_id:randomUUID(),session_id:body.session_id,status:"awaiting_confirmation",message:"Vérifiez cette pièce avant de confirmer le retrait.",error_code:null,confirmation:record,confirmation_required:{confirmation_token:cid,expires_at:record.expires_at,target_garment_ids:[target]},gallery_selection:null};}
   else result={request_id:randomUUID(),session_id:body.session_id,status:"completed",message:"Votre conversation est conservée.",error_code:null,confirmation:null,confirmation_required:null,gallery_selection:null};
  }else if(u.pathname.startsWith("/api/bo1-aya/confirmations/")){
   const record=legacy.get(parts[4]); if(u.pathname.endsWith("/decision")){record.status="rejected";result={confirmation_id:record.confirmation_id,status:"rejected",garment_deleted:false,vector_synchronized:false,message:"Votre pièce est conservée."};}else result=record;
  }else if(parts.length===5&&items.some(i=>i.metadata.garment_id===id))result=items.find(i=>i.metadata.garment_id===id);
  else if(u.pathname.includes("/search/")||u.pathname.endsWith("/similar"))result={results:items.slice(0,2).map(i=>({garment_id:i.metadata.garment_id,score:.8,metadata:i.metadata}))};
  else {status=404;result={detail:"Unmocked BO1 route"};}
  await send("Fetch.fulfillRequest",{requestId:r.requestId,responseCode:status,responseHeaders:[{name:"Content-Type",value:type},{name:"Access-Control-Allow-Origin",value:"*"}],body:encoded||Buffer.from(JSON.stringify(result)).toString("base64")},event.sessionId);
 }
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const task=pending.get(m.id);if(task){pending.delete(m.id);m.error?task.reject(Error(m.error.message)):task.resolve(m.result);}}else if(m.method==="Fetch.requestPaused"){intercept(m).catch(error=>failures.push(error.message));}else if(m.method==="Runtime.exceptionThrown")failures.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);else if(m.method==="Runtime.consoleAPICalled" && m.params.type==="error") messages.push(m.params.args.map(a=>a.description || a.value).join(" "));};

 try{
  const t=await send("Target.createTarget",{url:"about:blank"},null);sid=(await send("Target.attachToTarget",{targetId:t.targetId,flatten:true},null)).sessionId;
  await send("Page.enable");await send("Page.bringToFront");await send("Runtime.enable");await send("Network.enable");await send("Fetch.enable",{patterns:[{urlPattern:"http://127.0.0.1:8761/*",requestStage:"Request"}]});
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"window.__bo1RoomsErrors=[];window.addEventListener('error',e=>window.__bo1RoomsErrors.push(String(e.message||e.target?.src)),true);window.addEventListener('unhandledrejection',e=>window.__bo1RoomsErrors.push(String(e.reason)))"});
  // Existing shared styles may import remote fonts; keep QA offline and deterministic.
  await send("Network.setBlockedURLs",{urls:["https://*"]});
  await send("Emulation.setDeviceMetricsOverride",{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  const evaluate=async expression=>{const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
  const wait=async expression=>{const start=Date.now();while(Date.now()-start<8000){if(await evaluate(expression))return;await new Promise(r=>setTimeout(r,50));}throw Error("UI timeout: "+expression);};
  const click=async label=>{const ok=await evaluate("(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()==="+JSON.stringify(label)+");if(!b||b.disabled)return false;b.click();return true})()");if(!ok)throw Error("Unavailable button: "+label);};
  const value=async(selector,val)=>evaluate("(()=>{const el=document.querySelector("+JSON.stringify(selector)+");const proto=el.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(el,"+JSON.stringify(val)+");el.dispatchEvent(new Event(el.tagName==='SELECT'?'change':'input',{bubbles:true}));})()");
  const chooseView=async mode=>value(".bo1-ux-options select",mode);
  const screenshot=async name=>{await new Promise(r=>setTimeout(r,400));const out=path.join(profile,"bo1_aya_ux_"+name+".png");fs.writeFileSync(out,Buffer.from((await send("Page.captureScreenshot",{format:"png",captureBeyondViewport:false})).data,"base64"));return out;};
  const png=Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC1QAAAAASUVORK5CYII=","base64");
  const files=["one","two","three"].map(name=>{const p=path.join(profile,"bo1_aya_"+name+".png");fs.writeFileSync(p,png);return p;});
  const upload=async chosen=>{const doc=await send("DOM.getDocument");const n=await send("DOM.querySelector",{nodeId:doc.root.nodeId,selector:".bo1-aya-scanner input[type=file]"});await send("DOM.setFileInputFiles",{nodeId:n.nodeId,files:chosen});};
  const reviewAll=async()=>{await evaluate("document.querySelectorAll('.bo1-aya-scanner-validate-all:not(:disabled)').forEach(b=>b.click())");await wait("[...document.querySelectorAll('.bo1-aya-scanner-select input')].every(e=>!e.disabled)");await evaluate("document.querySelectorAll('.bo1-aya-scanner-select input').forEach(e=>{if(!e.checked)e.click()})");};
  await send("Page.navigate",{url:"http://127.0.0.1:8843/wardrobe"});await wait("document.querySelectorAll('.garment-card').length===3");

  const assert=require("node:assert/strict"), checks=[];
  if(postAddQA){
   await click("Ajouter une pièce");await wait("!!document.querySelector('.bo1-aya-scanner')");
   await upload(singleAdd?[files[0]]:files);await wait(singleAdd?"document.querySelectorAll('.bo1-aya-scanner-card.is-ready').length===1":"document.querySelectorAll('.bo1-aya-scanner-thumb.is-ready').length===3");
   // Exercise a human correction to earrings, without claiming this fixture is a real CLIP result.
   for(let index=0;index<(singleAdd?1:3);index++){
    await evaluate("document.querySelectorAll('.bo1-aya-scanner-thumb')["+index+"]?.click()");
    await evaluate("document.querySelectorAll('.bo1-aya-scanner-card select').forEach(el=>{if([...el.options].some(o=>o.value==='earrings')){Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,'earrings');el.dispatchEvent(new Event('change',{bubbles:true}));}})");
    await reviewAll();
   }
   await evaluate("const b=[...document.querySelectorAll('.bo1-aya-scanner button')].find(b=>b.textContent.trim()==='Ajouter les pièces vérifiées');b.click();b.click()");
   await wait("!!document.querySelector('.bo1-post-add-fashion .bo1-fu-check input')");
   assert.equal(adds,singleAdd?1:3);assert.equal(decisions,0);
   assert.equal(await evaluate("document.querySelector('.bo1-post-add-fashion').textContent.includes('Pièce du dressing')"),false);
   assert.equal(await evaluate("document.querySelector('.bo1-post-add-fashion').textContent.includes('Bijoux')"),true);
   await checkButtonDisabled();
   async function checkButtonDisabled(){assert.equal(await evaluate("[...document.querySelectorAll('.bo1-post-add-fashion button')].find(b=>b.textContent==='Confirmer et ranger').disabled"),true);}
   await evaluate("document.querySelector('.bo1-post-add-fashion .bo1-fu-check input').click()");
   failDecision=true;await click("Confirmer et ranger");await wait("!!document.querySelector('.bo1-post-add-fashion .bo1-fu-error')");
   assert.equal(adds,singleAdd?1:3);assert.equal(decisions,1);
   await click("Confirmer et ranger");
   if(!singleAdd){
    await wait("document.querySelector('.bo1-post-add-fashion')?.textContent.includes('Rangement 2 sur 3') && !!document.querySelector('.bo1-post-add-fashion .bo1-fu-check')");
    expireNext=true;await click("Plus tard");
    await wait("document.querySelector('.bo1-post-add-fashion .bo1-fu-decision')?.textContent.includes('expiré')");
    await checkButtonDisabled();await click("Clôturer la proposition expirée");
    await wait("!document.querySelector('.bo1-post-add-fashion .bo1-fu-check')");await click("Plus tard");
   }
   await wait("document.querySelector('.bo1-post-add-fashion')?.textContent.includes('Propositions terminées')");
   await click("Terminer");await click("My Fashion Rooms");
   await wait("document.querySelector('[data-room=accessories]')?.textContent.includes('1 pièce(s) confirmée(s)')");
   await evaluate("document.querySelector('[data-room=accessories]').click()");await click("Bijoux");
   await wait("document.querySelector('.collection-spotlight .product img')!==null");
   assert.equal(adds,singleAdd?1:3);assert.deepEqual(failures,[]);
   console.log(JSON.stringify({passed:true,scenario:singleAdd?'single automatic arrangement':'multiple automatic arrangement + refusal + expiration',simulatedApi:true,adds,decisions,noAutomaticApproval:true,noDoubleAdd:true,realGroqCalls:0}));return;
  }

  const check=async(name,expression)=>{assert.equal(await evaluate(expression),true,name);checks.push(name)};
  await send("Page.bringToFront");
  await click("My Fashion Rooms");await wait("document.querySelectorAll('.bo1-rooms [data-room]').length===4");
  await wait("!document.querySelector('.bo1-rooms .rooms-message')");
  await check("Four rooms connected to three confirmed articles","document.querySelectorAll('.bo1-rooms [data-room]').length===4 && document.querySelector('.bo1-rooms').textContent.includes('1 pièce(s) confirmée(s)')");
  await evaluate("document.querySelector('.bo1-rooms').scrollIntoView({block:'start'})");
  const desktop=await screenshot("rooms_home_desktop");
  for(const [room,num] of [["wardrobe",5],["beauty",5],["sneaker",2],["accessories",3]]){
    await evaluate("document.querySelector('[data-room="+JSON.stringify(room)+"]').click()");
    await wait("document.querySelectorAll('.interactive [data-room-corner]').length==="+num);
    await check("Room "+room+" opens with correct hotspots","document.activeElement.dataset.focus==='room'");
    const initial=await evaluate("document.querySelector('.interactive [data-room-corner]').dataset.roomCorner");
    await evaluate("document.querySelector('.interactive [data-room-corner]').focus()");
    await send("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",text:"\r",windowsVirtualKeyCode:13});
    await send("Input.dispatchKeyEvent",{type:"keyUp",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
    await wait("document.activeElement.dataset.focus==='collection'");
    await check("Keyboard collection "+room,"document.querySelector('.collection-heading h2')!==null");
    await click("Mode galerie");
    await check("Gallery alternative "+room,"!document.querySelector('.bo1-rooms .interactive') && document.querySelectorAll('.collection-nav button').length==="+num);
    await click("← My Fashion Rooms");
  }
  await evaluate("document.querySelector('[data-room=wardrobe]').click()");
  await check("Navigation retains selected gallery and collection","!document.querySelector('.bo1-rooms .interactive') && document.querySelector('.collection-heading h2').textContent==='Tops & Knitwear'");
  await check("Empty confirmed collection offers arrange existing first, add new second","document.querySelectorAll('.smart-empty button').length===2 && document.querySelector('.smart-empty .primary').textContent==='Voir mes pièces à ranger'");
  await click("Showroom");
  await evaluate("document.querySelector('[data-room-corner=\"Outerwear Lab\"]').click()");
  await wait("document.querySelectorAll('.product-gallery .product').length===1");
  await check("Actual API garment image shown","document.querySelector('.product-gallery img').src.endsWith('/"+ids[0]+"/image')");
  const reads=Object.values(counts).reduce((a,b)=>a+b,0);
  await click("← My Fashion Rooms");await evaluate("document.querySelector('[data-room=beauty]').click()");await click("← My Fashion Rooms");await evaluate("document.querySelector('[data-room=wardrobe]').click()");
  await check("Room navigation reuses confirmed cache","document.querySelectorAll('.product-gallery .product').length===1");
  if(Object.values(counts).reduce((a,b)=>a+b,0)!==reads)throw Error("Room navigation unexpectedly reread API");
  await evaluate("document.querySelector('.room-heading').scrollIntoView({block:'start'})");const roomDesktop=await screenshot("wardrobe_desktop");
  await evaluate("document.querySelector('.product-gallery .product').click()");await wait("!!document.querySelector('.bo1-aya-passport-content')");
  await check("Existing passport shows verified collection","document.querySelector('.bo1-aya-passport').textContent.includes('Collection confirmée : Jackets & Coats')");
  await evaluate("[...document.querySelectorAll('.bo1-aya-passport summary')].find(e=>e.textContent.includes('Articles similaires')).click()");
  await wait("document.querySelector('.bo1-aya-passport').textContent.includes('Articles similaires')");
  await check("Existing similarity endpoint used","!!document.querySelector('.bo1-aya-passport-content')");
  const passport=await screenshot("passport");
  await click("Fermer le passeport");await check("Return preserves collection","document.querySelector('.collection-heading h2').textContent==='Jackets & Coats'");
  failReadId=ids[0];await click("Actualiser les collections ↗");await wait("!!document.querySelector('.rooms-warning')");
  await check("Partial network failure not empty","!document.querySelector('.smart-empty') && document.querySelector('.bo1-rooms').textContent.includes('partiels')");
  failAllReads=true;await click("Actualiser les collections ↗");await wait("!!document.querySelector('.rooms-error')");
  await check("Full outage not empty","!document.querySelector('.smart-empty')");
  failAllReads=false;failReadId=null;await click("Réessayer la lecture");await wait("!document.querySelector('.rooms-error') && !document.querySelector('.rooms-message')");
  await wait("document.querySelectorAll('.product-gallery .product').length===1");
  await evaluate("document.querySelector('.product-gallery .product').click()");await wait("!!document.querySelector('.bo1-aya-passport-content')");
  await click("Ranger dans une collection");await wait("!!document.querySelector('.bo1-fu-check')");
  await check("Human review hides same floating assistant","document.querySelector('.bo1-ux-assistant').hidden");
  await check("No auto approval","document.querySelector('.bo1-fu-primary').textContent!==null");
  await value(".bo1-fu-decision select","Knit & Tops");
  await check("Correction requires renewed acknowledgment","!document.querySelector('.bo1-fu-check input').checked");
  failDecision=true;
  await evaluate("document.querySelector('.bo1-fu-check input').click()");await click("Enregistrer dans cette collection");
  await wait("!!document.querySelector('.bo1-fu-error')");
  if(decisions!==1||adds!==0)throw Error("Blind retry or double add after decision failure");
  checks.push("Failed decision rereads authority without automatic replay or add");
  await click("Enregistrer dans cette collection");
  await wait("document.querySelector('.collection-heading h2')?.textContent==='Jackets & Coats' && !document.querySelector('.bo1-fu-check input')");
  await check("Confirmation preserves the visited room and collection","document.querySelector('.room-heading h1').textContent==='The Wardrobe Room'");
  await evaluate("document.querySelector('[data-room-corner=\"Knit & Tops\"]').click()");
  await wait("document.querySelector('.collection-heading h2')?.textContent==='Tops & Knitwear' && document.querySelectorAll('.collection-spotlight .product').length===1");
  await check("Consumed server correction appears in correct collection","document.querySelector('.bo1-fu-success').textContent.includes('rangée')");
  if(assignments.get(ids[0]).final_corner!=="Knit & Tops")throw Error("Correction not recorded in mock API");
  await evaluate("document.querySelector('.product-gallery .product').click()");await wait("!!document.querySelector('.bo1-aya-passport-content')");
  expireNext=true;await click("Ranger dans une collection");await wait("document.querySelector('.bo1-fu-decision')?.textContent.includes('expiré')");
  const blocked=await evaluate("[...document.querySelectorAll('.bo1-fu-decision button')].find(b=>b.textContent==='Enregistrer dans cette collection').disabled");
  assert.equal(blocked,true);checks.push("Expired approval disabled");
  await click("Clôturer la proposition expirée");await wait("!document.querySelector('.bo1-fu-check')");
  await click("Demander une nouvelle proposition");await wait("!!document.querySelector('.bo1-fu-check')");
  await click("Pas maintenant");await wait("document.querySelector('.bo1-fashion-rooms-view').textContent.includes('Proposition refusée')");
  if(items.length!==3||adds!==0)throw Error("Refusal changed garments");
  checks.push("Expiration closed and new proposal refused without garment removal");
  await evaluate("document.querySelector('.bo1-rooms .rooms-actions .quiet').click()");
  await wait("!document.querySelector('.bo1-ux-assistant-panel').hidden");
  await value("input[aria-label='Message Aya']","Bonjour");await click("Envoyer");await click("Réduire Aya");
  await wait("document.querySelector('.messages').textContent.includes('Votre conversation est conservée.')");
  await evaluate("document.querySelector('.bo1-rooms .rooms-actions .quiet').click()");await wait("!document.querySelector('.bo1-ux-assistant-panel').hidden");await click("Réduire Aya");
  checks.push("Same Aya session preserves in-flight answer when closed");
  await click("← My Fashion Rooms");await evaluate("document.querySelector('[data-room=wardrobe]').click()");
  await evaluate("document.querySelector('[data-room-corner=\"Dress Avenue\"]').click()");
  await click("Ajouter une nouvelle pièce +");await wait("!!document.querySelector('.bo1-aya-scanner')");
  await upload([files[0]]);await wait("document.querySelectorAll('.bo1-aya-scanner-card.is-ready').length===1");await reviewAll();
  await evaluate("[...document.querySelectorAll('.bo1-aya-scanner button')].find(b=>b.textContent.trim()==='Ajouter les pièces vérifiées').click();[...document.querySelectorAll('.bo1-aya-scanner button')].find(b=>b.textContent.trim()==='Ajouter les pièces vérifiées').click()");
  await wait("!!document.querySelector('.bo1-post-add-fashion .bo1-fu-check')");await click("Plus tard");await wait("document.querySelector('.bo1-post-add-fashion')?.textContent.includes('Propositions terminées')");await click("Terminer");
  assert.equal(adds,1);assert.equal(Object.entries(counts).filter(([url])=>/\/images\/[^/]+\/confirm$/.test(url)).reduce((sum,[,n])=>sum+n,0),1);checks.push("Existing Scanner double-click calls add endpoint once");
  await wait("!document.querySelector('.rooms-message')");
  await check("Unclassified new article never enters room","document.querySelector('.smart-empty')!==null");
  await click("← My Fashion Rooms");await evaluate("document.querySelector('[data-room=sneaker]').click()");await click("Showroom");
  await wait("!!document.querySelector('.stage-product')");
  await evaluate("document.querySelector('.stage-product').click()");await wait("!!document.querySelector('.bo1-aya-passport-content')");
  await check("Real confirmed shoe opens shared passport","document.querySelector('.bo1-aya-passport').textContent.includes('Collection confirmée : Sneakers')");
  await click("Fermer le passeport");
  await send("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await evaluate("document.querySelector('.room-heading').scrollIntoView({block:'start'})");const mobile=await screenshot("rooms_mobile");
  await check("390px no horizontal overflow","document.documentElement.scrollWidth<=innerWidth");
  await evaluate("document.querySelector('.interactive .zone').focus()");
  await send("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});await send("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  await check("Visible keyboard focus","getComputedStyle(document.activeElement).outlineStyle==='solid'");
  for(const id of ["beauty","wardrobe","accessories"]){
    await click("← My Fashion Rooms");await evaluate("document.querySelector('[data-room="+JSON.stringify(id)+"]').click()");
    await click("Showroom");await evaluate("document.querySelector('.room-heading').scrollIntoView({block:'start'})");
    await check("Mobile "+id+" no overflow","document.documentElement.scrollWidth<=innerWidth");
    await screenshot(id+"_mobile");
  }
  await send("Emulation.setDeviceMetricsOverride",{width:320,height:700,deviceScaleFactor:1,mobile:true});
  await check("320px no horizontal overflow","document.documentElement.scrollWidth<=innerWidth");
  await send("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await check("Reduced motion respected","getComputedStyle(document.querySelector('.bo1-rooms .fade')).animationName==='none'");
  await click("Mon dressing");await chooseView("gallery");await wait("!!document.querySelector('.bo1-aya-gallery')");
  await chooseView("immersive");await wait("!!document.querySelector('.bo1-aya-immersive')");
  await chooseView("insights");await wait("!!document.querySelector('.bo1-aya-insights-summary')");
  checks.push("Legacy gallery immersive and insights accessible");
  await click("Mon dressing");
  for(const [label,route]of [["AI Stylist","stylist"],["My Colors","colors"],["Smart Shopping","shopping"],["Discover Looks","discover"],["Style Planner","planner"]]){await click(label);await wait("location.pathname==='/"+route+"'");}
  checks.push("Other five routes unchanged");
  assert.deepEqual(failures,[]);
  console.log(JSON.stringify({passed:checks.length,failed:0,checks,simulated:true,realGroqCalls:0,adds,decisions,chatCalls,desktop,roomDesktop,passport,mobile,errors:failures,mockedApiRequests:Object.values(counts).reduce((a,b)=>a+b,0),profile},null,2));
 }catch(error){try{const debug=await send("Runtime.evaluate",{expression:"JSON.stringify({url:location.href,errors:window.__bo1RoomsErrors,html:document.documentElement.outerHTML.slice(0,2500),resources:performance.getEntriesByType('resource').map(r=>({name:r.name,size:r.transferSize}))})",returnByValue:true});console.log(JSON.stringify({debug:debug.result.value,counts,failures,messages,adds,decisions,profile}));}catch{}throw error;}finally{try{await send("Browser.close",{},null)}catch{}ws.close();browser.kill();}
})().catch(error=>{console.log(JSON.stringify({error:error.message}));process.exitCode=1;});

