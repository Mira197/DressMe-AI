import { useState } from "react"
import { Camera, Heart, Upload, WandSparkles, X } from "lucide-react"
import { photos, palette } from "../data"
import { Button, IconButton, Modal, PageTitle } from "../components/shared"
import CameraCapture from "../components/CameraCapture"
import { analyzeColorProfile, type ColorAnalysisResponse, type RecommendedColor } from "../services/colorAnalysisApi"

type TryOnItem = { name: string; image: string; details?: string }

type ColorsPageProps = {
  favorites: string[]
  setFavorites: (value: string[]) => void
  tryOn: (item: TryOnItem) => void
  notify: (message: string) => void
}

export default function ColorsPage({ favorites, setFavorites, tryOn, notify }: ColorsPageProps) {
  const [portrait, setPortrait] = useState("")
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [analysis, setAnalysis] = useState<ColorAnalysisResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedColor, setSelectedColor] = useState<RecommendedColor>({
    name: "Cream",
    hex: "#F3E4CC",
    resolved: true,
  })
  const [stylePreference, setStylePreference] = useState("general")
  const [preferencesOpen, setPreferencesOpen] = useState(false)
  const [cameraOpen, setCameraOpen] = useState(false)
  const [paletteModalOpen, setPaletteModalOpen] = useState(false)
  const [paletteToSave, setPaletteToSave] = useState<RecommendedColor[]>([])
  const [savedPalette, setSavedPalette] = useState<RecommendedColor[]>([])
  const [selectedHairPreview, setSelectedHairPreview] = useState<string | null>(null)
  const [captureQualityMessage, setCaptureQualityMessage] = useState<string | null>(null)
  const recs = [
    { id: "color-1", title: "Everyday Warmth", item: "Camel knit sweater", image: photos.neutral },
    { id: "color-2", title: "Effortless Balance", item: "Olive wrap blouse", image: photos.blazerModel },
    { id: "color-3", title: "Soft Statement", item: "Terracotta slip dress", image: photos.pink },
  ]
  const colors = analysis?.palette?.recommended_colors || []
  const choosePhoto = (file: File | undefined) => {
    if (!file) return
    setSelectedFile(file)
    setPortrait(URL.createObjectURL(file))
    setAnalysis(null)
    setSelectedHairPreview(null)
    setError(null)
    setCaptureQualityMessage(null)
  }
  const chooseCameraCapture = (file: File) => {
    setSelectedFile(file)
    setPortrait(URL.createObjectURL(file))
    setAnalysis(null)
    setSelectedHairPreview(null)
    setError(null)
    setCaptureQualityMessage(null)
  }
  const analyze = async () => {
    if (!selectedFile) {
      setError("Please upload a photo first.")
      return
    }
    setLoading(true)
    setError(null)
    setCaptureQualityMessage(null)
    try {
      const result = await analyzeColorProfile(selectedFile, stylePreference)
      if (result.status === "recapture_required") {
        const warningText = result.warnings?.length ? ` ${result.warnings.join(". ")}.` : ""
        setAnalysis(null)
        setCaptureQualityMessage(`${result.message || "Photo quality needs improvement."}${warningText}`)
        return
      }
      setAnalysis(result)
      notify("Color analysis ready")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to analyze this photo.")
    } finally {
      setLoading(false)
    }
  }
  const openPaletteModal = () => {
    if (!colors.length) return
    setPaletteToSave([...colors])
    setPaletteModalOpen(true)
  }
  const closePaletteModal = () => {
    setPaletteToSave([])
    setPaletteModalOpen(false)
  }
  const savePalette = () => {
    if (!paletteToSave.length) return
    setSavedPalette([...paletteToSave])
    closePaletteModal()
    notify("Palette saved locally.")
  }
  return <div className="page">
    <PageTitle eyebrow="My Colors" title="Find the colors that feel like you." subtitle="A playful way to explore shades that complement your style." action={<Button variant="soft" onClick={() => setPreferencesOpen(true)}><WandSparkles /> Adjust Preferences</Button>} />
    <div className="color-layout">
      <section className="portrait-card panel">
        <img src={portrait || photos.neutral} alt={portrait ? "Your uploaded portrait" : "Sample portrait"} />
        <div className="two-actions">
          <label className="upload-btn"><Upload /> Upload Your Photo<input type="file" accept="image/*" onChange={(event) => choosePhoto(event.target.files?.[0])} /></label>
          <Button variant="outline" onClick={() => setCameraOpen(true)}><Camera /> Use Camera</Button>
        </div>
        <p>Use a photo in natural light.</p>
        {error && <p role="alert">{error}</p>}
        {captureQualityMessage && <div role="alert"><p>{captureQualityMessage}</p><Button variant="outline" onClick={() => setCameraOpen(true)}>Retake Photo</Button><Button variant="outline" onClick={() => { setSelectedFile(null); setPortrait(""); setCaptureQualityMessage(null) }}>Try Another Photo</Button></div>}
        <Button variant="outline" className="full" onClick={analyze} disabled={loading}>{loading ? "Analyzing..." : "Analyze My Colors"}</Button>
      </section>
      <section className="palette-card panel">
        <div className="palette-hero"><div><span className="eyebrow">{analysis ? "Your analysis" : "Preview palette"}</span><h2>{analysis?.palette?.season_hint || "Your Personalized Palette"}</h2><p>{analysis?.palette?.explanation || "Upload a photo to discover your palette."}</p></div><div className="fabric-shapes"><i /><i /><i /></div></div>
        {analysis?.profile && <div className="panel"><span className="eyebrow">Your color profile</span><p>Skin tone: <b>{analysis.profile.skin_tone}</b> · Undertone: <b>{analysis.profile.undertone}</b></p><p>Hair: <b>{analysis.profile.hair_color}</b> · Eyes: <b>{analysis.profile.eye_color}</b> · Contrast: <b>{analysis.profile.contrast}</b></p><div className="mini-swatches"><i style={{ background: analysis.profile.skin_hex }} /><i style={{ background: analysis.profile.hair_hex }} /><i style={{ background: analysis.profile.eye_hex }} /></div></div>}
        <div className="swatch-groups">{colors.length ? <div><h3>Your personalized colors</h3><div className="swatches">{colors.map((color) => <button type="button" key={color.name} className={selectedColor.name === color.name ? "active" : ""} onClick={() => setSelectedColor(color)}><i style={{ backgroundColor: color.hex }} /><span>{color.name}</span></button>)}</div></div> : <p>Upload a photo to discover your palette.</p>}</div>
        <div className="palette-footer"><span>Exploring <b>{selectedColor.name}</b></span><Button onClick={openPaletteModal} disabled={!colors.length}>Save Palette</Button></div>
      </section>
    </div>
    {analysis?.hair_recommendations && <section className="hair-recommendations panel">
      <span className="eyebrow">BO3 Personal Color Analysis</span>
      <h2>Recommended Hair Colors</h2>
      {analysis.hair_recommendations.recommended_hair_colors.length > 0
        ? <div className="hair-color-list">{analysis.hair_recommendations.recommended_hair_colors.map((color) => <div className="hair-color-item" key={`${color.name}-${color.hex}`}><i style={{ backgroundColor: color.hex }} /><span>{color.name}</span></div>)}</div>
        : <p>No reliable hair-color recommendation found for this profile.</p>}
      <h3>Best to avoid:</h3>
      <p>{analysis.hair_recommendations.avoid_hair_colors.join(", ") || "None listed"}</p>
      <h3>Why these colors?</h3>
      <p>{analysis.hair_recommendations.reason}</p>
      {typeof analysis.hair_recommendations.confidence === "number" && <p>Confidence: {Math.round(analysis.hair_recommendations.confidence * 100)}%</p>}
    </section>}
    {analysis?.hair_tryon && <section className="hair-tryon panel">
      <span className="eyebrow">AI Hair Color Virtual Try-On</span>
      <h2>See your recommended hair colors</h2>
      <div className="hair-tryon-feature">
        <div><span className="eyebrow">Original</span><img src={portrait || photos.neutral} alt="Original portrait" /></div>
        {selectedHairPreview && <img className="hair-tryon-large" src={`data:image/png;base64,${selectedHairPreview}`} alt="Selected hair color preview" />}
      </div>
      {analysis.hair_tryon.length > 0
        ? <div className="hair-tryon-grid">{analysis.hair_tryon.map((preview) => <button type="button" className="hair-tryon-card" key={`${preview.name}-${preview.hex}`} onClick={() => setSelectedHairPreview(preview.image_base64)}><img src={`data:image/png;base64,${preview.image_base64}`} alt={`${preview.name} preview`} /><span><i style={{ backgroundColor: preview.hex }} />{preview.name}</span></button>)}</div>
        : <p>No hair-color preview available for this profile.</p>}
    </section>}
    <section><div className="section-head"><div><span className="eyebrow">Styled in {selectedColor.name}</span><h2>Bring your palette to life</h2></div></div><div className="recommendation-grid">{recs.map((rec) => <article className="recommend-card" key={rec.id}><img src={rec.image} alt={rec.title} /><div><span className="eyebrow">{analysis ? "Personalized edit" : "Color edit"}</span><h3>{rec.title}</h3><p>{rec.item}</p><div className="mini-swatches">{(colors.length ? colors : palette.slice(0, 4).map((item) => ({ name: item.name, hex: item.hex, resolved: true }))).slice(0, 4).map((color) => <i key={color.name} style={{ backgroundColor: color.hex }} />)}</div><div className="card-actions"><Button onClick={() => tryOn({ name: rec.title, image: rec.image, details: rec.item })}>Try It On</Button><IconButton label={`Favorite ${rec.title}`} active={favorites.includes(rec.id)} onClick={() => setFavorites(favorites.includes(rec.id) ? favorites.filter((id) => id !== rec.id) : [...favorites, rec.id])}><Heart fill={favorites.includes(rec.id) ? "currentColor" : "none"} /></IconButton></div></div></article>)}</div></section>
    {cameraOpen && <CameraCapture onCapture={chooseCameraCapture} onClose={() => setCameraOpen(false)} onError={(message) => { setError(message); setCameraOpen(false) }} />}
    {preferencesOpen && <Modal title="Adjust preferences" onClose={() => setPreferencesOpen(false)}><label className="form-label">Style preference<select value={stylePreference} onChange={(event) => setStylePreference(event.target.value)}><option value="general">General</option><option value="elegant">Elegant</option><option value="casual">Casual</option><option value="minimal">Minimal</option><option value="romantic">Romantic</option><option value="sporty">Sporty</option></select></label><Button className="full" onClick={() => setPreferencesOpen(false)}>Save Preferences</Button></Modal>}
    {paletteModalOpen && <Modal title="Customize your palette" onClose={closePaletteModal} wide className="palette-save-modal">
      <p className="palette-modal-subtitle">Remove any colors you don't want before saving your palette.</p>
      <div className="palette-modal-meta">
        <span>{paletteToSave.length} {paletteToSave.length === 1 ? "color" : "colors"} selected</span>
        <Button variant="ghost" onClick={() => setPaletteToSave([...colors])}>Reset</Button>
      </div>
      <div className="palette-edit-list">
        {paletteToSave.map((color, index) => <div className="palette-edit-card" key={`${color.name}-${color.hex}-${index}`}>
          <i aria-hidden="true" style={{ backgroundColor: color.hex }} />
          <span>{color.name}</span>
          <button type="button" className="palette-remove-button" aria-label={`Remove ${color.name}`} onClick={() => setPaletteToSave((previous) => previous.filter((_, colorIndex) => colorIndex !== index))}><X /></button>
        </div>)}
      </div>
      {!paletteToSave.length && <p className="palette-empty-message">Keep at least one color in your palette.</p>}
      <div className="palette-modal-actions">
        <Button variant="outline" onClick={closePaletteModal}>Cancel</Button>
        <Button onClick={savePalette} disabled={!paletteToSave.length}>Save Palette</Button>
      </div>
    </Modal>}
  </div>
}
