import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_galleryLayout.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const { bo1AyaGroupGarments, bo1AyaGalleryPose } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

test("gallery groups only supplied BO1 garments and keeps source order in each category", () => {
  const items = [
    { metadata: { garment_id: "a", category: "jeans" } },
    { metadata: { garment_id: "b", category: "jacket" } },
    { metadata: { garment_id: "c", category: "jeans" } },
  ]
  const groups = bo1AyaGroupGarments(items)
  assert.deepEqual(
    groups.map((group) => group.category),
    ["jacket", "jeans"],
  )
  assert.deepEqual(
    groups.flatMap((group) =>
      group.garments.map((item) => item.metadata.garment_id),
    ),
    ["b", "a", "c"],
  )
  assert.equal(groups.flatMap((group) => group.garments).length, items.length)
  assert.deepEqual(bo1AyaGroupGarments([]), [])
  assert.deepEqual(
    items.map((item) => item.metadata.garment_id),
    ["a", "b", "c"],
  )
})

test("pseudo-3D pose highlights center and bounds distant cards", () => {
  assert.deepEqual(bo1AyaGalleryPose(2, 2), {
    rotateY: 0,
    translateY: 0,
    scale: 1,
    depth: 0,
  })
  assert.equal(bo1AyaGalleryPose(1, 2).rotateY, -12)
  assert.equal(bo1AyaGalleryPose(3, 2).rotateY, 12)
  assert.deepEqual(bo1AyaGalleryPose(100, 2), bo1AyaGalleryPose(5, 2))
})
