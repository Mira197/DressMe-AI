"""Exploratory FITB ranking by cosine to mean unit visible-item embeddings.

Equal contribution per visible item, no fitted weights or thresholds. This measures
visual similarity to an aggregate, not learned outfit compatibility or probability.
Category/style dominance and cancellation can bias the context. Five visualization
cases cannot support generalizable performance claims. Validation is never training.
"""
from collections.abc import Callable, Sequence
import json
import math
from pathlib import Path

from ..data.bo4_farah_polyvore_parquet_inspector import _local, _hash
from .bo4_farah_redundancy import validate_embedding, cosine_similarity


def rank_sample(index_path: Path, encoder: Callable[[str], Sequence[float]], *, dimension: int = 512,
                question_id: str | None = None) -> dict:
    """Inject an encoder; verify images, cache vectors, preserve source answer."""
    index_path = _local(index_path)
    before = _hash(index_path)
    with index_path.open(encoding='utf-8') as stream:
        index = json.load(stream)
    cache, hashes, results = {}, {}, []
    def embedding(identifier, records):
        record = records[identifier]
        relative = Path(record['relative_path'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Image path must be sample relative')
        path = _local(index_path.parent / relative)
        if not path.is_relative_to(index_path.parent):
            raise ValueError('Image outside sample')
        digest = _hash(path)
        if digest != record['sha256']:
            raise ValueError('Image hash mismatch')
        if path not in cache:
            vector = validate_embedding(encoder(str(path)), expected_dimension=dimension)
            scale = max(abs(v) for v in vector)
            scaled = [v/scale for v in vector]
            norm = math.hypot(*scaled)
            cache[path] = tuple(v/norm for v in scaled)
            hashes[path] = digest
        return cache[path]
    cases = index['questions'] if question_id is None else [c for c in index['questions'] if c['question_id']==question_id]
    if not cases:
        raise ValueError('Unknown FITB question')
    for case in cases:
        options = case['options']
        if len(options) != 4 or {o['letter'] for o in options} != set('ABCD'):
            raise ValueError('Expected four labeled options')
        target = case['source_answer']
        if sum(o['item_id'] == target['item_id'] for o in options) != 1 or not any(
            o['letter'] == target['letter'] and o['item_id'] == target['item_id'] for o in options):
            raise ValueError('Source answer is inconsistent or ambiguous')
        visible = [m for m in case['members'] if m['position'] != case['blank_position']]
        if not visible:
            raise ValueError('Empty visible context')
        vectors = [embedding(m['item_id'], case['images']) for m in visible]
        context = validate_embedding(tuple(math.fsum(v[j] for v in vectors)/len(vectors)
                                           for j in range(dimension)), expected_dimension=dimension)
        scores = [{'letter': o['letter'], 'cosine_similarity': cosine_similarity(
            context, embedding(o['item_id'], case['images']))} for o in options]
        scores.sort(key=lambda row: (-row['cosine_similarity'], row['letter']))
        for rank, row in enumerate(scores, 1):
            row['rank'] = rank
        results.append({'question_id': case['question_id'], 'visible_items': len(visible),
                        'ranking': scores, 'source_answer': target['letter'],
                        'source_answer_rank': next(r['rank'] for r in scores if r['letter'] == target['letter'])})
    if _hash(index_path) != before or any(_hash(p) != digest for p, digest in hashes.items()):
        raise ValueError('Source changed during inference')
    return {'method': 'cosine_to_mean_of_unit_visible_embeddings', 'dimension': dimension,
            'tie_break': 'option_letter_ascending', 'sample_index_sha256': before,
            'interpretation': 'visual_similarity_not_compatibility_probability',
            'limitations': ['visualization_sample_not_generalizable', 'aggregation_category_style_bias',
                            'no_training_or_calibration_on_validation'],
            'encoded_distinct_images': len(cache), 'questions': results, 'sources_unchanged': True}
