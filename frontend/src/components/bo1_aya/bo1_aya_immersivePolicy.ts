import type { BO1AyaGarment } from "../../types/bo1_aya_types"

// One real garment only in Phase 7B; no separate selected-wardrobe store.
export function bo1AyaImmersiveFeatured(garments: readonly BO1AyaGarment[]): BO1AyaGarment | null {
  return garments[0] ?? null
}

export const BO1_AYA_CAMERA = {
  minDistance: 3.8, maxDistance: 8, initialDistance: Math.hypot(0.7, 5.8),
  minAzimuth: -Math.PI / 3, maxAzimuth: Math.PI / 3,
  minPolar: Math.PI / 3, maxPolar: Math.PI / 2 - 0.06,
} as const
export type BO1AyaCameraAction = "left" | "right" | "closer" | "farther" | "reset"
export type BO1AyaCameraCommand = { action: BO1AyaCameraAction; sequence: number }

export function bo1AyaCameraStep(azimuth: number, distance: number, action: BO1AyaCameraAction) {
  const angle = Number.isFinite(azimuth) ? azimuth : 0
  const radius = Number.isFinite(distance) ? distance : BO1_AYA_CAMERA.initialDistance
  return {
    azimuth: Math.max(BO1_AYA_CAMERA.minAzimuth, Math.min(BO1_AYA_CAMERA.maxAzimuth,
      action === "reset" ? 0 : angle + (action === "left" ? -0.2 : action === "right" ? 0.2 : 0))),
    distance: Math.max(BO1_AYA_CAMERA.minDistance, Math.min(BO1_AYA_CAMERA.maxDistance,
      action === "reset" ? BO1_AYA_CAMERA.initialDistance : radius * (action === "closer" ? 0.85 : action === "farther" ? 1.18 : 1))),
  }
}

export function bo1AyaSupportsWebGL2(createCanvas: () => HTMLCanvasElement): boolean {
  try {
    const context = createCanvas().getContext("webgl2")
    if (!context) return false
    context.getExtension("WEBGL_lose_context")?.loseContext()
    return true
  } catch { return false }
}

/** Exactly one owner per loaded resource, including late completion after unmount. */
export function bo1AyaResourceLease<T>(
  load: (signal: AbortSignal) => Promise<T>, accept: (value: T) => void,
  dispose: (value: T) => void, fail: () => void,
): () => void {
  const controller = new AbortController()
  let resource: T | undefined
  let owned = false
  Promise.resolve().then(() => controller.signal.aborted ? undefined : load(controller.signal)).then((value) => {
    if (value === undefined) return
    if (controller.signal.aborted) { dispose(value); return }
    resource = value
    owned = true
    accept(value)
  }).catch(() => { if (!controller.signal.aborted) fail() })
  return () => {
    controller.abort()
    if (owned) { owned = false; dispose(resource as T) }
  }
}

/** Remove the context-loss listener on unmount; no automatic recreation loop. */
export function bo1AyaWatchContextLoss(target: EventTarget, fail: () => void): () => void {
  const lost = (event: Event) => { event.preventDefault(); fail() }
  target.addEventListener("webglcontextlost", lost)
  return () => target.removeEventListener("webglcontextlost", lost)
}
