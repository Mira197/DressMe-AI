import { customerText } from "../../services/bo1_aya_englishCopy"
/** Isolated experiment entry. Never imported by WardrobePage or production routes. */
import { useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { Canvas } from "@react-three/fiber"
import { OrbitControls } from "@react-three/drei/core/OrbitControls"
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js"
import { Box3, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, NoToneMapping, Vector3 } from "three"
import Showroom from "./bo1_aya_StudioShowroom"

type Record = { image: string; variant: string; file: string; input: string; source: string; vertices: number; faces: number }
const asset = (name: string) => "/bo1-quality-assets/" + encodeURIComponent(name)
function NeutralModel({ url, unlit }: {url: string; unlit: boolean}) {
  const [root, setRoot] = useState<Group | null>(null)
  useEffect(() => {
    const controller = new AbortController(); let scene: Group | null = null
    setRoot(null)
    void fetch(url, {signal: controller.signal}).then(r => r.arrayBuffer()).then(b => new GLTFLoader().parseAsync(b, "")).then(gltf => {
      scene = gltf.scene
      if (controller.signal.aborted) return
      const box = new Box3().setFromObject(scene), size = box.getSize(new Vector3()), center = box.getCenter(new Vector3())
      const scale = 2.3 / Math.max(size.x, size.y, size.z)
      scene.scale.setScalar(scale); scene.position.set(-center.x * scale, .43 + size.y * scale / 2 - center.y * scale, -center.z * scale)
      scene.traverse(object => {
        if (!(object instanceof Mesh)) return
        for (const material of Array.isArray(object.material) ? object.material : [object.material]) material.dispose()
        if (!object.geometry.getAttribute("normal")) object.geometry.computeVertexNormals()
        object.material = unlit ? new MeshBasicMaterial({vertexColors: true, toneMapped: false}) : new MeshStandardMaterial({vertexColors: true, metalness: 0, roughness: 1})
      })
      setRoot(scene)
    }).catch(error => { if (!controller.signal.aborted) console.error(error) })
    return () => { controller.abort(); scene?.traverse(object => {
      if (!(object instanceof Mesh)) return
      object.geometry.dispose()
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) material.dispose()
    }) }
  }, [url, unlit])
  return root ? <primitive object={root} /> : null
}
function Lab() {
  const [records, setRecords] = useState<Record[]>([]), [index, setIndex] = useState(0), [unlit, setUnlit] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => { void fetch(asset("bo1_aya_results.json")).then(r => { if (!r.ok) throw Error("Results unavailable"); return r.json() }).then(r => setRecords(r.records)).catch(e => setError(String(e))) }, [])
  const record = records[index]
  const [view, setView] = useState<"front" | "back" | "left" | "right">("right")
  const [neutralStudio, setNeutralStudio] = useState(false)
  return <main style={{fontFamily:"system-ui",background:"#eee9e3",color:"#24211e",padding:20,minHeight:"100vh"}}>
    <h1>BO1 V5 — experimental comparison</h1><p>Real generated meshes. No production defaults changed. No geometric accuracy claim.</p>
    {error && <p role="alert">{customerText(error)}</p>}
    <label>Variant <select value={index} onChange={e => setIndex(Number(e.target.value))}>{records.map((r,i) => <option key={r.variant} value={i}>{r.variant}</option>)}</select></label>{" "}
    <label><input type="checkbox" checked={unlit} onChange={e => setUnlit(e.target.checked)} /> Unlit vertex colors (no illumination / tone mapping)</label>
    <label><input id="bo1-neutral-studio" type="checkbox" checked={neutralStudio} onChange={e => setNeutralStudio(e.target.checked)} /> Optional neutral showroom preset</label>
    {(["front","back","left","right"] as const).map(v => <button key={v} onClick={() => setView(v)}>{v}</button>)}
    {record && <>
      <p>{record.vertices.toLocaleString()} vertices · {record.faces.toLocaleString()} faces · {record.variant}</p>
      <div style={{display:"flex",gap:20}}><figure><img src={asset(record.source)} style={{height:190}} alt="Actual source photograph"/><figcaption>Source photograph</figcaption></figure><figure><img src={asset(record.input)} style={{height:190}} alt="Actual model conditioning"/><figcaption>Model input after segmentation and padding</figcaption></figure></div>
      <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(320px,1fr))",gap:16}}>
        <section><h2>{neutralStudio ? "Optional neutral showroom" : "Existing DressMe warm showroom"}</h2><div style={{height:480}}><Showroom url={asset(record.file)} active command={{view,key:0}} rotate={false} light={neutralStudio ? "neutral" : "warm"} support={false} onStatus={() => {}} /></div></section>
        <section><h2>Neutral diagnostic: diffuse, smooth normals</h2><div style={{height:480}}><Canvas gl={{preserveDrawingBuffer:true,toneMapping:NoToneMapping}} camera={{position:view === "back" ? [0,2.15,-5.5] : view === "left" ? [-5.5,2.15,0] : view === "right" ? [5.5,2.15,0] : [0,2.15,5.5],fov:38}} key={view}>
          <color attach="background" args={["#d0d0d0"]} /><ambientLight intensity={1.7}/><directionalLight position={[3,5,5]} intensity={1.2}/>
          <NeutralModel url={asset(record.file)} unlit={unlit}/><OrbitControls target={[0,1.5,0]} enablePan={false}/>
        </Canvas></div></section>
      </div>
    </>}
  </main>
}
createRoot(document.getElementById("root")!).render(<Lab />)
