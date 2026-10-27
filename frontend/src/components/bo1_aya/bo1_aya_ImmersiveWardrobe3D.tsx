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
    .map((field) => field.value).join(" · ") || "Pièce du dressing"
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
    <p>{support === "unsupported" ? "WebGL2 n’est pas disponible sur cet appareil." : "Le rendu 3D est indisponible ou son contexte a été perdu."}</p>
    <p>Utilisez les informations et le passeport dans le panneau 2D ci-dessous.</p>
  </div>
  return <section className="bo1-aya-immersive" aria-labelledby="bo1-aya-immersive-title">
    <header><span className="bo1-aya-immersive-kicker">Un nouvel écrin pour vos pièces</span>
      <h2 id="bo1-aya-immersive-title">Immersion 3D</h2>
      <p>Une photographie de votre dressing, exposée dans un espace en trois dimensions.</p>
      <button type="button" onClick={onReturnToClassic}>Revenir au dressing</button></header>
    <div className="bo1-aya-immersive-layout">
      <div>
        <div className="bo1-aya-immersive-stage">
          {support === "checking" ? <p role="status">Vérification du rendu 3D…</p> : support !== "ready" ? unavailable :
            <BO1Aya3DBoundary fallback={unavailable}>
              <Suspense fallback={<p role="status">Chargement de la scène 3D…</p>}>
                <ImmersiveScene garment={garment} paused={scenePaused} motion={motionEnabled && !reducedMotion}
                  command={command} onFailure={fail} onPhotoStatus={setPhotoStatus} />
              </Suspense>
            </BO1Aya3DBoundary>}
        </div>
        <div className="bo1-aya-immersive-controls" role="group" aria-label="Contrôles de la caméra">
          {([ ["left", "Tourner à gauche"], ["right", "Tourner à droite"], ["closer", "Rapprocher"],
            ["farther", "Éloigner"], ["reset", "Réinitialiser la vue"] ] as const).map(([action, label]) =>
            <button type="button" key={action} onClick={() => cameraAction(action)} disabled={support !== "ready" || scenePaused}>{label}</button>)}
        </div>
        <label className="bo1-aya-immersive-motion"><input type="checkbox" checked={motionEnabled && !reducedMotion}
          disabled={reducedMotion} onChange={(event) => setMotionEnabled(event.target.checked)} /> Animation d’entrée légère</label>
        <p className="bo1-aya-immersive-note">Rotation et zoom limités. Les boutons permettent aussi la navigation au clavier.</p>
        {garment && support === "ready" && <p className="bo1-aya-immersive-note" role="status">{photoStatus === "loading"
          ? "Chargement de la photographie réelle…" : photoStatus === "ready" ? "Photographie réelle affichée sur le présentoir."
            : "Photographie indisponible dans la scène : un repère géométrique neutre est affiché."}</p>}
      </div>
      <aside className="bo1-aya-immersive-details" aria-label="Informations accessibles sur la pièce exposée">
        {garment ? <><span className="bo1-aya-immersive-kicker">Première pièce · 1 sur {garments.length}</span><h3>{name}</h3>
          <dl>{fields.map((field) => <div key={field.key}><dt>{field.label}</dt><dd>{field.value}
            <small>{field.state === "unknown" ? "À renseigner" : field.provenance === "predicted" ? "Prédiction à vérifier"
              : field.provenance === "confirmed" ? "Valeur validée" : "Provenance non renseignée"}</small></dd></div>)}</dl>
          <button type="button" onClick={() => onOpenPassport(garment.metadata.garment_id)}>Voir la fiche</button>
        </> : <><h3>Votre dressing est vide</h3><p>Ajoutez une pièce depuis le dressing pour la découvrir sur ce présentoir.</p></>}
        <p className="bo1-aya-immersive-note">Cette première version expose une seule pièce. La grille et la galerie donnent accès à toutes vos pièces.</p>
      </aside>
    </div>
  </section>
}
