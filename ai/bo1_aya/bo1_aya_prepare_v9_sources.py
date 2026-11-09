"""Extract only the audited V9-X UV algorithm, never execute notebook cells."""
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    notebook = json.loads(next(root.glob('*Finetuning*v2*.ipynb')).read_text(encoding='utf-8'))
    source = ''.join(notebook['cells'][111]['source'])
    assert 'BO1 AYA — V9-X FINAL : ALL-IN-ONE' in source
    body = source[source.index('with Image.open(image_path)'):source.index('# ------------------------------------------------------------\n# 8.')]
    body = body.replace('destination = OUT / name', 'destination = Path(output_glb).parent')
    body = body.replace('atlas_path = destination / "v9x_final_atlas.png"', 'atlas_path = destination / (Path(output_glb).stem + "_atlas.png")')
    body = body.replace('glb_path = destination / "v9x_final.glb"', 'glb_path = Path(output_glb)')
    head = '''"""V9-X FINAL, notebook cell 112: photographic front, synthetic rear textile."""
import numpy as np
import trimesh
from pathlib import Path
from PIL import Image
from scipy.ndimage import distance_transform_edt
from trimesh.visual.texture import TextureVisuals
from trimesh.visual.material import PBRMaterial

def texture_v9x(mesh, image_path, output_glb):
    V = np.asarray(mesh.vertices, dtype=np.float64)
    F = np.asarray(mesh.faces, dtype=np.int64)
    normals = np.asarray(mesh.vertex_normals).copy()
    face_normals = np.asarray(mesh.face_normals)
    FRONT_SIGN, MIRROR_HORIZONTAL, SIDE_THRESHOLD = -1, False, 0.35
    ATLAS_SIZE, REPEAT_X, REPEAT_Y = 2048, 3, 5
'''
    tail = '\n    return {"front_fraction": float(front_faces.mean()), "side_fraction": float(side_faces.mean()), "rear_texture": "synthetic_repeated_patch", "atlas": atlas_path.name}\n'
    target = root / 'bo1_aya_v9_texturing.py'
    with target.open('x', encoding='utf-8') as output:
        output.write(head + '\n'.join('    ' + line for line in body.splitlines()) + tail)
    print(target.name)


if __name__ == '__main__':
    main()
