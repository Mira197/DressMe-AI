import { CanvasTexture, SRGBColorSpace } from "three"

/** One bounded, CORS-authorized image; no global loader cache or external asset. */
export async function bo1AyaLoadGarmentTexture(url: string, signal: AbortSignal) {
  const response = await fetch(url, { signal, mode: "cors", credentials: "omit", cache: "force-cache" })
  if (!response.ok) throw new Error("Image unavailable")
  const bitmap = await createImageBitmap(await response.blob())
  const canvas = document.createElement("canvas")
  try {
    if (signal.aborted) throw new Error("Image cancelled")
    const scale = Math.min(1, 1024 / Math.max(bitmap.width, bitmap.height))
    canvas.width = Math.max(1, Math.round(bitmap.width * scale))
    canvas.height = Math.max(1, Math.round(bitmap.height * scale))
    const context = canvas.getContext("2d")
    if (!context) throw new Error("Image decoding unavailable")
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  } finally { bitmap.close() }
  const texture = new CanvasTexture(canvas)
  texture.colorSpace = SRGBColorSpace
  let disposed = false
  return {
    texture, aspect: canvas.width / canvas.height,
    dispose() {
      if (disposed) return
      disposed = true
      texture.dispose()
      canvas.width = canvas.height = 0
    },
  }
}
