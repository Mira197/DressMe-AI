import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const source = readFileSync(new URL("./bo1_aya_fashionUniversePolicy.ts", import.meta.url), "utf8")
const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const policy = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`)
const id = "11111111-1111-4111-8111-111111111111"
const classification = {
  prediction: { universe: "Wardrobe Studio", corner: "Outerwear Lab", score: .31 },
  second_prediction: { universe: "Wardrobe Studio", corner: "Knit & Tops", score: .30 },
  score_margin: .01, review_margin: .025, ambiguous: true, verification_status: "review_required",
  config_version: "sha256:" + "a".repeat(64), score_semantics: "mean_cosine_similarity", requires_human_validation: true,
  taxonomy_membership: "unverified", out_of_taxonomy_detection: "not_calibrated",
}
function review(status = "pending") { return { confirmation_id: id, garment_id: id, session_id: id, status, classification,
  final_universe: status === "consumed" ? "Wardrobe Studio" : null, final_corner: status === "consumed" ? "Outerwear Lab" : null,
  confirmed_at: status === "consumed" ? new Date().toISOString() : null, expires_at: new Date(Date.now() + 60000).toISOString(),
  config_version: "sha256:" + "a".repeat(64), corners: policy.BO1_AYA_FASHION_CORNERS, duplicate_snapshot: { status: "checked", candidates: [] } } }

test("exact fifteen corners, seven Studio and eight Vanity; no extra or reordered server taxonomy", () => {
  assert.equal(policy.BO1_AYA_FASHION_CORNERS["Wardrobe Studio"].length, 7)
  assert.equal(policy.BO1_AYA_FASHION_CORNERS["Vanity Lounge"].length, 8)
  assert.equal(new Set(Object.values(policy.BO1_AYA_FASHION_CORNERS).flat()).size, 15)
  assert.ok(policy.bo1AyaFashionCornersValid(policy.BO1_AYA_FASHION_CORNERS))
  assert.equal(policy.bo1AyaFashionCornersValid({ ...policy.BO1_AYA_FASHION_CORNERS, other: [] }), false)
  assert.equal(policy.bo1AyaFashionChoice("Vanity Lounge", "Outerwear Lab"), false)
})
test("clear and ambiguous Top-2 are distinct from mandatory human approval", () => {
  assert.ok(policy.bo1AyaFashionClassificationValid(classification))
  const clear = { ...classification, second_prediction: { ...classification.second_prediction, score: .21 }, score_margin: .1, ambiguous: false, verification_status: "predicted_unverified" }
  assert.ok(policy.bo1AyaFashionClassificationValid(clear))
  assert.equal(policy.bo1AyaFashionClassificationValid({ ...clear, requires_human_validation: false }), false)
  assert.equal(policy.bo1AyaFashionClassificationValid({ ...classification, score_margin: .5 }), false)
  assert.equal(policy.bo1AyaFashionClassificationValid({ ...classification, score_semantics: "probability" }), false)
})
test("configuration version matches the real backend sha256-prefixed contract, never a bare hash", () => {
  assert.ok(policy.bo1AyaFashionClassificationValid(classification))
  for (const version of ["a".repeat(64), "sha256:" + "a".repeat(63), "sha256:" + "g".repeat(64), "SHA256:" + "a".repeat(64), ""]) {
    assert.equal(policy.bo1AyaFashionClassificationValid({ ...classification, config_version: version }), false)
  }
  assert.match(policy.bo1AyaFashionError(502), /could not verify/)
})
test("only consumed valid assignments enter galleries; pending, null and removed garments excluded", () => {
  const items = [{ metadata: { garment_id: id } }, { metadata: { garment_id: "other" } }]
  assert.equal(policy.bo1AyaFashionGroup(items, new Map([[id, review()]]), "Outerwear Lab").length, 0)
  assert.equal(policy.bo1AyaFashionGroup(items, new Map([[id, review("consumed")]]), "Outerwear Lab").length, 1)
  assert.deepEqual(policy.bo1AyaFashionGroup([], new Map([[id, review("consumed")]]), "Outerwear Lab"), [])
})
test("pending/rejected/expired/consumed contracts and expiry are enforced", () => {
  for (const status of ["pending", "rejected", "expired", "consumed"]) assert.ok(policy.bo1AyaFashionReviewValid(review(status)))
  assert.equal(policy.bo1AyaFashionCanDecide(review("rejected")), false)
  assert.equal(policy.bo1AyaFashionCanDecide({ ...review(), expires_at: "2000-01-01T00:00:00Z" }), false)
  assert.equal(policy.bo1AyaFashionReviewValid({ ...review(), final_corner: "Outerwear Lab" }), false)
  assert.equal(policy.bo1AyaFashionReviewValid({ ...review("consumed"), confirmed_at: null }), false)
  assert.equal(policy.bo1AyaFashionReviewValid({ ...review(), duplicate_snapshot: { status: "checked", candidates: [{}] } }), false)
})
test("HTTP errors distinguish network, expired, conflict and unavailable service", () => {
  const messages = [0, 404, 409, 410, 422, 503].map(policy.bo1AyaFashionError)
  assert.equal(new Set(messages).size, 6)
  assert.match(messages[0], /Connection/)
  assert.match(messages[3], /expired/)
})
test("strict decision projection preserves explicit consent and excludes prediction-only fields", () => {
  const rawChoice = { ...classification.prediction, unexpected: "must not cross API" }
  const body = policy.bo1AyaFashionDecisionPayload(review(), "approve", rawChoice, true)
  assert.equal(body.score, undefined); assert.equal(body.unexpected, undefined); assert.equal(body.action, undefined)
  assert.equal(body.decision, "approve"); assert.equal(body.acknowledge_duplicates, true)
  assert.throws(() => policy.bo1AyaFashionDecisionPayload(review(), "approve", rawChoice, false))
  assert.throws(() => policy.bo1AyaFashionDecisionPayload(review(), "approve", { universe: "Wardrobe Studio", corner: "Invalid" }, true))
  const refusal = policy.bo1AyaFashionDecisionPayload(review(), "reject", rawChoice, true)
  assert.equal(refusal.corner, undefined); assert.equal(refusal.acknowledge_duplicates, undefined)
})
