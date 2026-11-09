import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { createRequire } from "node:module"
import { pathToFileURL } from "node:url"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
import React from "react"
import { renderToStaticMarkup } from "react-dom/server"

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const compile = text => ts.transpileModule(text, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const url = text => `data:text/javascript;base64,${Buffer.from(text).toString("base64")}`
const uxPolicyUrl = url(compile(read("./bo1_aya_wardrobeUXPolicy.ts")))
const passportPolicyUrl = url(compile(read("./bo1_aya_passportPolicy.ts")))
const policyUrl = url(compile(read("./bo1_aya_fashionUniversePolicy.ts")))
const policy = await import(policyUrl)
const mockApiUrl = url(`export class BO1AyaApiError extends Error { constructor(message,status){super(message);this.status=status} }
export const bo1AyaWardrobeApi=new Proxy({}, {get:(_,key)=>(...args)=>globalThis.__bo1FashionApi[key](...args)});`)
const mockApi = await import(mockApiUrl)
const fakeHooksUrl = url(["useState", "useRef", "useEffect", "useCallback"].map(name => `export const ${name}=(...args)=>globalThis.__bo1FashionHooks.${name}(...args);`).join("\n"))
const hookSource = read("../../hooks/bo1_aya_useFashionUniverse.ts")
const hook = await import(url(compile(hookSource).replace('"react"', JSON.stringify(fakeHooksUrl))
  .replace('"../services/bo1_aya_wardrobeApi"', JSON.stringify(mockApiUrl))
  .replace('"../components/bo1_aya/bo1_aya_fashionUniversePolicy"', JSON.stringify(policyUrl))))
const id = "11111111-1111-4111-8111-111111111111", id2 = "22222222-2222-4222-8222-222222222222"
const classification = { prediction: { universe: "Wardrobe Studio", corner: "Outerwear Lab", score: .31 }, second_prediction: { universe: "Wardrobe Studio", corner: "Knit & Tops", score: .30 }, score_margin: .01, review_margin: .025, ambiguous: true, verification_status: "review_required", config_version: "sha256:" + "a".repeat(64), score_semantics: "mean_cosine_similarity", requires_human_validation: true, taxonomy_membership: "unverified", out_of_taxonomy_detection: "not_calibrated" }
const garment = (key = id) => ({ metadata: { garment_id: key, category: "jacket", color: "black", season: null, style: null }, updated_at: "2026-01-01", image_url: "" })
const proposal = (key, session) => ({ analysis_id: id2, garment_id: key, session_id: session, expires_at: new Date(Date.now() + 60000).toISOString(), classification, corners: policy.BO1_AYA_FASHION_CORNERS })
const review = (key, session, status = "pending") => ({ ...proposal(key, session), confirmation_id: id2, status, final_universe: status === "consumed" ? "Wardrobe Studio" : null, final_corner: status === "consumed" ? "Outerwear Lab" : null, confirmed_at: status === "consumed" ? new Date().toISOString() : null, config_version: "sha256:" + "a".repeat(64), duplicate_snapshot: { status: "checked", candidates: [] } })
const tick = async () => { for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve)) }

/** Deterministic hook-state harness, not a browser/DOM accessibility simulation. */
function harness(api, initial = [garment()], seed = [], renderExtra = null) {
  const storage = new Map(seed), listeners = new Map()
  globalThis.localStorage = { getItem: k => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k) }
  globalThis.window = { addEventListener: (k, fn) => listeners.set(k, fn), removeEventListener: k => listeners.delete(k), setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {} }
  globalThis.__bo1FashionApi = { fashionConfirmed: async () => null, ...api }
  const cells = []; let index = 0, effects = [], queued = false, disposed = false, output, items = initial, active = true
  const schedule = () => { if (!queued && !disposed) { queued = true; queueMicrotask(() => { queued = false; if (!disposed) render() }) } }
  const runtime = {
    useState(initialValue) { const key = index++; if (!cells[key]) cells[key] = { value: typeof initialValue === "function" ? initialValue() : initialValue }; return [cells[key].value, next => { const value = typeof next === "function" ? next(cells[key].value) : next; if (!Object.is(value, cells[key].value)) { cells[key].value = value; schedule() } }] },
    useRef(value) { const key = index++; if (!cells[key]) cells[key] = { current: value }; return cells[key] },
    useEffect(fn, deps) { const key = index++, old = cells[key]; if (!old || deps.some((v, i) => !Object.is(v, old.deps[i]))) { cells[key] = { deps, cleanup: old?.cleanup }; effects.push(() => { old?.cleanup?.(); cells[key].cleanup = fn() }) } },
    useCallback(fn) { index++; return fn },
  }
  function render() { globalThis.__bo1FashionHooks = runtime; index = 0; output = renderExtra ? renderExtra(items) : hook.useBO1AyaFashionUniverse(items, active); const todo = effects; effects = []; todo.forEach(fn => fn()) }
  render()
  return { get state() { return output }, storage, listeners, props(nextItems, nextActive) { items = nextItems; active = nextActive; render() }, close() { disposed = true; cells.forEach(cell => cell?.cleanup?.()) } }
}
async function ready(h) { await tick(); h.state.select(id); await tick(); await h.state.classify(); await tick(); await h.state.createReview(); await tick() }
function methods(extra = {}) { return { fashionClassify: async (key, session) => proposal(key, session), fashionProposal: async (key, _, session) => proposal(key, session), fashionRequestConfirmation: async (key, _, session) => review(key, session), ...extra } }

test("hook caches valid confirmed reads across view switches; explicit refresh invalidates", async () => {
  let calls = 0
  const list = [garment()]
  const h = harness({ fashionConfirmed: async () => { calls++; return null } }, list)
  await tick(); assert.equal(calls, 1)
  h.props(list, false); await tick(); h.props(list, true); await tick(); assert.equal(calls, 1)
  h.state.refreshAll(); await tick(); assert.equal(calls, 2)
  h.close()
})

test("Jewelry approval invalidates only its cached record and updates the server-read collection immediately", async () => {
 const calls=new Map(); let saved=null
 const h=harness(methods({fashionConfirmed:async key=>{calls.set(key,(calls.get(key)||0)+1);return key===id?saved:null},
   fashionDecide:async body=>{saved={...review(id,body.session_id,"consumed"),final_universe:"Vanity Lounge",final_corner:"Jewelry Box"};return saved}}),[garment(),garment(id2)])
 await ready(h);h.state.setChoice({universe:"Vanity Lounge",corner:"Jewelry Box"});h.state.setAck(true);await tick()
 await h.state.decide("approve");await tick()
 assert.equal(h.state.assignments.get(id).final_corner,"Jewelry Box");assert.equal(calls.get(id),2);assert.equal(calls.get(id2),1)
 h.props([garment(),garment(id2)],false);await tick();h.props([garment(),garment(id2)],true);await tick()
 assert.equal(h.state.assignments.get(id).final_corner,"Jewelry Box");assert.equal(calls.get(id),2)
 h.close()
})

test("expired cache and browser restart reread confirmations instead of persisting assignment truth", async () => {
 const original=Date.now; let now=original(), calls=0, saved=null
 Date.now=()=>now
 try {
  const api={fashionConfirmed:async()=>{calls++;return saved}}
  const h=harness(api);await tick();assert.equal(h.state.assignments.get(id),null)
  saved=review(id,id,"consumed");now+=61000;h.listeners.get("focus")();await tick()
  assert.equal(calls,2);assert.equal(h.state.assignments.get(id).status,"consumed");h.close()
  const fresh=harness(api);await tick();assert.equal(calls,3);assert.equal(fresh.state.assignments.get(id).status,"consumed");fresh.close()
 } finally {Date.now=original}
})

test("changed image revision during post-decision reread cannot cache the old assignment for the new image", async () => {
 let reads=0, release
 const h=harness(methods({fashionConfirmed:async()=>{reads++;if(reads===2)return new Promise(resolve=>{release=()=>resolve(review(id,id,"consumed"))});return null},
   fashionDecide:async body=>review(id,body.session_id,"consumed")}))
 await ready(h);h.state.setAck(true);await tick();const decision=h.state.decide("approve");await tick()
 h.props([{...garment(),updated_at:"2026-12-01"}],true);await tick();release();await decision;await tick()
 assert.equal(h.state.assignments.get(id),null);assert.ok(reads>=3)
 h.close()
})

test("decision success without the expected confirmed read remains a visible failure, never a filled collection", async () => {
 const h=harness(methods({fashionDecide:async body=>review(id,body.session_id,"consumed"),fashionConfirmation:async()=>review(id,id,"consumed")}))
 await ready(h);h.state.setAck(true);await tick();await h.state.decide("approve");await tick()
 assert.ok(h.state.error);assert.ok(h.state.failures.includes(id));assert.equal(h.state.assignments.has(id),false)
 h.close()
})
test("confirmed fetch concurrency is capped at three and failures remain partial", async () => {
  let live = 0, max = 0
  const h = harness({ fashionConfirmed: async key => { live++; max = Math.max(max, live); await tick(); live--; if (key === id2) throw new Error("offline"); return null } }, [garment(), garment(id2), ...Array.from({ length: 5 }, (_, i) => garment(String(i)))])
  for (let i = 0; i < 5; i++) await tick()
  assert.equal(max, 3); assert.deepEqual(h.state.failures, [id2]); assert.equal(h.state.assignments.has(id2), false)
  h.close()
})
test("view switches preserve classification; changing selection clears the old proposal without saving", async () => {
  let release, requests = 0
  const h = harness(methods({ fashionClassify: (key, session) => new Promise(resolve => { release = () => resolve(proposal(key, session)) }), fashionRequestConfirmation: async () => { requests++; throw new Error("unexpected") } }))
  await tick(); h.state.select(id); await tick(); const pending = h.state.classify(); await tick()
  // View change cancels confirmed reads but preserves the operation and selection.
  h.props([garment()], false); release(); await pending; await tick()
  assert.equal(h.state.proposal.garment_id, id); assert.equal(h.state.assignments.get(id), null); assert.equal(requests, 0)
  h.state.select(id2); await tick(); assert.equal(h.state.proposal, null)
  h.close()
})

test("a late confirmed read cannot overwrite a newer revision even when abort is ignored", async () => {
  let release, calls = 0
  const h = harness({ fashionConfirmed: () => {
    calls++
    return calls === 1 ? new Promise(resolve => { release = () => resolve(review(id, id, "consumed")) }) : Promise.resolve(null)
  } })
  await tick()
  h.props([{ ...garment(), updated_at: "2026-03-01" }], true)
  await tick()
  assert.equal(h.state.assignments.get(id), null)
  release(); await tick()
  assert.equal(h.state.assignments.get(id), null)
  h.close()
})
test("approval needs checkbox; double submissions call the endpoint once; confirmed value is reread", async () => {
  let decisions = 0, reads = 0, saved = null, lastBody
  const h = harness(methods({ fashionConfirmed: async () => { reads++; return saved }, fashionDecide: async body => { decisions++; lastBody = body; saved = review(id, body.session_id, "consumed"); return saved } }))
  await ready(h); await h.state.decide("approve"); assert.equal(decisions, 0)
  h.state.setChoice({ universe: "Wardrobe Studio", corner: "Knit & Tops" }); h.state.setAck(true); await tick()
  await Promise.all([h.state.decide("approve"), h.state.decide("approve")]); await tick()
  assert.equal(decisions, 1); assert.equal(lastBody.corner, "Knit & Tops"); assert.ok(reads >= 2)
  assert.equal(h.state.assignments.get(id).status, "consumed"); assert.equal(h.state.review.status, "consumed")
  h.close()
})
test("refusal records no new confirmed assignment and never sends a corner", async () => {
  let body
  const h = harness(methods({ fashionDecide: async value => { body = value; return review(id, value.session_id, "rejected") } }))
  await ready(h); await h.state.decide("reject"); await tick()
  assert.equal(body.corner, undefined); assert.equal(h.state.review.status, "rejected"); assert.equal(h.state.assignments.get(id), null)
  h.close()
})
test("unchanged Top-1 with three Radar warnings sends only strict decision fields, never score", async () => {
  let body, saved = null
  const warnings = Array.from({ length: 3 }, (_, i) => ({
    garment: { garment_id: `${i + 4}4444444-4444-4444-8444-444444444444`, category: "jacket", color: "black" },
    visual_similarity: .8, duplicate_confirmed: false,
  }))
  const h = harness(methods({
    fashionRequestConfirmation: async (key, _, session) => ({ ...review(key, session), duplicate_snapshot: { status: "checked", candidates: warnings } }),
    fashionConfirmed: async () => saved,
    fashionDecide: async value => { body = value; saved = review(id, value.session_id, "consumed"); return saved },
  }))
  await ready(h)
  assert.equal(h.state.choice.corner, "Outerwear Lab")
  assert.equal(h.state.choice.score, .31) // Actual unmodified prediction object.
  assert.equal(h.state.review.duplicate_snapshot.candidates.length, 3)
  await h.state.decide("approve"); assert.equal(body, undefined)
  h.state.setAck(true); await tick(); await h.state.decide("approve"); await tick()
  assert.deepEqual(Object.keys(body).sort(), ["confirmation_id", "garment_id", "session_id", "decision", "universe", "corner", "acknowledge_duplicates"].sort())
  assert.equal(body.decision, "approve"); assert.equal(body.corner, "Outerwear Lab")
  assert.equal(body.acknowledge_duplicates, true); assert.equal(body.score, undefined)
  assert.equal(h.state.assignments.get(id).final_corner, "Outerwear Lab")
  h.close()
})
test("failed decision reads server status before explicit recovery; no automatic approval replay", async () => {
  const order = []; let saved
  const h = harness(methods({ fashionDecide: async body => { order.push("decide"); saved = review(id, body.session_id, "consumed"); throw new mockApi.BO1AyaApiError("offline", 0) },
    fashionConfirmation: async () => { order.push("status"); return saved }, fashionConfirmed: async () => saved || null,
    fashionRecover: async () => { order.push("recover"); return saved } }))
  await ready(h); h.state.setAck(true); await tick(); await h.state.decide("approve"); await tick()
  assert.deepEqual(order, ["decide", "status"]); assert.equal(h.state.needsRecovery, true)
  assert.ok(h.storage.get(policy.BO1_AYA_FASHION_PENDING_KEY))
  await h.state.recover(); await tick(); assert.deepEqual(order, ["decide", "status", "status", "recover"])
  assert.equal(h.state.needsRecovery, false); assert.equal(h.storage.has(policy.BO1_AYA_FASHION_PENDING_KEY), false)
  h.close()
})
test("expired approval is blocked", async () => {
  let decisions = 0
  const h = harness(methods({ fashionRequestConfirmation: async (key, _, session) => ({ ...review(key, session), expires_at: "2000-01-01T00:00:00Z" }), fashionDecide: async () => { decisions++ } }))
  await ready(h); h.state.setAck(true); await tick(); await h.state.decide("approve"); assert.equal(decisions, 0)
  h.close()
})
test("a changed article invalidates in-flight analysis even when the request ignores abort", async () => {
  let release
  const h = harness(methods({ fashionClassify: (key, session) => new Promise(resolve => { release = () => resolve(proposal(key, session)) }) }))
  await tick(); h.state.select(id); await tick(); const pending = h.state.classify(); await tick()
  h.props([{ ...garment(), updated_at: "2026-02-01" }], true); await tick(); release(); await pending; await tick()
  assert.equal(h.state.proposal, null); assert.equal(h.state.ack, false)
  h.close()
})
test("invalid or cross-article proposal fails closed", async () => {
  const h = harness(methods({ fashionClassify: async (_, session) => proposal(id2, session) }))
  await tick(); h.state.select(id); await tick(); await h.state.classify(); await tick()
  assert.equal(h.state.proposal, null); assert.ok(h.state.error)
  h.close()
})
test("lost creation response blocks blind retry and retains an explicit uncertainty warning", async () => {
  let calls = 0
  const h = harness(methods({ fashionRequestConfirmation: async () => { calls++; throw new mockApi.BO1AyaApiError("offline", 0) } }))
  await ready(h); assert.equal(h.state.creationUnknown, true)
  await h.state.createReview(); assert.equal(calls, 1); assert.match(h.state.notice || h.state.error, /reference|Connection/)
  h.close()
})
test("pending references survive restart and are revalidated through the server", async () => {
  let checked = 0
  const session = "33333333-3333-4333-8333-333333333333"
  const h = harness(methods({ fashionConfirmation: async (key, _, s) => { checked++; return review(key, s) } }), [garment()], [
    [policy.BO1_AYA_FASHION_SESSION_KEY, session],
    [policy.BO1_AYA_FASHION_PENDING_KEY, JSON.stringify({ sessionId: session, id, confirmationId: id2 })],
  ])
  await tick(); assert.equal(checked, 1); assert.equal(h.state.review.status, "pending"); assert.equal(h.state.selectedId, id)
  assert.equal(h.state.ack, false)
  h.close()
})
test("HTTP 410 decision reads expired status and releases UI for a new analysis", async () => {
  let session
  const h = harness(methods({ fashionRequestConfirmation: async (key, _, s) => { session = s; return review(key, s) },
    fashionDecide: async () => { throw new mockApi.BO1AyaApiError("expired", 410) },
    fashionConfirmation: async () => review(id, session, "expired") }))
  await ready(h); await h.state.decide("reject"); await tick()
  assert.equal(h.state.review.status, "expired"); assert.equal(h.state.needsRecovery, false)
  await h.state.classify(); await tick(); assert.equal(h.state.review, null); assert.ok(h.state.proposal)
  h.close()
})
test("restored effective-expired review must be closed through the API before another analysis", async () => {
  const session = "33333333-3333-4333-8333-333333333333"
  let closed = 0
  const h = harness(methods({ fashionConfirmation: async () => review(id, session, "expired"),
    fashionDecide: async () => { closed++; throw new mockApi.BO1AyaApiError("expired", 410) } }), [garment()], [
    [policy.BO1_AYA_FASHION_SESSION_KEY, session],
    [policy.BO1_AYA_FASHION_PENDING_KEY, JSON.stringify({ sessionId: session, id, confirmationId: id2 })],
  ])
  await tick(); assert.equal(h.state.needsExpiryClose, true)
  await h.state.classify(); await tick(); assert.equal(h.state.proposal, null)
  await h.state.decide("reject"); await tick(); assert.equal(closed, 1); assert.equal(h.state.needsExpiryClose, false)
  await h.state.classify(); await tick(); assert.ok(h.state.proposal)
  h.close()
})

// Real React server rendering exercises component output without inventing a DOM.
const require = createRequire(import.meta.url)
const dependencies = text => compile(text).replaceAll('"./bo1_aya_passportPolicy"', JSON.stringify(passportPolicyUrl)).replaceAll('"./bo1_aya_wardrobeUXPolicy"', JSON.stringify(uxPolicyUrl)).replaceAll('"../../services/bo1_aya_wardrobeApi"', JSON.stringify(mockApiUrl)).replaceAll('"react"', JSON.stringify(pathToFileURL(require.resolve("react")).href))
  .replaceAll('"react/jsx-runtime"', JSON.stringify(pathToFileURL(require.resolve("react/jsx-runtime")).href))
  .replaceAll('"lucide-react"', JSON.stringify(pathToFileURL(require.resolve("lucide-react")).href))
const galleryUrl = url(dependencies(read("./bo1_aya_FashionCornerGallery.tsx")).replace('"../../services/bo1_aya_wardrobeApi"', JSON.stringify(mockApiUrl)))
const panel = (await import(url(dependencies(read("./bo1_aya_FashionReviewPanel.tsx"))
  .replace('"./bo1_aya_fashionUniversePolicy"', JSON.stringify(policyUrl)).replace('"./bo1_aya_FashionCornerGallery"', JSON.stringify(galleryUrl))))).default
test("real React render: ambiguity, explicit acknowledgment, no technical IDs, all fifteen choices", () => {
  const r = review(id, id)
  const state = { review: r, proposal: null, selectedId: id, choice: r.classification.prediction, ack: false, busy: false }
  const html = renderToStaticMarkup(React.createElement(panel, { items: [garment()], state }))
  assert.match(html, /Two collections may suit/); assert.match(html, /not certainty/); assert.match(html, /checkbox/)
  assert.match(html, /disabled="">Save to This Collection/)
  assert.equal((html.match(/<optgroup/g) || []).length, 2)
  assert.doesNotMatch(html, new RegExp(`>${id}<`))
  for (const corner of Object.values(policy.BO1_AYA_FASHION_CORNERS).flat()) assert.ok(html.includes(corner.replaceAll("&", "&amp;")))
})
test("real React render: empty gallery and confirmed status do not masquerade as predictions", async () => {
  const Gallery = (await import(galleryUrl)).default
  const html = renderToStaticMarkup(React.createElement(Gallery, { corner: "Outerwear Lab", items: [], partial: true, onBack() {}, onSelect() {} }))
  assert.match(html, /may be incomplete/); assert.match(html, /No confirmed items/)
  const state = { review: review(id, id, "consumed"), assignments: new Map([[id, review(id, id, "consumed")]]), selectedId: id, choice: classification.prediction, busy: false }
  const confirmed = renderToStaticMarkup(React.createElement(panel, { items: [garment()], state }))
  assert.match(confirmed, /Item added to/); assert.doesNotMatch(confirmed, /type="checkbox"/)
})
test("real React render: all fifteen distinct corner cards use real counts", async () => {
  const Card = (await import(url(dependencies(read("./bo1_aya_FashionCornerCard.tsx"))))).default
  const html = renderToStaticMarkup(React.createElement("div", null, Object.values(policy.BO1_AYA_FASHION_CORNERS).flat().map((corner, index) => React.createElement(Card, { key: corner, corner, index, count: index === 0 ? 2 : 0, partial: true, onOpen() {} }))))
  assert.equal((html.match(/<button/g) || []).length, 15)
  assert.match(html, /2 items/); assert.match(html, /partial count/)
  for (let i = 0; i < 15; i++) assert.ok(html.includes(`bo1-fu-tone-${i}`))
})
test("isolated fifth view stays mounted, legacy modes remain, scoped responsive/reduced-motion styling", () => {
  const page = read("../../pages/bo1_aya_WardrobePage.tsx"), css = read("./bo1_aya_FashionUniverse.css")
  assert.match(page, /active=\{viewMode === "fashion"\}/)
  for (const component of ["BO1AyaAIWardrobeGallery", "BO1AyaImmersiveWardrobe3D", "BO1AyaWardrobeInsights"]) assert.ok(page.includes(component))
  assert.match(page, /BO1AyaAddPieceFlow/); assert.match(page, /BO1AyaAgentChat/)
  assert.match(css, /:focus-visible/); assert.match(css, /max-width: 700px/); assert.match(css, /prefers-reduced-motion: reduce/)
  assert.match(css, /\.bo1-fu\[hidden\]/)
})

const postHookUrl = url('export const useBO1AyaFashionUniverse=(...args)=>globalThis.__bo1PostUse(...args);')
const panelStubUrl = url('export default function Panel(){return null}')
const PostAdd = (await import(url(compile(read('./bo1_aya_PostAddFashion.tsx'))
  .replace('"react"', JSON.stringify(fakeHooksUrl))
  .replace('"react/jsx-runtime"', JSON.stringify(pathToFileURL(require.resolve('react/jsx-runtime')).href))
  .replace('"../../hooks/bo1_aya_useFashionUniverse"', JSON.stringify(postHookUrl))
  .replace('"./bo1_aya_FashionReviewPanel"', JSON.stringify(panelStubUrl))
  .replace(/import\s+["'][^"']+\.css["'];?/g, '')))).default

function postHarness(extra={}, items=[garment()]) {
 const handled=[],confirmed=[],classified=[],created=[];let saved=new Map(),latest
 globalThis.__bo1PostUse=(...args)=>latest=hook.useBO1AyaFashionUniverse(...args)
 const api=methods({fashionConfirmed:async key=>saved.get(key)||null,
  fashionClassify:async(key,s)=>{classified.push(key);return {...proposal(key,s),analysis_id:key===id?id2:id}},
  fashionRequestConfirmation:async(key,_,s)=>{created.push(key);return review(key,s)},
  fashionDecide:async body=>{const result=review(body.garment_id,body.session_id,body.decision==='approve'?'consumed':'rejected');if(result.status==='consumed')saved.set(body.garment_id,result);return result},...extra})
 const h=harness(api,items,[],rows=>{PostAdd({items:rows,onConfirmed:id=>confirmed.push(id),onHandled:id=>handled.push(id),onBack(){},onClose(){}});return latest})
 return {h,handled,confirmed,classified,created}
}

test('post-add single saved article automatically prepares exactly one review and never approves',async()=>{
 const {h,classified,created,confirmed}=postHarness();await tick()
 assert.deepEqual(classified,[id]);assert.deepEqual(created,[id]);assert.equal(h.state.review.status,'pending');assert.deepEqual(confirmed,[])
 h.state.setAck(true);await tick();await h.state.decide('approve');await tick()
 assert.deepEqual(confirmed,[id]);assert.deepEqual(classified,[id]);h.close()
})

test('post-add batch advances independently after refusal and confirmed read, never an add request',async()=>{
 const {h,classified,created,handled,confirmed}=postHarness({},[garment(),garment(id2)]);await tick()
 await h.state.decide('reject');await tick()
 assert.deepEqual(handled,[id]);assert.equal(h.state.selectedId,id2);assert.deepEqual(classified,[id,id2]);assert.deepEqual(created,[id,id2])
 h.state.setAck(true);await tick();await h.state.decide('approve');await tick()
 assert.deepEqual(confirmed,[id2]);assert.deepEqual(handled,[id,id2]);h.close()
})

test('post-add Fashion failure never retries automatically and does not advance or repeat the saved add',async()=>{
 let count=0
 const {h,handled}=postHarness({fashionClassify:async()=>{count++;throw new mockApi.BO1AyaApiError('unavailable',503)}})
 await tick();await tick();assert.equal(count,1);assert.ok(h.state.error);assert.deepEqual(handled,[])
 await h.state.classify();await tick();assert.equal(count,2);h.close()
})

test('post-add expiration blocks approval and supports explicit closure without advancing automatically',async()=>{
 const {h,handled}=postHarness({fashionRequestConfirmation:async(key,_,s)=>({...review(key,s),expires_at:'2000-01-01T00:00:00Z'})})
 await tick();h.state.setAck(true);await tick();await h.state.decide('approve');await tick()
 assert.deepEqual(handled,[]);assert.equal(h.state.review.status,'pending')
 await h.state.decide('reject');await tick();assert.deepEqual(handled,[id]);h.close()
})

test('compact review has no article selector, retains acknowledgment and folds correction/technical details',()=>{
 const r=review(id,id),state={review:r,selectedId:id,choice:r.classification.prediction,ack:false,busy:false}
 const html=renderToStaticMarkup(React.createElement(panel,{items:[garment()],state,compact:true}))
 assert.doesNotMatch(html,/Wardrobe item/);assert.match(html,/Confirm Collection/);assert.match(html,/Later/)
 assert.match(html,/Choose Another Collection/);assert.match(html,/type="checkbox"/);assert.match(html,/disabled="">Confirm Collection/)
})
