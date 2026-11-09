/** GPU transfer-function test using actual exported vertex RGB, not a recolor. */
import {BufferGeometry, Float32BufferAttribute, Mesh, MeshBasicMaterial, NoToneMapping, OrthographicCamera, Scene, SRGBColorSpace, Uint8BufferAttribute, WebGLRenderer} from "three"
import {bo1AyaStudioAppearance} from "./bo1_aya_studioAppearance"

export function bo1AyaProbeModelColors(samples: number[][]) {
  const renderer=new WebGLRenderer({antialias:false,preserveDrawingBuffer:true,alpha:false})
  renderer.setSize(32,32);renderer.toneMapping=NoToneMapping;renderer.outputColorSpace=SRGBColorSpace
  const scene=new Scene(),camera=new OrthographicCamera(-1,1,1,-1,.1,10);camera.position.z=1
  const results=[]
  for(const rgb of samples){
    const geometry=new BufferGeometry()
    geometry.setAttribute("position",new Float32BufferAttribute([-1,-1,0,3,-1,0,-1,3,0],3))
    geometry.setAttribute("color",new Uint8BufferAttribute([...rgb,...rgb,...rgb],3,true))
    const mesh=new Mesh(geometry,new MeshBasicMaterial({vertexColors:true,toneMapped:false}));scene.add(mesh)
    const read=()=>{renderer.render(scene,camera);const gl=renderer.getContext(),out=new Uint8Array(4);gl.readPixels(16,16,1,1,gl.RGBA,gl.UNSIGNED_BYTE,out);return [...out.slice(0,3)]}
    const before=read();bo1AyaStudioAppearance(mesh,false,true);const after=read()
    results.push({stored_rgb:rgb,before_rgb:before,after_rgb:after})
    scene.remove(mesh);geometry.dispose();mesh.material.dispose()
  }
  renderer.dispose();renderer.forceContextLoss()
  return results
}
