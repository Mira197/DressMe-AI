import { useEffect, useRef, useState, type ComponentRef } from "react"
import { Canvas, useFrame, useThree } from "@react-three/fiber"
import { OrbitControls } from "@react-three/drei/core/OrbitControls"
import { Group, Spherical, Vector3 } from "three"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import { bo1AyaPassportImagePath } from "./bo1_aya_passportPolicy"
import { BO1_AYA_CAMERA, bo1AyaCameraStep, bo1AyaResourceLease, bo1AyaWatchContextLoss, type BO1AyaCameraCommand } from "./bo1_aya_immersivePolicy"
import { bo1AyaLoadGarmentTexture } from "./bo1_aya_immersiveTexture"

type Props = { garment: BO1AyaGarment | null; paused: boolean; motion: boolean; command: BO1AyaCameraCommand; onFailure: () => void; onPhotoStatus: (status: "loading" | "ready" | "unavailable" | "none") => void }
type Photo = Awaited<ReturnType<typeof bo1AyaLoadGarmentTexture>>

function GarmentDisplay({ garment, motion, paused, onPhotoStatus }: Pick<Props, "garment" | "motion" | "paused" | "onPhotoStatus">) {
  const [photo, setPhoto] = useState<{ key: string; asset: Photo } | null>(null)
  const group = useRef<Group>(null)
  const started = useRef(0)
  const invalidate = useThree((state) => state.invalidate)
  const path = garment ? bo1AyaPassportImagePath(garment.metadata.garment_id, garment.image_url) : null
  const url = path && garment ? `${bo1AyaWardrobeApi.imageUrl(path)}?v=${encodeURIComponent(garment.updated_at)}` : null
  const activePhoto = photo?.key === url ? photo.asset : null
  useEffect(() => {
    setPhoto(null)
    if (!url) { onPhotoStatus("none"); return }
    onPhotoStatus("loading")
    return bo1AyaResourceLease((signal) => bo1AyaLoadGarmentTexture(url, signal),
      (asset) => { setPhoto({ key: url, asset }); onPhotoStatus("ready") },
      (asset) => asset.dispose(), () => { setPhoto(null); onPhotoStatus("unavailable") })
  }, [url, onPhotoStatus])
  useEffect(() => {
    started.current = performance.now()
    if (group.current && (!motion || paused)) group.current.rotation.y = 0
    invalidate()
  }, [motion, paused, garment?.metadata.garment_id, invalidate])
  useFrame(() => {
    if (!group.current || !motion || paused) return
    const progress = Math.min(1, (performance.now() - started.current) / 450)
    group.current.rotation.y = -0.035 * (1 - progress) ** 2
    if (progress < 1) invalidate()
  })
  if (!garment) return null
  const width = activePhoto ? Math.min(1.65, 2.1 * activePhoto.aspect) : 1.65
  const height = activePhoto ? width / activePhoto.aspect : 2.1
  return <group ref={group}>
    <mesh position={[0, 0.24, 0]}><cylinderGeometry args={[1.15, 1.3, 0.45, 40]} /><meshStandardMaterial color="#702342" roughness={0.7} /></mesh>
    <mesh position={[0, 0.65, 0]}><boxGeometry args={[0.15, 0.65, 0.15]} /><meshStandardMaterial color="#b87d91" /></mesh>
    <mesh position={[0, 1.85, 0]}><boxGeometry args={[1.94, 2.4, 0.18]} /><meshStandardMaterial color="#7d2e4e" roughness={0.5} /></mesh>
    <mesh position={[0, 1.85, 0.101]}><planeGeometry args={[1.78, 2.23]} /><meshBasicMaterial color="#fff8f0" /></mesh>
    {activePhoto ? <mesh position={[0, 1.85, 0.112]}>
      <planeGeometry args={[width, height]} /><meshBasicMaterial map={activePhoto.texture} toneMapped={false} />
    </mesh> : <group position={[0, 1.85, 0.12]}>
      <mesh><boxGeometry args={[0.72, 0.88, 0.04]} /><meshStandardMaterial color="#dac6c3" /></mesh>
      <mesh position={[0, 0.55, 0]}><torusGeometry args={[0.16, 0.025, 8, 24]} /><meshBasicMaterial color="#a27684" /></mesh>
    </group>}
  </group>
}

function SceneController({ command, paused, onFailure }: Pick<Props, "command" | "paused" | "onFailure">) {
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null)
  const { camera, gl, invalidate } = useThree()
  useEffect(() => bo1AyaWatchContextLoss(gl.domElement, onFailure), [gl, onFailure])
  useEffect(() => {
    if (!controls.current || paused) return
    if (command.action === "reset") {
      camera.position.set(0, 2.2, 5.8)
      controls.current.target.set(0, 1.5, 0)
    } else {
      const offset = new Vector3().copy(camera.position).sub(controls.current.target)
      const spherical = new Spherical().setFromVector3(offset)
      const next = bo1AyaCameraStep(spherical.theta, spherical.radius, command.action)
      spherical.theta = next.azimuth
      spherical.radius = next.distance
      camera.position.copy(controls.current.target).add(offset.setFromSpherical(spherical))
    }
    controls.current.update()
    invalidate()
  }, [command, paused, camera, invalidate])
  return <OrbitControls ref={controls} makeDefault enabled={!paused} target={[0, 1.5, 0]}
    enableDamping={false} enablePan={false} minDistance={BO1_AYA_CAMERA.minDistance} maxDistance={BO1_AYA_CAMERA.maxDistance}
    minAzimuthAngle={BO1_AYA_CAMERA.minAzimuth} maxAzimuthAngle={BO1_AYA_CAMERA.maxAzimuth}
    minPolarAngle={BO1_AYA_CAMERA.minPolar} maxPolarAngle={BO1_AYA_CAMERA.maxPolar} />
}

export default function BO1AyaImmersiveScene(props: Props) {
  return <Canvas aria-hidden="true" frameloop="demand" dpr={[1, 1.5]}
    camera={{ position: [0, 2.2, 5.8], fov: 42, near: 0.1, far: 35 }}
    gl={{ antialias: true, alpha: false, powerPreference: "low-power" }}
    fallback={<p>The 3D view is unavailable. Your item details are still available below.</p>}>
    <color attach="background" args={["#f7ece7"]} />
    <ambientLight intensity={1.2} /><directionalLight position={[3, 6, 4]} intensity={2} />
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, 0]}>
      <circleGeometry args={[7, 64]} /><meshStandardMaterial color="#ead6d6" roughness={0.95} />
    </mesh>
    <GarmentDisplay garment={props.garment} motion={props.motion} paused={props.paused} onPhotoStatus={props.onPhotoStatus} />
    <SceneController command={props.command} paused={props.paused} onFailure={props.onFailure} />
  </Canvas>
}
