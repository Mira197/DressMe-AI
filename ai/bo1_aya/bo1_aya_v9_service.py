"""Real V9: original frozen TSR modules + exact V7 overlays + V9-G decoder.

The complete V5 export supplies frozen base modules only. All V5-trained
post_processor/decoder tensors, and block 15, are replaced strictly before use.
No fallback, download, training or demo asset is used.
"""
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
import os

from PIL import Image, ImageOps

from ai.bo1_aya.bo1_aya_3d_studio_service import (
    BO1_ROOT, BO1AyaTripoSRV5Service, StudioUnavailable, validate_glb,
)

V7_SHA = '3f1fb392595cc5245a240006f5de936bd86323f7a227959a878cde51eefdf7df'
V9G_SHA = '74565b12097e529fb24e1686b3a88fc052b141b2905878667fbbe2f0583350c3'
V7 = BO1_ROOT / 'bo1_aya_models/bo1_aya_v7_best.pt'
V9G = BO1_ROOT / 'bo1_aya_models/BO1_AYA_V9X_PIPELINE_RECOVERY/checkpoints/V9G/bo1_aya_v9g_best.pt'


def load_overlays(model, v7_path, v9g_path):
    """Strict notebook order; digest, finite values and source identity required."""
    import torch
    for path, expected in [(v7_path, V7_SHA), (v9g_path, V9G_SHA)]:
        if sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise StudioUnavailable('Empreinte V7/V9-G inattendue ; aucun remplacement utilisé.')
    v7 = torch.load(v7_path, map_location='cpu', weights_only=True)
    v9g = torch.load(v9g_path, map_location='cpu', weights_only=True)
    if v7.get('version') != 'V7 backbone block 15' or v9g.get('source_checkpoint') != 'bo1_aya_v7_best.pt':
        raise StudioUnavailable('Provenance V7/V9-G incompatible.')
    for state in [v7['backbone_block_15'], v7['post_processor'], v7['decoder'], v9g['decoder']]:
        if not all(torch.isfinite(tensor).all().item() for tensor in state.values()):
            raise StudioUnavailable('Tenseur V7/V9-G non fini.')
    model.backbone.transformer_blocks[15].load_state_dict(v7['backbone_block_15'], strict=True)
    model.post_processor.load_state_dict(v7['post_processor'], strict=True)
    model.decoder.load_state_dict(v7['decoder'], strict=True)
    model.decoder.load_state_dict(v9g['decoder'], strict=True)
    return float(v9g['depth_factor'])


def largest_component_rgba(image):
    """Equivalent to V9-L cv2 8-connected largest component (no new dependency)."""
    import numpy as np
    from scipy.ndimage import label
    rgba = np.array(image.convert('RGBA'), copy=True)
    labels, count = label(rgba[:, :, 3] > 15, structure=np.ones((3, 3)))
    if not count:
        raise ValueError('Foreground segmentation empty')
    sizes = np.bincount(labels.ravel()); sizes[0] = 0
    rgba[:, :, 3] = np.where(labels == sizes.argmax(), rgba[:, :, 3], 0)
    return Image.fromarray(rgba)


class BO1AyaV9Service(BO1AyaTripoSRV5Service):
    def __init__(self, *, v7=V7, v9g=V9G, texture_strategy=None, **kwargs):
        super().__init__(**kwargs)
        self.v7, self.v9g = Path(v7), Path(v9g)
        self._v9_loaded = False
        self.depth_factor = None
        self.texture_strategy = texture_strategy or os.environ.get('BO1_V9_TEXTURE_STRATEGY', 'legacy')
        if self.texture_strategy not in {'legacy', 'visible_plus_x', 'visible_feathered', 'visible_harmonized', 'material_aware'}:
            raise ValueError('Unknown BO1 V9 texture strategy')

    def apply_texture(self, mesh, image_path, output):
        if self.texture_strategy == 'material_aware':
            from uuid import uuid4
            import shutil
            from ai.bo1_aya.bo1_aya_material_export import enhance_material, OUTPUTS
            from ai.bo1_aya.bo1_aya_feathered_uv import texture_harmonized_front
            if Path(output).exists():raise FileExistsError(output)
            folder=OUTPUTS/('bo1_aya_material_'+uuid4().hex[:12])
            baseline=folder/'bo1_aya_original_harmonized.glb'
            metrics=texture_harmonized_front(mesh,image_path,baseline)
            enhanced,report=enhance_material(baseline,image_path,folder,metrics,
                use_clip=os.environ.get('BO1_MATERIAL_USE_LOCAL_CLIP')=='1')
            shutil.copyfile(enhanced,output)
            return {**metrics,'texture_strategy':'material_aware',
                    'material_profile':report['material_profile'],
                    'appearance_completion':report['appearance_completion'],
                    'material_output_directory':folder.relative_to(BO1_ROOT).as_posix()}
        if self.texture_strategy == 'visible_harmonized':
            from ai.bo1_aya.bo1_aya_feathered_uv import texture_harmonized_front
            return texture_harmonized_front(mesh, image_path, output)
        if self.texture_strategy == 'visible_feathered':
            from ai.bo1_aya.bo1_aya_feathered_uv import texture_feathered_front
            return texture_feathered_front(mesh, image_path, output)
        if self.texture_strategy == 'visible_plus_x':
            from ai.bo1_aya.bo1_aya_visible_uv import texture_visible_front
            return texture_visible_front(mesh, image_path, output)
        from ai.bo1_aya.bo1_aya_v9_texturing import texture_v9x
        return texture_v9x(mesh, image_path, output)

    def status(self):
        status = super().status()
        missing = list(status.missing)
        missing.extend(path.name for path in [self.v7, self.v9g] if not path.is_file())
        return replace(status, available=not missing, missing=tuple(missing), model='triposr-v9')

    def _load_model(self, device):
        if self._v9_loaded:
            return self.model
        try:
            model = super()._load_model(device)
            self.depth_factor = load_overlays(model, self.v7, self.v9g)
            self._v9_loaded = True
            return model
        except Exception:
            self.model = None; self._session = None; self._v9_loaded = False
            raise

    def public_status(self):
        status = asdict(self.status())
        if status['available']:
            try:
                with self._lock:
                    self._load_model(status['device'])
            except Exception:
                status.update(available=False, missing=['Chargement strict V7/V9-G impossible ; vérifiez mémoire, empreintes et runtime.'])
        return {**status, 'loaded': self._v9_loaded, 'downloads_enabled': False,
                'appearance': 'uv_texture', 'uv_texturing': True,
                'texture_strategy': self.texture_strategy,
                'checkpoint': {'label': 'TripoSR V9 — V7 + V9-G / ' + self.texture_strategy,
                               'filename': self.v9g.name, 'resource': self.v9g.name,
                               'format': 'strict_v7_v9g_overlays'}}

    def close(self):
        super().close()
        self._v9_loaded = False

    def reconstruct_3d(self, image_path, output_glb_path, *, progress=lambda stage: None):
        import numpy as np
        import torch
        import trimesh
        started = perf_counter()
        output = Path(output_glb_path)
        if output.exists():
            raise FileExistsError('V9 never overwrites a generated GLB')
        status = self.status()
        if not status.available:
            raise StudioUnavailable(' ; '.join(status.missing))
        with self._lock:
            progress('loading_model')
            model = self._load_model(status.device)
            from rembg import remove
            from tsr.utils import resize_foreground
            progress('segmentation')
            with Image.open(image_path) as source:
                rgba = ImageOps.exif_transpose(source).convert('RGBA')
                rgba = remove(rgba, session=self._session).convert('RGBA')
            segmented = resize_foreground(largest_component_rgba(rgba), .85)
            segmented_path = output.with_name(output.stem + '_segmented.png')
            segmented.save(segmented_path)
            array = np.asarray(segmented, dtype=np.float32) / 255.0
            rgb = array[:, :, :3] * array[:, :, 3:4] + (1-array[:, :, 3:4]) * .5
            conditioning = Image.fromarray(np.uint8(np.clip(rgb * 255, 0, 255)))
            conditioning.save(output.with_name(output.stem + '_processed.png'))
            with torch.inference_mode():
                progress('inference')
                codes = model(conditioning, device=status.device)
                progress('extracting_mesh')
                mesh = model.extract_mesh(codes, has_vertex_color=True, resolution=128, threshold=10.0)[0]
            if not len(mesh.faces) or not np.isfinite(mesh.vertices).all():
                raise ValueError('Empty or invalid V9 geometry')
            vertices = np.asarray(mesh.vertices).copy()
            cx = (vertices[:, 0].min() + vertices[:, 0].max()) / 2
            vertices[:, 0] = cx + self.depth_factor * (vertices[:, 0] - cx)
            mesh.vertices = vertices
            mesh.export(output.with_name(output.stem + '_v9n.glb'))
            progress('texturing')
            metrics = self.apply_texture(mesh, segmented_path, output)
            validate_glb(output)
            scene = trimesh.load(output, force='scene', process=False)
            photos = [g for g in scene.geometry.values() if getattr(g.visual, 'uv', None) is not None and
                      getattr(getattr(g.visual, 'material', None), 'baseColorTexture', None) is not None]
            if not scene.geometry or not photos or (self.texture_strategy == 'legacy' and len(photos) != len(scene.geometry)):
                raise ValueError('V9-X UV texture missing after GLB readback')
            if (self.texture_strategy.startswith('visible_') or self.texture_strategy == 'material_aware') and (
                    sum(len(g.faces) for g in scene.geometry.values()) != len(mesh.faces) or
                    any(g.visual.kind not in {'vertex', 'texture'} for g in scene.geometry.values())):
                raise ValueError('Visibility export lost geometry or predicted appearance')
            report = {'real_inference': True, 'model': 'triposr-v9', 'device': status.device,
                      'source_sha256': sha256(Path(image_path).read_bytes()).hexdigest(),
                      'v7_sha256': V7_SHA, 'v9g_sha256': V9G_SHA,
                      'depth_factor': self.depth_factor, 'resolution': 128, 'density_threshold': 10,
                      'glb_sha256': sha256(output.read_bytes()).hexdigest(),
                      'bytes': output.stat().st_size, 'vertices': sum(len(g.vertices) for g in scene.geometry.values()),
                      'faces': sum(len(g.faces) for g in scene.geometry.values()),
                      'seconds': round(perf_counter()-started, 3), **metrics}
            output.with_name(output.stem + '_v9_provenance.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            progress('exporting')
            return output
