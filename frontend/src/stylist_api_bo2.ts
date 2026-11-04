/**
 * BO2 Personalized AI Stylist — API Client.
 *
 * Connects the frontend to the BO2 FastAPI backend endpoints:
 *   - GET    /api/bo2/health
 *   - POST   /api/bo2/chat
 *   - GET    /api/bo2/recommendations
 *   - GET    /api/bo2/profile
 *   - PUT    /api/bo2/profile   (Phase 4: update & persist style DNA)
 *   - GET    /api/bo2/sessions/{session_id}
 *   - DELETE /api/bo2/sessions/{session_id}
 */

import type {
  CatalogModeBO2,
  ChatResponseBO2,
  ProfileUpdatePayloadBO2,
  RecommendationDataBO2,
  StylistHealthBO2,
  UserProfileBO2,
} from './stylist_types_bo2'

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

class StylistApiError extends Error {
  status?: number
  constructor(message: string, status?: number) {
    super(message)
    this.name = 'StylistApiError'
    this.status = status
  }
}

/**
 * Check the operational health and model readiness of the BO2 stylist service.
 */
export async function checkHealth_bo2(): Promise<StylistHealthBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/health`, {
      headers: { 'Accept': 'application/json' },
    })
    if (!res.ok) {
      throw new StylistApiError(`Health check failed with status ${res.status}`, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof StylistApiError) throw err
    throw new StylistApiError('Cannot connect to AI Stylist backend. Please ensure backend is running.', 0)
  }
}

/**
 * Send a user message to the BO2 conversational stylist agent.
 * Supports multi-turn conversation context via session_id.
 */
export async function sendChatMessage_bo2(
  message: string,
  sessionId?: string,
  catalogMode: CatalogModeBO2 = 'production',
): Promise<ChatResponseBO2> {
  try {
    const payload: { message: string; session_id?: string; catalog_mode?: CatalogModeBO2 } = {
      message: message.trim(),
      catalog_mode: catalogMode,
    }
    if (sessionId) {
      payload.session_id = sessionId
    }

    const res = await fetch(`${API_BASE}/api/bo2/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: JSON.stringify(payload),
    })

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}))
      const detail = errData.detail || `Request failed with HTTP ${res.status}`

      if (res.status === 429) {
        throw new StylistApiError(
          'Groq token limit reached (7,000 tokens/min limit on free tier). Please wait a few moments before sending your next request.',
          429,
        )
      }
      if (res.status === 503) {
        throw new StylistApiError(
          'Wardrobe retrieval service is temporarily unavailable. Please try again shortly.',
          503,
        )
      }
      throw new StylistApiError(detail, res.status)
    }

    return await res.json()
  } catch (err: any) {
    if (err instanceof StylistApiError) throw err
    throw new StylistApiError(
      'Network error connecting to DressMe AI Stylist. Ensure the backend server is running on http://127.0.0.1:8000.',
      0,
    )
  }
}

/**
 * Fetch direct Top-3 outfit recommendations for an occasion without consuming LLM tokens.
 */
export async function getRecommendations_bo2(
  occasion: string,
  season: string = 'Fall',
  includeOuterwear: boolean = true,
  catalogMode: CatalogModeBO2 = 'production',
): Promise<RecommendationDataBO2> {
  try {
    const params = new URLSearchParams({
      occasion,
      season,
      include_outerwear: String(includeOuterwear),
      include_accessory: 'true',
      catalog_mode: catalogMode,
    })
    const res = await fetch(`${API_BASE}/api/bo2/recommendations?${params.toString()}`, {
      headers: { 'Accept': 'application/json' },
    })

    if (!res.ok) {
      throw new StylistApiError(`Failed to fetch recommendations: HTTP ${res.status}`, res.status)
    }

    return await res.json()
  } catch (err: any) {
    if (err instanceof StylistApiError) throw err
    throw new StylistApiError('Failed to fetch outfit recommendations from backend.', 0)
  }
}

/**
 * Retrieve Nour's active style preferences from the BO2 profile module.
 */
export async function getUserProfile_bo2(): Promise<UserProfileBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/profile`, {
      headers: { 'Accept': 'application/json' },
    })
    if (!res.ok) {
      throw new StylistApiError(`Failed to fetch profile: HTTP ${res.status}`, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof StylistApiError) throw err
    throw new StylistApiError('Failed to load user style profile.', 0)
  }
}

/**
 * Clear/reset an active conversation session on the backend.
 */
export async function resetSession_bo2(sessionId: string): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/bo2/sessions/${sessionId}`, {
      method: 'DELETE',
    })
  } catch (err) {
    console.warn('Failed to delete session on backend:', err)
  }
}

/**
 * Update and persist the user's Style DNA profile on the backend.
 * Sends only the fields that should change (partial update / PATCH semantics via PUT).
 */
export async function updateUserProfile_bo2(
  payload: ProfileUpdatePayloadBO2,
): Promise<UserProfileBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/profile`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: JSON.stringify(payload),
    })
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}))
      const detail = errData.detail || `Profile update failed with HTTP ${res.status}`
      if (res.status === 422) {
        throw new StylistApiError(`Validation error: ${JSON.stringify(detail)}`, 422)
      }
      throw new StylistApiError(detail, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof StylistApiError) throw err
    throw new StylistApiError('Failed to update style profile on backend.', 0)
  }
}
