import { useEffect, useRef, useState } from "react"
import { Canvas, useFrame, useThree } from "@react-three/fiber"
import { Euler, Vector3 } from "three"
import type { BO1AyaGarment } from "../../types/bo1_aya_types"
import { bo1AyaWardrobeApi as api } from "../../services/bo1_aya_wardrobeApi"
import { bo1AyaLoadGarmentTexture } from "./bo1_aya_immersiveTexture"
import Room from "./bo1_aya_ClosetRoom"
import { CLOSET_POSES, closetMove, closetPlacement, closetSection, type ClosetPose } from "./bo1_aya_closetPolicy"

export type ClosetCommand = ClosetPose & { token: number }
export type WalkInput = { forward: number; side: number; turn: number }
function ContextGuard({ onFailure }: {onFailure: () => void}) {
  const gl = useThree(state=>state.gl)
  useEffect(() => {
    const lost = (event: Event) => { event.preventDefault(); onFailure() }
    gl.domElement.addEventListener('webglcontextlost', lost)
    return () => gl.domElement.removeEventListener('webglcontextlost', lost)
  }, [gl,onFailure])
  return null
}
function Walker({ command, input, reduced }: { command: ClosetCommand; input: WalkInput; reduced: boolean }) {
  const { camera, gl } = useThree()
  const keys = useRef(new Set<string>())
  const goal = useRef<ClosetPose | null>(command)
  const look = useRef({ yaw: 0, pitch: 0, drag: false, x: 0, y: 0 })
  const direction = useRef(new Vector3())
  useEffect(() => { goal.current = command }, [command])
  useEffect(() => {
    const canvas = gl.domElement
    const down = (event: KeyboardEvent) => {
      if (document.activeElement !== canvas || !['w','a','s','d','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key)) return
      event.preventDefault(); keys.current.add(event.key); goal.current = null
    }
    const up = (event: KeyboardEvent) => keys.current.delete(event.key)
    const clear = () => { keys.current.clear(); look.current.drag = false }
    const pointerDown = (event: PointerEvent) => { canvas.focus(); look.current = {...look.current, drag: true, x: event.clientX, y: event.clientY} }
    const move = (event: PointerEvent) => {
      if (!look.current.drag) return
      goal.current = null
      look.current.yaw -= (event.clientX - look.current.x) * .004
      look.current.pitch = Math.max(-.65, Math.min(.65, look.current.pitch - (event.clientY - look.current.y) * .004))
      look.current.x = event.clientX; look.current.y = event.clientY
    }
    canvas.tabIndex = 0; canvas.setAttribute('aria-label', 'Walk through your closet. Use W A S D and drag to look around.')
    window.addEventListener('keydown', down); window.addEventListener('keyup', up); window.addEventListener('blur', clear)
    canvas.addEventListener('pointerdown', pointerDown); window.addEventListener('pointermove', move); window.addEventListener('pointerup', clear)
    return () => { window.removeEventListener('keydown', down); window.removeEventListener('keyup', up); window.removeEventListener('blur', clear); canvas.removeEventListener('pointerdown', pointerDown); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', clear) }
  }, [gl])
  useFrame((_, delta) => {
    const dt = Math.min(delta, .05), k = keys.current
    const forward = input.forward + (k.has('w') || k.has('ArrowUp') ? 1 : 0) - (k.has('s') || k.has('ArrowDown') ? 1 : 0)
    const side = input.side + (k.has('d') ? 1 : 0) - (k.has('a') ? 1 : 0)
    const turn = input.turn + (k.has('ArrowLeft') ? 1 : 0) - (k.has('ArrowRight') ? 1 : 0)
    if (forward || side || turn) goal.current = null
    look.current.yaw += turn * dt * 1.2
    if (goal.current) {
      const target = new Vector3(...goal.current.position)
      // Guided travel follows a perimeter waypoint if the island blocks a straight path.
      const dx = target.x - camera.position.x, dz = target.z - camera.position.z
      let stepX = dx, stepZ = dz
      const straight = closetMove(camera.position.x, camera.position.z, dx, dz)
      if (Math.hypot(straight[0]-target.x, straight[1]-target.z) > .15) {
        const lane = camera.position.x < 0 ? -2.6 : 2.6
        if (Math.abs(camera.position.x-lane) > .1) { stepX = lane-camera.position.x; stepZ = 0 }
        else { stepX = 0; stepZ = dz }
      }
      const distance = Math.hypot(stepX, stepZ), amount = Math.min(distance, dt * (reduced ? 3 : 1.9))
      const next = closetMove(camera.position.x, camera.position.z, stepX / (distance || 1) * amount, stepZ / (distance || 1) * amount)
      camera.position.set(next[0], 1.65, next[1])
      direction.current.set(...goal.current.target).sub(camera.position)
      const desired = Math.atan2(-direction.current.x, -direction.current.z)
      look.current.yaw += Math.atan2(Math.sin(desired-look.current.yaw), Math.cos(desired-look.current.yaw)) * Math.min(1, dt * 5)
      look.current.pitch *= .85
      if (camera.position.distanceTo(target) < .04) goal.current = null
    } else {
      const yaw = look.current.yaw, length = Math.max(1, Math.hypot(forward, side))
      const next = closetMove(camera.position.x, camera.position.z, (-Math.sin(yaw)*forward+Math.cos(yaw)*side)*dt*1.8/length, (-Math.cos(yaw)*forward-Math.sin(yaw)*side)*dt*1.8/length)
      camera.position.set(next[0], 1.65, next[1])
    }
    camera.quaternion.setFromEuler(new Euler(look.current.pitch, look.current.yaw, 0, 'YXZ'))
    gl.domElement.dataset.camera = camera.position.toArray().map(v=>v.toFixed(2)).join(',')
  })
  return null
}

function Photo({ item, index, selected, onSelect }: { item: BO1AyaGarment; index: number; selected: boolean; onSelect: (item: BO1AyaGarment) => void }) {
  const [asset, setAsset] = useState<Awaited<ReturnType<typeof bo1AyaLoadGarmentTexture>> | null>(null)
  const placement = closetPlacement(closetSection(item.metadata.category), index)
  useEffect(() => {
    const controller = new AbortController(); let resource: typeof asset = null
    setAsset(null)
    bo1AyaLoadGarmentTexture(api.imageUrl(item.image_url)+`?v=${encodeURIComponent(item.updated_at)}`, controller.signal).then(value => {
      if (controller.signal.aborted) value.dispose(); else { resource = value; setAsset(value) }
    }).catch(() => {})
    return () => { controller.abort(); resource?.dispose() }
  }, [item.image_url, item.updated_at])
  const height = closetSection(item.metadata.category) === 'clothes' ? 1.15 : .55
  const width = Math.min(.95, asset ? height * asset.aspect : .6)
  return <group position={placement.position} rotation={[0, placement.rotation, 0]} onClick={event => { event.stopPropagation(); onSelect(item) }}>
    <mesh position={[0, 0, -.025]}><boxGeometry args={[width+.09, height+.09, .045]} /><meshStandardMaterial color={selected ? '#81284b' : '#bda17a'} roughness={.45} /></mesh>
    <mesh><planeGeometry args={[width, height]} />{asset ? <meshBasicMaterial map={asset.texture} toneMapped={false} /> : <meshStandardMaterial color="#f0e6dc" />}</mesh>
  </group>
}

export default function BO1AyaClosetScene({ items, selected, onSelect, command, input, compact, reduced, onFailure }: { items: BO1AyaGarment[]; selected: string | null; onSelect: (item: BO1AyaGarment) => void; command: ClosetCommand; input: WalkInput; compact: boolean; reduced: boolean; onFailure: () => void }) {
  const counts: Record<string, number> = {}
  return <Canvas shadows={!compact} dpr={[1, compact ? 1 : 1.5]} camera={{ position: CLOSET_POSES.entrance.position, fov: 64, near: .08, far: 35 }} gl={{ antialias: !compact, powerPreference: 'low-power' }}>
    <ContextGuard onFailure={onFailure}/>
    <color attach="background" args={['#eee2d3']} /><fog attach="fog" args={['#eee2d3', 14, 30]} />
    <ambientLight intensity={1.3} color="#fff4e6" /><hemisphereLight args={['#fff4e2','#b8a28e',1.5]} />
    <directionalLight position={[2, 3.3, 4]} intensity={2} castShadow={!compact} shadow-mapSize={[1024,1024]} shadow-camera-left={-7} shadow-camera-right={7} shadow-camera-top={7} shadow-camera-bottom={-7} />
    <Room compact={compact} />
    {items.map(item => { const section = closetSection(item.metadata.category); const index = counts[section] ?? 0; counts[section] = index+1; return <Photo key={item.metadata.garment_id} item={item} index={index} selected={selected===item.metadata.garment_id} onSelect={onSelect} /> })}
    <Walker command={command} input={input} reduced={reduced} />
  </Canvas>
}
