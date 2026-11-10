/**
 * DressMe BO2 — Favorites API Client.
 * Phase 8: My Saved Looks (2D Outfit Favorites).
 *
 * Connects the frontend to the BO2 FastAPI favorites endpoints:
 *   - GET    /api/bo2/favorites
 *   - POST   /api/bo2/favorites
 *   - DELETE /api/bo2/favorites/{favorite_id}
 *   - GET    /api/bo2/favorites/check/{outfit_id}
 */

import type {
  FavoriteCreatePayloadBO2,
  FavoriteDeleteResponseBO2,
  FavoriteListResponseBO2,
  FavoriteOutfitBO2,
} from './favorites_types_bo2'
import type { OutfitItemBO2 } from './stylist_types_bo2'

const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

export class FavoritesApiErrorBO2 extends Error {
  status?: number
  constructor(message: string, status?: number) {
    super(message)
    this.name = 'FavoritesApiErrorBO2'
    this.status = status
  }
}

/**
 * Fetch all saved favorite looks from the backend.
 */
export async function getFavorites_bo2(): Promise<FavoriteListResponseBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/favorites`, {
      headers: { Accept: 'application/json' },
    })
    if (!res.ok) {
      throw new FavoritesApiErrorBO2(`Failed to fetch favorites: HTTP ${res.status}`, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof FavoritesApiErrorBO2) throw err
    throw new FavoritesApiErrorBO2('Cannot connect to Favorites service.', 0)
  }
}

/**
 * Save an outfit recommendation to favorites.
 */
export async function saveFavorite_bo2(outfit: OutfitItemBO2): Promise<FavoriteOutfitBO2> {
  const payload: FavoriteCreatePayloadBO2 = {
    outfit_id: outfit.outfit_id,
    title: outfit.title,
    occasion: outfit.occasion,
    style_match_percent: outfit.style_match_percent,
    garments: outfit.garments.map((g) => ({
      name: g.name,
      category: g.category,
      article_type: g.article_type,
      color: g.color,
      season: g.season,
      pattern: g.pattern,
      image_url: g.image_url,
    })),
    scores: outfit.scores,
    explanation: outfit.explanation,
    style_chips: outfit.style_chips,
  }

  try {
    const res = await fetch(`${API_BASE}/api/bo2/favorites`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
    })
    if (!res.ok) {
      const errText = await res.text()
      throw new FavoritesApiErrorBO2(`Failed to save outfit: ${errText}`, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof FavoritesApiErrorBO2) throw err
    throw new FavoritesApiErrorBO2('Cannot connect to Favorites service.', 0)
  }
}

/**
 * Remove an outfit from favorites by its favorite ID or original outfit_id.
 */
export async function deleteFavorite_bo2(
  favoriteIdOrOutfitId: string,
): Promise<FavoriteDeleteResponseBO2> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/favorites/${encodeURIComponent(favoriteIdOrOutfitId)}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    })
    if (!res.ok) {
      throw new FavoritesApiErrorBO2(`Failed to remove favorite: HTTP ${res.status}`, res.status)
    }
    return await res.json()
  } catch (err: any) {
    if (err instanceof FavoritesApiErrorBO2) throw err
    throw new FavoritesApiErrorBO2('Cannot connect to Favorites service.', 0)
  }
}

/**
 * Check if a specific outfit is currently saved.
 */
export async function checkFavorite_bo2(outfitId: string): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/bo2/favorites/check/${encodeURIComponent(outfitId)}`, {
      headers: { Accept: 'application/json' },
    })
    if (!res.ok) return false
    const data = await res.json()
    return !!data.is_favorite
  } catch {
    return false
  }
}

