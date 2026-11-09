import { useCallback, useEffect, useRef, useState } from "react"
import { bo1AyaWardrobeApi } from "../services/bo1_aya_wardrobeApi"
import type { BO1AyaGarment } from "../types/bo1_aya_types"

export function useBO1AyaWardrobe() {
  const [items, setItems] = useState<BO1AyaGarment[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const active = useRef<AbortController | null>(null)
  const refresh = useCallback(async () => {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setLoading(true)
    try {
      const current = await bo1AyaWardrobeApi.listGarments(controller.signal)
      if (controller.signal.aborted) return
      setItems(current)
      setError(null)
    } catch (failure) {
      if (controller.signal.aborted) return
      setItems([])
      setError(failure instanceof Error ? failure.message : "This action is temporarily unavailable")
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }, [])
  useEffect(() => {
    void refresh()
    const onFocus = () => {
      void refresh()
    }
    window.addEventListener("focus", onFocus)
    return () => {
      window.removeEventListener("focus", onFocus)
      active.current?.abort()
    }
  }, [refresh])
  return { items, loading, error, refresh }
}
