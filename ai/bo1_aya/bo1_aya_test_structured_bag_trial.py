"""Checks on the one real saved experiment, not a new reconstruction sweep."""
import json
from hashlib import sha256
from pathlib import Path
import numpy as np
from PIL import Image
from ai.bo1_aya.bo1_aya_structured_bag_trial import ROOT,SOURCE
from ai.bo1_aya.bo1_aya_hybrid_comparison_render import geometries
from ai.bo1_aya.bo1_aya_rear_surface_experiment import visibility
import trimesh

RUN=ROOT/'outputs/bo1_aya_structured_bag_344a8e52a5a8'


def test_original_uv_textures_and_connectivity_are_preserved():
    stats=json.loads((RUN/'bo1_aya_results.json').read_text())
    assert sha256(SOURCE.read_bytes()).hexdigest()==stats['source_sha256']
    before=sorted(geometries(RUN/'bo1_aya_before.glb'),key=lambda m:len(m.faces))
    after=sorted(geometries(RUN/'bo1_aya_after_REVIEW_ONLY.glb'),key=lambda m:len(m.faces))
    assert len(before)==len(after)
    assert len({len(m.faces) for m in before})==len(before), 'Ambiguous part correspondence'
    for a,b in zip(before,after):
        np.testing.assert_array_equal(a.faces,b.faces)
        np.testing.assert_array_equal(a.visual.uv,b.visual.uv)
        np.testing.assert_array_equal(np.asarray(a.visual.material.baseColorTexture),np.asarray(b.visual.material.baseColorTexture))


def test_saved_geometry_independently_preserves_handle_and_lateral_coordinates():
    before=sorted(geometries(RUN/'bo1_aya_before.glb'),key=lambda m:len(m.faces))
    after=sorted(geometries(RUN/'bo1_aya_after_REVIEW_ONLY.glb'),key=lambda m:len(m.faces))
    mesh=trimesh.util.concatenate(before)
    _,_,projection,_=visibility(mesh,[-1,0,0],384)
    old=np.concatenate([m.vertices for m in before])
    new=np.concatenate([m.vertices for m in after])
    stats=json.loads((RUN/'bo1_aya_results.json').read_text())
    handle=projection[:,1]<=stats['panel_rows'][0]
    np.testing.assert_array_equal(old[handle],new[handle])
    np.testing.assert_array_equal(old[:,1:],new[:,1:])
    assert np.any(old[:,0]!=new[:,0]), 'Check must exercise a genuinely changed copy'


def test_front_and_all_eight_projected_contours_remain_identical():
    for kind in ['geometry','shaded']:
        a=np.asarray(Image.open(RUN/f'bo1_aya_before_{kind}_000.png'))
        b=np.asarray(Image.open(RUN/f'bo1_aya_after_{kind}_000.png'))
        np.testing.assert_array_equal(a,b)
    for angle in range(0,360,45):
        a=np.asarray(Image.open(RUN/f'bo1_aya_before_geometry_{angle:03d}.png'))
        b=np.asarray(Image.open(RUN/f'bo1_aya_after_geometry_{angle:03d}.png'))
        np.testing.assert_array_equal(np.any(a!=a[0,0],axis=2),np.any(b!=b[0,0],axis=2))


def test_rejected_candidate_cannot_be_interpreted_as_validated():
    stats=json.loads((RUN/'bo1_aya_results.json').read_text())
    assert stats['decision']=='REJECTED' and stats['deployed'] is False
    assert stats['one_candidate_only'] and stats['no_further_variants']
    assert stats['flipped_triangles']==0
    assert stats['handle_and_upper_boundary_max_displacement']==0
    assert stats['protected_max_displacement']==0
    assert 'insufficient_visual_improvement' in stats['rejection_reasons']
    assert 'self_intersections_not_certified' in stats['rejection_reasons']
