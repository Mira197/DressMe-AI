import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const read = name => readFileSync(new URL(`./${name}`, import.meta.url), "utf8")
const compile = source => ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const url = source => `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`
const suggestionUrl = url(compile(read("bo1_aya_suggestionPolicy.ts")))
const suggestions = await import(suggestionUrl)
const reviewSource = read("bo1_aya_scannerReview.ts")
const review = await import(url(compile(reviewSource).replace('"./bo1_aya_suggestionPolicy"', JSON.stringify(suggestionUrl))))
const policy = await import(url(compile(read("bo1_aya_scannerPolicy.ts"))))
const scanner = read("bo1_aya_SmartClosetScanner.tsx")
const css = read("bo1_aya_SmartClosetScanner.css")
const now = Date.parse("2030-01-01T12:00:00Z")
function draft() {
  // Synthetic data tests review logic only; no CLIP inference or real API.
  const analysis = {
    analysis_id: "synthetic-a", expires_at: "2030-01-01T13:00:00Z",
    ambiguous: true, abstained: false, predicted_category: "shirt",
    category_matches: [{ category: "shirt", score: .322 }, { category: "t_shirt", score: .267 }],
    attribute_suggestions: Object.fromEntries(Object.entries({
      color: "white", style: "formal", season: "spring", pattern: "solid", sleeve_length: "long", closure: "buttons",
    }).map(([key, value]) => [key, { predicted: null, ambiguous: true, method: "clip_cosine", matches: [{ value, score: .3 }] }])),
  }
  return { analysis, attributes: suggestions.bo1AyaInitialAttributes(analysis), confirmed: new Set(), status: "ready", selected: false }
}
const summary = d => review.bo1AyaScannerReviewSummary(d.analysis, d.attributes, d.confirmed)
const approve = (d, at = now) => ({ ...d, ...review.bo1AyaScannerValidateSuggestions(d.analysis, d.attributes, d.confirmed, d.status, at) })

test("Tout valider approves all seven valid uncertain proposals on one draft without changing model data", () => {
  const d = draft()
  const before = JSON.stringify(d.analysis)
  const approved = approve(d)
  assert.equal(approved.confirmed.size, 7)
  assert.equal(summary(approved).reviewed, 7)
  assert.equal(summary(approved).reviewable.length, 0)
  assert.deepEqual(approved.attributes, d.attributes)
  assert.equal(JSON.stringify(d.analysis), before)
  assert.equal(d.confirmed.size, 0)
})

test("missing, unknown and invalid values are never confirmed or invented", () => {
  const d = draft()
  Object.assign(d.attributes, { color: null, style: "unknown", season: "", pattern: "invented" })
  const approved = approve(d)
  for (const key of ["color", "style", "season", "pattern"]) {
    assert.equal(approved.confirmed.has(key), false)
    assert.equal(summary(approved).fields[key], "unknown")
    assert.equal(approved.attributes[key], d.attributes[key])
  }
  assert.equal(summary(approved).unknown, 4)
})

test("bulk review never selects or saves: global checkbox remains mandatory", () => {
  const approved = approve(draft())
  assert.equal(approved.selected, false)
  assert.equal(policy.bo1AyaScannerCanConfirm("ready", approved.selected, "shirt", [], false), false)
  assert.equal(policy.bo1AyaScannerCanConfirm("ready", true, "shirt", [], false), true)
  const handler = scanner.slice(scanner.indexOf("function validateSuggestions"), scanner.indexOf("function uncertainFields"))
  assert.doesNotMatch(handler, /confirmAdd|confirmSelected|fetch\(/)
  assert.doesNotMatch(reviewSource, /fetch\(|confirmAdd|wardrobeApi/)
})

test("editing an approved field revokes garment selection and displays corrected confirmation", () => {
  const approved = approve(draft())
  const change = policy.bo1AyaScannerReviewAttributes(approved.attributes, { ...approved.attributes, color: "blue" }, approved.confirmed, "color")
  assert.equal(change.selected, false)
  assert.equal(summary({ ...approved, ...change }).fields.color, "corrected")
})

test("drafts remain independent and approvals never transfer to another image", () => {
  const a = draft(), b = draft()
  b.analysis.analysis_id = "synthetic-b"
  approve(a)
  assert.equal(b.confirmed.size, 0)
  assert.equal(summary(b).reviewable.length, 7)
  assert.match(scanner, /current\.analysis\?\.analysis_id !== entry\.analysis\?\.analysis_id/)
})

test("expired, malformed expiry and inactive analyses cannot be bulk-approved", () => {
  assert.equal(approve(draft(), Date.parse("2030-01-01T13:00:00Z")).confirmed.size, 0)
  const malformed = draft()
  malformed.analysis.expires_at = "invalid"
  assert.equal(approve(malformed).confirmed.size, 0)
  for (const status of ["queued", "analyzing", "expired", "added", "ignored", "adding", "analysis_error"]) {
    assert.equal(approve({ ...draft(), status }).confirmed.size, 0)
  }
})

test("reanalyzing clears old approvals before receiving the new analysis", () => {
  const reset = scanner.slice(scanner.indexOf("for (const entry of targets)"), scanner.indexOf("setBusy(true)"))
  assert.match(reset, /confirmed: new Set\(\)/)
  assert.match(reset, /analysis: undefined/)
  assert.match(reset, /selected: false/)
  assert.match(scanner, /const confirmed = new Set<AttributeKey>\(\)/)
})

test("Radar warnings survive review, including probable duplicates and unavailable checks", () => {
  const d = draft()
  d.analysis.duplicate_candidates = [{ relation: "probable_duplicate", uncertain: true }]
  d.analysis.duplicate_check_status = "unavailable"
  const approved = approve(d)
  assert.deepEqual(approved.analysis, d.analysis)
  assert.equal(approved.confirmed.size, 7)
  assert.match(scanner, /review similar items before adding/)
  assert.match(scanner, /could not check similar items/i)
})

test("review progress counts human approvals, not model confidence; unknowns remain visible", () => {
  const d = draft()
  d.analysis.ambiguous = false
  d.analysis.abstained = false
  d.analysis.predicted_category = "shirt"
  d.attributes.color = null
  const before = summary(d)
  assert.equal(before.fields.category, "predicted")
  assert.equal(before.reviewed, 0)
  const after = summary(approve(d))
  assert.equal(after.reviewed, 5)
  assert.equal(after.total, 7)
  assert.equal(after.unknown, 1)
  assert.equal(after.fields.category, "predicted")
})

test("non-applicable fields do not inflate progress or become batch-confirmed", () => {
  const d = draft()
  d.attributes.category = "jeans"
  d.attributes.sleeve_length = "not_applicable"
  d.attributes.closure = "not_applicable"
  const approved = approve(d)
  assert.equal(summary(approved).total, 5)
  assert.equal(summary(approved).fields.sleeve_length, "not_applicable")
  assert.equal(approved.confirmed.has("sleeve_length"), false)
})

test("analysis progress includes terminal errors but never labels queued work as complete", () => {
  assert.deepEqual(review.bo1AyaScannerAnalysisProgress([]), { completed: 0, total: 0 })
  assert.deepEqual(review.bo1AyaScannerAnalysisProgress(["queued", "analyzing", "ready", "analysis_error", "added"]), { completed: 3, total: 5 })
  assert.match(scanner, /analyses complete/)
  assert.match(scanner, /attributes reviewed by you/)
  assert.match(scanner, /selectedCount} reviewed item\(s\)/)
})

test("French labels preserve contract values, disabled reasons and keyboard-accessible controls", () => {
  assert.equal(review.bo1AyaScannerValueLabel("white"), "White")
  assert.equal(review.bo1AyaScannerValueLabel(null), "Unknown")
  assert.equal(review.bo1AyaScannerValueLabel("unrecognized"), "Value not recognized")
  assert.match(scanner, /disabled=\{busy \|\| expired \|\| !review!\.reviewable.length\}/)
  assert.match(scanner, /No uncertain suggestions are available/)
  assert.match(scanner, /I have reviewed this item and want to add it/)
  assert.match(scanner, /aria-describedby=/)
  assert.match(scanner, /aria-label="Photo review progress"/)
  assert.match(scanner, /event\.key !== "Tab"/)
  assert.match(scanner, /previousFocus\?\.focus\(\)/)
  assert.match(css, /:focus-visible/)
  assert.match(css, /prefers-reduced-motion/)
  assert.match(css, /@media \(max-width: 420px\)/)
  assert.match(css, /min-height: 0/)
  assert.match(css, /flex-shrink: 0/)
})
