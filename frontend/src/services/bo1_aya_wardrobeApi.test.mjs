import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("./bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

const source = readFileSync(
  new URL("./bo1_aya_wardrobeApi.ts", import.meta.url),
  "utf8",
)
const policySource = readFileSync(
  new URL("./bo1_aya_insightsPolicy.ts", import.meta.url),
  "utf8",
)
const policyCompiled = ts.transpileModule(policySource, {
  compilerOptions: {
    module: ts.ModuleKind.ESNext,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const policyUrl = `data:text/javascript;base64,${Buffer.from(policyCompiled).toString("base64")}`
const compiled = ts
  .transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  })
  .outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl).replace("./bo1_aya_insightsPolicy", policyUrl)
  .replace("../components/bo1_aya/bo1_aya_studio3dPolicy", `data:text/javascript;base64,${Buffer.from(ts.transpileModule(readFileSync(new URL("../components/bo1_aya/bo1_aya_studio3dPolicy.ts", import.meta.url), "utf8"), {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)).toString("base64")}`)
const api = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
)

test("server errors keep their status and diagnostic detail while customer copy is English", async () => {
  globalThis.fetch=async()=>Response.json({detail:"Erreur SQLite: vêtement indisponible"},{status:409})
  await assert.rejects(()=>api.bo1AyaWardrobeApi.getGarment("11111111-1111-4111-8111-111111111111"),error=>{
    assert.equal(error.status,409)
    assert.match(error.message,/current status/)
    assert.equal(error.technicalDetail,"Erreur SQLite: vêtement indisponible")
    return true
  })
})

test("active garment conflicts expose the owner-scoped existing garment id", async () => {
  globalThis.fetch = async () =>
    Response.json(
      { detail: "active garment already exists (11111111-1111-4111-8111-111111111111); confirmed attributes differ" },
      { status: 409 },
    )
  await assert.rejects(
    () => api.bo1AyaWardrobeApi.confirmAdd("draft-1", { category: "shirt" }),
    error => {
      assert.equal(error.status, 409)
      assert.equal(error.existingGarmentId, "11111111-1111-4111-8111-111111111111")
      assert.match(error.message, /already in your wardrobe/)
      return true
    },
  )
})

test("paginated wardrobe refresh forwards its abort signal to every page", async () => {
  const controller = new AbortController()
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push([url, options.signal])
    return Response.json({ items: calls.length === 1 ? Array.from({ length: 100 }, () => ({})) : [] })
  }
  assert.equal((await api.bo1AyaWardrobeApi.listGarments(controller.signal)).length, 100)
  assert.equal(calls.length, 2)
  assert.ok(calls.every(([, signal]) => signal === controller.signal))
})

test("Insights API uses the real season route and surfaces server or schema errors", async () => {
  const calls = []
  globalThis.fetch = async (url, init) => {
    calls.push([String(url), init])
    return Response.json({ detail: "Insights unavailable" }, { status: 503 })
  }
  await assert.rejects(
    api.bo1AyaWardrobeApi.getWardrobeInsights("winter"),
    /temporarily unavailable/,
  )
  assert.match(calls[0][0], /\/wardrobe\/insights\?season=winter$/)
  assert.equal(calls[0][1].signal, undefined)
  globalThis.fetch = async () => Response.json({ dna: { total_unique: NaN } })
  await assert.rejects(
    api.bo1AyaWardrobeApi.getWardrobeInsights(),
    /could not verify your wardrobe overview/,
  )
  globalThis.fetch = async () => {
    throw new Error("offline")
  }
  await assert.rejects(
    api.bo1AyaWardrobeApi.getWardrobeInsights(),
    /could not connect/,
  )
})

test("BO1 health and garment pagination use only the real API contract", async () => {
  const calls = []
  globalThis.fetch = async (url, init) => {
    calls.push([url, init])
    if (String(url).endsWith("/health"))
      return Response.json({
        status: "ok",
        service: "bo1-aya",
        mode: "isolated-development",
      })
    return Response.json({
      items: [{ metadata: { garment_id: "real-1", category: "jacket" } }],
    })
  }
  assert.equal((await api.bo1AyaWardrobeApi.health()).status, "ok")
  assert.equal(
    (await api.bo1AyaWardrobeApi.listGarments())[0].metadata.garment_id,
    "real-1",
  )
  assert.match(calls[1][0], /\/garments\?offset=0&limit=100$/)
  assert.equal(calls[1][1], undefined)
})

test("network failure never falls back to fictitious garments", async () => {
  globalThis.fetch = async () => {
    throw new Error("offline")
  }
  await assert.rejects(
    api.bo1AyaWardrobeApi.listGarments(),
    /could not connect/,
  )
})

test("empty wardrobe and HTTP errors remain explicit", async () => {
  globalThis.fetch = async () => Response.json({ items: [] })
  assert.deepEqual(await api.bo1AyaWardrobeApi.listGarments(), [])
  globalThis.fetch = async () =>
    Response.json({ detail: "API disabled" }, { status: 403 })
  await assert.rejects(api.bo1AyaWardrobeApi.listGarments(), /do not have access/)
})

test("image analysis sends raw bytes and reviewed add has no user_id", async () => {
  const calls = []
  const controller = new AbortController()
  globalThis.fetch = async (url, init) => {
    calls.push([url, init])
    if (String(url).endsWith("/analyze"))
      return Response.json({
        analysis_id: "draft-1",
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        duplicate_check_status: "checked",
        duplicate_candidates: [],
        category_matches: [],
        requires_review: true,
        attribute_suggestions: {
          color: {
            predicted: "black",
            matches: [{ value: "black", score: 0.31 }],
            ambiguous: false,
            score_margin: 0.08,
            method: "clip_cosine_and_foreground",
          },
        },
      })
    return Response.json({
      metadata: { garment_id: "real-1" },
      indexing_status: "indexed",
    })
  }
  const file = new File([new Uint8Array([137, 80, 78, 71])], "jacket.png", {
    type: "image/png",
  })
  const analyzed = await api.bo1AyaWardrobeApi.analyzeImage(
    file,
    controller.signal,
  )
  assert.equal(analyzed.analysis_id, "draft-1")
  assert.equal(analyzed.duplicate_check_status, "checked")
  assert.deepEqual(analyzed.duplicate_candidates, [])
  assert.equal(analyzed.attribute_suggestions.color.predicted, "black")
  assert.equal(calls[0][1].body, file)
  assert.equal(calls[0][1].headers["Content-Type"], "image/png")
  assert.equal(calls[0][1].signal, controller.signal)
  await api.bo1AyaWardrobeApi.confirmAdd("draft-1", {
    category: "jacket",
    color: "black",
    style: null,
    season: null,
  })
  assert.deepEqual(JSON.parse(calls[1][1].body), {
    category: "jacket",
    color: "black",
    style: null,
    season: null,
  })
  assert.throws(
    () =>
      api.bo1AyaWardrobeApi.analyzeImage(
        new File(["x"], "bad.txt", { type: "text/plain" }),
      ),
    /JPEG, PNG, or WEBP/,
  )
})

test("search, chat and authenticated decision use existing routes and no client user_id", async () => {
  const calls = []
  globalThis.fetch = async (url, init) => {
    calls.push([url, init])
    return Response.json({ results: [], status: "completed" })
  }
  await api.bo1AyaWardrobeApi.searchText("black jacket")
  await api.bo1AyaWardrobeApi.similar("garment-1")
  await api.bo1AyaWardrobeApi.chat("session-1", "show my wardrobe")
  await api.bo1AyaWardrobeApi.confirmation("confirmation-1", "session-1")
  await api.bo1AyaWardrobeApi.decide("confirmation-1", "session-1", "reject")
  assert.match(calls[0][0], /\/search\/text$/)
  assert.match(calls[1][0], /\/garments\/garment-1\/similar\?top_k=5$/)
  assert.deepEqual(JSON.parse(calls[2][1].body), {
    session_id: "session-1",
    message: "show my wardrobe",
  })
  assert.match(
    calls[3][0],
    /\/confirmations\/confirmation-1\?session_id=session-1$/,
  )
  assert.deepEqual(JSON.parse(calls[4][1].body), {
    session_id: "session-1",
    decision: "reject",
  })
  assert.equal(
    calls.some(
      ([, init]) => init?.body && String(init.body).includes("user_id"),
    ),
    false,
  )
})

test("chat normalizes valid Spotlight payloads and keeps null distinct from explicit empty results", async () => {
  const id = "f67134f7-a6c4-4f88-b30c-a869a040dc00"
  assert.deepEqual(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: [id.toUpperCase()],
      source: "list_wardrobe",
      match_count: 1,
    }),
    { garment_ids: [id], source: "list_wardrobe", match_count: 1 },
  )
  assert.deepEqual(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: [],
      source: "search_wardrobe",
      match_count: 0,
    }),
    { garment_ids: [], source: "search_wardrobe", match_count: 0 },
  )
  assert.equal(api.bo1AyaNormalizeGallerySelection(null), null)
  assert.equal(api.bo1AyaNormalizeGallerySelection(undefined), null)
  assert.equal(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: ["not-a-uuid"],
      source: "list_wardrobe",
      match_count: 1,
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: [id, id],
      source: "list_wardrobe",
      match_count: 2,
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: [id],
      source: "unknown",
      match_count: 1,
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeGallerySelection({
      garment_ids: [id],
      source: "list_wardrobe",
      match_count: 0,
    }),
    null,
  )

  globalThis.fetch = async () =>
    Response.json({
      status: "completed",
      message: "Aya",
      gallery_selection: null,
    })
  assert.equal(
    (await api.bo1AyaWardrobeApi.chat("session-1", "show my wardrobe"))
      .gallery_selection,
    null,
  )
  globalThis.fetch = async () =>
    Response.json({
      status: "completed",
      message: "Aya",
      gallery_selection: {
        garment_ids: [],
        source: "list_wardrobe",
        match_count: 0,
      },
    })
  assert.deepEqual(
    (await api.bo1AyaWardrobeApi.chat("session-1", "show nothing"))
      .gallery_selection,
    { garment_ids: [], source: "list_wardrobe", match_count: 0 },
  )
})

test("confirmation guard rejects stale, expired and unrelated requests", () => {
  const future = new Date(Date.now() + 60_000).toISOString()
  const past = new Date(Date.now() - 60_000).toISOString()
  const current = {
    confirmation_id: "id",
    garment_id: "garment-1",
    status: "pending",
    expires_at: future,
  }
  assert.equal(api.bo1AyaCanApprove(current, "garment-1"), true)
  assert.equal(api.bo1AyaCanApprove(current, "garment-2"), false)
  assert.equal(
    api.bo1AyaCanApprove({ ...current, status: "rejected" }, "garment-1"),
    false,
  )
  assert.equal(
    api.bo1AyaCanApprove({ ...current, expires_at: past }, "garment-1"),
    false,
  )
})

test("Phase 6D: chat sends selected_garment_id when valid and propagates HTTP 404 target errors", async () => {
  const validId = "f67134f7-a6c4-4f88-b30c-a869a040dc00"
  const calls = []

  // 1. Valid UUID is attached to request body
  globalThis.fetch = async (url, init) => {
    calls.push([String(url), init])
    return Response.json({
      status: "completed",
      message: "Analyse du vêtement sélectionné.",
      gallery_selection: null,
    })
  }

  const res = await api.bo1AyaWardrobeApi.chat(
    "session-6d",
    "Que penses-tu de ce vêtement ?",
    validId,
  )
  assert.equal(res.status, "completed")
  const sentBody = JSON.parse(calls[0][1].body)
  assert.equal(sentBody.selected_garment_id, validId)
  assert.equal(sentBody.session_id, "session-6d")

  // 2. Malformed ID is filtered out on the client before sending
  calls.length = 0
  await api.bo1AyaWardrobeApi.chat("session-6d", "Test", "not-a-valid-uuid")
  const secondBody = JSON.parse(calls[0][1].body)
  assert.equal("selected_garment_id" in secondBody, false)

  // 3. Null or undefined target is omitted
  calls.length = 0
  await api.bo1AyaWardrobeApi.chat("session-6d", "Sans cible", null)
  const thirdBody = JSON.parse(calls[0][1].body)
  assert.equal("selected_garment_id" in thirdBody, false)

  // 4. HTTP 404 from backend (e.g. non-existent, deleted or unauthorized target) is propagated as BO1AyaApiError
  globalThis.fetch = async () =>
    Response.json({ detail: "Garment not found" }, { status: 404 })

  await assert.rejects(
    api.bo1AyaWardrobeApi.chat("session-6d", "Question", validId),
    (err) => {
      assert.ok(err instanceof api.BO1AyaApiError)
      assert.equal(err.status, 404)
      assert.equal(err.message, "We could not find this item or request. Refresh and try again.")
      return true
    },
  )
})
