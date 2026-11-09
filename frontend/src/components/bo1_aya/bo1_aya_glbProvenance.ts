import { Mesh, type Group } from "three"

export type BO1GlbProvenance = {url: string; bytes: number; sha256: string | null; vertices: number; faces: number; uvTextures: boolean; vertexColors: boolean}

export async function bo1AyaGlbProvenance(url: string, buffer: ArrayBuffer, root: Group): Promise<BO1GlbProvenance> {
  let vertices=0,faces=0,uvTextures=false,vertexColors=false
  root.traverse(object=>{
    if (!(object instanceof Mesh)) return
    const geometry=object.geometry
    vertices+=geometry.getAttribute("position")?.count || 0
    faces+=(geometry.index?.count || geometry.getAttribute("position")?.count || 0)/3
    vertexColors ||= !!geometry.getAttribute("color")
    const materials=Array.isArray(object.material)?object.material:[object.material]
    uvTextures ||= !!geometry.getAttribute("uv") && materials.some(material=>"map" in material && !!material.map)
  })
  const digest=globalThis.crypto?.subtle ? await crypto.subtle.digest("SHA-256",buffer) : null
  return {url,bytes:buffer.byteLength,vertices,faces,uvTextures,vertexColors,
    sha256:digest ? [...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,"0")).join("") : null}
}
