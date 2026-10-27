import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { createRequire } from "node:module"
import { pathToFileURL } from "node:url"
import { test } from "node:test"
import ts from "typescript"
import React from "react"
import { renderToStaticMarkup } from "react-dom/server"

const read = name => readFileSync(new URL(name, import.meta.url), "utf8")
const compile = text => ts.transpileModule(text, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText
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
function harness(api, initial = [garment()], seed = []) {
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
  function render() { globalThis.__bo1FashionHooks = runtime; index = 0; output = hook.useBO1AyaFashionUniverse(items, active); const todo = effects; effects = []; todo.forEach(fn => fn()) }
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
  await h.state.createReview(); assert.equal(calls, 1); assert.match(h.state.notice || h.state.error, /identifiant|Connexion/)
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
  assert.match(html, /Deux collections semblent possibles/); assert.match(html, /pas des probabilités/); assert.match(html, /checkbox/)
  assert.match(html, /disabled="">Enregistrer dans cette collection/)
  assert.equal((html.match(/<optgroup/g) || []).length, 2)
  assert.doesNotMatch(html, new RegExp(`>${id}<`))
  for (const corner of Object.values(policy.BO1_AYA_FASHION_CORNERS).flat()) assert.ok(html.includes(corner.replaceAll("&", "&amp;")))
})
test("real React render: empty gallery and confirmed status do not masquerade as predictions", async () => {
  const Gallery = (await import(galleryUrl)).default
  const html = renderToStaticMarkup(React.createElement(Gallery, { corner: "Outerwear Lab", items: [], partial: true, onBack() {}, onSelect() {} }))
  assert.match(html, /n’est pas exhaustive/); assert.match(html, /Aucun article confirmé chargé/)
  const state = { review: review(id, id, "consumed"), selectedId: id, choice: classification.prediction, busy: false }
  const confirmed = renderToStaticMarkup(React.createElement(panel, { items: [garment()], state }))
  assert.match(confirmed, /Pièce rangée/); assert.doesNotMatch(confirmed, /type="checkbox"/)
})
test("real React render: all fifteen distinct corner cards use real counts", async () => {
  const Card = (await import(url(dependencies(read("./bo1_aya_FashionCornerCard.tsx"))))).default
  const html = renderToStaticMarkup(React.createElement("div", null, Object.values(policy.BO1_AYA_FASHION_CORNERS).flat().map((corner, index) => React.createElement(Card, { key: corner, corner, index, count: index === 0 ? 2 : 0, partial: true, onOpen() {} }))))
  assert.equal((html.match(/<button/g) || []).length, 15)
  assert.match(html, /2 pièces/); assert.match(html, /décompte partiel/)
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
