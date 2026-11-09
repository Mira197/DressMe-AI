"""Synthetic decision tests: no inference, weights or wardrobe storage."""
from dataclasses import replace
import pytest
from ai.bo1_aya.bo1_aya_experimental_selector import CandidateEvidence, select, family_for, GEOMETRY_DIRECTIONS


def candidate(name='A',quality=1):
    return CandidateEvidence(name,'same-photo',
        {k:quality*d for k,d in GEOMETRY_DIRECTIONS.items()},
        {'photo_mae':1/quality,'detail_correlation':quality})


def test_geometry_does_not_prefer_engine_name():
    assert select([candidate('V5',2),candidate('V11')],'dress')['geometry']['candidate_id']=='V5'


def test_equal_candidates_abstain():
    assert select([candidate('A'),candidate('B')],'bag')['geometry']['status']=='abstain'


def test_region_regression_cannot_be_hidden_by_global_improvement():
    a=candidate('A',2);a=replace(a,geometry={**a.geometry,'top_iou':0})
    assert select([a,candidate('B')],'dress')['geometry']['status']=='abstain'


@pytest.mark.parametrize('value',[None,float('nan'),float('inf')])
def test_unknown_evidence_is_not_zero(value):
    a=candidate();a=replace(a,appearance={**a.appearance,'photo_mae':value})
    assert select([a],'bag')['appearance']['status']=='abstain'


def test_raw_appearance_never_authorizes_final_selection():
    r=select([candidate('A',2),candidate('B')],'bag')
    assert r['final']['status']=='abstain'
    assert not r['final']['production_write_allowed']


def test_conflicting_appearance_and_geometry_abstain():
    a=replace(candidate('A',2),appearance=candidate('B').appearance)
    b=replace(candidate('B'),appearance=candidate('A',2).appearance)
    assert 'geometry_appearance_disagree' in select([a,b],'bag')['final']['reasons']


def test_measurement_sensitivity_revokes_recommendation():
    r=select([candidate('A',2),candidate('B')],'bag',{'perturbed':[candidate('A'),candidate('B',2)]})
    assert r['geometry']['reason']=='measurement_sensitivity_disagreement'


@pytest.mark.parametrize('bad',[replace(candidate('A'),source_sha256='other'),candidate('B')])
def test_mixed_photos_and_duplicate_ids_rejected(bad):
    with pytest.raises(ValueError):select([candidate('B'),bad],'bag')


def test_surface_smoothness_is_not_quality_score():
    a=replace(candidate('A'),descriptors={'roughness':0,'vertices':1000000})
    assert select([a,candidate('B')],'bag')['geometry']['status']=='abstain'


def test_invalid_candidate_excluded():
    r=select([candidate('A'),replace(candidate('B',2),technically_valid=False)],'bag')
    assert r['technical_exclusions']==['B']
    assert r['geometry']['candidate_id']=='A'


@pytest.mark.parametrize('category',['shoe','perfume','glasses','earrings'])
def test_extension_family_does_not_hardcode_model(category):
    assert family_for(category)!='unclassified'
    assert select([candidate('arbitrary',2),candidate('another')],category)['geometry']['candidate_id']=='arbitrary'


def test_fully_evidenced_recommendation_still_requires_review():
    a=replace(candidate(),appearance_scope='composed_uv_evaluated',uv_degenerate_faces=0,
        constructed_repetition=False,multi_view_quality_reviewed=True)
    r=select([a],'bag')['final']
    assert r['status']=='recommend_for_review' and r['human_review_required']
    assert not r['production_write_allowed']


def test_empty_candidates_abstain():
    assert select([],'unknown')['final']['status']=='abstain'


def test_photometry_uses_common_linear_colors_without_writing_mesh(tmp_path,monkeypatch):
    import numpy as np
    import trimesh
    from PIL import Image
    from ai.bo1_aya import bo1_aya_run_experimental_selector as runner
    image=tmp_path/'photo.png';Image.new('RGBA',(16,16),'white').save(image)
    mesh=trimesh.Trimesh(vertices=[[0,0,0],[0,1,0],[0,0,1]],faces=[[0,1,2]],process=False)
    mesh.visual.vertex_colors=np.full((3,4),255,dtype=np.uint8)
    original=mesh.vertices.copy()
    monkeypatch.setattr(runner,'geometries',lambda path:[mesh])
    monkeypatch.setattr(runner,'photographic_faces',lambda *a,**kw:(np.array([True]),np.zeros((3,2))))
    monkeypatch.setattr(runner,'raster_samples',lambda *a:(np.array([5]),np.array([5]),np.array([[1.,0,0]])))
    result,coverage,interior=runner.appearance_proxies({'A':'unused','B':'unused'},image)
    assert coverage==1 and interior==0
    assert result['A']['photo_mae']==0 and result['A']['detail_correlation'] is None
    np.testing.assert_array_equal(mesh.vertices,original)


def test_known_uv_issue_blocks_composed_recommendation():
    a=replace(candidate(),appearance_scope='composed_uv_evaluated',uv_degenerate_faces=1,
        constructed_repetition=False,multi_view_quality_reviewed=True)
    assert 'selected_composition_has_uv_or_constructed_repeat_issue' in select([a],'bag')['final']['reasons']
