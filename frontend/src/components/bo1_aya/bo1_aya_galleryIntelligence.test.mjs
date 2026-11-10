import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const seasonPolicyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL('../../pages/bo1_aya_seasonPolicy.ts',import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext}}).outputText).toString('base64')
const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_galleryIntelligence.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace(/(?:\.\.\/)*pages\/bo1_aya_seasonPolicy/g, seasonPolicyUrl)
const intelligence = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)
const {
  bo1AyaColorKey,
  bo1AyaSeasonKey,
  bo1AyaCategoryKey,
  bo1AyaSmartGroups,
  bo1AyaUniqueGarments,
  bo1AyaVisibleGarments,
  bo1AyaSelectedGarment,
  bo1AyaColorTint,
} = intelligence

const piece = (id, category, color, season) => ({
  metadata: { garment_id: id, category, color, season },
})
const two = [
  piece("one", "jacket", "black", "winter"),
  piece("two", "shirt", null, "all_seasons"),
]

test("overview and modes use only the two supplied garments", () => {
  assert.deepEqual(
    bo1AyaVisibleGarments(two, "overview", null).map(
      (x) => x.metadata.garment_id,
    ),
    ["one", "two"],
  )
  assert.deepEqual(
    bo1AyaSmartGroups(two, "color").map((x) => [x.key, x.garments.length]),
    [
      ["black", 1],
      ["Unknown", 1],
    ],
  )
  assert.deepEqual(
    bo1AyaSmartGroups(two, "season").map((x) => [x.key, x.garments.length]),
    [
      ["winter", 1],
      ["all_seasons", 1],
    ],
  )
  assert.deepEqual(
    bo1AyaSmartGroups(two, "category").map((x) => [x.key, x.garments.length]),
    [
      ["Tops", 1],
      ["Outerwear", 1],
    ],
  )
  assert.equal(bo1AyaColorKey(two[1]), "Unknown")
  assert.equal(bo1AyaSeasonKey(two[1]), "all_seasons")
})

test("all_seasons is compatible with four seasons but counted once in unique total", () => {
  for (const season of ["spring", "summer", "autumn", "winter"]) {
    const expected = season === "winter" ? 2 : 1
    assert.equal(bo1AyaVisibleGarments(two, "season", season).length, expected)
  }
  assert.deepEqual(
    bo1AyaVisibleGarments(two, "season", "all_seasons").map(
      (x) => x.metadata.garment_id,
    ),
    ["two"],
  )
  assert.equal(bo1AyaUniqueGarments(two).length, 2)
  assert.equal(bo1AyaUniqueGarments([...two, two[1]]).length, 2)
})

test("unknown colors and seasons stay separate from known groups", () => {
  const items = [
    ...two,
    piece("three", "bag", "  Blue ", null),
    piece("four", "unknown_type", "", "invalid"),
  ]
  assert.equal(bo1AyaColorKey(items[2]), "blue")
  assert.equal(bo1AyaSeasonKey(items[2]), "Unknown")
  assert.equal(bo1AyaSeasonKey(items[3]), "Unknown")
  assert.equal(bo1AyaVisibleGarments(items, "season", "summer").length, 1)
  assert.deepEqual(
    bo1AyaVisibleGarments(items, "season", "Unknown").map(
      (x) => x.metadata.garment_id,
    ),
    ["three", "four"],
  )
  assert.equal(bo1AyaVisibleGarments(items, "color", "Unknown").length, 2)
  assert.equal(
    bo1AyaVisibleGarments(items, "category", "Other")[0].metadata.garment_id,
    "four",
  )
  assert.equal(bo1AyaCategoryKey(items[2]), "Accessories")
  assert.equal(bo1AyaColorTint("never-seen"), "#f4e9e8")
})

test("BO1 taxonomy maps known garment classes and never invents a category", () => {
  assert.equal(bo1AyaCategoryKey(piece("a", "t_shirt", null, null)), "Tops")
  assert.equal(bo1AyaCategoryKey(piece("b", "shorts", null, null)), "Bottoms")
  assert.equal(
    bo1AyaCategoryKey(piece("c", "accessory", null, null)),
    "Accessories",
  )
  assert.equal(bo1AyaCategoryKey(piece("d", "made_up", null, null)), "Other")
})

test("selection survives mode/filter changes only while visible; deletion falls back safely", () => {
  assert.equal(bo1AyaSelectedGarment(two, "two").metadata.garment_id, "two")
  assert.equal(
    bo1AyaSelectedGarment(bo1AyaVisibleGarments(two, "color", "black"), "two")
      .metadata.garment_id,
    "one",
  )
  assert.equal(
    bo1AyaSelectedGarment([two[0]], "two").metadata.garment_id,
    "one",
  )
  assert.equal(bo1AyaSelectedGarment([], "two"), undefined)
})

test("dozens of garments keep deterministic groups and unique totals", () => {
  const items = Array.from({ length: 48 }, (_, index) =>
    piece(
      String(index),
      index % 2 ? "jeans" : "jacket",
      index % 3 ? "blue" : "black",
      index % 4 ? "summer" : "all_seasons",
    ),
  )
  const first = bo1AyaSmartGroups(items, "color")
  assert.deepEqual(
    first.map((group) => [group.key, group.garments.length]),
    [
      ["black", 16],
      ["blue", 32],
    ],
  )
  assert.deepEqual(bo1AyaSmartGroups(items, "color"), first)
  assert.equal(bo1AyaUniqueGarments(items).length, 48)
  assert.equal(bo1AyaVisibleGarments(items, "season", "summer").length, 48)
})

test("BO1 view switches and four gallery modes retain accessible button semantics", () => {
  const page = readFileSync(
    new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url),
    "utf8",
  )
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  const navigation = readFileSync(new URL("./bo1_aya_WardrobeNavigation.tsx", import.meta.url), "utf8")
  assert.match(page, /BO1AyaWardrobeNavigation value=\{viewMode\}/)
  assert.match(navigation, /aria-current=/)
  assert.match(navigation, /My Wardrobe/)
  assert.match(navigation, /value="gallery"/)
  for (const label of [
    "Vue d’ensemble",
    "By Color",
    "By Season",
    "By category",
  ]) {
    assert.ok(gallery.includes(`label: "${label}"`))
  }
  assert.match(gallery, /aria-current=\{mode === option\.value/)
})

test("BO1 gallery styles include mobile layout, keyboard focus and reduced motion", () => {
  const css = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.css", import.meta.url),
    "utf8",
  )
  assert.match(css, /@media \(max-width: 520px\)/)
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/)
  assert.match(css, /:focus-visible/)
  assert.match(css, /object-fit: contain/)
})
