import type { BO1AyaFashionClassification, BO1AyaFashionDecision, BO1AyaFashionReview, BO1AyaFashionUniverse } from "../../types/bo1_aya_types"

/** Exact BO1 taxonomy; a navigation catalogue, never fabricated classifications. */
export const BO1_AYA_FASHION_CORNERS = {
  "Wardrobe Studio": ["Knit & Tops", "Denim & Bottoms", "Dress Avenue", "Outerwear Lab", "Sneaker Station", "Shoe Gallery", "Sport Corner"],
  "Vanity Lounge": ["Perfume Bar", "Makeup Artist Studio", "Skincare Spa", "Bag Boutique", "Jewelry Box", "Watch & Shades", "Nail Bar", "Hair Accessories"],
} as const
export const BO1_AYA_FASHION_SESSION_KEY = "bo1_aya_fashion_session"
export const BO1_AYA_FASHION_PENDING_KEY = "bo1_aya_fashion_pending"
export const bo1AyaFashionUuid = (v: unknown): v is string => typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v)
const record = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v)
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v)
export function bo1AyaFashionChoice(universe: unknown, corner: unknown): boolean {
  return typeof universe === "string" && Object.prototype.hasOwnProperty.call(BO1_AYA_FASHION_CORNERS, universe) &&
    (BO1_AYA_FASHION_CORNERS[universe as BO1AyaFashionUniverse] as readonly unknown[]).includes(corner)
}
export function bo1AyaFashionCornersValid(v: unknown): boolean {
  return record(v) && Object.keys(v).length === 2 && Object.entries(BO1_AYA_FASHION_CORNERS).every(([u, corners]) =>
    Array.isArray(v[u]) && corners.length === v[u].length && corners.every((c, i) => (v[u] as unknown[])[i] === c))
}
export function bo1AyaFashionClassificationValid(v: unknown): v is BO1AyaFashionClassification {
  if (!record(v)) return false
  const a = v.prediction, b = v.second_prediction
  return [a, b].every(p => record(p) && bo1AyaFashionChoice(p.universe, p.corner) && finite(p.score) && p.score >= -1 && p.score <= 1) &&
    record(a) && record(b) && a.corner !== b.corner && finite(a.score) && finite(b.score) &&
    finite(v.score_margin) && v.score_margin >= 0 && Math.abs(a.score - b.score - v.score_margin) < 1e-6 &&
    finite(v.review_margin) && v.review_margin >= 0 && v.ambiguous === (v.score_margin < v.review_margin) &&
    v.verification_status === (v.ambiguous ? "review_required" : "predicted_unverified") &&
    v.requires_human_validation === true && v.taxonomy_membership === "unverified" &&
    v.out_of_taxonomy_detection === "not_calibrated" && v.score_semantics === "mean_cosine_similarity" &&
    typeof v.config_version === "string" && /^sha256:[0-9a-f]{64}$/.test(v.config_version)
}
export function bo1AyaFashionReviewValid(v: unknown): v is BO1AyaFashionReview {
  if (!record(v) || !bo1AyaFashionUuid(v.confirmation_id) || !bo1AyaFashionUuid(v.garment_id) ||
    !bo1AyaFashionUuid(v.session_id) || !bo1AyaFashionClassificationValid(v.classification) ||
    !bo1AyaFashionCornersValid(v.corners) || !Number.isFinite(Date.parse(String(v.expires_at))) ||
    !["pending", "rejected", "expired", "consumed"].includes(String(v.status)) ||
    v.config_version !== v.classification.config_version || !record(v.duplicate_snapshot) ||
    !["checked", "unavailable"].includes(String(v.duplicate_snapshot.status)) || !Array.isArray(v.duplicate_snapshot.candidates) ||
    !v.duplicate_snapshot.candidates.every(c => record(c) && record(c.garment) && bo1AyaFashionUuid(c.garment.garment_id) &&
      typeof c.garment.category === "string" && (c.garment.color === null || typeof c.garment.color === "string") &&
      finite(c.visual_similarity) && c.visual_similarity >= -1 && c.visual_similarity <= 1 && c.duplicate_confirmed === false)) return false
  return v.status === "consumed" ? bo1AyaFashionChoice(v.final_universe, v.final_corner) &&
    typeof v.confirmed_at === "string" && Number.isFinite(Date.parse(v.confirmed_at)) :
    v.final_universe === null && v.final_corner === null && v.confirmed_at === null
}
export function bo1AyaFashionCanDecide(review: BO1AyaFashionReview | null, now = Date.now()): boolean {
  return review?.status === "pending" && Date.parse(review.expires_at) > now
}
/** Strict projection: a Top-1 object also has a score at runtime, even when
 * TypeScript types it as a universe/corner choice. Never spread that object.
 */
export function bo1AyaFashionDecisionPayload(
  review: Pick<BO1AyaFashionReview, "confirmation_id" | "garment_id" | "session_id">,
  decision: BO1AyaFashionDecision["decision"],
  choice: { universe: BO1AyaFashionUniverse; corner: string } | null,
  acknowledged: boolean,
): BO1AyaFashionDecision {
  const ids = { confirmation_id: review.confirmation_id, garment_id: review.garment_id, session_id: review.session_id, decision }
  if (decision !== "approve") return ids
  if (!choice || !bo1AyaFashionChoice(choice.universe, choice.corner) || acknowledged !== true)
    throw new Error("Approval requires a valid explicit choice and duplicate-warning acknowledgment")
  return { ...ids, universe: choice.universe, corner: choice.corner, acknowledge_duplicates: acknowledged }
}
export function bo1AyaFashionGroup<T extends { metadata: { garment_id: string } }>(items: T[], assignments: Map<string, BO1AyaFashionReview | null>, corner: string): T[] {
  return items.filter(item => {
    const result = assignments.get(item.metadata.garment_id)
    return result?.status === "consumed" && result.final_corner === corner
  })
}
export function bo1AyaFashionError(status: number): string {
  return ({0: "Connection interrupted. Check your decision's status before trying again.",
    404: "We could not find this item or its suggestion. Please refresh and try again.",
    409: "This action is no longer available. The item may have changed, the confirmation may already be used, or another decision may be pending.",
    410: "This suggestion expired. Start a new analysis; no additional collection was confirmed.",
    422: "Choose a valid collection and acknowledge the warnings before confirming.",
    502: "We could not verify the collection response. No new collection has been confirmed.",
    503: "Collections are temporarily unavailable. Check your request's status before trying again.",
  } as Record<number, string>)[status] || "We could not finish this action. Check its status before trying again."
}
