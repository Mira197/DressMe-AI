/** Reversible presentation only. Stored RGB/positions/indices/GLBs remain intact. */
import { Color, Float32BufferAttribute, Mesh, MeshStandardMaterial, type BufferAttribute, type InterleavedBufferAttribute } from "three"

const originals = new WeakMap<Mesh, {
  hadNormals: boolean
  color?: BufferAttribute | InterleavedBufferAttribute
  linearColor?: Float32BufferAttribute
  materials: { material: MeshStandardMaterial; metalness: number; roughness: number; flatShading: boolean }[]
}>()

export function bo1AyaStudioAppearance(mesh: Mesh, neutral: boolean, decodeModelRgb = false) {
  let original = originals.get(mesh)
  if (!original) {
    original = { hadNormals: !!mesh.geometry.getAttribute("normal"), color: mesh.geometry.getAttribute("color"), materials: [] }
    for (const material of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
      if (material instanceof MeshStandardMaterial) original.materials.push({ material,
        metalness: material.metalness, roughness: material.roughness, flatShading: material.flatShading })
    }
    originals.set(mesh, original)
  }
  if (neutral && !mesh.geometry.getAttribute("normal")) mesh.geometry.computeVertexNormals()
  if (!neutral && !original.hadNormals) mesh.geometry.deleteAttribute("normal")
  // Our TripoSR exporter writes model RGB image samples directly to COLOR_0.
  // Decode those sRGB samples once for Three's linear lighting pipeline.
  // Never apply this to arbitrary glTF assets or mutate the stored attribute.
  if (original.color) {
    if (decodeModelRgb && !original.linearColor) {
      const source = original.color, values = new Float32Array(source.count * source.itemSize)
      const rgb = new Color()
      for (let i = 0; i < source.count; i++) {
        rgb.setRGB(source.getX(i), source.getY(i), source.getZ(i)).convertSRGBToLinear()
        values[i * source.itemSize] = rgb.r; values[i * source.itemSize + 1] = rgb.g; values[i * source.itemSize + 2] = rgb.b
        if (source.itemSize === 4) values[i * source.itemSize + 3] = source.getW(i)
      }
      original.linearColor = new Float32BufferAttribute(values, source.itemSize)
    }
    mesh.geometry.setAttribute("color", decodeModelRgb ? original.linearColor! : original.color)
  }
  for (const saved of original.materials) {
    saved.material.metalness = neutral ? 0 : saved.metalness
    saved.material.roughness = neutral ? 1 : saved.roughness
    saved.material.flatShading = neutral ? false : saved.flatShading
    saved.material.needsUpdate = true
  }
}
