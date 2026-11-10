export type BO1AyaFashionUniverse = "Wardrobe Studio" | "Vanity Lounge"
export type BO1AyaFashionPrediction = {
  universe: BO1AyaFashionUniverse
  corner: string
  score: number
}
export type BO1AyaFashionClassification = {
  prediction: BO1AyaFashionPrediction
  second_prediction: BO1AyaFashionPrediction
  score_margin: number
  review_margin: number
  ambiguous: boolean
  verification_status: "predicted_unverified" | "review_required"
  config_version: string
  score_semantics: "mean_cosine_similarity"
  requires_human_validation: true
  taxonomy_membership: "unverified"
  out_of_taxonomy_detection: "not_calibrated"
}
export type BO1AyaFashionProposal = {
  analysis_id: string
  garment_id: string
  session_id: string
  expires_at: string
  classification: BO1AyaFashionClassification
  corners: Record<BO1AyaFashionUniverse, string[]>
}
export type BO1AyaFashionReview = {
  confirmation_id: string
  garment_id: string
  session_id: string
  status: "pending" | "rejected" | "expired" | "consumed"
  classification: BO1AyaFashionClassification
  final_universe: BO1AyaFashionUniverse | null
  final_corner: string | null
  expires_at: string
  confirmed_at: string | null
  config_version: string
  corners: Record<BO1AyaFashionUniverse, string[]>
  duplicate_snapshot: { status: "checked" | "unavailable"; candidates: BO1AyaDuplicateRadarCandidate[] }
}
export type BO1AyaFashionDecision = {
  confirmation_id: string
  garment_id: string
  session_id: string
  decision: "approve" | "reject" | "cancel"
  universe?: BO1AyaFashionUniverse
  corner?: string
  acknowledge_duplicates?: boolean
}

export type BO1AyaGarment = {
  addition_outcome?: "created" | "restored" | "existing"
  metadata: {
    garment_id: string
    category: string
    color: string | null
    style: string | null
    season: string | null
    pattern: string | null
    sleeve_length: string | null
    closure: string | null
    image_uri: string | null
    created_at: string
    attribute_provenance: Record<string, "predicted" | "confirmed">
  }
  indexing_status: "pending" | "indexed" | "failed"
  updated_at: string
  image_url: string
}

export type BO1AyaSearchHit = {
  garment_id: string
  score: number
  metadata: BO1AyaGarment["metadata"]
}

export type BO1AyaAnalysis = {
  analysis_id: string
  expires_at?: string
  predicted_category: string | null
  ambiguous: boolean
  abstained: boolean
  category_matches: { category: string; score: number }[]
  duplicate_check_status?: "checked" | "unavailable"
  duplicate_candidates?: BO1AyaDuplicateCandidate[]
  attribute_suggestions?: Partial<Record<"color" | "style" | "season" | "pattern" | "sleeve_length" | "closure", {
    predicted: string | null
    matches: { value: string; score: number }[]
    ambiguous: boolean
    score_margin: number
    method: "clip_cosine" | "clip_cosine_and_foreground" | "not_applicable" | "category_use_hint"
    explanation?: string | null
  }>>
  requires_review: true
}

export type BO1AyaDuplicateCandidate = {
  garment: {
    garment_id: string
    category: string
    color: string | null
    style: string | null
    season: string | null
    pattern: string | null
    sleeve_length: string | null
    closure: string | null
  }
  visual_similarity: number
  same_category: boolean
  relation: "probable_duplicate" | "very_similar" | "distinct" | "uncertain"
  compared_attributes: Record<string, {
    incoming_value: string
    candidate_value: string
    matches: boolean
    reliable: boolean
  }>
  uncertain: boolean
  reasons: string[]
  duplicate_confirmed: false
  reason: string
}

export type BO1AyaDuplicateRadarCandidate = {
  garment: BO1AyaDuplicateCandidate["garment"] & {
    attribute_provenance: Record<string, "predicted" | "confirmed">
  }
  visual_similarity: number
  same_category: boolean
  relation: "probable_duplicate" | "very_similar" | "distinct" | "uncertain"
  compared_attributes: Record<string, {
    incoming_value: string
    candidate_value: string
    matches: boolean
    reliable: boolean
  }>
  uncertain: boolean
  reasons: string[]
  duplicate_confirmed: false
  reason: string
}

/** Exact successful response shape from the BO1 stored-garment Duplicate Radar route. */
export type BO1AyaDuplicateRadarResponse = {
  status: "available"
  candidates: BO1AyaDuplicateRadarCandidate[]
  score_semantics: "cosine_similarity"
  score_note: string
  interpretation: string
  heuristics: {
    probable_duplicate_at: number
    very_similar_at: number
    calibrated: false
  }
}

export type BO1AyaReviewedAttributes = {
  category: string
  color: string | null
  style: string | null
  season: string | null
  pattern: string | null
  sleeve_length: string | null
  closure: string | null
}

export type BO1AyaConfirmation = {
  confirmation_id: string
  status: "pending" | "approved" | "rejected" | "expired" | "consumed" | "unavailable"
  garment_id: string
  expires_at: string
}

export type BO1AyaGallerySelection = {
  garment_ids: string[]
  source: "list_wardrobe" | "search_wardrobe" | "find_similar"
  match_count: number
}

export type BO1AyaAgentResponse = {
  request_id: string
  session_id: string
  status: "completed" | "failed" | "awaiting_confirmation" | "pending" | "running"
  message: string
  error_code: string | null
  confirmation: BO1AyaConfirmation & { session_id: string } | null
  confirmation_required: {
    confirmation_token: string
    expires_at: string
    target_garment_ids: string[]
  } | null
  gallery_selection?: BO1AyaGallerySelection | null
  wardrobe_page?: BO1AyaChatWardrobePage | null
}

export type BO1AyaChatWardrobePage = {
  items: {name: string; number: number; fields: {label: string; value: string; status: string}[]}[]
  offset: number; limit: number; total: number | null; next_offset: number | null
  filters: Record<string,string>; read_at?: string
}

export type BO1AyaDecisionOutcome = {
  confirmation_id: string
  status: BO1AyaConfirmation["status"]
  garment_deleted: boolean
  vector_synchronized: boolean
  message: string
}

export type BO1AyaInsightsSeason = "spring" | "summer" | "autumn" | "winter"
export type BO1AyaInsightsAttribute = "category" | "color" | "season" | "style" | "pattern" | "sleeve_length" | "closure"
export type BO1AyaAttributeCoverage = {
  known: number
  missing_or_unknown: number
  not_applicable: number
  applicable: number
  completeness_rate: number | null
}
export type BO1AyaWardrobeInsights = {
  schema_version: 1
  dna: {
    total_unique: number
    distributions: Record<BO1AyaInsightsAttribute, Record<string, number>>
    all_seasons_count: number
    selected_season: BO1AyaInsightsSeason | null
    compatible_with_selected_season: number | null
    coverage: Record<BO1AyaInsightsAttribute, BO1AyaAttributeCoverage>
    overall_completeness_rate: number | null
    most_represented: { category: string[]; color: string[] }
  }
  xray: {
    garment_quality: {
      garment_id: string
      missing_or_unknown: BO1AyaInsightsAttribute[]
      predicted_to_verify: BO1AyaInsightsAttribute[]
      indexing_status: "pending" | "indexed" | "failed"
    }[]
    missing_attribute_garments: number
    predicted_attribute_garments: number
    non_indexed_garments: number
    indexing_counts: { pending: number; indexed: number; failed: number }
    descriptive_concentrations: {
      attribute: "category" | "color"
      value: string
      count: number
      denominator: number
      share: number
      calibrated: false
    }[]
    duplicate_candidates: null
    unavailable_information: string[]
  }
}
