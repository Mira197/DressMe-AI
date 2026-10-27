import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const source = readFileSync(
  new URL("./bo1_aya_seasonPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext },
}).outputText
const { bo1AyaSeasonLabel, bo1AyaSeasonMatches } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

test("all_seasons has its own label and matches every named season", () => {
  assert.equal(bo1AyaSeasonLabel("all_seasons"), "All Seasons / Toutes saisons")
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
