import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("./bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const compile = file => ts.transpileModule(readFileSync(new URL(file, import.meta.url), "utf8"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const url = js => `data:text/javascript;base64,${Buffer.from(js).toString("base64")}`
const api = await import(url(compile("./bo1_aya_wardrobeApi.ts").replace("./bo1_aya_insightsPolicy", url(compile("./bo1_aya_insightsPolicy.ts"))).replace("../components/bo1_aya/bo1_aya_studio3dPolicy", url(compile("../components/bo1_aya/bo1_aya_studio3dPolicy.ts")))))
test("all seven real Fashion endpoints, method bodies, no client identity and abort signal", async () => {
  const calls = []
  globalThis.fetch = async (path, init = {}) => { calls.push({ path, init, body: init.body ? JSON.parse(init.body) : undefined }); return Response.json(null) }
  const controller = new AbortController(), client = api.bo1AyaWardrobeApi
  await client.fashionClassify("article", "session", controller.signal)
  await client.fashionProposal("article", "analysis", "session", controller.signal)
  await client.fashionRequestConfirmation("article", "analysis", "session")
  await client.fashionConfirmation("article", "confirmation", "session", controller.signal)
  await client.fashionDecide({ garment_id: "article", confirmation_id: "confirmation", session_id: "session", decision: "approve", universe: "Wardrobe Studio", corner: "Outerwear Lab", acknowledge_duplicates: true })
  await client.fashionRecover("article", "confirmation", "session")
  await client.fashionConfirmed("article", controller.signal)
  assert.equal(calls.length, 7)
  for (const call of calls) { assert.ok(call.path.startsWith("http://127.0.0.1:8761/api/bo1-aya/garments/article/fashion/")); assert.equal(call.body?.user_id, undefined) }
  assert.equal(calls[0].init.signal, controller.signal)
  assert.deepEqual(calls[2].body, { analysis_id: "analysis", session_id: "session" })
  assert.match(calls[3].path, /\/confirmations\/confirmation\?session_id=session$/)
  assert.match(calls[4].path, /\/decision$/)
  assert.equal(calls[4].body.acknowledge_duplicates, true)
  assert.match(calls[5].path, /\/recover$/)
  assert.match(calls[6].path, /\/confirmed$/)
})
test("correction and refusal never call legacy deletion decision endpoint", async () => {
  const calls = []
  globalThis.fetch = async (path, init) => { calls.push([path, JSON.parse(init.body)]); return Response.json({}) }
  await api.bo1AyaWardrobeApi.fashionDecide({ garment_id: "x", confirmation_id: "c", session_id: "s", decision: "approve", universe: "Vanity Lounge", corner: "Bag Boutique", acknowledge_duplicates: true })
  await api.bo1AyaWardrobeApi.fashionDecide({ garment_id: "x", confirmation_id: "c", session_id: "s", decision: "reject" })
  assert.ok(calls.every(([path]) => path.includes("/fashion/confirmations/")))
  assert.equal(calls[1][1].corner, undefined)
})
test("404,409,410,422,503 and network failures preserve status and do not retry POST", async () => {
  for (const status of [404, 409, 410, 422, 503]) {
    let count = 0
    globalThis.fetch = async () => { count++; return Response.json({ detail: "Synthetic error" }, { status }) }
    await assert.rejects(api.bo1AyaWardrobeApi.fashionClassify("x", "s"), e => e.status === status)
    assert.equal(count, 1)
  }
  globalThis.fetch = async () => { throw new TypeError("offline") }
  await assert.rejects(api.bo1AyaWardrobeApi.fashionConfirmed("x"), e => e.status === 0)
})
