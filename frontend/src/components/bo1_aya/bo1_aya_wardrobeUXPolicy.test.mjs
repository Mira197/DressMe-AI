import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const compile = file => ts.transpileModule(readFileSync(new URL(file, import.meta.url), "utf8"), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const load = async file => import(`data:text/javascript;base64,${Buffer.from(compile(file)).toString("base64")}`)
const ux = await load("./bo1_aya_wardrobeUXPolicy.ts"), fashion = await load("./bo1_aya_fashionUniversePolicy.ts")
test("all fifteen stored corners have distinct natural labels without changing backend identifiers", () => {
  const corners = Object.values(fashion.BO1_AYA_FASHION_CORNERS).flat(), before = structuredClone(corners)
  assert.equal(Object.keys(ux.bo1AyaCollectionLabels).length, 15)
  assert.equal(new Set(corners.map(ux.bo1AyaCollectionLabel)).size, 15)
  assert.equal(ux.bo1AyaCollectionLabel("Outerwear Lab"), "Jackets & Coats")
  assert.deepEqual(corners, before)
})
test("only already-saved unique article IDs can be handed to post-import classification", () => {
  const ids = ["first", "second", "first", ""]
  assert.deepEqual(ux.bo1AyaUniqueSavedIds(ids), ["first", "second"])
  assert.deepEqual(ids, ["first", "second", "first", ""])
})
test("assistant visibility never overrides a prioritized form or confirmation", () => {
  assert.equal(ux.bo1AyaAssistantVisible(true, true), false)
  assert.equal(ux.bo1AyaAssistantVisible(false, false), false)
  assert.equal(ux.bo1AyaAssistantVisible(true, false), true)
})
