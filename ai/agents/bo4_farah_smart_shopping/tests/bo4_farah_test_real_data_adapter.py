"""Synthetic unit fixtures plus read-only integration on authorized local cases."""
import io
import json
import shutil
import socket
import uuid
from datetime import datetime, timezone

import pytest
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image
from pydantic import ValidationError

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_parquet_inspector import _hash
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_compatibility_sample import build_sample
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_real_data_adapter import prepare_real_demo
from ai.agents.bo4_farah_smart_shopping.bo4_farah_agent import BO4FarahAgent
from ai.agents.bo4_farah_smart_shopping.bo4_farah_run_real_data import LocalToolDriver
from ai.agents.bo4_farah_smart_shopping.bo4_farah_product_provider import MerchantProduct


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setenv('LANGSMITH_TRACING', 'false')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'false')
    def blocked(*a, **k):
        raise AssertionError('Network forbidden')
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)


@pytest.fixture
def synthetic_sample():
    root = BO4_ROOT/('bo4_farah_test_real_adapter_'+uuid.uuid4().hex)
    root.mkdir()
    try:
        outfits = [{'set_id': 'synthetic-context', 'items': [{'index': 1,'item_id':'synthetic-visible'},
                                                          {'index':2,'item_id':'synthetic-target'}]},
                   {'set_id':'synthetic-options','items':[{'index':i,'item_id':f'synthetic-option-{i}'} for i in range(1,4)]}]
        questions = [{'question':['synthetic-context_1'], 'blank_position':2,
                      'answers':['synthetic-options_1','synthetic-context_2','synthetic-options_2','synthetic-options_3']}]
        for name, raw in [('valid',outfits),('fill_in_blank_valid',questions)]:
            (root/f'bo4_farah_{name}.json').write_text(json.dumps(raw),encoding='utf-8')
        stream = io.BytesIO()
        Image.new('RGB',(4,4),'green').save(stream,format='PNG')
        identifiers = [m['item_id'] for o in outfits for m in o['items']]
        pq.write_table(pa.Table.from_pylist([{'item_id':i,'image':{'bytes':stream.getvalue(),'path':None}} for i in identifiers]),
                       root/'bo4_farah_validation.parquet')
        metadata = {i:{'category_id':'1','semantic_category':'tops','title':'synthetic',
                       'description':'synthetic','url_name':'synthetic','catgeories':[],'related':[]} for i in identifiers}
        meta = root/'bo4_farah_polyvore_item_metadata.json'
        meta.write_text(json.dumps(metadata),encoding='utf-8')
        output = root/'bo4_farah_sample'
        build_sample(root, output)
        yield root, output/'bo4_farah_compatibility_sample_index.json', meta
    finally:
        shutil.rmtree(root)


def prepare(fixture, **kwargs):
    _, index, meta = fixture
    return prepare_real_demo(index_path=index, metadata_path=meta, **kwargs)


def test_reference_contract_and_unknown_prices(synthetic_sample):
    demo = prepare(synthetic_sample)
    assert demo.request.wardrobe_items is None
    assert demo.request.product.price is None and demo.request.product.currency is None
    assert demo.request.product.color is None and demo.request.product.style is None
    assert demo.reference_context.visible_items[0].item.product_id == 'synthetic-visible'
    assert demo.request.product.product_id == 'synthetic-option-1'
    assert demo.offline_source_answer['item_id'] == 'synthetic-target'
    assert 'offline_source_answer' not in demo.model_dump()
    assert 'synthetic-target' not in json.dumps(demo.reference_context.model_dump(mode='json'))
    assert demo.used_image_count == 2 and demo.verified_case_image_count == 5


def test_determinism_and_explicit_money(synthetic_sample):
    a, b = prepare(synthetic_sample), prepare(synthetic_sample)
    assert a.model_dump() == b.model_dump()
    demo = prepare(synthetic_sample, candidate_option='C', price='180', budget='120')
    result = BO4FarahAgent(model=LocalToolDriver(),reference_context=demo.reference_context).run(demo.request)
    assert result['decision']['recommendation'] == 'skip'
    assert demo.request.product.currency == 'TND'
    assert demo.monetary_provenance == 'user_entered_scenario_amounts_not_polyvore_prices'
    with pytest.raises(ValidationError):
        prepare(synthetic_sample, price=180.0)


def test_images_and_source_hashes_preserved(synthetic_sample):
    root, _, _ = synthetic_sample
    before = {p:_hash(p) for p in root.rglob('*') if p.is_file()}
    demo = prepare(synthetic_sample)
    assert all(_hash(p) == digest for p,digest in before.items())
    for member in demo.reference_context.visible_items:
        path = __import__('pathlib').Path(member.item.image_path)
        assert path.is_relative_to(BO4_ROOT)
        with Image.open(path) as image:
            image.verify()


def test_missing_image_rejected(synthetic_sample):
    root, index, _ = synthetic_sample
    raw = json.loads(index.read_text())
    image = next(iter(raw['questions'][0]['images'].values()))['relative_path']
    (index.parent/image).unlink()
    with pytest.raises(FileNotFoundError):
        prepare(synthetic_sample)


def test_tampered_answer_or_parquet_source_rejected(synthetic_sample):
    root, index, _ = synthetic_sample
    raw = json.loads(index.read_text())
    raw['questions'][0]['source_answer']['letter'] = 'D'
    index.write_text(json.dumps(raw))
    with pytest.raises(ValueError,match='historical references'):
        prepare(synthetic_sample)
    (root/'bo4_farah_valid.json').write_text('[]')
    with pytest.raises(ValueError,match='hash mismatch'):
        prepare(synthetic_sample)


def test_missing_metadata_stays_unknown(synthetic_sample):
    _, _, meta = synthetic_sample
    meta.write_text('{}')
    demo = prepare(synthetic_sample)
    assert demo.request.product.category is None
    assert all(m.item.category is None for m in demo.reference_context.visible_items)


def test_llm_projection_excludes_answer_and_files(synthetic_sample):
    class Recording(LocalToolDriver):
        def invoke(self, messages):
            self.messages = messages
            return super().invoke(messages)
    demo = prepare(synthetic_sample)
    driver = Recording()
    result = BO4FarahAgent(model=driver,reference_context=demo.reference_context).run(demo.request)
    sent = str(driver.messages)
    for text in ['synthetic-target','source_answer','offline_source_answer','image_path',str(BO4_ROOT),'.png']:
        assert text not in sent
    assert 'dataset_reference_outfit_not_user_possessions' in sent
    assert result['provided_data']['wardrobe_items'] is None
    observations = {t['tool_name']:t['result'] for t in result['tool_results']}
    assert observations['bo4_farah_compatibility']['status'] == 'not_evaluated'
    assert observations['bo4_farah_compatibility']['score'] is None
    assert observations['bo4_farah_redundancy']['status'] == 'unavailable'
    assert observations['bo4_farah_wardrobe']['items'] is None
    assert result['decision']['recommendation'] == 'insufficient_information'


def test_reference_engine_requires_explicit_support(synthetic_sample):
    class PersonalEngine:
        def evaluate(self, context):
            pytest.fail('Personal wardrobe engine must not evaluate a dataset reference')
    demo = prepare(synthetic_sample)
    result = BO4FarahAgent(model=LocalToolDriver(), reference_context=demo.reference_context,
                          compatibility_engine=PersonalEngine()).run(demo.request)
    value = next(t['result'] for t in result['tool_results'] if t['tool_name']=='bo4_farah_compatibility')
    assert value['status'] == 'not_evaluated' and value['score'] is None


@pytest.mark.parametrize('case_number',range(5))
def test_real_local_cases_read_only(case_number):
    index = BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_compatibility_sample_index.json'
    if not index.is_file():
        pytest.skip('Authorized local real dataset is not present')
    before = _hash(index)
    demo = prepare_real_demo(case_number=case_number)
    assert demo.request.wardrobe_items is None and demo.request.product.price is None
    assert demo.reference_context.split == 'validation'
    assert demo.reference_context.provenance['source_revision'] is None
    assert demo.used_image_count == len({demo.request.product.product_id,
                                       *(m.item.product_id for m in demo.reference_context.visible_items)})
    assert demo.verified_case_image_count >= demo.used_image_count
    assert _hash(index) == before


def test_merchant_contract_has_no_polyvore_price():
    assert MerchantProduct(merchant_source='synthetic-authorized-source',product_id='synthetic').price is None
    with pytest.raises(ValidationError):
        MerchantProduct(merchant_source='synthetic', product_id='synthetic',price='50')
    product = MerchantProduct(merchant_source='synthetic',product_id='synthetic',price='50',currency='TND',
                              official_url='https://example.org/synthetic',verified_at=datetime.now(timezone.utc))
    assert product.currency == 'TND'
