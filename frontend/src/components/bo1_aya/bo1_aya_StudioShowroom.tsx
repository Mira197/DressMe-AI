import { useEffect, useRef, useState, type ComponentRef, type RefObject, type ReactNode } from "react"
import { Canvas, useFrame, useThree } from "@react-three/fiber"
import { OrbitControls } from "@react-three/drei/core/OrbitControls"
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js"
import { ACESFilmicToneMapping, NoToneMapping, Box3, CatmullRomCurve3, DoubleSide, Group, Mesh, Texture, Vector3 } from "three"
import { BO1_STUDIO_VIEWS, type BO1StudioView } from "./bo1_aya_studio3dPolicy"
import { bo1AyaStudioAppearance } from "./bo1_aya_studioAppearance"
import { bo1AyaGlbProvenance, type BO1GlbProvenance } from "./bo1_aya_glbProvenance"
import { bo1AyaRotationAngle, BO1_STUDIO_INTERACTION_PAUSE_MS, type BO1StudioInteraction } from "./bo1_aya_studioRotation"

function dispose(root: Group) {
  root.traverse(object => {
    if (!(object instanceof Mesh)) return
    object.geometry.dispose()
    for (const material of Array.isArray(object.material) ? object.material : [object.material]) {
      for (const value of Object.values(material)) if (value instanceof Texture) value.dispose()
      material.dispose()
    }
  })
}

function GeneratedGarment({ url, onStatus, neutral, alignmentKey, authored, onProvenance, expectedSha256 }: { url: string | null; onStatus: (status: string) => void; neutral: boolean; alignmentKey: string | null; authored: boolean; onProvenance?: (info: BO1GlbProvenance)=>void; expectedSha256?: string }) {
  const [model, setModel] = useState<{url: string; root: Group} | null>(null)
  const reference = useRef<{key: string | null; size: Vector3; center: Vector3} | null>(null)
  useEffect(() => { if (!authored) model?.root.traverse(object => { if (object instanceof Mesh) bo1AyaStudioAppearance(object, neutral, neutral) }) }, [model, neutral, authored])
  useEffect(() => {
    setModel(null)
    if (!url) return
    const controller = new AbortController(); let asset: Group | null = null
    onStatus("loading")
    void fetch(url, {signal: controller.signal, cache: "no-store"}).then(async response => {
      if (!response.ok) throw Error("3D model unavailable")
      const buffer = await response.arrayBuffer()
      if (buffer.byteLength < 28 || new DataView(buffer).getUint32(0, true) !== 0x46546c67) throw Error("The 3D model could not be opened")
      const gltf = await new GLTFLoader().parseAsync(buffer, "")
      asset = gltf.scene
      const provenance = await bo1AyaGlbProvenance(url, buffer, asset)
      if (controller.signal.aborted) { dispose(asset); asset = null; return }
      if (expectedSha256 && provenance.sha256 !== expectedSha256) throw Error("The downloaded file does not match the expected preview")
      onProvenance?.(provenance)
      const bounds = new Box3().setFromObject(asset)
      if (!reference.current || reference.current.key !== alignmentKey) reference.current = {key: alignmentKey, size: bounds.getSize(new Vector3()), center: bounds.getCenter(new Vector3())}
      const {size, center} = reference.current
      const extent = Math.max(size.x, size.y, size.z)
      if (!Number.isFinite(extent) || extent <= 0) throw Error("Maillage vide")
      const scale = 2.3 / extent
      asset.scale.setScalar(scale)
      asset.position.set(-center.x * scale, .43 + size.y * scale / 2 - center.y * scale, -center.z * scale)
      asset.traverse(object => { if (object instanceof Mesh) { object.castShadow = true; object.receiveShadow = true } })
      setModel({url, root: asset}); onStatus("ready")
    }).catch(() => { if (asset) { dispose(asset); asset = null } if (!controller.signal.aborted) onStatus("error") })
    return () => { controller.abort(); if (asset) { dispose(asset); asset = null } }
  }, [url, onStatus, alignmentKey, onProvenance, expectedSha256])
  return model && model.url === url ? <primitive object={model.root} dispose={null} /> : null
}

function Turntable({ command, rotate, interaction, children, assetKey }: {
  command: {view: BO1StudioView; key: number}; rotate: boolean
  interaction: RefObject<BO1StudioInteraction>; children: ReactNode; assetKey: string | null
}) {
  const pivot = useRef<Group>(null)
  useEffect(() => { if (pivot.current) pivot.current.rotation.y = 0 }, [command.view, command.key, assetKey])
  useFrame((_, delta) => {
    if (!pivot.current) return
    const paused = interaction.current.active || performance.now() < interaction.current.resumeAt || document.hidden
    pivot.current.rotation.y = bo1AyaRotationAngle(pivot.current.rotation.y, delta, rotate, paused)
  })
  return <group ref={pivot} name="bo1-aya-garment-turntable">{children}</group>
}

function Camera({ command, interaction }: { command: {view: BO1StudioView; key: number}; interaction: RefObject<BO1StudioInteraction> }) {
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null)
  const { camera } = useThree()
  const destination = useRef<Vector3 | null>(null)
  useEffect(() => { destination.current = new Vector3(...BO1_STUDIO_VIEWS[command.view]) }, [command.view, command.key])
  useFrame((_, delta) => {
    if (!destination.current) return
    camera.position.lerp(destination.current, 1 - Math.exp(-delta * 6))
    controls.current?.update()
    if (camera.position.distanceTo(destination.current) < .005) {
      camera.position.copy(destination.current)
      controls.current?.update()
      destination.current = null
    }
  })
  return <OrbitControls ref={controls} target={[0, 1.5, 0]} makeDefault
    enablePan={false} minDistance={2.5} maxDistance={9} minPolarAngle={.2} maxPolarAngle={Math.PI * .8}
    onStart={() => { destination.current = null; interaction.current.active = true }}
    onEnd={() => { interaction.current.active = false; interaction.current.resumeAt = performance.now() + BO1_STUDIO_INTERACTION_PAUSE_MS }} />
}

function Architecture({ light, support }: { light: "warm" | "day" | "editorial" | "neutral"; support: boolean }) {
  const arch = new CatmullRomCurve3([new Vector3(-4, 5.7, -2.9), new Vector3(-2.6, 5.5, -3.6), new Vector3(-1.5, 4.9, -3.9), new Vector3(-1.1, 4.2, -4), new Vector3(-1.1, 2.1, -4)])
  const neutral = light === "neutral"
  const color = neutral ? "#ffffff" : light === "day" ? "#fff7ef" : "#ffe3b0"
  return <>
    <color attach="background" args={["#d3c3af"]} /><fog attach="fog" args={["#d3c3af", 13, 30]} />
    <ambientLight intensity={light === "editorial" ? .6 : 1.3} />
    <hemisphereLight args={[neutral ? "#ffffff" : "#fff3df", neutral ? "#808080" : "#82715f", 1.3]} />
    <spotLight castShadow position={[3, 7, 4]} intensity={light === "editorial" ? 95 : 65} angle={.6} penumbra={1} color={color} shadow-mapSize={[1024, 1024]} />
    <spotLight position={[-4, 5, 1]} intensity={45} angle={.7} penumbra={1} color={neutral ? "#ffffff" : "#fff6ee"} />
    <pointLight position={[0, 2.5, -2.5]} intensity={12} color={neutral ? "#ffffff" : "#ffdeb0"} />
    <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[40, 40]} /><meshStandardMaterial color="#c8b9a4" roughness={.34} metalness={.1} /></mesh>
    <mesh position={[0, 3, -1]} receiveShadow><cylinderGeometry args={[6, 6, 6, 96, 1, true, Math.PI / 2, Math.PI]} /><meshStandardMaterial side={DoubleSide} color="#c9b9a3" roughness={.8} /></mesh>
    <mesh position={[0, 3.2, -4.8]} receiveShadow><boxGeometry args={[12, 6.4, .3]} /><meshStandardMaterial color="#d2c3b0" roughness={.82} /></mesh>
    <mesh><tubeGeometry args={[arch, 64, .022, 8, false]} /><meshStandardMaterial color="#fff5df" emissive="#ffe2b4" emissiveIntensity={4} /></mesh>
    {[0, 1, 2].map(step => <mesh key={step} position={[3.5, .15 + step * .18, -2.9 - step * .6]} receiveShadow><boxGeometry args={[4, .3 + step * .36, .8]} /><meshStandardMaterial color="#d1c2ac" roughness={.7} /></mesh>)}
    <mesh position={[0, .19, 0]} receiveShadow castShadow><cylinderGeometry args={[1.62, 1.66, .38, 96]} /><meshStandardMaterial color="#e2d5c1" roughness={.54} metalness={.08} /></mesh>
    <mesh position={[0, .1, 0]} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[1.648, .018, 12, 128]} /><meshStandardMaterial color="#fff9df" emissive="#ffdda4" emissiveIntensity={5} /></mesh>
    <mesh position={[0, .389, 0]}><cylinderGeometry args={[1.6, 1.6, .012, 96]} /><meshStandardMaterial color="#e7dac6" roughness={.35} metalness={.13} /></mesh>
    {support && <group><mesh position={[0, .46, 0]}><cylinderGeometry args={[.28, .3, .06, 48]} /><meshStandardMaterial color="#ae9070" metalness={.75} roughness={.25} /></mesh>
      <mesh position={[0, 1.1, 0]}><cylinderGeometry args={[.012, .012, 1.3, 12]} /><meshStandardMaterial color="#ae9070" metalness={.8} roughness={.2} /></mesh></group>}
  </>
}

export default function BO1AyaStudioShowroom({ url, active, command, rotate, light, support, onStatus, alignmentKey = url, authored = false, onProvenance, expectedSha256 }: {
  url: string | null; active: boolean; command: {view: BO1StudioView; key: number}; rotate: boolean
  light: "warm" | "day" | "editorial" | "neutral"; support: boolean; onStatus: (status: string) => void
  alignmentKey?: string | null
  authored?: boolean
  onProvenance?: (info: BO1GlbProvenance)=>void
  expectedSha256?: string
}) {
  const interaction = useRef<BO1StudioInteraction>({active: false, resumeAt: 0})
  useEffect(() => {
    const resume = () => { interaction.current.active = false; interaction.current.resumeAt = performance.now() + BO1_STUDIO_INTERACTION_PAUSE_MS }
    window.addEventListener("blur", resume)
    document.addEventListener("visibilitychange", resume)
    return () => { window.removeEventListener("blur", resume); document.removeEventListener("visibilitychange", resume) }
  }, [])
  return <Canvas shadows dpr={[1, 1.5]} frameloop={active ? "always" : "never"} camera={{position: [3.8, 2.8, 5.3], fov: 38, near: .1, far: 40}}
    gl={{antialias: true, powerPreference: "high-performance", toneMapping: light === "neutral" ? NoToneMapping : ACESFilmicToneMapping}} fallback={<p>The 3D view is unavailable on this device. You can still download your model.</p>}>
    <Architecture light={light} support={support} /><Turntable assetKey={url} command={command} rotate={rotate} interaction={interaction}><GeneratedGarment url={url} onStatus={onStatus} neutral={light === "neutral"} alignmentKey={alignmentKey} authored={authored} onProvenance={onProvenance} expectedSha256={expectedSha256} /></Turntable><Camera command={command} interaction={interaction} />
  </Canvas>
}
