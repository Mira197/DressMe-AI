export interface ColorProfile {
  skin_tone: string
  undertone: string
  hair_color: string
  eye_color: string
  contrast: string
  skin_hex: string
  hair_hex: string
  eye_hex: string
}

export type RecommendedColor = {
  name: string
  hex: string
  resolved: boolean
}

export interface ColorPaletteResult {
  recommended_colors: RecommendedColor[]
  resolved_colors?: RecommendedColor[]
  explanation: string
  confidence?: number
  season_hint?: string | null
}

export interface HairColor {
  name: string
  hex: string
}

export interface HairRecommendations {
  recommended_hair_colors: HairColor[]
  avoid_hair_colors: string[]
  reason: string
  confidence: number
  warnings?: string[]
}

export interface SimilarProfile {
  score: number
  dataset_id: number
  skin_tone: string
  undertone: string
  hair_color: string
  eye_color: string
  recommended_colors: string[]
}

export interface ColorAnalysisResponse {
  status?: "recapture_required"
  message?: string
  capture_quality?: Record<string, unknown>
  warnings?: string[]
  profile?: ColorProfile
  palette?: ColorPaletteResult
  hair_recommendations?: HairRecommendations
  hair_tryon?: Array<{ name: string; hex?: string; image_base64: string; provider?: string }>
  similar_profiles?: SimilarProfile[]
}

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || ""

export async function analyzeColorProfile(
  file: File,
  stylePreference?: string,
): Promise<ColorAnalysisResponse> {
  const formData = new FormData()
  formData.append("image", file)
  if (stylePreference) formData.append("style_preference", stylePreference)

  console.log("[BO3] selected file:", {
    name: file.name,
    type: file.type,
    size: file.size,
  })
  console.log("[BO3] style preference:", stylePreference)
  for (const [key, value] of formData.entries()) {
    console.log("[BO3 FormData]", key, value)
  }

  const response = await fetch(`${API_BASE_URL}/color-analysis/analyze`, {
    method: "POST",
    body: formData,
  })

  if (!response.ok) {
    const errorText = await response.text()
    console.error("[BO3 API ERROR]", response.status, errorText)
    throw new Error(`API ${response.status}: ${errorText || "Empty error response"}`)
  }

  return (await response.json()) as ColorAnalysisResponse
}
