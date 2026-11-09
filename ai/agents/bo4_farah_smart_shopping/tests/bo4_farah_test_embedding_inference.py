"""Real checkpoint, synthetic feature contracts; offline, no training."""
import json
import pytest
import torch
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_trained_compatibility import TrainedCompatibilityEngine
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_compatibility_ranker import category_index


@pytest.fixture
def engine():
    root=BO4_ROOT/'models/bo4_farah_compatibility_model_v1'
    if not all((root/name).is_file() for name in ('bo4_farah_ranker.safetensors','bo4_farah_ranker_metadata.json')):
        pytest.skip('Actual models/ artifacts missing')
    metadata=json.loads((root/'bo4_farah_ranker_metadata.json').read_text())
    value=TrainedCompatibilityEngine(root,None,encoder_revision=metadata['encoder_revision'],
                                     preprocessing_sha256=metadata['preprocessing_sha256'])
    value._load()
    return value


def inputs():
    generator=torch.Generator().manual_seed(42)
    return [torch.nn.functional.normalize(torch.randn(n,512,generator=generator),dim=1) for n in (4,3)]


def test_actual_checkpoint_matches_notebook_forward(engine):
    options,context=inputs()
    result=engine.rank_embeddings(options,context,['shoes']*4,['tops','bottoms','outerwear'])
    with torch.inference_mode():
        expected=[engine.model(option[None],context[None],torch.tensor([5]),
                  torch.tensor([[1,2,4]]),torch.ones(1,3,dtype=torch.bool)).item() for option in options]
    assert result['scores']==pytest.approx(expected,abs=1e-5)
    assert result==engine.rank_embeddings(options,context,['footwear']*4,['tops','bottoms','outerwear'])
    assert [r['score'] for r in result['ranking']]==sorted(result['scores'],reverse=True)
    assert result['output_semantics']=='raw_ranking_logit_not_probability'
    assert engine.metadata['architecture']=={'dimension':512,'hidden':64,'type_dimension':16}
    assert category_index('all-body')==3 and category_index('hats')==7


@pytest.mark.parametrize('kind',['dimension','empty','nan','zero','nonunit','category_count','category_typo'])
def test_invalid_features_rejected(engine,kind):
    options,context=inputs();categories=['tops']*4
    if kind=='dimension':options=options[:,:511]
    if kind=='empty':context=context[:0]
    if kind=='nan':options[0,0]=float('nan')
    if kind=='zero':options[0]=0
    if kind=='nonunit':options*=2
    if kind=='category_count':categories=['tops']
    if kind=='category_typo':categories[0]='invented'
    with pytest.raises(ValueError):engine.rank_embeddings(options,context,categories,['tops']*len(context))


def test_ties_and_context_order(engine):
    options,context=inputs();options[:]=options[0].clone()
    result=engine.rank_embeddings(options,context,[None]*4,['tops','bottoms','footwear'])
    assert [row['rank'] for row in result['ranking']]==[1,1,1,1]
    reversed_result=engine.rank_embeddings(options,context.flip(0),[None]*4,['footwear','bottoms','tops'])
    assert reversed_result['scores']==pytest.approx(result['scores'],abs=1e-5)
