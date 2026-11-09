import { useState, type ReactNode } from "react"
import { MeshReflectorMaterial } from "@react-three/drei/core/MeshReflectorMaterial"

const cream = "#eee3d2", wood = "#baa38a", brass = "#b49562"
function Block({ at, size, color = cream, children, ...props }: { at: [number, number, number]; size: [number, number, number]; color?: string; children?: ReactNode; onClick?: () => void }) {
  return <mesh position={at} receiveShadow castShadow {...props}><boxGeometry args={size} />{children || <meshStandardMaterial color={color} roughness={.72} />}</mesh>
}
function Cabinet({ position, rotation = 0, hanging = false, drawers = false }: { position: [number, number, number]; rotation?: number; hanging?: boolean; drawers?: boolean }) {
  const [open, setOpen] = useState(false)
  return <group position={position} rotation={[0, rotation, 0]}>
    <Block at={[0, 1.55, -.38]} size={[1.34, 3.1, .12]} color="#d1bda4" />
    {[-.7, .7].map(x => <Block key={x} at={[x, 1.55, 0]} size={[.09, 3.1, .82]} />)}
    {[.14, 2.88, 3.04].map(y => <Block key={y} at={[0, y, 0]} size={[1.5, .09, .88]} />)}
    <Block at={[0, 2.79, .3]} size={[1.26, .025, .04]} color={brass}>
      <meshStandardMaterial color="#f8d7a0" emissive="#ffc675" emissiveIntensity={1.3} />
    </Block>
    {hanging ? <>
      <mesh position={[0, 2.45, .07]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[.023, .023, 1.3, 12]} /><meshStandardMaterial color={brass} metalness={.7} roughness={.3} /></mesh>
      {[-.38, 0, .38].map(x => <group key={x} position={[x, 2.24, .08]}>
        <mesh position={[0, .12, 0]}><torusGeometry args={[.075, .012, 6, 16, Math.PI * 1.6]} /><meshStandardMaterial color={brass} /></mesh>
        {[-1, 1].map(side => <mesh key={side} position={[side * .11, -.03, 0]} rotation={[0, 0, side * .45]}><boxGeometry args={[.25, .023, .035]} /><meshStandardMaterial color={brass} /></mesh>)}
      </group>)}
    </> : [.55, 1.15, 1.85, 2.42].map(y => <Block key={y} at={[0, y, .05]} size={[1.34, .055, .74]} color={wood} />)}
    {drawers && <group position={[0, 0, open ? .45 : 0]} onClick={event => { event.stopPropagation(); setOpen(v => !v) }}>
      <Block at={[0, .35, .4]} size={[1.29, .32, .06]} color="#d4c1ad" />
      <Block at={[0, .35, .45]} size={[.3, .025, .025]} color={brass} />
      <Block at={[0, .21, .05]} size={[1.22, .035, .68]} color={wood} />
    </group>}
  </group>
}

export default function BO1AyaClosetRoom({ compact }: { compact: boolean }) {
  return <group>
    <Block at={[0, -.09, 0]} size={[11.4, .18, 12.4]} color="#d9c7b2" />
    {/* Long oak planks, cabinet joinery and layered cornices, not stock assets. */}
    {Array.from({length: 23}, (_, i) => <Block key={i} at={[-5.5 + i * .5, .008, 0]} size={[.485, .018, 12]} color={i % 3 ? "#d8c4aa" : "#d0baa0"} />)}
    <Block at={[0, 1.8, -5.45]} size={[11.4, 3.6, .16]} />
    {[-5.6, 5.6].map(x => <Block key={x} at={[x, 1.8, 0]} size={[.16, 3.6, 11]} />)}
    {[-3.4, 3.4].map(x => <Block key={x} at={[x, 1.8, 5.9]} size={[4.4, 3.6, .14]} />)}
    <Block at={[0, 3.3, 5.9]} size={[2.4, .6, .16]} />
    <Block at={[0, 3.65, 0]} size={[11.3, .12, 12]} color="#f6efe4" />
    {[-5.3, 5.3].map(x => <Block key={x} at={[x, 3.3, 0]} size={[.16, .14, 11.6]} color="#e4d1b7" />)}
    {[-3.5, -2.1, -.7, .7, 2.1, 3.5].map(x => <Cabinet key={x} position={[x, 0, -5]} hanging drawers />)}
    {[-3.5, -2.1, -.7, 2.5, 3.9].map(z => <Cabinet key={'l'+z} position={[-5, 0, z]} rotation={Math.PI / 2} drawers />)}
    {[-3.5, -2.1, -.7, 1.5, 2.9, 4.3].map(z => <Cabinet key={'r'+z} position={[5, 0, z]} rotation={-Math.PI / 2} drawers />)}
    {/* Stone-topped island and upholstered bench; navigation uses matching bounds. */}
    <Block at={[0, .5, .2]} size={[2.1, 1, 2]} color="#c5ae94" />
    <Block at={[0, 1.04, .2]} size={[2.28, .12, 2.18]} color="#f5eada" />
    {[-.6, .6].map(x => <group key={x}>
      {[.35, .7].map(y => <Block key={y} at={[x, y, 1.21]} size={[.9, .28, .025]} color="#d0baa2" />)}
      <Block at={[x, .72, 1.24]} size={[.32, .025, .025]} color={brass} />
    </group>)}
    <mesh position={[0, .4, 2.1]} castShadow receiveShadow><boxGeometry args={[2, .45, .8]} /><meshStandardMaterial color="#be8d96" roughness={.95} /></mesh>
    {[-.8, .8].flatMap(x => [1.85, 2.35].map(z => <Block key={`${x}-${z}`} at={[x, .14, z]} size={[.045, .28, .045]} color={brass} />))}
    {/* Mirror at the entrance; lower-cost satin finish on smaller devices. */}
    <group position={[-3.6, 1.7, 5.79]} rotation={[0, Math.PI, 0]}>
      <Block at={[0, 0, -.04]} size={[1.7, 2.85, .06]} color={brass} />
      <mesh position={[0, 0, .005]}><planeGeometry args={[1.56, 2.71]} />
        {compact ? <meshStandardMaterial color="#d3d0c6" metalness={.85} roughness={.18} /> : <MeshReflectorMaterial resolution={256} mirror={.65} mixStrength={.4} color="#d8d3ca" metalness={.65} roughness={.15} />}
      </mesh>
    </group>
    {[[-2.8, -2.7], [2.8, -2.7], [-2.8, 2.7], [2.8, 2.7]].map(([x,z]) => <group key={`${x}-${z}`} position={[x, 3.35, z]}>
      <mesh rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[.3, .018, 8, 32]} /><meshStandardMaterial color={brass} metalness={.6} roughness={.3} emissive="#fff0ce" emissiveIntensity={1.1} /></mesh>
      <pointLight color="#ffe4bd" intensity={4} distance={6} decay={2} />
    </group>)}
    <mesh position={[0, .025, 3.8]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[2.6, 1.7]} /><meshStandardMaterial color="#dfc9c3" roughness={1} /></mesh>
  </group>
}
