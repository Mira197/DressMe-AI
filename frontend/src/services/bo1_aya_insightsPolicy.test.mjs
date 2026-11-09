import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("./bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_insightsPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const { bo1AyaParseWardrobeInsights: parse } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)
const attributes = [
  "category",
  "color",
  "season",
  "style",
  "pattern",
  "sleeve_length",
  "closure",
]

function empty() {
  return {
    schema_version: 1,
    dna: {
      total_unique: 0,
      distributions: Object.fromEntries(attributes.map((key) => [key, {}])),
      all_seasons_count: 0,
      selected_season: null,
      compatible_with_selected_season: null,
      coverage: Object.fromEntries(
        attributes.map((key) => [
          key,
          {
            known: 0,
            missing_or_unknown: 0,
            not_applicable: 0,
            applicable: 0,
            completeness_rate: null,
          },
        ]),
      ),
      overall_completeness_rate: null,
      most_represented: { category: [], color: [] },
    },
    xray: {
      garment_quality: [],
      missing_attribute_garments: 0,
      predicted_attribute_garments: 0,
      non_indexed_garments: 0,
      indexing_counts: { pending: 0, indexed: 0, failed: 0 },
      descriptive_concentrations: [],
      duplicate_candidates: null,
      unavailable_information: ["No global duplicate calculation"],
    },
  }
}

function one() {
  const value = empty()
  value.dna.total_unique = 1
  value.dna.distributions.category = { jacket: 1 }
  value.dna.distributions.color = { black: 1 }
  value.dna.distributions.season = { all_seasons: 1 }
  value.dna.distributions.style = { casual: 1 }
  value.dna.distributions.pattern = { solid: 1 }
  value.dna.distributions.sleeve_length = { long: 1 }
  value.dna.distributions.closure = { zipper: 1 }
  for (const key of attributes)
    value.dna.coverage[key] = {
      known: 1,
      missing_or_unknown: 0,
      not_applicable: 0,
      applicable: 1,
      completeness_rate: 1,
    }
  value.dna.all_seasons_count = 1
  value.dna.overall_completeness_rate = 1
  value.dna.most_represented = { category: ["jacket"], color: ["black"] }
  value.xray.indexing_counts = { pending: 0, indexed: 1, failed: 0 }
  return value
}

test("empty wardrobe preserves null completeness and no invented observations", () => {
  assert.deepEqual(parse(empty()), empty())
  const invalid = empty()
  invalid.dna.overall_completeness_rate = 0
  assert.equal(parse(invalid), null)
})

test("single category, color, all_seasons and selected season are coherent", () => {
  const value = one()
  value.dna.selected_season = "winter"
  value.dna.compatible_with_selected_season = 1
  assert.equal(parse(value)?.dna.compatible_with_selected_season, 1)
  value.dna.compatible_with_selected_season = 2
  assert.equal(parse(value), null)
})

test("unknown, null and not_applicable semantics use real denominators", () => {
  const value = one()
  value.dna.distributions.color = {}
  value.dna.coverage.color = {
    known: 0,
    missing_or_unknown: 1,
    not_applicable: 0,
    applicable: 1,
    completeness_rate: 0,
  }
  value.dna.most_represented.color = []
  value.dna.distributions.closure = {}
  value.dna.coverage.closure = {
    known: 0,
    missing_or_unknown: 0,
    not_applicable: 1,
    applicable: 0,
    completeness_rate: null,
  }
  value.dna.overall_completeness_rate = 5 / 6
  value.xray.garment_quality = [
    {
      garment_id: "a50c8fa0-1254-46d6-b06a-bde250123abc",
      missing_or_unknown: ["color"],
      predicted_to_verify: [],
      indexing_status: "indexed",
    },
  ]
  value.xray.missing_attribute_garments = 1
  assert.equal(parse(value)?.dna.coverage.closure.completeness_rate, null)
  value.dna.coverage.closure.completeness_rate = 0
  assert.equal(parse(value), null)
})

test("invalid JSON statistics, NaN, Infinity, and mismatched totals are rejected", () => {
  const value = one()
  value.dna.distributions.color = { black: 2 }
  assert.equal(parse(value), null)
  value.dna.distributions.color = { black: 1 }
  value.dna.coverage.color.completeness_rate = NaN
  assert.equal(parse(value), null)
  value.dna.coverage.color.completeness_rate = 1
  value.xray.indexing_counts.pending = Infinity
  assert.equal(parse(value), null)
  assert.equal(parse({}), null)
})

test("predicted fields and SQLite indexing require consistent X-Ray counts", () => {
  const value = one()
  value.xray.indexing_counts = { pending: 1, indexed: 0, failed: 0 }
  value.xray.non_indexed_garments = 1
  value.xray.predicted_attribute_garments = 1
  value.xray.garment_quality = [
    {
      garment_id: "a50c8fa0-1254-46d6-b06a-bde250123abc",
      missing_or_unknown: [],
      predicted_to_verify: ["color"],
      indexing_status: "pending",
    },
  ]
  assert.equal(parse(value)?.xray.predicted_attribute_garments, 1)
  value.xray.garment_quality[0].garment_id = "technical-id"
  assert.equal(parse(value), null)
})

test("multiple colors and descriptive concentration remain factual", () => {
  const value = one()
  value.dna.total_unique = 5
  for (const key of attributes) {
    const old = value.dna.distributions[key]
    value.dna.distributions[key] = Object.fromEntries(
      Object.entries(old).map(([name]) => [name, 5]),
    )
    value.dna.coverage[key] = {
      known: 5,
      missing_or_unknown: 0,
      not_applicable: 0,
      applicable: 5,
      completeness_rate: 1,
    }
  }
  value.dna.distributions.color = { black: 4, blue: 1 }
  value.dna.most_represented.color = ["black"]
  value.dna.all_seasons_count = 5
  value.xray.indexing_counts.indexed = 5
  value.xray.descriptive_concentrations = [
    {
      attribute: "color",
      value: "black",
      count: 4,
      denominator: 5,
      share: 0.8,
      calibrated: false,
    },
  ]
  assert.equal(parse(value)?.dna.distributions.color.blue, 1)
  value.xray.descriptive_concentrations[0].share = 0.99
  assert.equal(parse(value), null)
})
