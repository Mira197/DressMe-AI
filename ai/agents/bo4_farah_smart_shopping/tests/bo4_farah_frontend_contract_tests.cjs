// Offline frontend service tests; all fetches mocked, no Groq or external traffic.
const fs = require('node:fs'); const path = require('node:path'); const vm = require('node:vm'); const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../../../..');
const ts = require(path.join(root, 'frontend/node_modules/typescript'));
let source = fs.readFileSync(path.join(root, 'frontend/src/services/bo4_farah_shopping_api.ts'), 'utf8');
source = source.replace(/^const env = .*$/m, 'const env = { VITE_BO4_FARAH_API_URL: "http://127.0.0.1:8764" }');
const javascript = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const calls = []; let reply;
const exportsObject = {};
vm.runInNewContext(javascript, { exports: exportsObject, module: { exports: exportsObject },
  window: { setTimeout, clearTimeout }, AbortController, DOMException, TypeError,
  fetch: async (url, init) => { calls.push({ url, init }); return Array.isArray(reply)?reply.shift():reply; } });
const api = exportsObject;
const request = { candidate: { image_id: 'a'.repeat(32), category: 'outerwear' }, wardrobe: null, outfit_context: null,
  price: '110', budget: '180', currency: 'TND', provider: 'local', cloud_consent: false };
const result = { mode: 'local_tools_no_llm', decision: { recommendation: 'insufficient_information' },
  explanation: 'Synthetic response fixture', budget: { status: 'affordable' }, redundancy: { status: 'wardrobe_unavailable', matches: [] },
  compatibility: { status: 'not_evaluated', score: null, exploratory_context_similarity: null }, rag: { status: 'unavailable' }, tool_calls: [], errors: [] };
async function main() {
  assert.match(api.apiErrorMessage('model:rate_limit_or_quota',503),/usage limit/);
  assert.match(api.apiErrorMessage('model:provider_timeout',503),/took too long/);
  assert.match(api.apiErrorMessage('model:invalid_api_key',503),/credentials/);
  const panelSource=fs.readFileSync(path.join(root,'frontend/src/components/bo4_farah_AnalysisPanel.tsx'),'utf8');
  assert.match(panelSource,/apiErrorMessage\(result.provider_warning,503\)/);
  assert.doesNotMatch(panelSource,/Online advice is unavailable\. This snapshot uses the local observations\./);

  reply = new Response(JSON.stringify(result), { status: 200 });
  await api.analyze(request);
  assert.equal(JSON.parse(calls[0].init.body).cloud_consent, false);
  assert.equal(JSON.parse(calls[0].init.body).provider, 'local');
  calls.length = 0; reply = new Response(JSON.stringify({ groq_api_enabled: false }), { status: 200 });
  await assert.rejects(api.checkGroqAvailability(), /switched off/);
  assert.equal(calls.length, 1); assert.ok(calls[0].url.endsWith('/health'));
  calls.length = 0;
  await assert.rejects(api.analyze({ ...request, provider: 'groq', cloud_consent: false }), /Enable personalised online advice/);
  assert.equal(calls.length, 0);
  reply = new Response(JSON.stringify(result), { status: 200 });
  await api.analyze({ ...request, provider: 'groq', cloud_consent: true });
  assert.equal(JSON.parse(calls[0].init.body).cloud_consent, true);
  assert.equal(JSON.parse(calls[0].init.body).provider, 'groq');
  reply = new Response(JSON.stringify({ detail: 'model:provider_timeout' }), { status: 504 });
  await assert.rejects(api.analyze(request), error => error.code === 'model:provider_timeout' && error.status === 504 && /took too long/.test(error.message));
  const syntheticJfif = { name: 'bo4_farah_synthetic.jfif', type: '', size: 4,
    slice: () => new Blob([Uint8Array.from([255,216,255,224])]) };
  api.validateFile(syntheticJfif);
  reply = new Response(JSON.stringify({ image_id: 'b'.repeat(32), image_url: '/bo4/images/synthetic' }), { status: 201 });
  await api.uploadImage(syntheticJfif);
  assert.equal(calls.at(-1).init.headers['Content-Type'], 'image/jpeg');
  assert.match(api.apiErrorMessage('validation_error', 422, [
    { field:'outfit_context',label_fr: 'tenue de référence', message_fr: 'champ non reconnu par le serveur actif' }
  ]), /Please check: Your look/);
  assert.match(api.apiErrorMessage('groq_call_not_enabled_or_consented', 403), /your consent/);
  assert.equal(request.price, '110'); assert.equal(request.budget, '180');
  const oldUpload={image_id:'old',image_url:'/bo4/images/old'};
  calls.length=0;
  reply=[new Response('',{status:404}),new Response(JSON.stringify({image_id:'renewed',image_url:'/bo4/images/renewed'}),{status:201})];
  assert.equal((await api.ensureImageUpload(syntheticJfif,oldUpload)).image_id,'renewed');
  assert.deepEqual(calls.map(c=>c.init.method||'GET'),['GET','POST']);
  calls.length=0;reply=new Response('',{status:200});
  assert.equal(await api.ensureImageUpload(syntheticJfif,oldUpload),oldUpload);
  assert.equal(calls.length,1);
  calls.length=0;reply=new Response('',{status:409});
  await assert.rejects(api.ensureImageUpload(syntheticJfif,oldUpload));
  assert.equal(calls.length,1,'Integrity errors must never be bypassed by reupload');
  calls.length=0;reply=new Response('',{status:503});
  await assert.rejects(api.ensureImageUpload(syntheticJfif,oldUpload));
  assert.equal(calls.length,1,'Provider failures must not cause upload loops');
  console.log('Frontend consent/error contract checks passed (mocked fetch only).');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
assert.equal(api.MAX_WARDROBE_ITEMS, 50);
assert.equal(api.MAX_OUTFIT_ITEMS, 12);

// Attribute presentation uses structured observations, never parses prose or
// invents a new attribute/novelty judgement. These are explicit render fixtures.
{
  const frontendRequire = require('node:module').createRequire(path.join(root,'frontend/package.json'));
  const jsxSource=fs.readFileSync(path.join(root,'frontend/src/components/bo4_farah_StyleDetails.tsx'),'utf8');
  const jsx=ts.transpileModule(jsxSource,{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020}}).outputText;
  const components={};
  const language={};
  const languageSource=fs.readFileSync(path.join(root,'frontend/src/services/bo4_farah_shopping_language.ts'),'utf8');
  vm.runInNewContext(ts.transpileModule(languageSource,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,{exports:language});
  vm.runInNewContext(jsx,{exports:components,require:name=>name.includes('bo4_farah_shopping_language')?language:frontendRequire(name)});
  const React=frontendRequire('react');
  const render=frontendRequire('react-dom/server').renderToStaticMarkup;
  const html=render(React.createElement(components.default,{attributes:[
    {attribute:'color',candidate_value:'gris',comparisons:[['owned-a','beige'],['owned-b','bleu']],status:'new_in_snapshot',source:'automatic_visual_estimate'},
    {attribute:'pattern',candidate_value:'imprimé',comparisons:[['owned-a','uni']],status:'represented',source:'user_confirmed'},
    {attribute:'length',candidate_value:null,status:'unknown'}]}));
  assert.match(html,/#a4a2a4/);assert.match(html,/bo4-pattern-print/);
  assert.match(html,/Beige/);assert.match(html,/Blue/);
  assert.match(html,/A different detail/);assert.match(html,/Already represented/);
  assert.match(html,/Details estimated from your photo/);
  assert.match(html,/title="Swatches illustrate/);
  assert.equal((html.match(/class="bo4-style-tile"/g)||[]).length,2);
  const unknown=render(React.createElement(components.default,{attributes:[{attribute:'color',candidate_value:'bleu',status:'unknown'}]}));
  assert.match(unknown,/No comparison yet/);assert.doesNotMatch(unknown,/A different detail/);
  const conflict=render(React.createElement(components.default,{attributes:[{attribute:'color',candidate_value:'bleu',status:'conflicting_confirmations'}]}));
  assert.match(conflict,/Conflicting details/);
  const merchant=render(React.createElement(components.default,{attributes:[{attribute:'color',candidate_value:'ivoire',status:'unknown',source:'product_page'}]}));
  assert.match(merchant,/Ivory/);assert.match(merchant,/Details from the product page/);
  assert.doesNotMatch(merchant,/entered by you/);
  const emptyDetails=render(React.createElement(components.default,{attributes:[]}));
  assert.doesNotMatch(emptyDetails,/entered by you/);
  assert.equal(language.fashionLabel('blazer structuré · noir'),'Tailored blazer · Black');
  assert.equal(language.fashionLabel('My wardrobe note'),'My wardrobe note');
  assert.equal(language.fashionLabel('courte'),'Short');
  assert.equal(language.fashionLabel('ivoire'),'Ivory');
  const snapshot=language.shoppingSnapshot({...result,budget:{status:'exceeded',overrun:'70',price_currency:'TND'},purchase_assessment:{idea_count:0,attributes:[],outfit_ideas:[]}});
  assert.match(snapshot.budget,/70 TND over/);assert.match(snapshot.explanation,/70 TND beyond/);
  const newType=language.shoppingSnapshot({...result,budget:{status:'affordable',amount_difference:'110',price_currency:'TND'},redundancy:{status:'no_comparable_items',matches:[]},purchase_assessment:{idea_count:3,attributes:[],outfit_ideas:[]}});
  assert.match(newType.outfits,/3 outfit ideas to explore/);
  assert.equal(newType.headline,'A fresh addition to explore.');
  assert.match(newType.opportunity,/welcome possibility/);
  assert.match(newType.opportunity,/decision is still open/);
  assert.equal(language.shoppingSnapshot({...result,budget:{status:'affordable'},redundancy:{status:'wardrobe_unavailable'}}).opportunity,null);
  assert.equal(language.shoppingSnapshot({...result,shopping_verdict:'BUY'}).headline,"That’s a yes.");
  assert.equal(language.shoppingSnapshot({...result,shopping_verdict:'SKIP'}).headline,'Let this one go.');
  assert.match(newType.explanation,/outfit suitability is not confirmed/);
  assert.match(newType.explanation,/not currently represented/);
  assert.match(newType.explanation,/110 TND/);
  assert.doesNotMatch(newType.explanation,/More wardrobe evidence/);
  const colourVariant=language.shoppingSnapshot({...result,budget:{status:'affordable',amount_difference:'180',price_currency:'TND'},redundancy:{status:'ranked',matches:[{product_id:'white-trainer',cosine_similarity:.92,rank:1}]},purchase_assessment:{idea_count:1,attributes:[],outfit_ideas:[],piece_comparisons:[{owned_image_id:'white-trainer',exact_image_match:false,product_identity_verified:false,criteria:[{criterion:'garment_type',status:'same',candidate_value:'casual sneakers',owned_value:'casual sneakers'},{criterion:'color',status:'different',candidate_value:'noir',owned_value:'blanc'}]}]}});
  assert.match(colourVariant.explanation,/same type of piece in Black and White/);
  assert.match(colourVariant.explanation,/180 TND/);
  assert.equal(colourVariant.exactImageMatch,false);
  const unavailableSport={...result,purchase_assessment:{intended_occasion:'sport',occasion_status:'no_admissible_or_complete_outfit',idea_count:0,attributes:[],outfit_ideas:[]}};
  assert.match(language.shoppingSnapshot(unavailableSport).outfits,/for this occasion/);
  assert.doesNotMatch(language.shoppingSnapshot(unavailableSport).outfits,/Not enough pieces/);
  const colourPair={owned_image_id:'white-shoe',exact_image_match:false,product_identity_verified:false,criteria:[{criterion:'garment_type',candidate_value:'casual sneakers',owned_value:'casual sneakers',status:'same',source:'automatic_visual_estimate'},{criterion:'color',candidate_value:'noir',owned_value:'blanc',status:'different',source:'automatic_visual_estimate'}]};
  const colourResult={...result,budget:{status:'affordable',amount_difference:'110',price_currency:'TND'},redundancy:{status:'ranked',matches:[{product_id:'white-shoe',rank:1,cosine_similarity:.9}]},purchase_assessment:{piece_comparisons:[colourPair],attributes:[],idea_count:2,outfit_ideas:[]}};
  assert.match(language.shoppingSnapshot(colourResult).explanation,/colour option/);
  assert.match(language.shoppingSnapshot(colourResult).explanation,/Black and White/);
  assert.notEqual(language.shoppingSnapshot(colourResult).headline,'Avoid buying it twice.');
  const facts=render(React.createElement(components.ComparisonFacts,{result:colourResult,ownedId:'white-shoe'}));
  assert.match(facts,/Type already owned/);
  assert.match(facts,/role="status"/);
  for(const removed of ['Intended use','Ways to wear it','Not established','110 TND left'])assert.ok(!facts.includes(removed));
  const insightsSource=fs.readFileSync(path.join(root,'frontend/src/components/bo4_farah_PurchaseInsights.tsx'),'utf8');
  assert.doesNotMatch(insightsSource,/<table|bo4-comparison-table-scroll/);
  assert.match(insightsSource,/aria-label="Explore your analysis"/);
  assert.match(insightsSource,/node\?\.showModal\(\)/);
  assert.match(insightsSource,/aria-label="Close outfit details"/);
  assert.doesNotMatch(facts,/Checked/);
  const samePhoto=language.shoppingSnapshot({...result,image_evidence:{exact_match_image_ids:['owned-jeans'],product_identity_verified:false}});
  assert.equal(samePhoto.headline,'Avoid buying it twice.');
  assert.match(samePhoto.explanation,/skip this purchase unless you intend to replace it/);
  const resemblanceOnly=language.shoppingSnapshot({...result,redundancy:{status:'ranked',matches:[{product_id:'other',cosine_similarity:0.99,rank:1}]}});
  assert.equal(resemblanceOnly.exactImageMatch,false);
  assert.notEqual(resemblanceOnly.headline,samePhoto.headline);
  console.log('Visual attribute rendering checks passed: true values, swatches, comparison provenance, unknown/conflicting evidence.');
}
