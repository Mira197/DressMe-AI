import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"

const component = readFileSync(
  new URL("./bo1_aya_WardrobeInsights.tsx", import.meta.url),
  "utf8",
)
const css = readFileSync(
  new URL("./bo1_aya_WardrobeInsights.css", import.meta.url),
  "utf8",
)
const page = readFileSync(
  new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url),
  "utf8",
)

test("DNA and X-Ray mode is additive to Classic View and AI Gallery", () => {
  assert.match(page, /"classic" \| "gallery" \| "insights"/)
  assert.match(page, /BO1AyaWardrobeNavigation/)
  assert.match(page, /BO1AyaAIWardrobeGallery/)
  assert.match(page, /BO1AyaWardrobeInsights revision=\{insightsRevision\}/)
  assert.match(page, /BO1AyaAIWardrobeGallery garments=\{items\}/)
})

test("dashboard never renders technical garment IDs or invents global duplicates", () => {
  assert.doesNotMatch(component, /garment_id/)
  assert.match(component, /Aucun doublon global n’est calculé ici/)
  assert.match(component, /Ce n’est pas une vérification Qdrant en temps réel/)
  assert.match(component, /Données insuffisantes/)
})

test("refresh, stale-request cancellation, keyboard and reduced-motion support exist", () => {
  assert.match(page, /onAdded=\{refreshWardrobe\}/)
  assert.match(page, /onWardrobeChanged=\{refreshWardrobe\}/)
  assert.match(component, /new AbortController\(\)/)
  assert.match(component, /controller\.abort\(\)/)
  assert.match(component, /window\.addEventListener\("focus"/)
  assert.match(css, /:focus-visible/)
  assert.match(css, /prefers-reduced-motion: reduce/)
  assert.match(css, /max-width: 600px/)
})
