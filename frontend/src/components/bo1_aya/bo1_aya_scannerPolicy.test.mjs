import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const seasonPolicyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL('../../pages/bo1_aya_seasonPolicy.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText).toString('base64')
const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_scannerPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/(?:\.\.\/)*pages\/bo1_aya_seasonPolicy/g, seasonPolicyUrl)
const policy = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)
const scannerSource = readFileSync(
  new URL("./bo1_aya_SmartClosetScanner.tsx", import.meta.url),
  "utf8",
)

const suggestionSource = readFileSync(
  new URL("./bo1_aya_suggestionPolicy.ts", import.meta.url), "utf8",
)
const suggestions = await import(`data:text/javascript;base64,${Buffer.from(
  ts.transpileModule(suggestionSource, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/(?:\.\.\/)*pages\/bo1_aya_seasonPolicy/g, seasonPolicyUrl),
).toString("base64")}`)

// Synthetic analysis: these tests exercise review decisions, not CLIP quality.
const analysis = {
    ambiguous: true, abstained: false, predicted_category: "shirt",
  category_matches: [{ category: "shirt", score: .322 }, { category: "t_shirt", score: .267 }],
  attribute_suggestions: Object.fromEntries(Object.entries({
    color: "white", style: "formal", season: "spring", pattern: "solid",
    sleeve_length: "long", closure: "buttons",
  }).map(([key, value]) => [key, {
    predicted: key === "season" ? value : null, ambiguous: true, method: "clip",
    matches: [{ value, score: .3 }],
  }])),
}
function outstanding(state) {
  const map = suggestions.bo1AyaGetUncertaintyMap(analysis, state.attributes)
  return Object.keys(map).filter(key => map[key].isUncertain && !state.confirmed.has(key))
}
function proposed() {
  return { attributes: suggestions.bo1AyaInitialAttributes(analysis), confirmed: new Set(), selected: false }
}
function review(state, key, value = state.attributes[key]) {
  return policy.bo1AyaScannerReviewAttributes(
    state.attributes, { ...state.attributes, [key]: value }, state.confirmed, key,
  )
}

test("an uncertain preselected proposal can be explicitly confirmed without changing its value", () => {
  const state = proposed()
  assert.ok(outstanding(state).includes("color"))
  const reviewed = review(state, "color")
  assert.equal(reviewed.attributes.color, "white")
  assert.ok(!outstanding(reviewed).includes("color"))
  assert.equal(state.confirmed.size, 0, "state is not mutated")
  assert.equal(reviewed.selected, false, "attribute approval is not garment selection")
})

test("each of the seven proposals needs review before the garment checkbox is eligible", () => {
  let state = proposed()
  assert.equal(outstanding(state).length, 7)
  for (const key of Object.keys(state.attributes)) {
    assert.equal(policy.bo1AyaScannerCanSelect("ready", state.attributes.category, outstanding(state), false), false)
    state = review(state, key)
  }
  assert.equal(policy.bo1AyaScannerCanSelect("ready", state.attributes.category, outstanding(state), false), true)
  assert.equal(policy.bo1AyaScannerCanConfirm("ready", false, state.attributes.category, [], false), false)
  assert.equal(policy.bo1AyaScannerCanConfirm("ready", true, state.attributes.category, [], false), true)
})

test("a corrected value is explicitly reviewed and requires renewed garment selection", () => {
  const state = { ...proposed(), selected: true }
  const corrected = review(state, "color", "blue")
  assert.equal(corrected.attributes.color, "blue")
  assert.ok(corrected.confirmed.has("color"))
  assert.equal(corrected.selected, false)
  assert.ok(!outstanding(corrected).includes("color"))
})

test("optional Unknown remains null; Unknown category still prevents selection and submission", () => {
  let state = proposed()
  for (const key of Object.keys(state.attributes)) state = review(state, key)
  state = review(state, "season", null)
  assert.equal(state.attributes.season, null)
  assert.deepEqual(outstanding(state), [])
  assert.equal(policy.bo1AyaScannerCanSelect("ready", "shirt", [], false), true)
  state = review(state, "category", "")
  assert.equal(policy.bo1AyaScannerCanSelect("ready", state.attributes.category, outstanding(state), false), false)
  assert.equal(policy.bo1AyaScannerCanConfirm("ready", true, "", [], false), false)
})

test("dependent suggestions replaced by a category edit cannot inherit approval of old values", () => {
  const state = proposed()
  state.confirmed.add("closure")
  state.confirmed.add("sleeve_length")
  const next = policy.bo1AyaScannerReviewAttributes(state.attributes, {
    ...state.attributes, category: "jeans", closure: "not_applicable", sleeve_length: "not_applicable",
  }, state.confirmed, "category")
  assert.ok(next.confirmed.has("category"))
  assert.ok(!next.confirmed.has("closure"))
  assert.ok(!next.confirmed.has("sleeve_length"))
})

test("duplicate warnings are advisory and never replace human attribute and garment review", () => {
  for (const relation of ["probable_duplicate", "very_similar", "uncertain"]) {
    const state = { ...proposed(), duplicate_candidates: [{ relation }] }
    assert.equal(policy.bo1AyaScannerCanSelect("ready", "shirt", outstanding(state), false), false)
    let reviewed = state
    for (const key of Object.keys(state.attributes)) reviewed = review(reviewed, key)
    assert.equal(policy.bo1AyaScannerCanSelect("ready", "shirt", outstanding(reviewed), false), true)
    assert.equal(policy.bo1AyaScannerCanConfirm("ready", true, "shirt", outstanding(reviewed), false), true)
  }
})

test("review eligibility cannot bypass expiration or an inactive analysis", () => {
  assert.equal(policy.bo1AyaScannerCanSelect("ready", "shirt", [], true), false)
  for (const status of ["queued", "analyzing", "expired", "ignored", "added", "adding", "analysis_error"]) {
    assert.equal(policy.bo1AyaScannerCanSelect(status, "shirt", [], false), false)
  }
})

test("Scanner wires dedicated attribute approval and selection-independent checkbox eligibility", () => {
  assert.match(scannerSource, /Confirm This Value/)
  assert.match(scannerSource, /current\.attributes, current\.attributes, current\.confirmed, key/)
  assert.match(scannerSource, /const canSelect = bo1AyaScannerCanSelect\(/)
  assert.match(scannerSource, /disabled=\{busy \|\| !canSelect\}/)
  assert.doesNotMatch(scannerSource, /disabled=\{busy \|\| !canAdd\}/)
})

test("scanner validates API-aligned image MIME, extension and 25 MiB size limit", () => {
  assert.equal(
    policy.bo1AyaValidateScannerFile({
      name: "jacket.JPG",
      type: "image/jpeg",
      size: 12,
    }),
    null,
  )
  assert.match(
    policy.bo1AyaValidateScannerFile({
      name: "jacket.png",
      type: "image/jpeg",
      size: 12,
    }),
    /valid/,
  )
  assert.match(
    policy.bo1AyaValidateScannerFile({
      name: "jacket.gif",
      type: "image/gif",
      size: 12,
    }),
    /valid/,
  )
  assert.match(
    policy.bo1AyaValidateScannerFile({
      name: "empty.webp",
      type: "image/webp",
      size: 0,
    }),
    /empty/,
  )
  assert.match(
    policy.bo1AyaValidateScannerFile({
      name: "large.png",
      type: "image/png",
      size: 25 * 1024 * 1024 + 1,
    }),
    /25 MB/,
  )
})

test("limited scanner jobs never exceed concurrency and keep result order despite out-of-order completion", async () => {
  let active = 0
  let peak = 0
  const jobs = [30, 5, 15, 1].map((delay, index) => async () => {
    active += 1
    peak = Math.max(peak, active)
    await new Promise((resolve) => setTimeout(resolve, delay))
    active -= 1
    return index
  })
  assert.deepEqual(await policy.bo1AyaRunLimited(jobs, 2), [0, 1, 2, 3])
  assert.equal(peak, 2)
})

test("only an explicitly selected, reviewed, active analysis can be submitted", () => {
  assert.equal(
    policy.bo1AyaScannerCanConfirm("ready", true, "jacket", [], false),
    true,
  )
  assert.equal(
    policy.bo1AyaScannerCanConfirm("ready", false, "jacket", [], false),
    false,
  )
  assert.equal(
    policy.bo1AyaScannerCanConfirm("ready", true, "", [], false),
    false,
  )
  assert.equal(
    policy.bo1AyaScannerCanConfirm("ready", true, "jacket", ["color"], false),
    false,
  )
  assert.equal(
    policy.bo1AyaScannerCanConfirm("ready", true, "jacket", [], true),
    false,
  )
  assert.equal(
    policy.bo1AyaScannerCanConfirm("analyzing", true, "jacket", [], false),
    false,
  )
})

test("duplicate labels state that probability-like wording is heuristic and alternatives remain distinct", () => {
  assert.match(policy.bo1AyaRelationLabel("probable_duplicate"), /heuristique/)
  assert.equal(
    policy.bo1AyaRelationLabel("very_similar"),
    "Very similar item",
  )
  assert.equal(policy.bo1AyaRelationLabel("distinct"), "Visuellement distinct")
  assert.equal(
    policy.bo1AyaRelationLabel("uncertain"),
    "Comparaison incertaine",
  )
})

test("closed or superseded requests cannot update scanner rows; technical garment IDs are not rendered as text", () => {
  assert.equal(policy.bo1AyaScannerRequestIsCurrent(true, 4, 4), true)
  assert.equal(policy.bo1AyaScannerRequestIsCurrent(true, 3, 4), false)
  assert.equal(policy.bo1AyaScannerRequestIsCurrent(false, 4, 4), false)
  const references = scannerSource
    .split("\n")
    .filter((line) => line.includes("candidate.garment.garment_id"))
  assert.equal(references.length, 2)
  assert.ok(
    references.every(
      (line) => line.includes("imageUrl(") || line.includes("key={"),
    ),
  )
})

test("scanner offers individual selection, one active submit guard, keyboard dismissal and reduced motion", () => {
  const css = readFileSync(
    new URL("./bo1_aya_SmartClosetScanner.css", import.meta.url),
    "utf8",
  )
  assert.match(scannerSource, /multiple accept=/)
  assert.match(scannerSource, /Add Reviewed Items/)
  assert.match(scannerSource, /if \(addLockRef\.current\) return/)
  assert.match(scannerSource, /event\.key === "Escape"/)
  assert.match(scannerSource, /event\.key !== "Tab"/)
  assert.match(scannerSource, /duplicate_check_status === "unavailable"/)
  assert.match(css, /prefers-reduced-motion/)
})
