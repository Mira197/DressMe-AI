"""Synthetic regression coverage for the explicitly derived protocol."""
from types import SimpleNamespace
import pytest
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_protocol import derive_disjoint_protocol,require_derived_training_ready

def fixture():
    ids={'train':['a','b'],'valid':['c'],'test':['d']}
    bundle=SimpleNamespace(lookup=lambda split:{i:i for i in ids[split]})
    images={s:{i:{'sha256':i,'pixel_sha256':i} for i in v} for s,v in ids.items()}
    def q(i):return {'context_ids':[i],'option_ids':[],'row_zero_based':0}
    rows={s:[q(v[0])] for s,v in ids.items()}
    return bundle,images,rows

def test_derived_pixels_exclude_other_identifier():
    bundle,images,rows=fixture();images['train']['a']['pixel_sha256']='d'
    selected,excluded=derive_disjoint_protocol(bundle,images,rows)
    assert not selected['train'] and excluded[0]['reason']=='higher_priority_raw_image_overlap'

def test_all_options_are_checked():
    bundle,images,rows=fixture();rows['train'][0]['option_ids']=['d'];images['train']['d']=images['test']['d']
    selected,excluded=derive_disjoint_protocol(bundle,images,rows)
    assert not selected['train']

def test_independent_derived_gate_and_source_immutability():
    bundle,images,rows=fixture()
    selected,excluded=derive_disjoint_protocol(bundle,images,rows)
    require_derived_training_ready(selected,images,rights_evidence='public license and access terms',source_revision='pinned',image_issues=[])
    assert rows['train'][0]['context_ids']==['a'] and not excluded
    with pytest.raises(ValueError):require_derived_training_ready(selected,images,rights_evidence=None,source_revision='pinned',image_issues=[])

def test_gate_rejects_leakage_and_missing_pixels():
    bundle,images,rows=fixture();images['valid']['c']['pixel_sha256']='d'
    with pytest.raises(ValueError,match='leakage'):require_derived_training_ready(rows,images,rights_evidence='terms',source_revision='pinned',image_issues=[])
    images['valid']['c'].pop('pixel_sha256')
    with pytest.raises(ValueError,match='Pixel'):require_derived_training_ready(rows,images,rights_evidence='terms',source_revision='pinned',image_issues=[])
