"""Optional, traceable GLB copies under BO1 outputs; never geometry correction."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from PIL import Image
import trimesh
from trimesh.visual.texture import TextureVisuals
from ai.bo1_aya.bo1_aya_material_texture_analyzer import analyze_material_texture
from ai.bo1_aya.bo1_aya_texture_completion import complete_hidden_atlas

OUTPUTS=Path(__file__).resolve().parent/'outputs'


def enhance_material(source_glb, image_path, output_dir, metrics, *, use_clip=False):
    folder=Path(output_dir).resolve()
    if not folder.is_relative_to(OUTPUTS.resolve()) or folder==OUTPUTS.resolve():raise ValueError('BO1 outputs subdirectory required')
    folder.mkdir(parents=True,exist_ok=True)
    output=folder/'bo1_aya_material_aware.glb'
    if output.exists():raise FileExistsError(output)
    source=Path(source_glb);before=sha256(source.read_bytes()).hexdigest()
    scene=trimesh.load(source,force='scene',process=False)
    if len(scene.geometry)!=1:raise ValueError('One verified V9 atlas mesh required')
    mesh=next(iter(scene.geometry.values()))
    if any(not np.array_equal(scene.graph[n][0],np.eye(4)) for n in scene.graph.nodes_geometry):
        raise ValueError('Unexpected scene transforms; refuse guessed geometry')
    profile=analyze_material_texture(image_path,use_clip=use_clip)
    old_atlas=mesh.visual.material.baseColorTexture
    atlas,photo,hidden,completion=complete_hidden_atlas(mesh,np.asarray(old_atlas),metrics,profile)
    if profile['patch']:
        with Image.open(image_path) as image:image.crop(profile['patch']['xyxy']).save(folder/'bo1_aya_audit_patch.png')
    if not completion['applied']:
        output.write_bytes(source.read_bytes())
    else:
        result=trimesh.Scene()
        for name,selected in [('observed_front_unchanged',photo),('unobserved_material_completion',hidden)]:
            if not selected.any():continue
            faces=mesh.faces[selected];ids,index=np.unique(faces,return_inverse=True)
            part=trimesh.Trimesh(vertices=mesh.vertices[ids],faces=index.reshape(-1,3),process=False)
            part.vertex_normals=mesh.vertex_normals[ids].copy()
            material=deepcopy(mesh.visual.material)
            if name.startswith('unobserved'):
                material.baseColorTexture=Image.fromarray(atlas)
                material.roughnessFactor=float(profile['roughness']);material.metallicFactor=0.
            part.visual=TextureVisuals(uv=mesh.visual.uv[ids].copy(),material=material)
            result.add_geometry(part,node_name=name)
        def sampler(tree):
            tree['samplers']=[{'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071}]
            for texture in tree.get('textures',[]):texture['sampler']=0
        output.write_bytes(trimesh.exchange.gltf.export_glb(result,tree_postprocessor=sampler))
    assert sha256(source.read_bytes()).hexdigest()==before
    report={'schema_version':'bo1-material-1','engine':'triposr-v9','texture_strategy':'material_aware',
        'created_at':datetime.now(timezone.utc).isoformat(),
        'base_strategy':'visible_harmonized','source_glb_sha256':before,
        'glb_sha256':sha256(output.read_bytes()).hexdigest(),'material_profile':profile,
        'appearance_completion':completion,'geometry_modified':False,'front_axis':'+X raw TSR'}
    (folder/'bo1_aya_material_provenance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return output,report
