import type {
  BO1AyaFashionDecision,
  BO1AyaFashionProposal,
  BO1AyaFashionReview,
  BO1AyaAgentResponse,
  BO1AyaAnalysis,
  BO1AyaConfirmation,
  BO1AyaDecisionOutcome,
  BO1AyaDuplicateRadarCandidate,
  BO1AyaDuplicateRadarResponse,
  BO1AyaGallerySelection,
  BO1AyaGarment,
  BO1AyaInsightsSeason,
  BO1AyaReviewedAttributes,
  BO1AyaSearchHit,
  BO1AyaWardrobeInsights,
} from "../types/bo1_aya_types"
import { bo1AyaParseWardrobeInsights } from "./bo1_aya_insightsPolicy"
import { englishError } from "./bo1_aya_englishCopy"
import { bo1AyaStudioJob, bo1AyaStudioStatus, bo1AyaStudioRefinement, bo1AyaStudioDemo } from "../components/bo1_aya/bo1_aya_studio3dPolicy"

export const BO1_AYA_API_ORIGIN = "http://127.0.0.1:8761"
const base = `${BO1_AYA_API_ORIGIN}/api/bo1-aya`

export class BO1AyaApiError extends Error {
  readonly existingGarmentId?: string

  constructor(
    message: string,
    readonly status: number,
    readonly technicalDetail?: unknown,
  ) {
    super(message)
    const detail = typeof technicalDetail === "string" ? technicalDetail : ""
    const match = detail.match(
      /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i,
    )
    this.existingGarmentId = match?.[0]
  }
}

const gallerySources = new Set([
  "list_wardrobe",
  "search_wardrobe",
  "find_similar",
])
const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const radarRelations = new Set([
  "probable_duplicate",
  "very_similar",
  "distinct",
  "uncertain",
])
const radarAttributes = new Set([
  "category",
  "color",
  "style",
  "pattern",
  "sleeve_length",
  "closure",
])

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value)

function validRadarCandidate(
  value: unknown,
): value is BO1AyaDuplicateRadarCandidate {
  if (
    !isRecord(value) ||
    !isRecord(value.garment) ||
    !isRecord(value.compared_attributes)
  )
    return false
  const garment = value.garment
  if (
    typeof garment.garment_id !== "string" ||
    !uuidPattern.test(garment.garment_id) ||
    typeof garment.category !== "string" ||
    !garment.category.trim() ||
    !["color", "style", "season", "pattern", "sleeve_length", "closure"].every(
      (key) => garment[key] === null || typeof garment[key] === "string",
    ) ||
    !isRecord(garment.attribute_provenance) ||
    !Object.values(garment.attribute_provenance).every(
      (value) => value === "predicted" || value === "confirmed",
    )
  )
    return false
  if (
    typeof value.visual_similarity !== "number" ||
    !Number.isFinite(value.visual_similarity) ||
    value.visual_similarity < -1 ||
    value.visual_similarity > 1 ||
    typeof value.same_category !== "boolean" ||
    typeof value.relation !== "string" ||
    !radarRelations.has(value.relation) ||
    typeof value.uncertain !== "boolean" ||
    value.uncertain !== (value.relation === "uncertain") ||
    !Array.isArray(value.reasons) ||
    !value.reasons.every((reason) => typeof reason === "string") ||
    value.duplicate_confirmed !== false ||
    typeof value.reason !== "string"
  )
    return false
  for (const [attribute, comparison] of Object.entries(
    value.compared_attributes,
  )) {
    if (
      !radarAttributes.has(attribute) ||
      !isRecord(comparison) ||
      typeof comparison.incoming_value !== "string" ||
      typeof comparison.candidate_value !== "string" ||
      typeof comparison.matches !== "boolean" ||
      typeof comparison.reliable !== "boolean"
    )
      return false
  }
  return true
}

/** Defensively parse only the actual stored-garment Duplicate Radar success contract. */
export function bo1AyaNormalizeDuplicateRadarResponse(
  value: unknown,
): BO1AyaDuplicateRadarResponse | null {
  if (
    !isRecord(value) ||
    value.status !== "available" ||
    !Array.isArray(value.candidates) ||
    !value.candidates.every(validRadarCandidate) ||
    value.score_semantics !== "cosine_similarity" ||
    typeof value.score_note !== "string" ||
    typeof value.interpretation !== "string" ||
    !isRecord(value.heuristics) ||
    typeof value.heuristics.probable_duplicate_at !== "number" ||
    !Number.isFinite(value.heuristics.probable_duplicate_at) ||
    typeof value.heuristics.very_similar_at !== "number" ||
    !Number.isFinite(value.heuristics.very_similar_at) ||
    value.heuristics.probable_duplicate_at < -1 ||
    value.heuristics.probable_duplicate_at > 1 ||
    value.heuristics.very_similar_at < -1 ||
    value.heuristics.very_similar_at > 1 ||
    value.heuristics.very_similar_at >=
      value.heuristics.probable_duplicate_at ||
    value.heuristics.calibrated !== false
  )
    return null
  const ids = value.candidates.map((item) =>
    (item as BO1AyaDuplicateRadarCandidate).garment.garment_id.toLowerCase(),
  )
  if (new Set(ids).size !== ids.length) return null
  return value as unknown as BO1AyaDuplicateRadarResponse
}

/** Validate the BO1 server's optional structured selection; malformed data never becomes an empty result. */
export function bo1AyaNormalizeGallerySelection(
  value: unknown,
): BO1AyaGallerySelection | null {
  if (value === null || value === undefined) return null
  if (!value || typeof value !== "object") return null
  const candidate = value as Record<string, unknown>
  if (
    !gallerySources.has(String(candidate.source)) ||
    !Array.isArray(candidate.garment_ids) ||
    !Number.isInteger(candidate.match_count) ||
    Number(candidate.match_count) < 0 ||
    Number(candidate.match_count) > 100 ||
    candidate.match_count !== candidate.garment_ids.length
  )
    return null
  const ids = candidate.garment_ids
  if (
    !ids.every(
      (id): id is string => typeof id === "string" && uuidPattern.test(id),
    )
  )
    return null
  const normalizedIds = ids.map((id) => id.toLowerCase())
  if (new Set(normalizedIds).size !== normalizedIds.length) return null
  return {
    garment_ids: normalizedIds,
    source: candidate.source as BO1AyaGallerySelection["source"],
    match_count: normalizedIds.length,
  }
}

export function bo1AyaCanApprove(
  record: BO1AyaConfirmation,
  garmentId: string,
): boolean {
  return (
    record.status === "pending" &&
    record.garment_id === garmentId &&
    Number.isFinite(Date.parse(record.expires_at)) &&
    Date.parse(record.expires_at) > Date.now()
  )
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${base}${path}`, init)
  } catch {
    throw new BO1AyaApiError(
      "We could not connect to your wardrobe. Please try again later.",
      0,
    )
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String(body.detail)
        : `HTTP ${response.status}`
    throw new BO1AyaApiError(englishError(response.status, detail), response.status, detail)
  }
  try {
    return (await response.json()) as T
  } catch {
    throw new BO1AyaApiError("We could not read the response. Please try again.", 502)
  }
}

function json(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }
}

function image(file: File, signal?: AbortSignal): RequestInit {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type))
    throw new BO1AyaApiError("Choose a JPEG, PNG, or WEBP image.", 415)
  if (!file.size || file.size > 25 * 1024 * 1024)
    throw new BO1AyaApiError("Choose an image under 25 MB.", 413)
  return {
    method: "POST",
    headers: { "Content-Type": file.type },
    body: file,
    signal,
  }
}

export const bo1AyaWardrobeApi = {
  studioStatus: (signal?: AbortSignal) => request<unknown>("/3d-studio/status", { signal }).then(bo1AyaStudioStatus),
  studioDemo: (signal?: AbortSignal) => request<unknown>("/3d-studio/demo", {signal}).then(bo1AyaStudioDemo),
  studioGenerate: (file: File) => request<unknown>("/3d-studio/reconstruct", image(file)).then(bo1AyaStudioJob),
  studioJob: (id: string, signal?: AbortSignal) => request<unknown>(`/3d-studio/jobs/${encodeURIComponent(id)}`, { signal }).then(bo1AyaStudioJob),
  studioSmooth: (id: string) => request<unknown>(`/3d-studio/jobs/${encodeURIComponent(id)}/smooth`, { method: "POST" }).then(value => bo1AyaStudioRefinement(value, id)),
  fashionClassify: (id: string, sessionId: string, signal?: AbortSignal) =>
    request<BO1AyaFashionProposal>(`/garments/${encodeURIComponent(id)}/fashion/classify`,
      { ...json({ session_id: sessionId }), signal }),
  fashionProposal: (id: string, analysisId: string, sessionId: string, signal?: AbortSignal) =>
    request<BO1AyaFashionProposal>(`/garments/${encodeURIComponent(id)}/fashion/proposals/${encodeURIComponent(analysisId)}?session_id=${encodeURIComponent(sessionId)}`, { signal }),
  fashionRequestConfirmation: (id: string, analysisId: string, sessionId: string) =>
    request<BO1AyaFashionReview>(`/garments/${encodeURIComponent(id)}/fashion/confirmations`,
      json({ analysis_id: analysisId, session_id: sessionId })),
  fashionConfirmation: (id: string, confirmationId: string, sessionId: string, signal?: AbortSignal) =>
    request<BO1AyaFashionReview>(`/garments/${encodeURIComponent(id)}/fashion/confirmations/${encodeURIComponent(confirmationId)}?session_id=${encodeURIComponent(sessionId)}`, { signal }),
  fashionDecide: (body: BO1AyaFashionDecision) =>
    request<BO1AyaFashionReview>(`/garments/${encodeURIComponent(body.garment_id)}/fashion/confirmations/${encodeURIComponent(body.confirmation_id)}/decision`, json(body)),
  fashionRecover: (id: string, confirmationId: string, sessionId: string) =>
    request<BO1AyaFashionReview>(`/garments/${encodeURIComponent(id)}/fashion/confirmations/${encodeURIComponent(confirmationId)}/recover`, json({ session_id: sessionId })),
  fashionConfirmed: (id: string, signal?: AbortSignal) =>
    request<BO1AyaFashionReview | null>(`/garments/${encodeURIComponent(id)}/fashion/confirmed`, { signal }),
  health: () =>
    request<{ status: string; service: string; mode: string }>("/health"),
  async listGarments(signal?: AbortSignal): Promise<BO1AyaGarment[]> {
    const items: BO1AyaGarment[] = []
    for (let offset = 0; ; offset += 100) {
      const page = await request<{ items: BO1AyaGarment[] }>(
        `/garments?offset=${offset}&limit=100`,
        signal ? { signal } : undefined,
      )
      items.push(...page.items)
      if (page.items.length < 100) return items
    }
  },
  getGarment: (id: string, signal?: AbortSignal) =>
    request<BO1AyaGarment>(`/garments/${encodeURIComponent(id)}`, { signal }),
  confirmSeasons: (id: string, season: string | null, expectedUpdatedAt: string) =>
    request<BO1AyaGarment>(`/garments/${encodeURIComponent(id)}/season`, json({season, expected_updated_at: expectedUpdatedAt})),
  async getWardrobeInsights(
    season?: BO1AyaInsightsSeason,
    signal?: AbortSignal,
  ): Promise<BO1AyaWardrobeInsights> {
    const value = await request<unknown>(
      `/wardrobe/insights${
        season ? `?season=${encodeURIComponent(season)}` : ""
      }`,
      { signal },
    )
    const result = bo1AyaParseWardrobeInsights(value)
    if (!result)
      throw new BO1AyaApiError(
        "We could not verify your wardrobe overview.",
        502,
      )
    return result
  },
  imageUrl: (path: string) => `${BO1_AYA_API_ORIGIN}${path}`,
  analyzeImage: (file: File, signal?: AbortSignal) =>
    request<BO1AyaAnalysis>("/images/analyze", image(file, signal)),
  confirmAdd: (id: string, attributes: BO1AyaReviewedAttributes) =>
    request<BO1AyaGarment>(
      `/images/${encodeURIComponent(id)}/confirm`,
      json(attributes),
    ),
  searchText: (query: string, topK = 5) =>
    request<{ results: BO1AyaSearchHit[] }>(
      "/search/text",
      json({ query, top_k: topK }),
    ),
  searchImage: (file: File, topK = 5) =>
    request<{ results: BO1AyaSearchHit[] }>(
      `/search/image?top_k=${topK}`,
      image(file),
    ),
  similar: (id: string, topK = 5) =>
    request<{ results: BO1AyaSearchHit[] }>(
      `/garments/${encodeURIComponent(id)}/similar?top_k=${topK}`,
    ),
  async duplicateRadar(
    id: string,
    topK = 5,
    signal?: AbortSignal,
  ): Promise<BO1AyaDuplicateRadarResponse> {
    const value = await request<unknown>(
      `/garments/${encodeURIComponent(id)}/duplicates?top_k=${topK}`,
      { signal },
    )
    const result = bo1AyaNormalizeDuplicateRadarResponse(value)
    if (!result)
      throw new BO1AyaApiError("We could not verify the similarity results.", 502)
    return result
  },
  async chat(
    sessionId: string,
    message: string,
    selectedGarmentId?: string | null,
    wardrobePage?: {offset:number;limit:number;[key:string]:string|number},
  ): Promise<BO1AyaAgentResponse> {
    // Only send the hint if it passes local UUID validation.
    // The server independently re-validates ownership and active status.
    const body: Record<string, unknown> = { session_id: sessionId, message }
    if (wardrobePage) body.wardrobe_page = wardrobePage
    if (
      selectedGarmentId &&
      uuidPattern.test(selectedGarmentId)
    ) {
      body.selected_garment_id = selectedGarmentId.toLowerCase()
    }
    const response = await request<unknown>("/chat", json(body))
    if (!response || typeof response !== "object")
      throw new BO1AyaApiError("We could not verify Aya's reply.", 502)
    const rawBody = response as Record<string, unknown>
    return {
      ...rawBody,
      gallery_selection: bo1AyaNormalizeGallerySelection(
        rawBody.gallery_selection,
      ),
    } as BO1AyaAgentResponse
  },

  confirmation: (id: string, sessionId: string) =>
    request<BO1AyaConfirmation>(
      `/confirmations/${encodeURIComponent(id)}?session_id=${encodeURIComponent(sessionId)}`,
    ),
  decide: (
    id: string,
    sessionId: string,
    decision: "approve" | "reject" | "cancel",
  ) =>
    request<BO1AyaDecisionOutcome>(
      `/confirmations/${encodeURIComponent(id)}/decision`,
      json({ session_id: sessionId, decision }),
    ),
}
