"""Synthetic injected encoders only; never load CLIP in unit tests."""
import builtins
import hashlib
import json
import shutil
import socket
import uuid

import pytest

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
from ai.agents.bo4_farah_smart_shopping.scoring.bo4_farah_clip_fitb_baseline import rank_sample


@pytest.fixture
def sample():
    root = BO4_ROOT / ('bo4_farah_test_clip_'+uuid.uuid4().hex)
    root.mkdir()
    records = {}
    for name in ['visible', 'a', 'b', 'c', 'd']:
        path = root / ('bo4_farah_'+name+'.bin')
        path.write_bytes(b'synthetic fixture '+name.encode())
        records[name] = {'relative_path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    case = {'question_id': 'synthetic', 'members': [{'item_id': 'visible', 'position': 1},
                                                  {'item_id': 'a', 'position': 2}],
            'blank_position': 2, 'options': [{'letter': n.upper(), 'item_id': n} for n in 'abcd'],
            'source_answer': {'letter': 'A', 'item_id': 'a'}, 'images': records}
    index = root / 'bo4_farah_index.json'
    index.write_text(json.dumps({'questions': [case, case]}), encoding='utf-8')
    try:
        yield index
    finally:
        shutil.rmtree(root)


def synthetic_encoder(path):
    name = path.rsplit('bo4_farah_', 1)[1].split('.')[0]
    return {'visible': [2., 0.], 'a': [1., 0.], 'b': [0., 1.],
            'c': [-1., 0.], 'd': [0., 1.]}[name]


def test_ranking_negative_ties_cache_no_model_no_network(sample, monkeypatch):
    original = builtins.__import__
    def guarded(name, *args, **kwargs):
        if name.startswith(('torch', 'transformers', 'ai.vision', 'qdrant_client')):
            raise AssertionError('Model import forbidden')
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', guarded)
    monkeypatch.setattr(socket, 'create_connection', lambda *a, **k: pytest.fail('Network forbidden'))
    calls = []
    def encoder(path):
        calls.append(path)
        return synthetic_encoder(path)
    before = {p: p.read_bytes() for p in sample.parent.iterdir()}
    result = rank_sample(sample, encoder, dimension=2)
    ranking = result['questions'][0]['ranking']
    assert [r['letter'] for r in ranking] == ['A', 'B', 'D', 'C']
    assert [r['cosine_similarity'] for r in ranking] == [1., 0., 0., -1.]
    assert result['questions'][0]['source_answer_rank'] == 1
    assert len(calls) == 5
    assert all(p.read_bytes() == value for p, value in before.items())


def test_dimension_and_zero_vectors(sample):
    with pytest.raises(ValueError):
        rank_sample(sample, synthetic_encoder)
    with pytest.raises(ValueError):
        rank_sample(sample, lambda _: [0., 0.], dimension=2)


def test_hash_and_path_protection(sample):
    raw = json.loads(sample.read_text())
    raw['questions'][0]['images']['visible']['relative_path'] = '../bo4_farah_outside.bin'
    sample.write_text(json.dumps(raw), encoding='utf-8')
    with pytest.raises(ValueError):
        rank_sample(sample, synthetic_encoder, dimension=2)


def test_source_answer_checked(sample):
    raw = json.loads(sample.read_text())
    raw['questions'][0]['source_answer']['letter'] = 'B'
    sample.write_text(json.dumps(raw), encoding='utf-8')
    with pytest.raises(ValueError):
        rank_sample(sample, synthetic_encoder, dimension=2)


def test_changed_image_rejected(sample):
    (sample.parent/'bo4_farah_visible.bin').write_bytes(b'changed synthetic')
    with pytest.raises(ValueError, match='hash mismatch'):
        rank_sample(sample, synthetic_encoder, dimension=2)
