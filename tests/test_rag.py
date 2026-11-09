from types import SimpleNamespace

import pytest

from ai.rag.embeddings import prefixed_text
from ai.rag.ingestion import chunk_cards, load_cards
from ai.rag.retriever import map_search_results


class WordTokenizer:
    def __init__(self):
        self.words = {}
    def encode(self, text, add_special_tokens=False):
        output = []
        for word in text.split():
            self.words.setdefault(word, len(self.words))
            output.append(self.words[word])
        return output
    def decode(self, tokens, skip_special_tokens=True):
        reverse = {value: key for key, value in self.words.items()}
        return ' '.join(reverse[token] for token in tokens)


def card():
    return dict(id='test-source', title='Conseil', text=' '.join(f'mot{i}' for i in range(700)),
                source='Rédaction projet', categories=['packing'])


def test_window_chunk_size_overlap_and_stable_ids():
    tokenizer = WordTokenizer()
    chunks = chunk_cards([card()], tokenizer)
    assert all(chunk['token_count'] <= 250 for chunk in chunks)
    assert chunks[0]['text'].split()[-40:] == chunks[1]['text'].split()[:40]
    assert chunks == chunk_cards([card()], tokenizer)
    assert all(chunk['source_id'] == 'test-source' for chunk in chunks)
    assert all(chunk['source'] == 'Rédaction projet' for chunk in chunks)


def test_paragraphs_do_not_overlap_and_differ_from_windows():
    tokenizer = WordTokenizer()
    example = card()
    example['text'] = ' '.join(f'a{i}' for i in range(280)) + '\n\n' + ' '.join(f'b{i}' for i in range(280))
    paragraphs = chunk_cards([example], tokenizer, 'paragraphs')
    assert all(chunk['token_count'] <= 250 for chunk in paragraphs)
    assert not set(paragraphs[0]['text'].split()) & set(paragraphs[1]['text'].split())
    assert {c['id'] for c in paragraphs}.isdisjoint(c['id'] for c in chunk_cards([example], tokenizer))


def test_e5_prefixes_do_not_reuse_clip_space():
    assert prefixed_text(' conseils ', 'query') == 'query: conseils'
    assert prefixed_text('conseils', 'passage') == 'passage: conseils'
    with pytest.raises(ValueError):
        prefixed_text('image', 'image')
    with pytest.raises(ValueError):
        prefixed_text(' ', 'query')


def test_retrieval_preserves_source_identity_and_provenance():
    hits = map_search_results([SimpleNamespace(id='chunk-id', score=.8,
        payload=dict(source_id='packing-1', title='Valise', text='Conseil original.', source='Équipe', categories=['packing']))])
    assert hits[0]['id'] == 'packing-1'
    assert hits[0]['chunk_id'] == 'chunk-id'
    assert hits[0]['source'] == 'Équipe'
    assert hits[0]['review_status'] == 'human_review_pending'


def test_twenty_corpus_cards_and_eval_references_are_consistent():
    import json
    from pathlib import Path
    cards = load_cards()
    assert len(cards) == 20 and len({c['id'] for c in cards}) == 20
    ids = {c['id'] for c in cards}
    queries = json.loads(Path('data/evaluation/rag_queries.json').read_text(encoding='utf-8'))
    assert len(queries) == 20
    assert all(set(q['relevant_source_ids']) <= ids and q['relevant_source_ids'] for q in queries)
