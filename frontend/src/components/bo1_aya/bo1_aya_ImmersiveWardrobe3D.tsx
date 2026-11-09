import { lazy, Suspense, useCallback, useEffect, useState } from "react"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { BO1Aya3DBoundary } from "./bo1_aya_3DFallback"
import { bo1AyaPassportFields } from "./bo1_aya_passportPolicy"
import { bo1AyaImmersiveFeatured, bo1AyaSupportsWebGL2, type BO1AyaCameraAction, type BO1AyaCameraCommand } from "./bo1_aya_immersivePolicy"
import "./bo1_aya_ImmersiveWardrobe3D.css"

const ImmersiveScene = lazy(() => import("./bo1_aya_ImmersiveScene"))
type Props = {
  garments: readonly BO1AyaGarment[]; paused: boolean
  onOpenPassport: (id: string) => void; onReturnToClassic: () => void
}

export default function BO1AyaImmersiveWardrobe3D({ garments, paused, onOpenPassport, onReturnToClassic }: Props) {
  const garment = bo1AyaImmersiveFeatured(garments)
  const fields = garment ? bo1AyaPassportFields(garment) : []
  const name = fields.filter((field) => (field.key === "category" || field.key === "color") && field.state === "known")
    .map((field) => field.value).join(" · ") || "Wardrobe item"
  const [support, setSupport] = useState<"checking" | "ready" | "unsupported" | "lost">("checking")
  const [photoStatus, setPhotoStatus] = useState<"loading" | "ready" | "unavailable" | "none">("loading")
  const [reducedMotion, setReducedMotion] = useState(false)
  const [motionEnabled, setMotionEnabled] = useState(true)
  const [visible, setVisible] = useState(true)
  const [command, setCommand] = useState<BO1AyaCameraCommand>({ action: "reset", sequence: 0 })
  const fail = useCallback(() => setSupport("lost"), [])
  const cameraAction = (action: BO1AyaCameraAction) => setCommand((current) => ({ action, sequence: current.sequence + 1 }))
  useEffect(() => {
    setSupport(bo1AyaSupportsWebGL2(() => document.createElement("canvas")) ? "ready" : "unsupported")
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)")
    const updateMotion = () => setReducedMotion(preference.matches)
    const updateVisibility = () => setVisible(!document.hidden)
    updateMotion(); updateVisibility()
    preference.addEventListener("change", updateMotion)
    document.addEventListener("visibilitychange", updateVisibility)
    return () => {
      preference.removeEventListener("change", updateMotion)
      document.removeEventListener("visibilitychange", updateVisibility)
    }
  }, [])
  const scenePaused = paused || !visible
  const unavailable = <div className="bo1-aya-immersive-stage-message" role="status">
    <p>{support === "unsupported" ? "The immersive view is not available on this device." : "The 3D view is unavailable or was interrupted."}</p>
    <p>You can still explore your item details below.</p>
  </div>
  return <section className="bo1-aya-immersive" aria-labelledby="bo1-aya-immersive-title">
    <header><span className="bo1-aya-immersive-kicker">A new setting for your favorites</span>
      <h2 id="bo1-aya-immersive-title">Immersive 3D</h2>
      <p>Explore a photo from your wardrobe in a three-dimensional space.</p>
      <button type="button" onClick={onReturnToClassic}>Back to My Wardrobe</button></header>
    <div className="bo1-aya-immersive-layout">
      <div>
        <div className="bo1-aya-immersive-stage">
          {support === "checking" ? <p role="status">Checking the 3D view…</p> : support !== "ready" ? unavailable :
            <BO1Aya3DBoundary fallback={unavailable}>
              <Suspense fallback={<p role="status">Loading the 3D scene…</p>}>
                <ImmersiveScene garment={garment} paused={scenePaused} motion={motionEnabled && !reducedMotion}
                  command={command} onFailure={fail} onPhotoStatus={setPhotoStatus} />
              </Suspense>
            </BO1Aya3DBoundary>}
        </div>
        <div className="bo1-aya-immersive-controls" role="group" aria-label="Camera controls">
          {([ ["left", "Rotate Left"], ["right", "Rotate Right"], ["closer", "Zoom In"],
            ["farther", "Zoom Out"], ["reset", "Reset View"] ] as const).map(([action, label]) =>
            <button type="button" key={action} onClick={() => cameraAction(action)} disabled={support !== "ready" || scenePaused}>{label}</button>)}
        </div>
        <label className="bo1-aya-immersive-motion"><input type="checkbox" checked={motionEnabled && !reducedMotion}
          disabled={reducedMotion} onChange={(event) => setMotionEnabled(event.target.checked)} /> Gentle entrance animation</label>
        <p className="bo1-aya-immersive-note">Rotation and zoom are limited. You can also use the buttons with your keyboard.</p>
        {garment && support === "ready" && <p className="bo1-aya-immersive-note" role="status">{photoStatus === "loading"
          ? "Loading your item photo…" : photoStatus === "ready" ? "Your item photo is shown on the display."
            : "Your photo is unavailable. A neutral placeholder is shown instead."}</p>}
      </div>
      <aside className="bo1-aya-immersive-details" aria-label="Details of the displayed item">
        {garment ? <><span className="bo1-aya-immersive-kicker">First item · 1 of {garments.length}</span><h3>{name}</h3>
          <dl>{fields.map((field) => <div key={field.key}><dt>{field.label}</dt><dd>{field.value}
            <small>{field.state === "unknown" ? "Not provided" : field.provenance === "predicted" ? "Suggested — please review"
              : field.provenance === "confirmed" ? "Confirmed value" : "Source not recorded"}</small></dd></div>)}</dl>
          <button type="button" onClick={() => onOpenPassport(garment.metadata.garment_id)}>View Item Details</button>
        </> : <><h3>Your wardrobe is empty</h3><p>Add an item to your wardrobe to see it here.</p></>}
        <p className="bo1-aya-immersive-note">This display shows one item. Use the grid or gallery to explore your full wardrobe.</p>
      </aside>
    </div>
  </section>
}
