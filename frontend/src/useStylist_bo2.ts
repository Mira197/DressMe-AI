/**
 * BO2 Personalized AI Stylist — React State & Orchestration Hook.
 *
 * Phase 4: Added profile editing, save, cancel, and reset support.
 * Profile save invalidates outfit cache and triggers fresh recommendations.
 */

import { useEffect, useRef, useState } from 'react'
import {
  checkHealth_bo2,
  getRecommendations_bo2,
  getUserProfile_bo2,
  resetSession_bo2,
  sendChatMessage_bo2,
  updateUserProfile_bo2,
} from './stylist_api_bo2'
import type {
  CatalogModeBO2,
  ChatMessageBO2,
  OutfitItemBO2,
  ProfileUpdatePayloadBO2,
  UserProfileBO2,
} from './stylist_types_bo2'

const INITIAL_MESSAGE: ChatMessageBO2 = {
  id: 'msg-welcome',
  from: 'stylist',
  text: "Hello Nour! I'm your DressMe personal stylist. Tell me what occasion or look you're planning, or select an occasion above to view Top-3 curated outfits tailored to your soft-neutral aesthetic.",
  timestamp: Date.now(),
}

export function useStylist_bo2() {
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessageBO2[]>([INITIAL_MESSAGE])
  const [currentOccasion, setCurrentOccasion] = useState<string>('University')
  const [catalogMode, setCatalogMode] = useState<CatalogModeBO2>('production')
  const [outfits, setOutfits] = useState<OutfitItemBO2[]>([])
  const [activeOutfitIndex, setActiveOutfitIndex] = useState<number>(0)
  const [profile, setProfile] = useState<UserProfileBO2 | null>(null)

  const [loadingChat, setLoadingChat] = useState<boolean>(false)
  const [loadingOutfits, setLoadingOutfits] = useState<boolean>(false)
  const [savingProfile, setSavingProfile] = useState<boolean>(false)
  const [profileSaveError, setProfileSaveError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [backendReady, setBackendReady] = useState<boolean>(false)

  // Cache recommendations by occasion and catalog mode to avoid redundant calls
  const outfitCache = useRef<Record<string, OutfitItemBO2[]>>({})

  // Initialize: health check, profile, and initial recommendations
  useEffect(() => {
    let isMounted = true

    async function init() {
      try {
        const health = await checkHealth_bo2()
        if (isMounted) setBackendReady(health.status === 'ok')
      } catch (e) {
        console.warn('BO2 backend health check failed:', e)
        if (isMounted) setBackendReady(false)
      }

      try {
        const p = await getUserProfile_bo2()
        if (isMounted) setProfile(p)
      } catch (e) {
        console.warn('Failed to load BO2 profile:', e)
      }

      // Load initial University recommendations with default production mode
      loadOccasionOutfits('University', 'production')
    }

    init()
    return () => {
      isMounted = false
    }
  }, [])

  // Load outfits for a given occasion and mode
  async function loadOccasionOutfits(occ: string, modeOverride?: CatalogModeBO2) {
    const activeMode = modeOverride || catalogMode
    const cacheKey = `${activeMode}:${occ}`

    if (outfitCache.current[cacheKey] && outfitCache.current[cacheKey].length > 0) {
      setOutfits(outfitCache.current[cacheKey])
      setActiveOutfitIndex(0)
      return
    }

    setLoadingOutfits(true)
    setError(null)
    try {
      const data = await getRecommendations_bo2(occ, 'Fall', true, activeMode)
      const list = data.top_3_outfits || []
      outfitCache.current[cacheKey] = list
      setOutfits(list)
      setActiveOutfitIndex(0)
    } catch (err: any) {
      console.error('Error loading occasion recommendations:', err)
      setError(err.message || 'Failed to fetch recommendations.')
    } finally {
      setLoadingOutfits(false)
    }
  }

  // Switch occasion filter
  function selectOccasion(occ: string) {
    setCurrentOccasion(occ)
    loadOccasionOutfits(occ, catalogMode)
  }

  // Switch catalog mode filter (Production, Pilot V2, Hybrid)
  function selectCatalogMode(mode: CatalogModeBO2) {
    setCatalogMode(mode)
    loadOccasionOutfits(currentOccasion, mode)
  }

  // Send a chat message to the agent
  async function sendMessage(text: string) {
    const trimmed = text.trim()
    if (!trimmed || loadingChat) return

    const userMsg: ChatMessageBO2 = {
      id: `usr-${Date.now()}`,
      from: 'user',
      text: trimmed,
      timestamp: Date.now(),
    }

    setMessages((prev) => [...prev, userMsg])
    setLoadingChat(true)
    setError(null)

    try {
      const response = await sendChatMessage_bo2(trimmed, sessionId || undefined, catalogMode)

      // Preserve backend session ID for multi-turn continuity
      if (response.session_id) {
        setSessionId(response.session_id)
      }

      const stylistMsg: ChatMessageBO2 = {
        id: `sty-${Date.now()}`,
        from: 'stylist',
        text: response.response,
        timestamp: Date.now(),
        tools_called: response.tools_called,
        recommendations: response.recommendations || null,
      }

      setMessages((prev) => [...prev, stylistMsg])

      // If structured recommendations were returned, update the featured outfit display
      if (response.recommendations?.top_3_outfits && response.recommendations.top_3_outfits.length > 0) {
        const newOutfits = response.recommendations.top_3_outfits
        const newOcc = response.recommendations.occasion || currentOccasion
        const respMode = response.recommendations.catalog_mode || catalogMode
        setOutfits(newOutfits)
        setActiveOutfitIndex(0)
        setCurrentOccasion(newOcc)
        outfitCache.current[`${respMode}:${newOcc}`] = newOutfits
      }
    } catch (err: any) {
      console.error('Chat error:', err)
      const errorText = err.message || 'An error occurred while styling your request.'
      setError(errorText)

      const errorMsg: ChatMessageBO2 = {
        id: `err-${Date.now()}`,
        from: 'stylist',
        text: errorText,
        timestamp: Date.now(),
        isError: true,
      }
      setMessages((prev) => [...prev, errorMsg])
    } finally {
      setLoadingChat(false)
    }
  }

  // Reset conversation to a fresh state
  async function startNewSession() {
    if (sessionId) {
      await resetSession_bo2(sessionId)
    }
    setSessionId(null)
    setMessages([INITIAL_MESSAGE])
    setError(null)
  }

  // ── Phase 4: Profile editing ──────────────────────────────────────────────

  /**
   * Save updated profile preferences.
   * On success: updates local profile, clears outfit cache, reloads recommendations.
   */
  async function saveProfile(payload: ProfileUpdatePayloadBO2): Promise<boolean> {
    setSavingProfile(true)
    setProfileSaveError(null)
    try {
      const updated = await updateUserProfile_bo2(payload)
      setProfile(updated)
      // Invalidate all cached recommendations (profile changed → stale)
      outfitCache.current = {}
      // Reload recommendations with current occasion + mode using fresh profile
      await loadOccasionOutfits(currentOccasion, catalogMode)
      return true
    } catch (err: any) {
      const msg = err.message || 'Failed to save profile.'
      setProfileSaveError(msg)
      return false
    } finally {
      setSavingProfile(false)
    }
  }

  /**
   * Reload profile from backend (useful after external changes).
   */
  async function reloadProfile(): Promise<void> {
    try {
      const p = await getUserProfile_bo2()
      setProfile(p)
    } catch (e) {
      console.warn('Failed to reload BO2 profile:', e)
    }
  }

  const activeOutfit = outfits[activeOutfitIndex] || null

  return {
    sessionId,
    messages,
    currentOccasion,
    catalogMode,
    outfits,
    activeOutfit,
    activeOutfitIndex,
    profile,
    loadingChat,
    loadingOutfits,
    savingProfile,
    profileSaveError,
    error,
    backendReady,
    selectOccasion,
    selectCatalogMode,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion: () => loadOccasionOutfits(currentOccasion, catalogMode),
    saveProfile,
    reloadProfile,
  }
}
