import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_seasonPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const { bo1AyaSeasonLabel, bo1AyaSeasonMatches } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

test("all_seasons has its own label and matches every named season", () => {
  assert.equal(bo1AyaSeasonLabel("all_seasons"), "All Seasons")
  for (const season of ["spring", "summer", "autumn", "winter"]) {
    assert.equal(bo1AyaSeasonMatches("all_seasons", season), true)
  }
  assert.equal(bo1AyaSeasonMatches("all_seasons", "all_seasons"), true)
})

test("unknown and single seasons are not silently treated as all_seasons", () => {
  assert.equal(bo1AyaSeasonMatches("Unknown", "summer"), false)
  assert.equal(bo1AyaSeasonMatches("winter", "summer"), false)
  assert.equal(bo1AyaSeasonMatches("winter", "winter"), true)
  assert.equal(bo1AyaSeasonMatches("winter", "All"), true)
})

test("multi-season values keep their label and match only selected compatible seasons", () => {
  assert.equal(bo1AyaSeasonLabel("spring+autumn"), "Spring + Autumn")
  for (const season of ["spring", "autumn"]) assert.equal(bo1AyaSeasonMatches("spring+autumn", season), true)
  for (const season of ["summer", "winter", "all_seasons"]) assert.equal(bo1AyaSeasonMatches("spring+autumn", season), false)
  assert.equal(bo1AyaSeasonLabel("summer"), "Summer")
})

test("year-round, summer-only, winter-only, transitional and ambiguous fixtures stay distinct", () => {
  const fixtures = {jeans: "all_seasons", summerDress: "summer", winterCoat: "winter", lightJacket: "spring+autumn", uncertainShirt: "Unknown"}
  assert.deepEqual(Object.entries(fixtures).filter(([,s])=>bo1AyaSeasonMatches(s,"winter")).map(([id])=>id),["jeans","winterCoat"])
  assert.deepEqual(Object.entries(fixtures).filter(([,s])=>bo1AyaSeasonMatches(s,"summer")).map(([id])=>id),["jeans","summerDress"])
  assert.deepEqual(Object.entries(fixtures).filter(([,s])=>bo1AyaSeasonMatches(s,"autumn")).map(([id])=>id),["jeans","lightJacket"])
})
