/**
 * BO2 Personalized AI Stylist — Virtual Try-On API Client.
 *
 * Connects the React frontend to the Leffa VTO FastAPI endpoints:
 *   - GET  /api/bo2/vto/health
 *   - POST /api/bo2/vto/try-on
 *
 * Requirements:
 * - Uses multipart/form-data without manual Content-Type boundary
 * - Supports cancellation via AbortSignal
 * - Supports upper_body, lower_body, and full_outfit modes
 * - Handles HTTP 400, 413, 422, 502, 503 error diagnostics
 * - Distinguishes SUCCESS, PARTIAL_SUCCESS, and error states
 * - Zero secret or token exposure
 */

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

export type VTOModeBO2 = 'upper_body' | 'lower_body' | 'full_outfit'

export interface VTOHealthResponseBO2 {
  status: string
  service: string
  space_id: string
  mock_mode: boolean
  hf_token_configured: boolean
  supported_modes: VTOModeBO2[]
  target_resolution: string
}

export interface VTOGarmentPayloadBO2 {
  garment_id?: number | string
  category: string
  name?: string
  image_url?: string
  path?: string
}

export interface VTOStageMetadataBO2 {
  stage: number
  garment_id?: any
  model_type: string
  garment_type: string
  duration_seconds: number
  error?: string
}

export interface VTOPartialResultBO2 {
  stage: number
  label: string
  image: string
}

export interface VTOTryOnResponseBO2 {
  status: 'SUCCESS' | 'PARTIAL_SUCCESS'
  mode: VTOModeBO2
  is_mock: boolean
  result_image: string
  duration_seconds: number
  stages: VTOStageMetadataBO2[]
  partial_result?: VTOPartialResultBO2 | null
  error?: string
}

export interface VTOTryOnRequestBO2 {
  photo: File | Blob
  mode: VTOModeBO2
  garments: VTOGarmentPayloadBO2[]
  // Note: mockMode is intentionally omitted — inference mode is backend-controlled via DRESSME_VTO_MOCK_MODE env-var
}

export class VTOApiError_bo2 extends Error {
  status?: number
  details?: any

  constructor(message: string, status?: number, details?: any) {
    super(message)
    this.name = 'VTOApiError_bo2'
    this.status = status
    this.details = details
  }
}

/**
 * Checks Virtual Try-On backend health, active mode, and token availability.
 * Consumes zero ZeroGPU quota.
 */
export async function checkVTOHealth_bo2(signal?: AbortSignal): Promise<VTOHealthResponseBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/vto/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    })

    if (!res.ok) {
      throw new VTOApiError_bo2(`VTO health check returned HTTP ${res.status}`, res.status)
    }

    return await res.json()
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw err
    }
    if (err instanceof VTOApiError_bo2) {
      throw err
    }
    throw new VTOApiError_bo2(
      'Unable to connect to Virtual Try-On service. Please verify the backend is running.',
      0
    )
  }
}

/**
 * Executes a single or sequential Virtual Try-On request via multipart/form-data.
 * Supports cancellation via AbortSignal.
 */
export async function executeVTOTryOn_bo2(
  request: VTOTryOnRequestBO2,
  signal?: AbortSignal
): Promise<VTOTryOnResponseBO2> {
  const formData = new FormData()

  // Attach photo
  if (request.photo instanceof File) {
    formData.append('photo', request.photo, request.photo.name)
  } else {
    formData.append('photo', request.photo, 'user_photo.png')
  }

  // Attach mode
  formData.append('mode', request.mode)

  // Attach garments JSON
  formData.append('garments', JSON.stringify(request.garments))

  // Note: mock_mode is NOT sent — inference mode is determined exclusively by the backend
  // environment variable DRESSME_VTO_MOCK_MODE. Clients have no override capability.

  try {
    const res = await fetch(`${API_BASE}/api/bo2/vto/try-on`, {
      method: 'POST',
      // Note: Do NOT set Content-Type header so browser adds proper multipart boundary
      headers: {
        Accept: 'application/json',
      },
      body: formData,
      signal,
    })

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}))
      const detail = errData.detail || `VTO request failed with HTTP ${res.status}`

      if (res.status === 413) {
        throw new VTOApiError_bo2(
          'Photo exceeds the 10 MB maximum upload limit. Please choose a smaller image.',
          413,
          errData
        )
      }
      if (res.status === 422) {
        throw new VTOApiError_bo2(
          detail || 'Invalid or unsupported photo format. Please upload a JPEG, PNG, or WebP photo.',
          422,
          errData
        )
      }
      if (res.status === 400) {
        throw new VTOApiError_bo2(
          detail || 'Invalid try-on request. Please verify the selected garments.',
          400,
          errData
        )
      }
      if (res.status === 503) {
        if (detail.includes('ZeroGPU quota')) {
          throw new VTOApiError_bo2(
            'Hugging Face ZeroGPU daily quota temporarily exhausted. Please try again shortly or use Mock Mode.',
            503,
            errData
          )
        }
        throw new VTOApiError_bo2(
          detail || 'Virtual Try-On service is temporarily unavailable. Please try again later.',
          503,
          errData
        )
      }
      if (res.status === 502) {
        throw new VTOApiError_bo2(
          'The upstream Virtual Try-On space encountered an issue. Please try again in a few moments.',
          502,
          errData
        )
      }

      throw new VTOApiError_bo2(detail, res.status, errData)
    }

    const data: VTOTryOnResponseBO2 = await res.json()
    return data
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw err
    }
    if (err instanceof VTOApiError_bo2) {
      throw err
    }
    throw new VTOApiError_bo2(
      'Network error connecting to Virtual Try-On backend. Please ensure the server is reachable.',
      0
    )
  }
}

