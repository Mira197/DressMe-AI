import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_passportPolicy.ts", import.meta.url),
  "utf8",
)
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const {
  bo1AyaPassportFields,
  bo1AyaPassportAcceptDetail,
  bo1AyaPassportImagePath,
  bo1AyaPassportDate,
  bo1AyaTranslateAttributeValue,
} = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)
const id = "61e44353-066b-48c8-b5ef-1a7356230bf7"
const secondId = "82f55464-177c-59d9-c6fa-2b8467341cf8"
const sample = {
  metadata: {
    garment_id: id,
    category: "jacket",
    color: "black",
    style: "casual",
    season: "all_seasons",
    pattern: "solid",
    sleeve_length: "long",
    closure: "zipper",
    created_at: "2025-01-10T12:00:00Z",
    attribute_provenance: {
      category: "confirmed",
      color: "predicted",
      style: "confirmed",
    },
  },
  indexing_status: "indexed",
  updated_at: "2025-02-10T12:00:00Z",
  image_url: `/api/bo1-aya/garments/${id}/image`,
}

test("real detail policy covers seven stored attributes and distinct provenance", () => {
  const fields = bo1AyaPassportFields(sample)
  assert.equal(fields.length, 7)
  assert.deepEqual(
    fields.map((field) => field.key),
    [
      "category",
      "color",
      "style",
      "season",
      "pattern",
      "sleeve_length",
      "closure",
    ],
  )
  assert.equal(fields[0].provenance, "confirmed")
  assert.equal(fields[0].value, "Jacket")
  assert.equal(fields[1].provenance, "predicted")
  assert.equal(fields[1].value, "Black")
  assert.equal(fields[3].value, "All Seasons")
  assert.equal(fields[3].provenance, "unrecorded")
  assert.equal(fields[6].value, "Zipper")
  assert.ok(fields.every((field) => !field.value.includes(id)))
})

test("unknown, not applicable and absent dates do not become invented facts", () => {
  const item = {
    ...sample,
    metadata: {
      ...sample.metadata,
      color: null,
      style: "Unknown",
      sleeve_length: "not_applicable",
      category: `jacket ${id}`,
      attribute_provenance: {},
    },
  }
  const fields = bo1AyaPassportFields(item)
  assert.deepEqual(fields.map((field) => field.state).slice(0, 3), [
    "known",
    "unknown",
    "unknown",
  ])
  assert.equal(
    fields.find((field) => field.key === "sleeve_length").value,
    "Not applicable",
  )
  assert.ok(fields[0].value.includes("[reference hidden]"))
  assert.equal(bo1AyaPassportDate(undefined), null)
  assert.equal(bo1AyaPassportDate("invalid"), null)
  assert.match(bo1AyaPassportDate(sample.metadata.created_at), /2025/)
})

test("selection and photo must match the currently requested garment", () => {
  assert.equal(bo1AyaPassportAcceptDetail(id, sample), true)
  assert.equal(bo1AyaPassportAcceptDetail(secondId, sample), false)
  assert.equal(
    bo1AyaPassportAcceptDetail(id, { ...sample, indexing_status: "made_up" }),
    false,
  )
  assert.equal(bo1AyaPassportImagePath(id, sample.image_url), sample.image_url)
  assert.equal(bo1AyaPassportImagePath(secondId, sample.image_url), null)
  assert.equal(
    bo1AyaPassportImagePath(id, "https://outside.example/image.png"),
    null,
  )
  assert.equal(bo1AyaPassportImagePath(id, null), null)
})

test("page owns one passport selection; Classic and Gallery use the same verified detail loader", () => {
  const page = readFileSync(
    new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url),
    "utf8",
  )
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  const detail = readFileSync(
    new URL("./bo1_aya_GalleryDetailsPanel.tsx", import.meta.url),
    "utf8",
  )
  const passport = readFileSync(
    new URL("./bo1_aya_DigitalGarmentPassport.tsx", import.meta.url),
    "utf8",
  )
  const css = readFileSync(
    new URL("./bo1_aya_DigitalGarmentPassport.css", import.meta.url),
    "utf8",
  )
  assert.match(page, /selectedPassportId, setSelectedPassportId/)
  assert.match(page, /onOpen=\{\(\) => setSelectedPassportId\(item\.id\)\}/)
  assert.match(page, /onOpenPassport=\{setSelectedPassportId\}/)
  assert.match(
    gallery,
    /onOpenPassport=\{\(\) => onOpenPassport\(selectedId\)\}/,
  )
  assert.match(detail, /View Item Details/)
  assert.match(
    passport,
    /bo1AyaWardrobeApi\.getGarment\(garmentId, controller\.signal\)/,
  )
  assert.match(passport, /controller\.abort\(\)/)
  assert.match(passport, /if \(controller\.signal\.aborted\) return/)
  assert.match(passport, /failure\.status === 404/)
  assert.match(passport, /onError=\{\(\) => setPhotoMissing\(true\)\}/)
  assert.match(passport, /event\.key === "Escape"/)
  assert.match(passport, /role="dialog" aria-modal="true"/)
  assert.match(passport, /onOpenExistingActions/)
  assert.doesNotMatch(passport, /\{garmentId\}/)
  assert.doesNotMatch(passport, /dangerouslySetInnerHTML/)
  assert.match(css, /:focus-visible/)
  assert.match(css, /prefers-reduced-motion:reduce/)
  assert.match(css, /max-width:650px/)
  assert.match(page, /BO1AyaWardrobeNavigation/)
  assert.match(page, /BO1AyaAIWardrobeGallery/)
  assert.match(page, /Find Similar Items/)
})

test("attribute translations present stored terms in English while preserving unknown or custom values", () => {
  assert.equal(bo1AyaTranslateAttributeValue("jacket"), "Jacket")
  assert.equal(bo1AyaTranslateAttributeValue("shirt"), "Shirt")
  assert.equal(bo1AyaTranslateAttributeValue("black"), "Black")
  assert.equal(bo1AyaTranslateAttributeValue("white"), "White")
  assert.equal(bo1AyaTranslateAttributeValue("autumn"), "Autumn")
  assert.equal(bo1AyaTranslateAttributeValue("spring"), "Spring")
  assert.equal(bo1AyaTranslateAttributeValue("zipper"), "Zipper")
  assert.equal(bo1AyaTranslateAttributeValue("buttons"), "Buttons")
  assert.equal(bo1AyaTranslateAttributeValue("long"), "Long Sleeves")
  assert.equal(bo1AyaTranslateAttributeValue("custom_unseen_term"), "custom unseen term")
})

test("remaining BO1 taxonomy values are translated without changing stored attributes", () => {
  const original = structuredClone(sample)
  for (const [value, expected] of Object.entries({
    checked: "Checked", polka_dot: "Polka Dot", open_front: "Open Front",
    sporty: "Sporty", streetwear: "Streetwear", trousers: "Trousers", accessory: "Accessory",
  })) assert.equal(bo1AyaTranslateAttributeValue(value), expected)
  bo1AyaPassportFields(sample)
  assert.deepEqual(sample, original)
  assert.equal(bo1AyaTranslateAttributeValue("__proto__"), "  proto  ")
})

