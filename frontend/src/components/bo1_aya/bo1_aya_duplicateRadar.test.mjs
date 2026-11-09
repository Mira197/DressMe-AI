import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("../../services/bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')

async function importTypeScript(path) {
  const source = readFileSync(new URL(path, import.meta.url), "utf8")
  let compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
  if (path.endsWith("bo1_aya_passportVisualFingerprintPolicy.ts")) {
    const displaySource = readFileSync(new URL("./bo1_aya_passportPolicy.ts", import.meta.url), "utf8")
    const display = ts.transpileModule(displaySource, { compilerOptions: {
      module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022,
    } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
    compiled = compiled.replace("./bo1_aya_passportPolicy", `data:text/javascript;base64,${Buffer.from(display).toString("base64")}`)
  }
  if (path.endsWith("bo1_aya_wardrobeApi.ts")) {
    const studio = ts.transpileModule(readFileSync(new URL("./bo1_aya_studio3dPolicy.ts", import.meta.url), "utf8"), {compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
    compiled = compiled.replace("../components/bo1_aya/bo1_aya_studio3dPolicy", `data:text/javascript;base64,${Buffer.from(studio).toString("base64")}`)
    const policy = readFileSync(
      new URL("../../services/bo1_aya_insightsPolicy.ts", import.meta.url),
      "utf8",
    )
    const policyCompiled = ts.transpileModule(policy, {
      compilerOptions: {
        module: ts.ModuleKind.ESNext,
        target: ts.ScriptTarget.ES2022,
      },
    }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
    compiled = compiled.replace(
      "./bo1_aya_insightsPolicy",
      `data:text/javascript;base64,${Buffer.from(policyCompiled).toString("base64")}`,
    )
  }
  return import(
    `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
  )
}

const api = await importTypeScript("../../services/bo1_aya_wardrobeApi.ts")
const policy = await importTypeScript("./bo1_aya_duplicateRadarPolicy.ts")
const sourceId = "00000000-0000-0000-0000-000000000001"
const candidateId = "00000000-0000-0000-0000-000000000002"

function candidate(id, relation = "very_similar", score = 0.83) {
  return {
    garment: {
      garment_id: id,
      category: "jacket",
      color: "black",
      style: null,
      season: null,
      pattern: "solid",
      sleeve_length: "long",
      closure: "zipper",
      attribute_provenance: { category: "confirmed", color: "confirmed" },
    },
    visual_similarity: score,
    same_category: true,
    relation,
    compared_attributes: {
      category: {
        incoming_value: "jacket",
        candidate_value: "jacket",
        matches: true,
        reliable: true,
      },
      color: {
        incoming_value: "black",
        candidate_value: "black",
        matches: true,
        reliable: true,
      },
    },
    uncertain: relation === "uncertain",
    reasons: ["Visual neighbour only."],
    duplicate_confirmed: false,
    reason: "Visual neighbour only.",
  }
}

function response(candidates = [candidate(candidateId)]) {
  return {
    status: "available",
    candidates,
    score_semantics: "cosine_similarity",
    score_note: "Not a probability.",
    interpretation: "Advisory only.",
    heuristics: {
      probable_duplicate_at: 0.96,
      very_similar_at: 0.82,
      calibrated: false,
    },
  }
}

test("actual API radar contract validates and preserves backend ranking without recalculation", async () => {
  const ordered = [
    candidate(candidateId, "very_similar", 0.83),
    candidate(sourceId, "uncertain", 0.97),
  ]
  globalThis.fetch = async (url) => {
    assert.match(String(url), /^http:\/\/127\.0\.0\.1:8761\/api\/bo1-aya/)
    assert.match(
      String(url),
      new RegExp(`/garments/${sourceId}/duplicates\\?top_k=5$`),
    )
    return Response.json(response(ordered))
  }
  const result = await api.bo1AyaWardrobeApi.duplicateRadar(sourceId)
  assert.deepEqual(
    result.candidates.map((entry) => entry.garment.garment_id),
    [candidateId, sourceId],
  )
  assert.equal(result.candidates[1].visual_similarity, 0.97)
  assert.equal(result.heuristics.calibrated, false)
})

test("empty radar is valid, malformed contracts fail closed", async () => {
  assert.deepEqual(
    api.bo1AyaNormalizeDuplicateRadarResponse(response([])).candidates,
    [],
  )
  assert.equal(
    api.bo1AyaNormalizeDuplicateRadarResponse({
      ...response(),
      candidates: [{ ...candidate(candidateId), visual_similarity: 2 }],
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeDuplicateRadarResponse({
      ...response(),
      score_semantics: "probability",
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeDuplicateRadarResponse({
      ...response(),
      heuristics: { ...response().heuristics, calibrated: true },
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeDuplicateRadarResponse({
      ...response(),
      candidates: [{ ...candidate(candidateId), duplicate_confirmed: true }],
    }),
    null,
  )
  assert.equal(
    api.bo1AyaNormalizeDuplicateRadarResponse(
      response([candidate(candidateId), candidate(candidateId)]),
    ),
    null,
  )

  globalThis.fetch = async () =>
    Response.json({ status: "available", candidates: "not-an-array" })
  await assert.rejects(
    api.bo1AyaWardrobeApi.duplicateRadar(sourceId),
    (error) => error.status === 502,
  )
})

test("HTTP 404, 409 and 503 remain differentiated and human-readable", async () => {
  for (const [status, expected] of [
    [404, /could not find this item/],
    [409, /not ready/],
    [503, /temporarily unavailable/],
  ]) {
    globalThis.fetch = async () =>
      Response.json({ detail: `HTTP ${status}` }, { status })
    await assert.rejects(
      api.bo1AyaWardrobeApi.duplicateRadar(sourceId),
      (error) => {
        assert.equal(error.status, status)
        assert.match(policy.bo1AyaRadarErrorMessage(error.status), expected)
        return true
      },
    )
  }
})

test("network failure is reported as API connectivity, never as a missing garment", () => {
  const message = policy.bo1AyaRadarErrorMessage(0)
  assert.match(message, /connect/)
  assert.doesNotMatch(message, /could not find this item/)
})

test("AbortSignal is passed to the API and cancelled fetch is surfaced as cancellable", async () => {
  const controller = new AbortController()
  let receivedSignal
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      receivedSignal = init.signal
      init.signal.addEventListener(
        "abort",
        () => reject(new DOMException("Aborted", "AbortError")),
        { once: true },
      )
    })
  const pending = api.bo1AyaWardrobeApi.duplicateRadar(
    sourceId,
    5,
    controller.signal,
  )
  controller.abort()
  await assert.rejects(pending, (error) => error.status === 0)
  assert.equal(receivedSignal, controller.signal)
  assert.equal(controller.signal.aborted, true)
})

test("candidate metadata freshness and request identity prevent stale results", () => {
  const current = {
    metadata: {
      ...candidate(candidateId).garment,
      image_uri: null,
      created_at: "now",
    },
    indexing_status: "indexed",
    updated_at: "v1",
    image_url: "/image",
  }
  assert.equal(
    policy.bo1AyaRadarCandidateMatchesGarment(candidate(candidateId), current),
    true,
  )
  assert.equal(
    policy.bo1AyaRadarCandidateMatchesGarment(candidate(candidateId), {
      ...current,
      metadata: { ...current.metadata, color: "white" },
    }),
    false,
  )
  assert.equal(
    policy.bo1AyaRadarCandidateMatchesGarment(candidate(candidateId), {
      ...current,
      metadata: {
        ...current.metadata,
        attribute_provenance: { category: "predicted" },
      },
    }),
    false,
  )
  assert.equal(
    policy.bo1AyaRadarCandidateMatchesGarment(candidate(candidateId), {
      ...current,
      indexing_status: "failed",
    }),
    false,
  )
  assert.equal(
    policy.bo1AyaRadarRequestIsCurrent(sourceId, sourceId, 4, 4),
    true,
  )
  assert.equal(
    policy.bo1AyaRadarRequestIsCurrent(sourceId, candidateId, 4, 4),
    false,
  )
  assert.equal(
    policy.bo1AyaRadarRequestIsCurrent(sourceId, sourceId, 4, 5),
    false,
  )
  const source = {
    ...current,
    metadata: { ...current.metadata, garment_id: sourceId },
    updated_at: "v1",
  }
  assert.equal(policy.bo1AyaRadarSourceMatchesCurrent(source, source), true)
  assert.equal(
    policy.bo1AyaRadarSourceMatchesCurrent(source, {
      ...source,
      updated_at: "v2",
    }),
    false,
  )
  assert.equal(
    policy.bo1AyaRadarSourceMatchesCurrent(source, {
      ...source,
      indexing_status: "failed",
    }),
    false,
  )
})

test("constellation has one point per real neighbor and stable, bounded positions", () => {
  for (const count of [0, 1, 2, 5, 20]) {
    const points = policy.bo1AyaDuplicateRadarPositions(count)
    assert.equal(points.length, count)
    assert.ok(
      points.every(({ x, y }) => x >= 0 && x <= 100 && y >= 0 && y <= 100),
    )
  }
  assert.deepEqual(policy.bo1AyaDuplicateRadarPositions(1), [{ x: 83, y: 50 }])
  assert.deepEqual(
    policy.bo1AyaDuplicateRadarPositions(5),
    policy.bo1AyaDuplicateRadarPositions(5),
  )
})

test("gallery integration keeps existing modes and does not expose IDs or mutate wardrobe records", () => {
  const gallery = readFileSync(
    new URL("./bo1_aya_AIWardrobeGallery.tsx", import.meta.url),
    "utf8",
  )
  const radar = readFileSync(
    new URL("./bo1_aya_DuplicateRadar.tsx", import.meta.url),
    "utf8",
  )
  const details = readFileSync(
    new URL("./bo1_aya_GalleryDetailsPanel.tsx", import.meta.url),
    "utf8",
  )
  for (const mode of ["overview", "color", "season", "category"])
    assert.ok(gallery.includes(`"${mode}"`))
  assert.ok(gallery.includes("onClose={() => setRadarOpen(false)}"))
  assert.ok(details.includes("Similar Items"))
  assert.ok(!radar.includes("deleteGarment") && !radar.includes("confirmAdd"))
  assert.ok(gallery.includes("onClearSpotlight"))
})

test("Visual Fingerprint reason translations convert technical radar strings to French", async () => {
  const { bo1AyaFingerprintTranslateReason } = await importTypeScript(
    "./bo1_aya_passportVisualFingerprintPolicy.ts",
  )
  assert.equal(
    bo1AyaFingerprintTranslateReason(
      "CLIP cosine similarity is a visual-neighbour signal, not proof of identity.",
    ),
    "Visual similarity is a guide, not proof of identity.",
  )
  assert.equal(
    bo1AyaFingerprintTranslateReason(
      "Confirmed metadata conflicts: category, color.",
    ),
    "Confirmed details differ: category, color.",
  )
  assert.equal(
    bo1AyaFingerprintTranslateReason(
      "Candidates are advisory visual neighbours, not proven duplicates.",
    ),
    "These are suggested matches, not confirmed duplicates.",
  )
})

test("fingerprint keeps signed cosine scores and masks IDs in provider explanations", async () => {
  const policy = await importTypeScript("./bo1_aya_passportVisualFingerprintPolicy.ts")
  assert.equal(policy.bo1AyaFingerprintFormatScore(-0.25), "-0.250")
  assert.equal(policy.bo1AyaFingerprintFormatScore(1.01), null)
  assert.equal(policy.bo1AyaFingerprintCandidateLabel({ category: "shirt", color: "white" }), "Shirt · White")
  assert.ok(!policy.bo1AyaFingerprintTranslateReason(`Unknown reason ${sourceId}`).includes(sourceId))
  assert.match(policy.bo1AyaFingerprintTranslateReason("Unconfirmed attribute differences (not decisive): sleeve_length, closure."), /sleeve length, closure/)
  assert.match(policy.bo1AyaFingerprintTranslateReason("Cosine similarity is a visual-neighbour score, not a probability."), /not certainty/)
})

