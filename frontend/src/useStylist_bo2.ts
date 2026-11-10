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
  const [selectedTab, setSelectedTab] = useState<string>('University')
  // Pilot V3 (1,000 garments, dressme_garments_pilot_v3_bo2) is the exclusive catalog mode
  const catalogMode: CatalogModeBO2 = 'pilot_v3'
  
  // Isolated state: Regular occasion recommendations
  const [outfits, setOutfits] = useState<OutfitItemBO2[]>([])
  const [activeOutfitIndex, setActiveRegularOutfitIndex] = useState<number>(0)
  
  // Isolated state: AI Stylist chat recommendations (Pilot V3 picks)
  const [chatOutfits, setChatOutfits] = useState<OutfitItemBO2[]>([])
  const [activeChatOutfitIndex, setActiveChatOutfitIndex] = useState<number>(0)
  const [chatOccasion, setChatOccasion] = useState<string | null>(null)

  const [profile, setProfile] = useState<UserProfileBO2 | null>(null)

  const [loadingChat, setLoadingChat] = useState<boolean>(false)
  const [loadingOutfits, setLoadingOutfits] = useState<boolean>(false)
  const [savingProfile, setSavingProfile] = useState<boolean>(false)
  const [profileSaveError, setProfileSaveError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [backendReady, setBackendReady] = useState<boolean>(false)

  // Cache regular recommendations by occasion and catalog mode to avoid redundant calls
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

      // Load initial University recommendations with pilot_v3 mode
      loadOccasionOutfits('University', 'pilot_v3')
    }

    init()
    return () => {
      isMounted = false
    }
  }, [])

  // Load outfits for a given occasion and mode (for regular occasion tabs)
  async function loadOccasionOutfits(occ: string, modeOverride?: CatalogModeBO2) {
    const activeMode = modeOverride || catalogMode
    const cacheKey = `${activeMode}:${occ}`

    if (outfitCache.current[cacheKey] && outfitCache.current[cacheKey].length > 0) {
      setOutfits(outfitCache.current[cacheKey])
      setActiveRegularOutfitIndex(0)
      return
    }

    setLoadingOutfits(true)
    setError(null)
    try {
      const data = await getRecommendations_bo2(occ, 'Fall', true, activeMode)
      const list = data.top_3_outfits || []
      outfitCache.current[cacheKey] = list
      setOutfits(list)
      setActiveRegularOutfitIndex(0)
    } catch (err: any) {
      console.error('Error loading occasion recommendations:', err)
      setError(err.message || 'Failed to fetch recommendations.')
    } finally {
      setLoadingOutfits(false)
    }
  }

  // Switch tabs (Casual, Work, University, Evening, or AI Stylist Picks)
  function selectTab(tab: string) {
    setSelectedTab(tab)
    if (tab === 'AI Stylist Picks') {
      // Keep chat recommendations isolated and preserved; do not trigger occasion re-fetch
      return
    }
    setCurrentOccasion(tab)
    loadOccasionOutfits(tab, catalogMode)
  }

  // Switch occasion filter (backwards-compatible alias)
  function selectOccasion(occ: string) {
    selectTab(occ)
  }

  // Retained for backward-compatibility; no-op as Pilot V3 is permanently enforced
  function selectCatalogMode(_mode?: CatalogModeBO2) {
    // Pilot V3 is the exclusive catalog mode for AI Stylist recommendations
  }

  // Send a chat message to the agent (enforces Pilot V3 catalog)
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
      // AI Stylist chat outfit recommendations strictly use Pilot V3
      const response = await sendChatMessage_bo2(trimmed, sessionId || undefined, 'pilot_v3')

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

      // If structured recommendations were returned, update ONLY the AI Stylist Picks state
      if (response.recommendations?.top_3_outfits && response.recommendations.top_3_outfits.length > 0) {
        const newOutfits = response.recommendations.top_3_outfits
        const recOccasion = response.recommendations.occasion || 'Evening Dinner Look'
        setChatOutfits(newOutfits)
        setActiveChatOutfitIndex(0)
        setChatOccasion(recOccasion)
        // Seamlessly display in the dedicated "AI Stylist Picks" tab without overwriting regular occasion tabs
        setSelectedTab('AI Stylist Picks')
      }
      // Note: If no recommendations were returned (general chat/advice), chatOutfits is NOT cleared!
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

  const isStylistPicks = selectedTab === 'AI Stylist Picks'
  const displayedOutfits = isStylistPicks ? chatOutfits : outfits
  const displayedActiveIndex = isStylistPicks ? activeChatOutfitIndex : activeOutfitIndex
  const activeOutfit = displayedOutfits[displayedActiveIndex] || null
  const displayedOccasion = isStylistPicks ? (chatOccasion || 'AI Stylist Picks') : currentOccasion

  const setActiveOutfitIndex = (idx: number) => {
    if (isStylistPicks) {
      setActiveChatOutfitIndex(idx)
    } else {
      setActiveRegularOutfitIndex(idx)
    }
  }

  return {
    sessionId,
    messages,
    currentOccasion,
    selectedTab,
    isStylistPicks,
    displayedOccasion,
    catalogMode,
    outfits: displayedOutfits,
    activeOutfit,
    activeOutfitIndex: displayedActiveIndex,
    profile,
    loadingChat,
    loadingOutfits,
    savingProfile,
    profileSaveError,
    error,
    backendReady,
    selectTab,
    selectOccasion,
    selectCatalogMode,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion: () => {
      if (!isStylistPicks) {
        loadOccasionOutfits(currentOccasion, catalogMode)
      }
    },
    saveProfile,
    reloadProfile,
  }
}
