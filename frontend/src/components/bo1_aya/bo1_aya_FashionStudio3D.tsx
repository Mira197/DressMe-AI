import { Component, Suspense, lazy, useCallback, useEffect, useRef, useState, type ReactNode } from "react"
import { bo1AyaWardrobeApi as api } from "../../services/bo1_aya_wardrobeApi"
import { bo1AyaArtifactLabel, bo1AyaArtifactView, BO1_STUDIO_REFERENCE_ONLY, BO1_STUDIO_STAGES, BO1_V9X_REFERENCE_SHA256, type BO1StudioJob, type BO1StudioStatus, type BO1StudioView, type BO1StudioRefinement, type BO1StudioDemo } from "./bo1_aya_studio3dPolicy"
import "./bo1_aya_FashionStudio3D.css"
import type { BO1GlbProvenance } from "./bo1_aya_glbProvenance"
import { englishCopy, customerText, developerCopyEnabled } from "../../services/bo1_aya_englishCopy"

const Showroom = lazy(() => import("./bo1_aya_StudioShowroom"))
class ViewerBoundary extends Component<{children: ReactNode}, {failed: boolean}> {
  state = {failed: false}
  static getDerivedStateFromError() { return {failed: true} }
  render() { return this.state.failed ? <p role="alert">The 3D view is unavailable. You can still download your model.</p> : this.props.children }
}
const message = (error: unknown) => error instanceof Error ? customerText(error.message) : "The studio is temporarily unavailable."
const V9_STAGES: Record<string, string> = {loading_model: "Preparing your 3D preview", inference: "Creating your 3D item", texturing: "Adding your photo's details", postprocessing: "Finishing your preview"}

export default function BO1AyaFashionStudio3D({ active }: {active: boolean}) {
  const [status, setStatus] = useState<BO1StudioStatus | null>(null), [statusError, setStatusError] = useState("")
  const [file, setFile] = useState<File | null>(null), [preview, setPreview] = useState<string | null>(null)
  const [job, setJob] = useState<BO1StudioJob | null>(null), [history, setHistory] = useState<BO1StudioJob[]>([])
  const [selected, setSelected] = useState<BO1StudioJob | null>(null), [sending, setSending] = useState(false)
  const [error, setError] = useState(""), [unknown, setUnknown] = useState(false), [pollKey, setPollKey] = useState(0)
  const [demoInfo, setDemoInfo] = useState<BO1StudioDemo | null>(null), [demo, setDemo] = useState(false)
  const [provenance, setProvenance] = useState<BO1GlbProvenance | null>(null)
  const onProvenance = useCallback((info: BO1GlbProvenance) => setProvenance(info), [])
  useEffect(() => {
    if (!active || !demo) return
    const controller = new AbortController()
    void api.studioDemo(controller.signal).then(value => { if (!controller.signal.aborted) setDemoInfo(value) }).catch(() => { if (!controller.signal.aborted) setDemoInfo(null) })
    return () => controller.abort()
  }, [active, demo])
  const [modelState, setModelState] = useState("none"), [rotate, setRotate] = useState(false), [support, setSupport] = useState(false)
  const [light, setLight] = useState<"warm" | "day" | "editorial" | "neutral">("neutral")
  const [refinements, setRefinements] = useState<Record<string, BO1StudioRefinement>>({})
  const [after, setAfter] = useState(false), [smoothing, setSmoothing] = useState(false)
  const refinementLock = useRef(false), selectedId = useRef<string | undefined>(undefined)
  selectedId.current = selected?.job_id
  useEffect(() => { setAfter(false) }, [selected?.job_id])
  const [command, setCommand] = useState<{view: BO1StudioView; key: number}>({view: "reset", key: 0})
  const [seen, setSeen] = useState(false), [reduced, setReduced] = useState(false)
  const lock = useRef(false), statusLock = useRef(false), alive = useRef(true), viewport = useRef<HTMLDivElement>(null)
  const busy = sending || job?.status === "queued" || job?.status === "processing"
  const serverV9 = status?.model === "triposr-v9"
  const displayedV9 = selected ? selected.model === "triposr-v9" : serverV9
  const selectedV9 = selected?.model === "triposr-v9"
  const generatedName = selectedV9 ? "TripoSR V9 · V7 + V9-G" : "TripoSR V5"
  const developer = developerCopyEnabled()
  useEffect(() => {
    if (BO1_STUDIO_REFERENCE_ONLY) {
      setDemo(true); setRotate(false)
      setCommand(old => ({view: "reset", key: old.key + 1}))
    }
  }, [active])
  const onModelStatus = useCallback((state: string) => setModelState(state), [])
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  useEffect(() => { if (active) setSeen(true) }, [active])
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)")
    const update = () => { setReduced(query.matches); if (query.matches) setRotate(false) }
    update(); query.addEventListener("change", update); return () => query.removeEventListener("change", update)
  }, [])
  useEffect(() => { if (!file) { setPreview(null); return }; const url = URL.createObjectURL(file); setPreview(url); return () => URL.revokeObjectURL(url) }, [file])
  const refreshStatus = useCallback(async () => {
    if (BO1_STUDIO_REFERENCE_ONLY || statusLock.current) return
    statusLock.current = true
    try { const value = await api.studioStatus(); if (alive.current) { setStatus(value); setStatusError("") } }
    catch (error) { if (alive.current) { setStatus(null); setStatusError(message(error)) } }
    finally { statusLock.current = false }
  }, [])
  useEffect(() => {
    if (!active || BO1_STUDIO_REFERENCE_ONLY) return
    void refreshStatus()
    const check = () => { void refreshStatus() }
    const timer = window.setInterval(check, 15_000)
    window.addEventListener("focus", check)
    return () => { window.clearInterval(timer); window.removeEventListener("focus", check) }
  }, [active, refreshStatus])
  useEffect(() => {
    if (BO1_STUDIO_REFERENCE_ONLY || !job || !["queued", "processing"].includes(job.status)) return
    const controller = new AbortController(); let timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const value = await api.studioJob(job.job_id, controller.signal)
        if (controller.signal.aborted || !alive.current) return
        setJob(value); setError("")
        if (value.status === "completed") {
          setSelected(value); setHistory(old => [value, ...old.filter(item => item.job_id !== value.job_id)])
          void refreshStatus()
        } else if (value.status === "failed") { setError(customerText(value.error || "") || "We could not create your 3D preview."); void refreshStatus() }
        else timer = setTimeout(poll, 1500)
      } catch (error) { if (!controller.signal.aborted) setError("Progress check interrupted: " + message(error) + " Your request has not been restarted.") }
    }
    timer = setTimeout(poll, 500)
    return () => { controller.abort(); clearTimeout(timer) }
  }, [job?.job_id, pollKey])
  const chooseFile = (next: File | undefined) => {
    if (BO1_STUDIO_REFERENCE_ONLY || !next || busy || unknown) return
    if (!["image/jpeg", "image/png", "image/webp"].includes(next.type) || !next.size || next.size > 25 * 1024 * 1024) { setError("Choose a JPEG, PNG, or WEBP image under 25 MB."); return }
    setDemo(false); setFile(next); setJob(null); setSelected(null); setModelState("none"); setError("")
    setProvenance(null); setRotate(false)
    setCommand(old => ({view: "reset", key: old.key + 1}))
  }
  const generate = async () => {
    if (BO1_STUDIO_REFERENCE_ONLY || demo || lock.current || busy || unknown || !file || !status?.available) return
    lock.current = true; setDemo(false); setSending(true); setError(""); setSelected(null); setModelState("none")
    try { const value = await api.studioGenerate(file); if (alive.current) setJob(value) }
    catch (error) {
      if (alive.current) {
        setError(message(error))
        if (!error || typeof error !== "object" || !("status" in error) || [0, 502].includes(Number(error.status))) setUnknown(true)
      }
    } finally { lock.current = false; if (alive.current) setSending(false) }
  }
  const baseUrl = selected?.model_url ? api.imageUrl(selected.model_url) : null
  const refinement = selected ? refinements[selected.job_id] : undefined
  const generatedUrl = after && refinement ? api.imageUrl(refinement.model_url) : baseUrl
  const url = demo ? (demoInfo?.available && demoInfo.model_url ? api.imageUrl(demoInfo.model_url) : null) : generatedUrl
  const verifiedDemo = demo && !!url && modelState === "ready" && provenance?.url === url && provenance.sha256 === BO1_V9X_REFERENCE_SHA256 && provenance.uvTextures
  const displayedReady = !!url && modelState === "ready" && provenance?.url === url && (!demo || verifiedDemo)
  const selectMode = (nextDemo: boolean) => {
    if (BO1_STUDIO_REFERENCE_ONLY && !nextDemo) return
    if (nextDemo === demo) return
    setDemo(nextDemo); setModelState("none"); setProvenance(null); setRotate(false)
    setCommand(old => ({view: "reset", key: old.key + 1}))
  }
  const smooth = async () => {
    if (!selected || refinementLock.current || !baseUrl) return
    const target = selected
    refinementLock.current = true; setSmoothing(true); setError(""); setRotate(false)
    try {
      const value = await api.studioSmooth(target.job_id)
      if (value.source_sha256 !== target.source_sha256) throw Error("This comparison does not match your selected item.")
      if (alive.current) {
        setRefinements(old => ({...old, [target.job_id]:value}))
        if (selectedId.current === target.job_id) setAfter(true)
      }
    } catch (error) { if (alive.current) setError("Comparison unavailable: " + message(error) + " Your original model is unchanged.") }
    finally { refinementLock.current = false; if (alive.current) setSmoothing(false) }
  }
  return <section className="bo1-studio3d" hidden={!active} aria-label="3D Fashion Studio">
    <header className="bo1-studio3d-heading"><div><span>AYA ATELIER · IMAGE TO OBJECT</span><h2>3D Fashion <em>Studio.</em></h2><p>One item. A new perspective.</p></div><span className="bo1-studio3d-badge">{demo ? verifiedDemo ? "SAMPLE PREVIEW" : "CHECKING SAMPLE PREVIEW" : displayedV9 ? "YOUR 3D STUDIO" : "YOUR 3D STUDIO"}</span></header>
    <div className="bo1-studio3d-mode-selector" role="group" aria-label="Studio preview mode">
      <button type="button" className="bo1-studio3d-demo" aria-pressed={demo} onClick={() => selectMode(true)}>View Sample</button>
      <button type="button" aria-pressed={!demo} disabled={BO1_STUDIO_REFERENCE_ONLY} title={BO1_STUDIO_REFERENCE_ONLY ? "Creation is temporarily unavailable" : undefined} onClick={() => selectMode(false)}>{demo ? "Back to My Creation" : serverV9 ? "Create My 3D Item" : "Create My 3D Item"}</button>
    </div>
    {BO1_STUDIO_REFERENCE_ONLY && <p role="status">The sample preview is available. Creating new items is temporarily paused; your saved results are safe.</p>}
    {displayedReady && <a className="bo1-studio3d-displayed-download" href={`${url}?download=true`}>Download 3D Model</a>}
    <div className="bo1-studio3d-layout"><aside className="bo1-studio3d-panel">
      <span className="bo1-studio3d-kicker">01 / CREATE</span><h3>Your item, in a new dimension.</h3><p>Start with a clear photo of one item against a simple background.</p>
      <label className="bo1-studio3d-upload" onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); chooseFile(event.dataTransfer.files[0]) }}>
        {preview ? <img src={preview} alt="Selected item photo" /> : <><span aria-hidden="true">＋</span><strong>Drop Your Photo Here</strong><small>or choose an image</small></>}
        <input type="file" accept="image/jpeg,image/png,image/webp" disabled={BO1_STUDIO_REFERENCE_ONLY || busy || unknown} onChange={event => { chooseFile(event.target.files?.[0]); event.currentTarget.value = "" }} />
      </label><small>JPEG, PNG, WEBP · Up to 25 MB and 20 megapixels</small>
      <p className="bo1-studio3d-model">{demo ? "Sample preview" : "How It Works"} <strong>{demo ? verifiedDemo ? "Sample 3D Preview" : "Loading and checking the sample" : selected ? englishCopy.studio.preview : "Upload a photo to begin"}</strong><small>{demo ? "This is a saved sample, not a preview created from your photo." : displayedV9 ? "Your 3D item is created from the photo you upload." : "Your 3D item is created from the photo you upload."}</small></p>
      <button type="button" className="bo1-studio3d-primary" onClick={() => void generate()} disabled={demo || !file || !status?.available || busy || unknown}>{busy ? "Creating Your Item…" : "Create My 3D Item"}<span aria-hidden="true"> ↗</span></button>
      {busy && <p role="status" className="bo1-studio3d-processing">{sending ? "Uploading your photo" : (job?.model === "triposr-v9" ? V9_STAGES[job.stage] : undefined) || BO1_STUDIO_STAGES[job?.stage || "queued"] || "Preparing your preview"} · Your first preview may take a little longer.</p>}
      {error && <p className="bo1-studio3d-error" role="alert">{customerText(error)}</p>}
      {unknown && <p role="alert">Your request may have been received, but we could not confirm its status. Please check before trying again to avoid duplicate requests.</p>}
      {busy && error && <button type="button" onClick={() => setPollKey(key => key + 1)}>Resume Progress Check</button>}
      {!demo && statusError && <p role="alert">{statusError}</p>}
      {!demo && status && !status.available && <div className="bo1-studio3d-setup"><strong>Creation is temporarily unavailable</strong><p>The creation service is not ready. Your request has not been started.</p><details><summary>Service Details</summary><ul><li>Please check again in a moment. If this continues, contact support.</li></ul></details><button type="button" onClick={() => void refreshStatus()}>Check Availability</button></div>}
      {!demo && !!status?.warnings.length && <p>Creating your 3D preview may take a moment.</p>}
      <p className="bo1-studio3d-output-note">{demo ? "A saved sample for you to explore. No new item is created in this mode." : serverV9 ? "Your 3D preview is created from one photo. Some details on the sides and back may be estimated." : "Your 3D preview is created from one photo. Some details on the sides and back may be estimated."}</p>
      {demo && demoInfo && !demoInfo.available && <small>The sample preview is unavailable or could not be verified.</small>}
      {demo && <p role="status">This is a sample dress, not a preview created from your photo.</p>}
      {verifiedDemo && url && <a href={`${url}?download=true`}>Download Sample Model ↗</a>}
      {!demo && selected && baseUrl && <a className="bo1-studio3d-download" href={`${baseUrl}?download=true`}>Download Original Model ↗</a>}
      {!demo && selected && !selectedV9 && baseUrl && <div className="bo1-studio3d-comparison">
        {!refinement && <button type="button" disabled={smoothing || modelState !== "ready"} onClick={() => void smooth()}>{smoothing ? "Preparing Comparison…" : "Compare a Softer Finish"}</button>}
        {refinement && <><div role="group" aria-label="Before and after comparison"><button type="button" aria-pressed={!after} onClick={() => { setAfter(false); setRotate(false) }}>Before · original</button><button type="button" aria-pressed={after} onClick={() => { setAfter(true); setRotate(false) }}>After · softer finish</button></div>
          <small>Same camera and lighting. This finish does not guarantee a more accurate shape.</small>
          <details hidden={!developer}><summary>Finish Details</summary><p>Surface variation: {(100 * (1 - refinement.metrics.roughness_after / Math.max(refinement.metrics.roughness_before, 1e-15))).toFixed(1)} % reduction. Maximum change: {(100 * refinement.metrics.max_displacement_over_diagonal).toFixed(3)} % of the overall size.</p></details>
          <a href={`${api.imageUrl(refinement.model_url)}?download=true`}>Download Comparison Model ↗</a></>}
      </div>}
      {!!history.length && <label className="bo1-studio3d-history">Your Recent Creations<select disabled={busy} value={selected?.job_id || ""} onChange={event => { setSelected(history.find(item => item.job_id === event.target.value) || null); setModelState("none") }}><option value="">Choose a previous creation</option>{history.map((item, index) => <option key={item.job_id} value={item.job_id}>Creation {history.length - index} · {new Date(item.created_at).toLocaleTimeString("en-US")}</option>)}</select></label>}
      <details className="bo1-studio3d-limits"><summary>About Your 3D Preview</summary><p>Your preview is created from one photo. The thickness, sides, and back may differ from the real item. This is not a virtual fitting.</p><p>Quality varies by item and photograph. A preview cannot verify how a real garment fits.</p></details>
    </aside><div className="bo1-studio3d-showroom" ref={viewport}>
      <div className="bo1-studio3d-scene-label"><span>02 / THE SHOWROOM</span><strong>{demo ? verifiedDemo ? "Sample 3D Preview" : modelState === "error" ? "Sample preview could not be verified" : "Loading sample preview" : selected ? englishCopy.studio.preview : englishCopy.studio.create}</strong></div>
      <div className="bo1-studio3d-canvas" role="img" aria-label="Interactive 3D showroom with camera controls below the preview">
        {seen && <ViewerBoundary><Suspense fallback={<p role="status">Opening your 3D studio…</p>}><Showroom url={url} alignmentKey={demo ? url : baseUrl} authored={demo || selectedV9} onProvenance={onProvenance} expectedSha256={demo ? BO1_V9X_REFERENCE_SHA256 : selected?.provenance_verified && !after ? selected.glb_sha256 : undefined} active={active} command={{...command, view: demo ? command.view : bo1AyaArtifactView(command.view, selected)}} rotate={rotate && !reduced} light={light} support={support} onStatus={onModelStatus} /></Suspense></ViewerBoundary>}
      </div>
      {!selected && !demo && <p className="bo1-studio3d-scene-note">Your 3D item will appear here when it is ready.</p>}
      {modelState === "loading" && <p className="bo1-studio3d-scene-note" role="status">Loading your 3D item…</p>}
      {displayedReady && <p className="bo1-studio3d-loaded" role="status">{demo ? "Sample 3D Preview" : englishCopy.studio.preview}</p>}
      {modelState === "error" && <p className="bo1-studio3d-scene-note" role="alert">We could not display this file. You can still download it.</p>}
      <div className="bo1-studio3d-controls" aria-label="Showroom controls">
        <div>{([["front", "Front"], ["back", "Back"], ["left", "Left"], ["right", "Right"], ["reset", "Reset"]] as const).map(([view, label]) => <button type="button" key={view} onClick={() => { setRotate(false); setCommand(old => ({view, key: old.key + 1})) }}>{label}</button>)}</div>
        <div><button type="button" aria-pressed={rotate} disabled={reduced || modelState !== "ready"} onClick={() => setRotate(value => !value)}>Auto Rotate: {rotate ? "ON" : "OFF"}</button><label>Lighting<select value={light} onChange={event => setLight(event.target.value as typeof light)}><option value="warm">Champagne</option><option value="day">Daylight</option><option value="editorial">Editorial</option><option value="neutral">Neutral — Soft Light</option></select></label><label><input type="checkbox" checked={support} onChange={event => setSupport(event.target.checked)} />Display Stand</label><button type="button" onClick={() => { void (document.fullscreenElement ? document.exitFullscreen() : viewport.current?.requestFullscreen())?.catch(() => setError("Fullscreen is not available on this device.")) }}>Fullscreen</button></div>
        <small>{reduced ? "Auto rotation is disabled by your reduced motion preference. " : "Auto rotation pauses while dragging or zooming, then resumes. View buttons switch it off. "}Drag to orbit · Scroll or pinch to zoom</small>
      </div>
      {developer && provenance && provenance.url === url && modelState === "ready" && <details className="bo1-studio3d-provenance"><summary>Developer Diagnostics</summary><dl>
        {!demo && selected?.provenance_verified && selected.material_profile && <>
          <dt>Estimated appearance · not verified</dt><dd>Material: {selected.material_profile.material} · texture: {selected.material_profile.texture} · finish: {selected.material_profile.finish}</dd>
          <dt>Back and side appearance</dt><dd>{selected.appearance_completion?.applied ? "Estimated color finish; photographed front preserved" : "Original predicted appearance retained"}</dd>
        </>}
        <dt>Source</dt><dd>{demo ? "Saved sample" : after ? "Generated — comparison copy" : `Generated — ${generatedName}`}</dd>
        <dt>Server file</dt><dd>{demo ? demoInfo?.filename || "v9x_final.glb" : after ? "bo1_aya_smoothed_v1.glb" : selected?.artifact_filename || "Not recorded for this creation"}</dd>
        <dt>Download URL</dt><dd>{provenance.url}</dd><dt>Downloaded SHA-256</dt><dd>{provenance.sha256 || "Not measured: Web Crypto unavailable"}</dd>
        <dt>Bytes / vertices / faces</dt><dd>{provenance.bytes.toLocaleString("en-US")} bytes · {provenance.vertices.toLocaleString("en-US")} · {provenance.faces.toLocaleString("en-US")}</dd>
        <dt>Recorded appearance</dt><dd>UV textures: {provenance.uvTextures ? "yes" : "no"} · vertex colors : {provenance.vertexColors ? "yes" : "no"}</dd>
        {!demo && <><dt>Job</dt><dd>{selected?.job_id}</dd><dt>Verified texture strategy</dt><dd>{selected?.provenance_verified ? selected.texture_strategy || "Not recorded" : "Not verified for this file"}</dd><dt>Recorded front axis</dt><dd>{selected?.front_axis || "Not recorded"}</dd><dt>Recorded checkpoint</dt><dd>{selected?.checkpoint ? selected.checkpoint.resource : "Not recorded for this older creation"}</dd></>}
      </dl></details>}
    </div></div>
  </section>
}
