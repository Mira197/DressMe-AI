"""Lightweight appearance descriptors. Material identity/BRDF are not measured."""
from hashlib import sha256
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import binary_erosion, sobel


def analyze_material_texture(image_path: Path, mask_path: Path | None = None, *, use_clip=False) -> dict:
    with Image.open(image_path) as source:
        if source.width*source.height>20_000_000:raise ValueError('Image exceeds 20 MP')
        rgba=np.asarray(ImageOps.exif_transpose(source).convert('RGBA'))
    if rgba.shape[0]*rgba.shape[1]>20_000_000:raise ValueError('Image exceeds 20 MP')
    mask=rgba[:,:,3]>127
    mask_known=bool((~mask).any())
    if mask_path is not None:
        with Image.open(mask_path) as source:external=np.asarray(source.convert('L'))>127
        if external.shape!=mask.shape:raise ValueError('Mask dimensions differ')
        mask &= external;mask_known=True
    interior=binary_erosion(mask,iterations=3)
    if interior.sum()<256:raise ValueError('Insufficient foreground pixels')
    pixels=rgba[:,:,:3][interior].astype(float)
    # Deterministic closed palette bins; no random sampling or material assertion.
    bins=np.floor(pixels/32).astype(int)
    keys,counts=np.unique(bins,axis=0,return_counts=True)
    order=np.argsort(-counts,kind='stable')[:3]
    palette=[np.rint(np.median(pixels[(bins==keys[i]).all(axis=1)],axis=0)).astype(int).tolist() for i in order]
    dominant=np.asarray(palette[0])
    near=np.max(np.abs(pixels-dominant),axis=1)<40
    share=float(near.mean())
    # Separate lighting/shadow intensity from color-family coherence. Retain a
    # majority raw-color guard so black/white or red/black parts are not merged.
    chromaticity=pixels/np.maximum(pixels.sum(axis=1,keepdims=True),1)
    reference=dominant/max(float(dominant.sum()),1)
    coherent=float(((np.max(np.abs(chromaticity-reference),axis=1)<.08)&(pixels.mean(axis=1)>10)).mean())
    gray=rgba[:,:,:3].astype(float).mean(axis=2)/255
    gradient=np.hypot(sobel(gray,axis=0),sobel(gray,axis=1))/8
    edge_fraction=float((gradient[interior]>.035).mean())
    texture='smooth' if edge_fraction<.06 else 'fine_grain' if edge_fraction<.18 else 'patterned'
    pattern='plain' if coherent>=.88 and share>=.6 and texture!='patterned' else 'unknown_or_patterned'
    patches=[]
    size=24
    for y in range(0,len(gray)-size+1,12):
        for x in range(0,gray.shape[1]-size+1,12):
            if interior[y:y+size,x:x+size].all():
                tile=rgba[y:y+size,x:x+size,:3].astype(float)
                patches.append((float(tile.std(axis=(0,1)).mean()),x,y))
    patch=None
    if patches:
        variance,x,y=min(patches)
        patch={'xyxy':[x,y,x+size,y+size],'mean_channel_std':variance,'use':'audit_only_never_repeated'}
    profile={'schema_version':'bo1-material-1','source_sha256':sha256(Path(image_path).read_bytes()).hexdigest(),
        'material':'unknown','material_candidates':[], 'material_status':'unverified_appearance_only',
        'texture':texture,'pattern':pattern,'finish':'unknown','dominant_color_rgb':palette[0],
        'palette_rgb':palette,'roughness':.8,'metallic':0.,'transmission':0.,
        'parameter_origin':'conservative_artistic_presets_not_BRDF_estimation',
        'confidence':None,'confidence_kind':'not_calibrated_no_probability',
        'dominant_color_share':share,'chromaticity_coherence':coherent,'edge_fraction':edge_fraction,'mask_known':mask_known,
        'color_scope':'foreground_mask' if mask_known else 'unmasked_image_may_include_background',
        'patch':patch,'fill_eligible':mask_known and pattern=='plain' and patch is not None,
        'notes':['Single photo does not identify real material or hidden details.',
                 'Specularity depends on lighting; finish and transparency remain unverified.',
                 'Color/edge eligibility thresholds are conservative engineering presets, not calibrated accuracy.']}
    if use_clip:
        try:
            from ai.bo1_aya.bo1_aya_clip_runtime import get_bo1_clip_runtime
            runtime=get_bo1_clip_runtime()
            names=['leather','synthetic leather','fabric','satin','denim','metal','plastic','glass','suede']
            prompts=[f'A product photo of an item with a {name} appearance.' for name in names]
            text=np.asarray(runtime.encode_text(prompts));image=np.asarray(runtime.encode_images([image_path])[0])
            scores=text@image;top=np.argsort(-scores)[:2]
            profile['material_candidates']=[{'appearance':names[i],'cosine_similarity':float(scores[i])} for i in top]
            profile['material_margin']=float(scores[top[0]]-scores[top[1]])
            profile['material']=names[top[0]]
            profile['material_status']='unverified_zero_shot_appearance_suggestion'
            profile['material_inference']='existing_BO1_local_CLIP_no_download'
            profile['notes'].append('CLIP ranks appearance hypotheses; no validated material decision threshold.')
            # An uncalibrated classifier never authorizes glass/metal completion.
            if any(names[i] in {'glass','metal'} for i in top):profile['fill_eligible']=False
        except (ImportError,FileNotFoundError,RuntimeError,ValueError) as error:
            profile['notes'].append('Local CLIP unavailable: '+type(error).__name__+'; heuristic fallback only.')
    return profile
