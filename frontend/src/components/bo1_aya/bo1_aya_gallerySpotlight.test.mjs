import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

function load(path) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8")
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
  return import(
    `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
  )
}

const spotlight = await load("./bo1_aya_gallerySpotlight.ts")
const uuidA = "7de490d3-dd53-40fd-9655-846caee5aa01"
const uuidB = "8ef501e4-ee64-41fe-a766-957dbff6bb12"
const uuidC = "9fa612f5-ff75-42af-b877-a68ec007cc23"
const garment = (
  id,
  category = "jacket",
  color = "black",
  season = "winter",
) => ({
  metadata: { garment_id: id, category, color, season },
})

test("new chat turn clears previous selection and a null response leaves no Spotlight", () => {
  const prior = {
    sessionId: "old-session",
    requestId: "old-request",
    status: "settled",
    selection: { garment_ids: [uuidA] },
  }
  const searching = spotlight.bo1AyaStartGallerySpotlight(
    "new-session",
    "new-request",
  )
  assert.equal(searching.status, "searching")
  assert.equal(searching.selection, null)
  assert.equal(
    spotlight.bo1AyaResolveGallerySpotlight(
      searching,
      "new-session",
      "new-request",
      null,
    ),
    null,
  )
  assert.equal(
    spotlight.bo1AyaStartGallerySpotlight("new-session", "new-request")
      .selection,
    null,
  )
})

test("a late response from an older request or conversation cannot replace current Spotlight", () => {
  const current = spotlight.bo1AyaStartGallerySpotlight(
    "session-b",
    "request-b",
  )
  const selection = {
    garment_ids: [uuidA],
    source: "list_wardrobe",
    match_count: 1,
  }
  assert.equal(
    spotlight.bo1AyaResolveGallerySpotlight(
      current,
      "session-a",
      "request-a",
      selection,
    ),
    current,
  )
  assert.equal(
    spotlight.bo1AyaResolveGallerySpotlight(
      current,
      "session-b",
      "request-a",
      selection,
    ),
    current,
  )
  assert.equal(
    spotlight.bo1AyaResolveGallerySpotlight(
      current,
      "session-b",
      "request-b",
      selection,
    ).selection,
    selection,
  )
})

test("counts current and visible matches separately and drops deleted or absent garments", () => {
  const selection = {
    garment_ids: [uuidA, uuidB, uuidC],
    source: "list_wardrobe",
    match_count: 3,
  }
  const current = [garment(uuidA), garment(uuidB, "shirt", "white")]
  const visible = [current[1]]
  assert.deepEqual(
    spotlight.bo1AyaGallerySpotlightCounts(selection, current, visible),
    {
      presentCount: 2,
      visibleCount: 1,
      missingCount: 1,
      hiddenCount: 1,
    },
  )
})

test("valid empty selection remains distinct from a missing response in the gallery contract", () => {
  const page = readFileSync(
    new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url),
    "utf8",
  )
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  assert.match(page, /responseReceived|resolveGalleryRequest/)
  assert.match(gallery, /No matching items/)
  assert.match(gallery, /selection.match_count === 0/)
})

test("all four modes receive Spotlight state; classic mode and authenticated confirmation remain wired", () => {
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  const page = readFileSync(
    new URL("../../pages/bo1_aya_WardrobePage.tsx", import.meta.url),
    "utf8",
  )
  const chat = readFileSync(
    new URL("./bo1_aya_AgentChat.tsx", import.meta.url),
    "utf8",
  )
  assert.equal(
    (gallery.match(/spotlightIds=\{spotlightIds\}/g) || []).length,
    4,
  )
  assert.match(gallery, /Show All/)
  assert.match(page, /viewMode === "classic"/)
  assert.match(page, /BO1AyaAIWardrobeGallery/)
  assert.match(chat, /bo1AyaWardrobeApi.decide/)
  assert.match(chat, /confirmation_required/)
})

test("Spotlight UI never renders garment identifiers as labels", () => {
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  assert.doesNotMatch(gallery, /garment_ids\.map\([^)]*=>[^)]*\)/)
  assert.match(
    gallery,
    /visibleCount} item\(s\) of \{selection\.match_count\}/,
  )
})
