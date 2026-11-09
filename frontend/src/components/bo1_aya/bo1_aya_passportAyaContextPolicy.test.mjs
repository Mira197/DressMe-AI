import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_passportAyaContextPolicy.ts", import.meta.url),
  "utf8",
)
const displaySource = readFileSync(new URL("./bo1_aya_passportPolicy.ts", import.meta.url), "utf8")
const display = ts.transpileModule(displaySource, { compilerOptions: {
  module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022,
} }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace("./bo1_aya_passportPolicy", `data:text/javascript;base64,${Buffer.from(display).toString("base64")}`)
const {
  bo1AyaBuildTargetLabel,
  bo1AyaValidateTargetId,
  bo1AyaBuildPassportTarget,
  bo1AyaIsTargetStale,
  bo1AyaTargetIndicatorText,
  bo1AyaChatPlaceholder,
  bo1AyaTargetResponseIsCurrent,
} = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

const UUID_1 = "f67134f7-a6c4-4f88-b30c-a869a040dc00"
const UUID_2 = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"

function makeGarment(overrides = {}) {
  return {
    metadata: {
      garment_id: UUID_1,
      category: "jacket",
      color: "black",
      style: "casual",
      season: "all_seasons",
      pattern: "solid",
      sleeve_length: "long",
      closure: "zipper",
      attribute_provenance: { category: "confirmed", color: "predicted" },
      ...overrides,
    },
    indexing_status: "indexed",
    updated_at: "2025-02-10T12:00:00Z",
    image_url: `/api/bo1-aya/garments/${UUID_1}/image`,
  }
}

// --- Label construction ---

test("label uses color + category when both are meaningful", () => {
  const label = bo1AyaBuildTargetLabel(makeGarment())
  assert.equal(label, "Jacket · Black")
  assert.ok(!label.includes(UUID_1))
})

test("label falls back to category when color is unknown or absent", () => {
  assert.equal(bo1AyaBuildTargetLabel(makeGarment({ color: null })), "Jacket")
  assert.equal(bo1AyaBuildTargetLabel(makeGarment({ color: "unknown" })), "Jacket")
  assert.equal(bo1AyaBuildTargetLabel(makeGarment({ color: "not_applicable" })), "Jacket")
})

// --- ID validation ---

test("validateTargetId accepts well-formed UUIDs only", () => {
  assert.equal(bo1AyaValidateTargetId(UUID_1), true)
  assert.equal(bo1AyaValidateTargetId(UUID_1.toUpperCase()), true)
  assert.equal(bo1AyaValidateTargetId("not-a-uuid"), false)
  assert.equal(bo1AyaValidateTargetId(""), false)
  assert.equal(bo1AyaValidateTargetId(null), false)
  assert.equal(bo1AyaValidateTargetId(42), false)
})

// --- Target building ---

test("buildPassportTarget returns a valid target for a correct garment", () => {
  const target = bo1AyaBuildPassportTarget(makeGarment())
  assert.ok(target !== null)
  assert.equal(target.garmentId, UUID_1.toLowerCase())
  assert.equal(target.label, "Jacket · Black")
  assert.ok(!target.label.includes(UUID_1))
})

test("late responses remain stale after target change, removal, and A-to-B-to-A", async () => {
  let resolve
  const pending = new Promise((done) => { resolve = done })
  const sent = { id: UUID_1, revision: 1 }
  let current = { id: UUID_2, revision: 2 }
  const response = pending.then(() => bo1AyaTargetResponseIsCurrent(sent.id, current.id, sent.revision, current.revision))
  current = { id: UUID_1, revision: 3 }
  resolve()
  assert.equal(await response, false)
  assert.equal(bo1AyaTargetResponseIsCurrent(UUID_1, null), false)
  assert.equal(bo1AyaTargetResponseIsCurrent(null, UUID_1), false)
  assert.equal(bo1AyaTargetResponseIsCurrent(null, null), true)
})

test("UUIDs embedded in stored labels are masked on all target surfaces", () => {
  const target = bo1AyaBuildPassportTarget(makeGarment({ color: `blue ${UUID_2}` }))
  assert.ok(!target.label.includes(UUID_2))
  assert.ok(!bo1AyaTargetIndicatorText({ ...target, label: UUID_2 }).includes(UUID_2))
  assert.ok(!bo1AyaChatPlaceholder(false, { ...target, label: UUID_2 }).includes(UUID_2))
})

test("buildPassportTarget returns null for a malformed or blank garment_id", () => {
  assert.equal(bo1AyaBuildPassportTarget(makeGarment({ garment_id: "not-a-uuid" })), null)
  assert.equal(bo1AyaBuildPassportTarget(makeGarment({ garment_id: "" })), null)
})

// --- Staleness detection ---

test("isTargetStale returns false when the garment is in the active list", () => {
  const target = { garmentId: UUID_1, label: "black jacket" }
  assert.equal(bo1AyaIsTargetStale(target, [UUID_1, UUID_2]), false)
  assert.equal(bo1AyaIsTargetStale(target, [UUID_1.toUpperCase()]), false)
})

test("isTargetStale returns true when the garment has been removed", () => {
  const target = { garmentId: UUID_1, label: "black jacket" }
  assert.equal(bo1AyaIsTargetStale(target, [UUID_2]), true)
  assert.equal(bo1AyaIsTargetStale(target, []), true)
})

test("isTargetStale returns false for a null target", () => {
  assert.equal(bo1AyaIsTargetStale(null, [UUID_1]), false)
})

// --- Indicator text ---

test("targetIndicatorText shows label without UUID when a target is set", () => {
  const target = { garmentId: UUID_1, label: "black jacket" }
  const text = bo1AyaTargetIndicatorText(target)
  assert.ok(text.includes("black jacket"))
  assert.ok(!text.includes(UUID_1))
})

test("targetIndicatorText returns null when no target", () => {
  assert.equal(bo1AyaTargetIndicatorText(null), null)
})

// --- Placeholder text ---

test("chatPlaceholder: pending beats target", () => {
  const target = { garmentId: UUID_1, label: "black jacket" }
  const text = bo1AyaChatPlaceholder(true, target)
  assert.ok(text.toLowerCase().includes("confirm"))
})

test("chatPlaceholder references target label when garment is selected", () => {
  const target = { garmentId: UUID_1, label: "black jacket" }
  const text = bo1AyaChatPlaceholder(false, target)
  assert.ok(text.includes("black jacket"))
  assert.ok(!text.includes(UUID_1))
})

test("chatPlaceholder is generic when no target and no pending confirmation", () => {
  const text = bo1AyaChatPlaceholder(false, null)
  assert.ok(text.length > 0)
  const uuidRe = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i
  assert.ok(!uuidRe.test(text))
})

// --- No UUID leak across all surfaces ---

test("no Phase 6D user-facing surface leaks a UUID", () => {
  const target = bo1AyaBuildPassportTarget(makeGarment())
  assert.ok(target !== null)
  const uuidRe = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i
  assert.ok(!uuidRe.test(target.label))
  assert.ok(!uuidRe.test(bo1AyaTargetIndicatorText(target) ?? ""))
  assert.ok(!uuidRe.test(bo1AyaChatPlaceholder(false, target)))
})
