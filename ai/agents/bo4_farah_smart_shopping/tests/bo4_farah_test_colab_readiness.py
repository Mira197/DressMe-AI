"""Synthetic protocol/ranker tests and notebook syntax checks, never local training."""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import torch
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_compatibility_sample import resolve_questions
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_loader import PolyvoreOutfit,PolyvoreFITB,PolyvoreCompatibility
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_protocol import audit_protocol,require_training_ready
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import TypeAwareRanker,ranking_metrics,export_ranker
from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_trained_compatibility import TrainedCompatibilityEngine
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility import CompatibilityInput
from ai.agents.bo4_farah_smart_shopping.bo4_farah_schemas import ShoppingProduct,WardrobeItem
from ai.agents.bo4_farah_smart_shopping.tests.bo4_farah_test_api import api,upload


def sources():
    outfits=[{'set_id':str(n),'items':[{'item_id':str(n)+'a','index':1},{'item_id':str(n)+'b','index':2}]} for n in range(1,5)]
    fitb=[{'question':['1_1'],'answers':['1_2','2_2','3_2','4_2'],'blank_position':2}]
    return outfits,fitb


@pytest.mark.parametrize('split,prefix',[('train','train'),('valid','validation'),('test','test')])
def test_split_aware_question_names(split,prefix):
    outfits,fitb=sources();resolved,_=resolve_questions(outfits,fitb,split=split)
    assert resolved[0]['question_id']==prefix+'_fitb_row_0'
    legacy,_=resolve_questions(outfits,fitb)
    assert legacy[0]['question_id']=='validation_fitb_row_0'


def test_quarantine_records_without_repair():
    outfits,fitb=sources();fitb[0]['answers'][1]='1_2';original=json.dumps(fitb)
    rejected=[];accepted,counts=resolve_questions(outfits,fitb,split='test',rejection_records=rejected)
    assert not accepted and counts['ambiguous_source_answer']==1
    assert rejected==[{'kind':'fitb','split':'test','row_zero_based':0,'reason':'ambiguous_source_answer'}]
    assert json.dumps(fitb)==original


def bundle():
    outfits,fitb=sources()
    class SyntheticBundle:
        outfits={s:tuple(PolyvoreOutfit.model_validate(o) for o in outfits) for s in ('train','valid','test')}
        fitb={s:tuple(PolyvoreFITB.model_validate(o) for o in fitb) for s in ('train','valid','test')}
        compatibility={s:() for s in ('train','valid','test')}
        def lookup(self,split):return {r.set_id+'_'+str(m.index):m.item_id for r in self.outfits[split] for m in r.items}
    return SyntheticBundle()


def test_order_invariant_label_conflict_and_disjoint_gate():
    b=bundle();b.compatibility={**b.compatibility,'test':(
        PolyvoreCompatibility(source_label=1,tokens=('1_1','1_2'),source_line=1),
        PolyvoreCompatibility(source_label=0,tokens=('1_2','1_1'),source_line=2))}
    report,clean,quarantine=audit_protocol(b)
    conflicts=[r for r in quarantine if r['reason']=='conflicting_labels_same_item_multiset']
    assert {r['line_one_based'] for r in conflicts}=={1,2}
    assert not report['strict_product_disjoint']
    with pytest.raises(ValueError,match='NO-GO'):require_training_ready(report,rights_evidence='synthetic only',source_revision='synthetic revision')
    assert b.compatibility['test'][1].source_label==0


def test_identical_image_options_quarantined():
    b=bundle();ids=list(b.lookup('valid').values())
    images={'valid':{i:{'sha256':i} for i in ids}}
    images['valid']['1b']['sha256']=images['valid']['2b']['sha256']
    report,clean,quarantine=audit_protocol(b,images)
    assert not clean['valid']
    assert any(r['reason']=='candidate_or_context_image_duplicate' for r in quarantine)


def test_tied_candidate_metrics_never_use_source_position():
    result,rows=ranking_metrics([[1,1,1,1],[0,1,0,0]],[0,1],['tops','tops'])
    assert result['n']==2 and result['top1_accuracy']==0.5
    assert result['ties']==1 and rows[0]['rank']==2.5
    with pytest.raises(ValueError):ranking_metrics([[float('nan')]*4],[0])


def test_ranker_context_order_invariance_and_invalid_input():
    torch.manual_seed(1);model=TypeAwareRanker().eval()
    a=torch.randn(2,512);ctx=torch.randn(2,3,512);ct=torch.tensor([1,2]);types=torch.tensor([[1,2,3],[3,2,1]]);mask=torch.ones(2,3,dtype=torch.bool)
    with torch.inference_mode():
        score=model(a,ctx,ct,types,mask);other=model(a,ctx.flip(1),ct,types.flip(1),mask)
    assert torch.allclose(score,other,atol=1e-6)
    with pytest.raises(ValueError):model(a,ctx,ct,types,torch.zeros_like(mask))
    with pytest.raises(ValueError):model(torch.randn(2,4),ctx,ct,types,mask)


def artifact_metadata():
    return {'protocol':'bo4_polyvore_v1','strict_product_disjoint':True,'independent_test_count':1,
            'rights_evidence':'EXPLICIT SYNTHETIC TEST ONLY','source_revision':'synthetic',
            'encoder_revision':'synthetic_encoder','preprocessing_sha256':'synthetic_processor',
            'metrics':{'n':1,'top1_accuracy':0.0,'mrr':0.25}}


def test_export_requires_actual_evaluation_gate(api):
    _,store=api;destination=store.root.parent/'bo4_farah_synthetic_artifact'
    with pytest.raises(ValueError):export_ranker(TypeAwareRanker(),destination,{})
    assert not destination.exists()


def test_safe_cpu_artifact_adapter_and_missing_model(api):
    client,store=api
    a,b=upload(client,'red'),upload(client,'blue')
    candidate=ShoppingProduct(product_id='synthetic_a',image_path=str(store.resolve(a)[0]),category='outerwear')
    context=CompatibilityInput(candidate=candidate,wardrobe_items=[WardrobeItem(product_id='synthetic_b',image_path=str(store.resolve(b)[0]),category='tops')])
    destination=store.root.parent/'bo4_farah_synthetic_artifact'
    encoder=lambda path:[1.0]+[0.0]*511
    engine=TrainedCompatibilityEngine(destination,encoder,encoder_revision='synthetic_encoder',preprocessing_sha256='synthetic_processor')
    assert engine.evaluate(context).status=='unavailable'
    export_ranker(TypeAwareRanker(),destination,artifact_metadata())
    result=engine.evaluate(context)
    assert result.status=='evaluated' and 0<=result.score<=1
    reference=CompatibilityInput(candidate=candidate,metadata={'context_role':'dataset_reference_outfit_not_user_possessions','reference_items':[i.model_dump(mode='json') for i in context.wardrobe_items]})
    assert engine.evaluate(reference).score==result.score
    wrong=TrainedCompatibilityEngine(destination,encoder,encoder_revision='wrong',preprocessing_sha256='synthetic_processor')
    assert wrong.evaluate(context).score is None
    changed=TrainedCompatibilityEngine(destination,lambda path:[1.0]*512,encoder_revision='synthetic_encoder',preprocessing_sha256='synthetic_processor')
    assert changed.evaluate(context).status=='unavailable'
    weights=destination/'bo4_farah_ranker.safetensors';weights.write_bytes(b'EXPLICIT SYNTHETIC CORRUPTION')
    corrupt=TrainedCompatibilityEngine(destination,encoder,encoder_revision='synthetic_encoder',preprocessing_sha256='synthetic_processor')
    assert corrupt.evaluate(context).score is None


def test_notebook_is_syntactically_executable_and_unexecuted():
    nb=json.loads((BO4_ROOT/'bo4_farah_colab_compatibility.ipynb').read_text(encoding='utf-8'))
    assert nb['nbformat']==4
    for cell in nb['cells']:
        if cell['cell_type']=='code':
            assert cell['execution_count'] is None and not cell['outputs']
            ast.parse(''.join(cell['source']))
    code='\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code')
    assert 'RUN_TRAINING=False' in code and 'require_derived_training_ready' in code
    assert 'derive_disjoint_protocol(bundle,images,official_questions)' in code
    assert 'Cloud dataset differs from the completed local audit' in code
    assert 'local_files_only=True' in code and 'pip install' not in code
    assert "test_marker.open('x')" in code
    first_code=next(''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code')
    assert "os.environ['CUBLAS_WORKSPACE_CONFIG']=':4096:8'" in first_code
    assert "SOURCE_REVISION='22cc0c748c293a598e1df561a76abe96273cb76a'" in first_code


def test_notebook_feature_and_ranking_cells_execute_without_target_leakage():
    import torch.nn.functional as F
    nb=json.loads((BO4_ROOT/'bo4_farah_colab_compatibility.ipynb').read_text(encoding='utf-8'))
    cell=next(''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code' and ''.join(c['source']).startswith('def tensors'))
    metadata={i:SimpleNamespace(semantic_category='tops') for i in 'abcdef'}
    scope={'torch':torch,'F':F,'device':torch.device('cpu'),'bundle':SimpleNamespace(metadata=metadata),
           'category_index':lambda value:1,'ranking_metrics':ranking_metrics}
    exec(compile(cell,'bo4_farah_notebook_features','exec'),scope)
    e1=torch.zeros(512);e1[0]=1;e2=torch.zeros(512);e2[1]=1
    features={'a':e1,'b':e1,'c':e1,'d':e2,'e':-e1,'f':-e2}
    rows=[{'context_ids':['a','b'],'option_ids':['c','d','e','f']}]
    scores=scope['baseline_scores'](rows,features)
    assert scores==[[1.0,0.0,-1.0,0.0]]
    assert scope['logits_for'](TypeAwareRanker(),rows,features).shape==(1,4)
    # Only evaluation receives the synthetic ground truth; feature code did not.
    report,_=scope['metrics']([{**rows[0],'target_index':0}],scores)
    assert report['n']==1 and report['top1_accuracy']==1.0
