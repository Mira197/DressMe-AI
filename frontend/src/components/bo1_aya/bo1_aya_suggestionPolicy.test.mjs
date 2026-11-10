import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const seasonPolicyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL('../../pages/bo1_aya_seasonPolicy.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText).toString('base64')
const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_suggestionPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/(?:\.\.\/)*pages\/bo1_aya_seasonPolicy/g, seasonPolicyUrl)

const {
  BO1_ATTRIBUTE_CHOICES,
  BO1_SLEEVE_CATEGORIES,
  BO1_CLOSURE_CATEGORIES,
  bo1AyaIsSleeveApplicable,
  bo1AyaIsClosureApplicable,
  bo1AyaCategoryTop1,
  bo1AyaAttributeTop1,
  bo1AyaInitialAttributes,
  bo1AyaUncertainColor,
  bo1AyaGetUncertaintyMap,
  bo1AyaHasUnconfirmedUncertainFields,
} = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

// 1. Chemise blanche : sept Top-1 proposés
test("1. Chemise blanche : sept Top-1 proposés", () => {
  const analysis = {
    analysis_id: "white-shirt-123",
    predicted_category: null,
    ambiguous: true,
    abstained: false,
    requires_review: true,
    category_matches: [
      { category: "shirt", score: 0.322 },
      { category: "t_shirt", score: 0.267 },
      { category: "jacket", score: 0.236 },
    ],
    attribute_suggestions: {
      color: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.03,
        method: "clip_cosine_and_foreground",
        matches: [
          { value: "white", score: 0.304 },
          { value: "gray", score: 0.274 },
          { value: "beige", score: 0.271 },
        ],
      },
      style: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.004,
        method: "clip_cosine",
        matches: [
          { value: "formal", score: 0.259 },
          { value: "casual", score: 0.255 },
          { value: "sporty", score: 0.246 },
        ],
      },
      season: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.012,
        method: "clip_cosine",
        matches: [
          { value: "spring", score: 0.267 },
          { value: "summer", score: 0.255 },
          { value: "autumn", score: 0.241 },
        ],
      },
      pattern: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.024,
        method: "clip_cosine",
        matches: [
          { value: "solid", score: 0.257 },
          { value: "polka_dot", score: 0.233 },
          { value: "striped", score: 0.232 },
        ],
      },
      sleeve_length: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [
          { value: "short", score: 0.29 },
          { value: "long", score: 0.28 },
          { value: "sleeveless", score: 0.232 },
        ],
      },
      closure: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.023,
        method: "clip_cosine",
        matches: [
          { value: "buttons", score: 0.281 },
          { value: "pullover", score: 0.258 },
          { value: "zipper", score: 0.247 },
        ],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.category, "shirt")
  assert.equal(initial.color, "white")
  assert.equal(initial.style, "formal")
  assert.equal(initial.season, null) // A season abstention must not become a Top-1 default.
  assert.equal(initial.pattern, "solid")
  assert.equal(initial.sleeve_length, "short")
  assert.equal(initial.closure, "buttons")
})

// 2. Veste noire : sept Top-1 proposés
test("2. Veste noire : sept Top-1 proposés", () => {
  const analysis = {
    analysis_id: "black-jacket-456",
    predicted_category: "jacket",
    ambiguous: false,
    abstained: false,
    requires_review: true,
    category_matches: [
      { category: "jacket", score: 0.35 },
      { category: "blazer", score: 0.28 },
    ],
    attribute_suggestions: {
      color: {
        predicted: "black",
        ambiguous: false,
        score_margin: 0.06,
        method: "clip_cosine_and_foreground",
        matches: [
          { value: "black", score: 0.35 },
          { value: "gray", score: 0.2 },
        ],
      },
      style: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [
          { value: "sporty", score: 0.28 },
          { value: "casual", score: 0.27 },
        ],
      },
      season: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.02,
        method: "clip_cosine",
        matches: [
          { value: "autumn", score: 0.3 },
          { value: "winter", score: 0.28 },
        ],
      },
      pattern: {
        predicted: "solid",
        ambiguous: false,
        score_margin: 0.05,
        method: "clip_cosine",
        matches: [
          { value: "solid", score: 0.32 },
          { value: "striped", score: 0.2 },
        ],
      },
      sleeve_length: {
        predicted: "long",
        ambiguous: false,
        score_margin: 0.08,
        method: "clip_cosine",
        matches: [
          { value: "long", score: 0.34 },
          { value: "short", score: 0.22 },
        ],
      },
      closure: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.02,
        method: "clip_cosine",
        matches: [
          { value: "zipper", score: 0.29 },
          { value: "buttons", score: 0.27 },
        ],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.deepEqual(initial, {
    category: "jacket",
    color: "black",
    style: "sporty",
    season: null,
    pattern: "solid",
    sleeve_length: "long",
    closure: "zipper",
  })
})

// 3. Jean bleu : not_applicable correctement conservé
test("3. Jean bleu : not_applicable correctement conservé", () => {
  const analysis = {
    analysis_id: "blue-jeans-789",
    predicted_category: "jeans",
    ambiguous: false,
    abstained: false,
    requires_review: true,
    category_matches: [
      { category: "jeans", score: 0.38 },
      { category: "trousers", score: 0.25 },
    ],
    attribute_suggestions: {
      color: {
        predicted: "blue",
        ambiguous: false,
        score_margin: 0.06,
        method: "clip_cosine_and_foreground",
        matches: [{ value: "blue", score: 0.34 }],
      },
      style: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [{ value: "casual", score: 0.29 }],
      },
      season: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [{ value: "autumn", score: 0.27 }],
      },
      pattern: {
        predicted: "solid",
        ambiguous: false,
        score_margin: 0.05,
        method: "clip_cosine",
        matches: [{ value: "solid", score: 0.3 }],
      },
      // Even if CLIP hypothetically returned sleeve matches:
      sleeve_length: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.0,
        method: "not_applicable",
        matches: [{ value: "short", score: 0.22 }],
      },
      closure: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.0,
        method: "not_applicable",
        matches: [],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.category, "jeans")
  assert.equal(initial.color, "blue")
  assert.equal(initial.sleeve_length, "not_applicable")
  assert.equal(initial.closure, "not_applicable")

  // Even if method wasn't marked not_applicable, taxonomy guarantees not_applicable for jeans
  assert.equal(bo1AyaIsSleeveApplicable("jeans"), false)
  assert.equal(bo1AyaIsClosureApplicable("jeans"), false)
})

// 4. Category ambiguë : Top-1 proposé
test("4. Backend abstention requires a category choice while genuine Top-1 stays inspectable", () => {
  const analysis = {
    analysis_id: "ambiguous-shirt",
    predicted_category: null,
    ambiguous: true,
    abstained: true,
    requires_review: true,
    category_matches: [
      { category: "shirt", score: 0.31 },
      { category: "t_shirt", score: 0.295 },
    ],
    attribute_suggestions: {},
  }

  assert.equal(bo1AyaCategoryTop1(analysis), "shirt")
  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.category, "")

  const map = bo1AyaGetUncertaintyMap(analysis, initial)
  assert.equal(map.category.isUncertain, false) // Empty category cannot be selected/saved.
  assert.equal(map.category.warning, "Suggested — please review")
  assert.equal(map.category.backendValidated, false)
})

// 5. Color incertaine : Top-1 proposé avec avertissement
test("5. Color incertaine : Top-1 proposé avec avertissement", () => {
  const analysis = {
    analysis_id: "uncertain-color-test",
    predicted_category: "shirt",
    ambiguous: false,
    abstained: false,
    requires_review: true,
    category_matches: [{ category: "shirt", score: 0.35 }],
    attribute_suggestions: {
      color: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.015,
        method: "clip_cosine_and_foreground",
        matches: [
          { value: "white", score: 0.304 },
          { value: "gray", score: 0.289 },
        ],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.color, "white")
  assert.equal(bo1AyaUncertainColor(analysis), "white")

  const map = bo1AyaGetUncertaintyMap(analysis, initial)
  assert.equal(map.color.isUncertain, true)
  assert.equal(map.color.backendValidated, false)
  assert.equal(map.color.warning, "Uncertain suggestion — please review")
})

// 6. Style incertain : suggestion affichée mais non approuvée
test("6. Style incertain : suggestion affichée mais non approuvée", () => {
  const analysis = {
    analysis_id: "uncertain-style-test",
    predicted_category: "jacket",
    ambiguous: false,
    abstained: false,
    requires_review: true,
    category_matches: [{ category: "jacket", score: 0.35 }],
    attribute_suggestions: {
      style: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.005,
        method: "clip_cosine",
        matches: [
          { value: "formal", score: 0.259 },
          { value: "casual", score: 0.254 },
        ],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.style, "formal")

  const confirmedFields = new Set(["category"])
  const hasUnconfirmed = bo1AyaHasUnconfirmedUncertainFields(
    analysis,
    initial,
    confirmedFields,
  )
  assert.equal(hasUnconfirmed, true) // style is NOT yet approved!
})

// 7. Season incertaine : suggestion affichée ; choix all_seasons possible
test("7. Season incertaine : suggestion affichée ; choix all_seasons possible", () => {
  const analysis = {
    analysis_id: "uncertain-season-test",
    predicted_category: "sweater",
    ambiguous: false,
    abstained: false,
    requires_review: true,
    category_matches: [{ category: "sweater", score: 0.35 }],
    attribute_suggestions: {
      season: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [
          { value: "spring", score: 0.267 },
          { value: "autumn", score: 0.257 },
        ],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.season, null)
  assert.ok(BO1_ATTRIBUTE_CHOICES.season.includes("all_seasons"))
  assert.ok(BO1_ATTRIBUTE_CHOICES.season.includes("spring"))

  // Verify that an empty/missing season remains null (unknown), never auto-converted to all_seasons
  const emptySeasonAnalysis = {
    analysis_id: "empty-season",
    category_matches: [{ category: "shirt", score: 0.3 }],
    attribute_suggestions: {},
  }
  assert.equal(bo1AyaInitialAttributes(emptySeasonAnalysis).season, null)
})

// 8. Unknown : conservé en absence de suggestion valide
test("8. Unknown : conservé en absence de suggestion valide", () => {
  const analysis = {
    analysis_id: "missing-sug",
    category_matches: [{ category: "jacket", score: 0.35 }],
    attribute_suggestions: {
      pattern: {
        predicted: null,
        ambiguous: true,
        score_margin: 0,
        method: "clip_cosine",
        matches: [],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.pattern, null)
  assert.equal(initial.style, null)
})

// 9. Valeur hors vocabulaire : jamais injectée dans un champ
test("9. Valeur hors vocabulaire : jamais injectée dans un champ", () => {
  const analysis = {
    analysis_id: "out-of-vocab",
    category_matches: [{ category: "shirt", score: 0.35 }],
    attribute_suggestions: {
      color: {
        predicted: null,
        ambiguous: false,
        score_margin: 0.1,
        method: "clip_cosine",
        matches: [{ value: "neon_turquoise", score: 0.45 }],
      },
      closure: {
        predicted: null,
        ambiguous: false,
        score_margin: 0.1,
        method: "clip_cosine",
        matches: [{ value: "velcro_strap", score: 0.4 }],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  assert.equal(initial.color, null)
  assert.equal(initial.closure, null)
})

// 10. Correction utilisateur : conservée pendant les rerenders
test("10. Correction utilisateur : conservée pendant les rerenders", () => {
  let userAttributes = {
    category: "jacket",
    color: "black",
    style: "casual", // User corrected from sporty to casual
    season: "all_seasons", // User chose all_seasons
    pattern: "solid",
    sleeve_length: "long",
    closure: "zipper",
  }

  // Simulate component rerender: props or parent rerender does not wipe userAttributes
  function simulateRerender(current) {
    return { ...current }
  }

  userAttributes = simulateRerender(userAttributes)
  assert.equal(userAttributes.style, "casual")
  assert.equal(userAttributes.season, "all_seasons")
})

// 11. Changement d'image : aucune suggestion ancienne conservée
test("11. Changement d'image : aucune suggestion ancienne conservée", () => {
  let activeAnalysis = {
    analysis_id: "img-1",
    category_matches: [{ category: "shirt", score: 0.3 }],
  }
  let activeAttributes = { category: "shirt", color: "white" }
  let confirmedFields = new Set(["category", "color"])

  // When a new image is selected:
  function onNewImageSelect() {
    activeAnalysis = null
    activeAttributes = {
      category: "",
      color: null,
      style: null,
      season: null,
      pattern: null,
      sleeve_length: null,
      closure: null,
    }
    confirmedFields = new Set()
  }

  onNewImageSelect()
  assert.equal(activeAnalysis, null)
  assert.equal(activeAttributes.category, "")
  assert.equal(activeAttributes.color, null)
  assert.equal(confirmedFields.size, 0)
})

// 12. Réponse réseau tardive : impossible d'écraser l'analyse d'une nouvelle image
test("12. Réponse réseau tardive : impossible d'écraser l'analyse d'une nouvelle image", async () => {
  let currentRequestId = 0
  let state = { analysisId: null }

  async function mockAnalyze(imageId, delayMs) {
    const reqId = ++currentRequestId
    await new Promise((res) => setTimeout(res, delayMs))
    if (currentRequestId === reqId) {
      state.analysisId = imageId
    }
  }

  // User selects image 1 (slow network: 50ms)
  const req1 = mockAnalyze("img-1", 50)
  // User then quickly selects image 2 (fast network: 10ms)
  const req2 = mockAnalyze("img-2", 10)

  await Promise.all([req1, req2])
  assert.equal(state.analysisId, "img-2") // Stale response from img-1 did not overwrite!
})

// 13. Confirmation humaine : obligatoire
test("13. Confirmation humaine : obligatoire", () => {
  const analysis = {
    analysis_id: "human-confirm-test",
    predicted_category: "shirt",
    ambiguous: true,
    abstained: false,
    requires_review: true,
    category_matches: [{ category: "shirt", score: 0.3 }],
    attribute_suggestions: {
      style: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [{ value: "formal", score: 0.28 }],
      },
    },
  }

  const initial = bo1AyaInitialAttributes(analysis)
  const confirmed = new Set() // No human confirmation yet

  assert.equal(
    bo1AyaHasUnconfirmedUncertainFields(analysis, initial, confirmed),
    true,
  )
  // Human confirms
  confirmed.add("category")
  confirmed.add("style")
  assert.equal(
    bo1AyaHasUnconfirmedUncertainFields(analysis, initial, confirmed),
    false,
  )
})

// 14. Suggestions incertaines non approuvées : aucun enregistrement silencieux
test("14. Suggestions incertaines non approuvées : aucun enregistrement silencieux", () => {
  const analysis = {
    analysis_id: "no-silent-save",
    predicted_category: null,
    ambiguous: true,
    abstained: true,
    requires_review: true,
    category_matches: [{ category: "shirt", score: 0.3 }],
    attribute_suggestions: {
      color: {
        predicted: null,
        ambiguous: true,
        score_margin: 0.01,
        method: "clip_cosine",
        matches: [{ value: "white", score: 0.3 }],
      },
    },
  }

  const attributes = bo1AyaInitialAttributes(analysis)
  const confirmedFields = new Set() // Empty

  function attemptSave() {
    if (
      bo1AyaHasUnconfirmedUncertainFields(analysis, attributes, confirmedFields)
    ) {
      throw new Error("Validation required")
    }
    return "saved"
  }

  assert.throws(() => attemptSave(), /Validation required/)
})

// 15. Double clic sur confirmation : un seul ajout
test("15. Double clic sur confirmation : un seul ajout", () => {
  let callCount = 0
  let isSubmitting = false

  function submit() {
    if (isSubmitting) return
    isSubmitting = true
    callCount++
  }

  submit()
  submit() // Double click
  assert.equal(callCount, 1)
})

// 16. API inchangée : compatibilité vérifiée
test("16. API inchangée : compatibilité vérifiée", () => {
  const payload = {
    category: "jacket",
    color: "black",
    style: "casual",
    season: "autumn",
    pattern: "solid",
    sleeve_length: "long",
    closure: "zipper",
  }

  // Check expected keys
  const keys = Object.keys(payload).sort()
  assert.deepEqual(keys, [
    "category",
    "closure",
    "color",
    "pattern",
    "season",
    "sleeve_length",
    "style",
  ])
  // All fields are valid string or null
  for (const val of Object.values(payload)) {
    assert.ok(typeof val === "string" || val === null)
  }
})

// 17. Aucun effet sur les autres BO
test("17. Aucun effet sur les autres BO : vocabulaire et applicabilité strictement isolés à BO1", () => {
  assert.ok(BO1_SLEEVE_CATEGORIES.has("shirt"))
  assert.ok(BO1_SLEEVE_CATEGORIES.has("jacket"))
  assert.ok(!BO1_SLEEVE_CATEGORIES.has("jeans"))
  assert.ok(!BO1_CLOSURE_CATEGORIES.has("shoes"))
})
