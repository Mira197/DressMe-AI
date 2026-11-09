/* Focused Chrome QA: real React, intercepted BO1 API, no production writes/CLIP/Groq.
 * Start Vite preview on 127.0.0.1:8843, then run this script from frontend.
 */
const { spawn } = require('node:child_process');
const { mkdtempSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
(async () => {
  const profile = mkdtempSync(join(tmpdir(), 'bo1_aya_rooms_sync_'));
  const chrome = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--disable-gpu', '--no-first-run', '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'], { windowsHide: true, stdio: ['ignore', 'ignore', 'pipe'] });
  let ws, session, seq = 0, pending = new Map();
  const endpoint = await new Promise((resolve, reject) => {
    let output = ''; const timer = setTimeout(() => reject(Error('Chrome startup timeout')), 15000);
    chrome.on('error', reject); chrome.stderr.on('data', b => { output += b; const m = output.match(/DevTools listening on (ws:\/\/[^\s]+)/); if (m) { clearTimeout(timer); resolve(m[1]); } });
  });
  ws = new WebSocket(endpoint); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  const send = (method, params = {}, sid = session) => new Promise((resolve, reject) => {
    const id = ++seq, timer = setTimeout(() => { pending.delete(id); reject(Error(method + ' timeout')); }, 10000);
    pending.set(id, { resolve: v => { clearTimeout(timer); resolve(v); }, reject });
    ws.send(JSON.stringify({ id, method, params, ...(sid ? { sessionId: sid } : {}) }));
  });
  const id = randomUUID(), aid = randomUUID(), cid = randomUUID();
  const corners = { 'Wardrobe Studio': ['Knit & Tops', 'Denim & Bottoms', 'Dress Avenue', 'Outerwear Lab', 'Sneaker Station', 'Shoe Gallery', 'Sport Corner'], 'Vanity Lounge': ['Perfume Bar', 'Makeup Artist Studio', 'Skincare Spa', 'Bag Boutique', 'Jewelry Box', 'Watch & Shades', 'Nail Bar', 'Hair Accessories'] };
  const classification = { prediction: { universe: 'Vanity Lounge', corner: 'Jewelry Box', score: .4 }, second_prediction: { universe: 'Vanity Lounge', corner: 'Watch & Shades', score: .3 }, score_margin: .1, review_margin: .025, ambiguous: false, verification_status: 'predicted_unverified', config_version: 'sha256:' + 'a'.repeat(64), score_semantics: 'mean_cosine_similarity', requires_human_validation: true, taxonomy_membership: 'unverified', out_of_taxonomy_detection: 'not_calibrated' };
  const article = { metadata: { garment_id: id, category: 'earrings', color: 'gold', season: null, style: null, attribute_provenance: { category: 'confirmed', color: 'confirmed' } }, image_url: '/api/bo1-aya/garments/' + id + '/image', updated_at: '2026-01-01T00:00:00Z', indexing_status: 'indexed' };
  let proposal, review, confirmed = null, decisions = 0, reads = 0; const errors = [];
  async function intercept(event) {
    const req = event.params, url = new URL(req.request.url), path = url.pathname;
    const body = req.request.postData ? JSON.parse(req.request.postData) : {};
    let value = {}, status = 200, type = 'application/json';
    if (req.request.method === 'OPTIONS') status = 204;
    else if (path.endsWith('/image')) { type = 'image/svg+xml'; value = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200"><rect width="200" height="200" fill="#eee"/><circle cx="65" cy="100" r="30" stroke="gold" stroke-width="8" fill="none"/><circle cx="140" cy="100" r="30" stroke="gold" stroke-width="8" fill="none"/></svg>'; }
    else if (path.endsWith('/garments')) value = { items: Number(url.searchParams.get('offset') || 0) === 0 ? [article] : [] };
    else if (path.endsWith('/confirmed')) { reads++; value = confirmed; }
    else if (path.endsWith('/classify')) value = proposal = { analysis_id: aid, garment_id: id, session_id: body.session_id, expires_at: new Date(Date.now() + 900000).toISOString(), classification, corners };
    else if (path.includes('/proposals/')) value = proposal;
    else if (path.endsWith('/fashion/confirmations')) value = review = { ...proposal, confirmation_id: cid, config_version: classification.config_version, status: 'pending', final_universe: null, final_corner: null, confirmed_at: null, duplicate_snapshot: { status: 'checked', candidates: [] } };
    else if (path.endsWith('/decision')) {
      assert.equal(body.acknowledge_duplicates, true); assert.equal(body.corner, 'Jewelry Box'); assert.equal(body.score, undefined); decisions++;
      value = confirmed = review = { ...review, status: 'consumed', final_universe: 'Vanity Lounge', final_corner: 'Jewelry Box', confirmed_at: new Date().toISOString() };
    } else if (path.includes('/confirmations/')) value = review;
    else if (path.endsWith('/' + id)) value = article;
    else { status = 503; value = { detail: 'Unrelated route disabled in isolated QA' }; }
    await send('Fetch.fulfillRequest', { requestId: req.requestId, responseCode: status, responseHeaders: [{ name: 'Content-Type', value: type }, { name: 'Access-Control-Allow-Origin', value: '*' }, { name: 'Access-Control-Allow-Headers', value: 'Content-Type' }, { name: 'Access-Control-Allow-Methods', value: 'GET, POST, OPTIONS' }], body: Buffer.from(type === 'application/json' ? JSON.stringify(value) : value).toString('base64') }, event.sessionId);
  }
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const p = pending.get(m.id); if (p) { pending.delete(m.id); m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result); } } else if (m.method === 'Fetch.requestPaused') intercept(m).catch(e => errors.push(e.message)); else if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text); };
  try {
    const target = await send('Target.createTarget', { url: 'about:blank' }, null); session = (await send('Target.attachToTarget', { targetId: target.targetId, flatten: true }, null)).sessionId;
    await send('Runtime.enable'); await send('Page.enable'); await send('Network.enable');
    await send('Network.setBlockedURLs', { urls: ['https://*'] });
    await send('Fetch.enable', { patterns: [{ urlPattern: 'http://127.0.0.1:8761/*', requestStage: 'Request' }] });
    const evalJS = async expression => { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw Error(r.exceptionDetails.text); return r.result.value; };
    const wait = async expression => { const start = Date.now(); while (Date.now() - start < 8000) { if (await evalJS(expression)) return; await new Promise(r => setTimeout(r, 50)); } throw Error('UI timeout: ' + expression); };
    const click = async text => { assert.equal(await evalJS(`(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&b.textContent.trim()===${JSON.stringify(text)});if(!b||b.disabled)return false;b.click();return true})()`), true, text); };
    await send('Page.navigate', { url: 'http://127.0.0.1:8843/wardrobe' });
    await wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='My Fashion Rooms')"); await click('My Fashion Rooms');
    await wait("document.querySelector('.rooms-unassigned')?.textContent.includes('Mes pièces à ranger · 1')");
    await evalJS("document.querySelector('[data-room=accessories]').click()"); await click('Bijoux');
    await wait("document.querySelector('.preview-caption')?.textContent.includes('0 pièce(s) confirmée(s)')");
    await evalJS("document.querySelector('.rooms-unassigned .product').click()");
    await wait(`document.querySelector('.bo1-fu-review select')?.value===${JSON.stringify(id)}`);
    await click('Me proposer une collection'); await wait("!!document.querySelector('.bo1-fu-check input')");
    await click('← My Fashion Rooms'); await evalJS("document.querySelector('[data-room=wardrobe]').click()");
    await click('← My Fashion Rooms'); await evalJS("document.querySelector('[data-room=accessories]').click()");
    assert.equal(await evalJS("document.querySelector('.collection-heading h2').textContent"), 'Bijoux');
    assert.equal(decisions, 0); await evalJS("document.querySelector('.bo1-fu-check input').click()");
    await click('Enregistrer dans cette collection');
    await wait("document.querySelector('.preview-caption')?.textContent.includes('1 pièce(s) confirmée(s)')");
    assert.equal(await evalJS("document.querySelector('.collection-heading h2').textContent"), 'Bijoux');
    assert.equal(await evalJS("document.querySelector('.room-heading h1').textContent"), 'The Accessories Room');
    assert.equal(await evalJS(`document.querySelector('.collection-spotlight .product img')?.src.endsWith('/${id}/image')`), true);
    assert.equal(decisions, 1); assert.equal(reads, 2);
    await send('Page.reload', { ignoreCache: true }); await wait("[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='My Fashion Rooms')"); await click('My Fashion Rooms');
    await wait("document.querySelector('[data-room=accessories]')?.textContent.includes('1 pièce(s) confirmée(s)')");
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ status: 'passed', scenario: 'earrings → explicit confirmation → Jewelry Box → Accessories Room → browser reload', simulatedApi: true, decisions, confirmedReads: reads, realGroqCalls: 0, productionWrites: 0 }));
  } finally { try { await send('Browser.close', {}, null); } catch {} ws.close(); chrome.kill(); }
})().catch(e => { console.error(e.message); process.exitCode = 1; });
