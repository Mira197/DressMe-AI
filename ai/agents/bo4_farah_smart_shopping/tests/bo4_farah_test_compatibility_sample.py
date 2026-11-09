"""Synthetic-only fixtures; all temporary files remain inside BO4."""
import hashlib
import io
import json
import shutil
import socket
import uuid

import pytest
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image

from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_compatibility_sample import (
    build_sample, resolve_questions,
)
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT


def synthetic():
    outfits = [{'set_id': 'synthetic', 'items': [
        {'index': i, 'item_id': f'synthetic-{i}'} for i in range(1, 6)]}]
    question = {'question': ['synthetic_1'], 'blank_position': 2,
                'answers': ['synthetic_3', 'synthetic_2', 'synthetic_4', 'synthetic_5']}
    # Source context has exactly one visible member.
    outfits.append({'set_id': 'synthetic-context', 'items': outfits[0]['items'][:2]})
    question['question'] = ['synthetic-context_1']
    question['answers'][1] = 'synthetic-context_2'
    return outfits, [question]


@pytest.fixture
def local():
    root = BO4_ROOT / ('bo4_farah_test_compatibility_'+uuid.uuid4().hex)
    root.mkdir()
    outfits, questions = synthetic()
    for name, value in [('valid', outfits), ('fill_in_blank_valid', questions)]:
        (root / f'bo4_farah_{name}.json').write_text(json.dumps(value), encoding='utf-8')
    stream = io.BytesIO()
    Image.new('RGB', (3, 3), 'blue').save(stream, format='PNG')
    pq.write_table(pa.Table.from_pylist([{'item_id': f'synthetic-{i}', 'image': {'bytes': stream.getvalue(), 'path': None}}
                                      for i in range(1, 6)]), root / 'bo4_farah_validation.parquet')
    try:
        yield root
    finally:
        shutil.rmtree(root)


def test_resolution_and_answer():
    cases, rejected = resolve_questions(*synthetic())
    assert not rejected
    assert len(cases[0]['options']) == 4
    assert cases[0]['source_answer'] == {'letter': 'B', 'item_id': 'synthetic-2'}
    assert resolve_questions(*synthetic())[0] == cases


def test_ambiguous_excluded():
    outfits, questions = synthetic()
    outfits[0]['items'][2]['item_id'] = 'synthetic-2'
    cases, rejected = resolve_questions(outfits, questions)
    assert cases == []
    assert rejected['ambiguous_source_answer'] == 1


def test_unresolved_option():
    outfits, questions = synthetic()
    questions[0]['answers'][0] = 'missing_1'
    assert resolve_questions(outfits, questions)[1]['option_unresolved'] == 1


def test_source_context_mismatch():
    outfits, questions = synthetic()
    questions[0]['question'].append('synthetic-context_2')
    assert resolve_questions(outfits, questions)[1]['context_mismatch'] == 1


def test_images_index_determinism_and_sources(local, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Network forbidden')
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    originals = {p: p.read_bytes() for p in local.iterdir()}
    first = build_sample(local, local / 'bo4_farah_first')
    second = build_sample(local, local / 'bo4_farah_second')
    assert first['questions'] == 1 and first['distinct_images'] == 5
    assert len(first['boards']) == 2
    indices = [json.loads((local / folder / 'bo4_farah_compatibility_sample_index.json').read_text())
               for folder in ['bo4_farah_first', 'bo4_farah_second']]
    assert indices[0] == indices[1]
    for identifier, record in indices[0]['questions'][0]['images'].items():
        image = local / 'bo4_farah_first' / record['relative_path']
        assert hashlib.sha256(image.read_bytes()).hexdigest() == record['sha256']
        assert image.resolve().is_relative_to(BO4_ROOT)
    assert all(p.read_bytes() == value for p, value in originals.items())
    assert (local/'bo4_farah_first'/'bo4_farah_question_00_hidden.png').read_bytes() != (
        local/'bo4_farah_first'/'bo4_farah_question_00_solution.png').read_bytes()
    with pytest.raises(ValueError):
        build_sample(local, local/'bo4_farah_first')


def test_missing_image_no_output(local):
    pq.write_table(pa.table({'item_id': ['synthetic-1'], 'image': [{'bytes': b'invalid', 'path': None}]}),
                   local/'bo4_farah_validation.parquet')
    result = build_sample(local, local/'bo4_farah_empty')
    assert result['questions'] == 0
    assert not (local/'bo4_farah_empty').exists()


def test_scope_and_limit(local):
    with pytest.raises(ValueError):
        build_sample(local, BO4_ROOT.parent/'bo4_farah_outside')
    with pytest.raises(ValueError):
        build_sample(local, local/'bo4_farah_output', limit=6)
