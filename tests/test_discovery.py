import io
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from qdrant_client import QdrantClient

from ai.vision.fashion_encoder import FashionEncoder, normalized
from backend.app.api import discovery as api
from backend.app.bo5_main import app
from backend.app.services import discovery as service


class FakeEncoder:
    def images(self, images):
        vectors = []
        for image in images:
            vector = np.zeros(512, dtype=np.float32)
            vector[0 if image.getpixel((0, 0))[0] > 100 else 1] = 1
            vectors.append(vector)
        return np.stack(vectors)

    def query(self, text, image, image_weight):
        if not text.strip() and image is None:
            raise ValueError('Add a description or an image.')
        self.last = (text, image, image_weight)
        vector = np.zeros(512, dtype=np.float32)
        vector[0 if text == 'red' else 1] = 1
        return vector


@pytest.fixture
def context(tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'IMAGE_DIR', tmp_path)
    encoder = FakeEncoder()
    store = service.DiscoveryStore(client=QdrantClient(':memory:'), encoder=encoder)
    monkeypatch.setattr(api, 'get_store', lambda: store)
    with TestClient(app) as client:
        yield client, store, encoder
    store.client.close()


def jpeg(color='red'):
    raw = io.BytesIO()
    Image.new('RGB', (20, 20), color).save(raw, format='JPEG')
    return raw.getvalue()


def test_search_cosine_filter_and_idempotence(context):
    client, store, _ = context
    identity = str(uuid4())
    red = {'id': identity, 'title': 'Red shirt', 'category': 'Tops', 'color': 'red', 'source': 'test'}
    blue = {'title': 'Blue trousers', 'category': 'Bottoms', 'color': 'blue', 'source': 'test'}
    store.add([red, blue], [Image.new('RGB', (20, 20), 'red'), Image.new('RGB', (20, 20), 'blue')])
    store.add([red], [Image.new('RGB', (20, 20), 'red')])
    assert store.status()['count'] == 2
    response = client.post('/api/discovery/search', data={'text': 'red', 'limit': 1})
    assert response.status_code == 200
    assert response.json()['results'][0]['title'] == 'Red shirt'
    assert response.json()['results'][0]['score'] == pytest.approx(1)
    filtered = client.post('/api/discovery/search', data={'text': 'blue', 'category': 'Bottoms'})
    assert [p['title'] for p in filtered.json()['results']] == ['Blue trousers']
    empty = client.post('/api/discovery/search', data={'text': 'red', 'category': 'Shoes'})
    assert empty.json()['results'] == []


def test_product_and_multimodal_crop(context):
    client, store, encoder = context
    response = client.post('/api/discovery/products', data={'title': 'Test shirt', 'category': 'Tops'},
                           files={'image': ('shirt.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    response = client.post('/api/discovery/search', data={'text': 'red', 'image_weight': .4, 'right': .5},
                           files={'image': ('query.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    assert encoder.last[0] == 'red'
    assert encoder.last[1].size == (10, 20)
    assert encoder.last[2] == .4


def test_all_results_beyond_previous_limits(context):
    client, store, _ = context
    records = [{'title': f'Garment {i}', 'category': 'Tops' if i < 25 else 'Bottoms',
                'source': 'test'} for i in range(30)]
    images = [Image.new('RGB', (20, 20), 'red' if i % 2 else 'blue') for i in range(30)]
    store.add(records, images)
    response = client.post('/api/discovery/search', data={'text': 'garment'})
    assert response.status_code == 200
    results = response.json()['results']
    assert len(results) == 30
    assert len({row['id'] for row in results}) == 30
    assert [row['score'] for row in results] == sorted([row['score'] for row in results], reverse=True)
    filtered = client.post('/api/discovery/search', data={'text': 'garment', 'category': 'Tops'})
    assert len(filtered.json()['results']) == 25
    assert all(row['category'] == 'Tops' for row in filtered.json()['results'])
    limited = client.post('/api/discovery/search', data={'text': 'garment', 'limit': 100})
    assert len(limited.json()['results']) == 30


def test_invalid_input_and_empty_catalogue(context):
    client, store, _ = context
    assert client.post('/api/discovery/search', data={'text': 'red'}).status_code == 400
    assert client.post('/api/discovery/search', data={'text': 'red', 'limit': 0}).status_code == 422
    assert client.post('/api/discovery/search', data={'category': 'Unknown'}).status_code == 422
    assert client.post('/api/discovery/products', data={'title': 'x', 'category': 'Tops'},
                       files={'image': ('x.jpg', b'not an image', 'image/jpeg')}).status_code == 400
    assert client.post('/api/discovery/search', data={'right': 0},
                       files={'image': ('x.jpg', jpeg(), 'image/jpeg')}).status_code == 400
    with pytest.raises(ValueError, match='10 MB'):
        api.decode_image(b'x' * (api.MAX_BYTES + 1))


def test_fusion_in_shared_space():
    encoder = object.__new__(FashionEncoder)
    encoder.images = lambda images: np.array([[1, 0]], dtype=np.float32)
    encoder.text = lambda text: np.array([0, 1], dtype=np.float32)
    assert np.allclose(encoder.query('blue', Image.new('RGB', (1, 1)), .75), normalized([.75, .25]))
    assert np.allclose(encoder.query('blue'), [0, 1])
    with pytest.raises(ValueError):
        encoder.query()


def test_dataset_sample_mapping_and_retry(context, monkeypatch):
    client, store, _ = context
    page = [{'row': {'id': i, 'articleType': 'Shirts', 'subCategory': 'Topwear',
                     'masterCategory': 'Apparel', 'baseColour': 'Red',
                     'productDisplayName': f'Red shirt {i}', 'image': {'src': 'https://example.test/image'}}}
            for i in range(20)]
    def download(url, timeout):
        return io.BytesIO(json.dumps({'rows': page}).encode() if '/rows?' in url else jpeg())
    monkeypatch.setattr(api, 'urlopen', download)
    api.import_ashraq(16)
    assert store.status()['count'] == 16
    assert api.jobs['state'] == 'complete'
    assert api.jobs['imported'] == 16
    api.import_ashraq(16)
    assert store.status()['count'] == 16
    assert store.status()['categories'] == ['Tops']
    def no_image_download(url, timeout):
        assert '/rows?' in url
        return io.BytesIO(json.dumps({'rows': page}).encode())
    monkeypatch.setattr(api, 'urlopen', no_image_download)
    api.import_ashraq(16)
    assert api.jobs['state'] == 'complete'
    assert api.jobs['imported'] == 16


def test_dataset_download_retries_temporary_errors(monkeypatch):
    from urllib.error import HTTPError
    attempts = []
    def download(url, timeout):
        attempts.append(url)
        if len(attempts) < 3:
            raise HTTPError(url, 502, 'Bad Gateway', {}, None)
        return io.BytesIO(b'data')
    monkeypatch.setattr(api, 'urlopen', download)
    monkeypatch.setattr(api.time, 'sleep', lambda seconds: None)
    assert api.dataset_bytes('https://example.test') == b'data'
    assert len(attempts) == 3


def test_disk_store_across_worker_threads_and_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'IMAGE_DIR', tmp_path)
    monkeypatch.setattr(service, 'STORE_DIR', tmp_path / 'vectors')
    store = service.DiscoveryStore(encoder=FakeEncoder())
    with ThreadPoolExecutor(max_workers=1) as worker:
        worker.submit(store.add, [{'title': 'Shirt', 'category': 'Tops', 'source': 'test'}],
                      [Image.new('RGB', (20, 20), 'red')]).result()
        assert worker.submit(store.status).result()['count'] == 1
    store.client.close()
    restored = service.DiscoveryStore(encoder=FakeEncoder())
    assert restored.status()['count'] == 1
    restored.client.close()


def test_type_and_color_constraints_exclude_wrong_products_before_limit(context):
    client, store, _ = context
    records = [
        {'title': 'Black Formal Shoes', 'category': 'Shoes', 'color': 'Black'},
        {'title': 'Black Slippers', 'category': 'Shoes', 'color': 'Black'},
        {'title': 'Black Flip Flops Shoes', 'category': 'Shoes', 'color': 'Black'},
        {'title': 'Black Sandals', 'category': 'Shoes', 'color': 'Black'},
        {'title': 'Blue Sports Shoes', 'category': 'Shoes', 'color': 'Navy Blue'},
        {'title': 'Black Shoe Accessories', 'category': 'Accessories', 'color': 'Black'},
    ]
    for row in records:
        row['source'] = 'test'
    store.add(records, [Image.new('RGB', (20, 20), 'blue')] +
              [Image.new('RGB', (20, 20), 'red')] * 5)
    for text in ['black shoes', 'shoes black', 'chaussures noires', 'noir choes', 'black shose', 'blak shoes']:
        response = client.post('/api/discovery/search', data={'text': text, 'limit': 1})
        assert response.status_code == 200
        assert [row['title'] for row in response.json()['results']] == ['Black Formal Shoes']
    blue = client.post('/api/discovery/search', data={'text': 'blue shoes'})
    assert [row['title'] for row in blue.json()['results']] == ['Blue Sports Shoes']
    slippers = client.post('/api/discovery/search', data={'text': 'black slippers'})
    assert {row['title'] for row in slippers.json()['results']} == {'Black Slippers', 'Black Flip Flops Shoes'}
    absent = client.post('/api/discovery/search', data={'text': 'green shoes'})
    assert absent.json()['results'] == []
    typo = client.post('/api/discovery/search', data={'text': 'slippes black'})
    assert {row['title'] for row in typo.json()['results']} == {'Black Slippers', 'Black Flip Flops Shoes'}
    assert typo.json()['applied_filters'] == {'types': ['slippers'], 'colors': ['black'], 'genders': []}


def test_spelling_does_not_change_valid_types_or_colors():
    from backend.app.services.search_constraints import constraints_for
    assert constraints_for('black shorts') == ({'shorts'}, {'black'})
    assert constraints_for('rose shirt') == ({'shirts'}, {'pink'})
    assert constraints_for('blue shoes') == ({'shoes'}, {'blue'})


@pytest.mark.parametrize('query,category,target,wrong_type', [
    ('chemise blanche', 'Tops', 'White Shirt', 'White T-shirt'),
    ('blue jeans', 'Bottoms', 'Blue Jeans', 'Blue Jeggings'),
    ('robe bleue', 'Dresses', 'Blue Dress', 'Blue Top'),
    ('grey blazer', 'Outerwear', 'Grey Blazer', 'Grey Waistcoat'),
    ('black shoes', 'Shoes', 'Black Formal Shoes', 'Black Sandals'),
    ('portefeuille marron', 'Accessories', 'Brown Wallet', 'Brown Handbag'),
])
def test_strict_search_in_every_category(context, query, category, target, wrong_type):
    from backend.app.services.search_constraints import constraints_for
    client, store, _ = context
    color = next(iter(constraints_for(query)[1])).title()
    records = [
        {'title': target, 'color': color, 'category': category, 'source': 'test'},
        {'title': wrong_type, 'color': color, 'category': category, 'source': 'test'},
        {'title': target, 'color': 'Red', 'category': category, 'source': 'test'},
    ]
    store.add(records, [Image.new('RGB', (20, 20), 'red')] * 3)
    for selected_category in ['', category]:
        response = client.post('/api/discovery/search', data={'text': query, 'category': selected_category})
        assert response.status_code == 200
        assert [row['title'] for row in response.json()['results']] == [target]


@pytest.mark.parametrize('query,article,category,color', [
    ('black hoodie', 'Hooded Sweatshirts', 'Tops', 'Black'),
    ('pink cardigan', 'Cardigans', 'Tops', 'Pink'),
    ('green kurta', 'Kurtas', 'Tops', 'Green'),
    ('grey track pants', 'Track Pants', 'Bottoms', 'Grey'),
    ('black leggings', 'Leggings', 'Bottoms', 'Black'),
    ('blue raincoat', 'Rain Jacket', 'Outerwear', 'Blue'),
    ('silver watch', 'Watches', 'Accessories', 'Silver'),
    ('boucles d’oreilles dorées', 'Earrings', 'Accessories', 'Gold'),
    ('bracelet bronze', 'Bracelet', 'Accessories', 'Bronze'),
    ('sac à dos noir', 'Backpacks', 'Accessories', 'Black'),
    ('blue sneakers', 'Sports Shoes', 'Shoes', 'Blue'),
])
def test_dataset_types_and_french_terms(query, article, category, color):
    from backend.app.services.search_constraints import constraints_for, matches_constraints
    product = {'title': 'A product title without type information', 'article_type': article,
               'category': category, 'color': color}
    assert matches_constraints(product, constraints_for(query))
    product['color'] = 'Red'
    assert not matches_constraints(product, constraints_for(query))


def test_exact_subtypes_avoid_brand_words_and_parent_collisions():
    from backend.app.services.search_constraints import constraints_for, matches_constraints
    sandals = {'title': 'Crocs Dora Boots Pink Sandals', 'article_type': 'Sandals', 'category': 'Shoes', 'color': 'Pink'}
    assert not matches_constraints(sandals, constraints_for('pink boots'))
    formal = {'title': 'Blue Formal Shoes', 'article_type': 'Formal Shoes', 'category': 'Shoes', 'color': 'Blue'}
    assert not matches_constraints(formal, constraints_for('blue sneakers'))
    coat = {'title': 'Black Coat', 'article_type': 'Coats', 'category': 'Outerwear', 'color': 'Black'}
    assert not matches_constraints(coat, constraints_for('black blazer'))


@pytest.mark.parametrize('category,kind,article', [
    ('Tops', 'tops', 'Shirts'), ('Bottoms', 'jeans', 'Jeans'),
    ('Dresses', 'dress', 'Dresses'), ('Outerwear', 'blazer', 'Blazers'),
    ('Shoes', 'shoes', 'Formal Shoes'), ('Accessories', 'watch', 'Watches'),
])
@pytest.mark.parametrize('gender', ['Men', 'Women'])
def test_gender_filter_in_all_categories(context, category, kind, article, gender):
    client, store, _ = context
    other = 'Women' if gender == 'Men' else 'Men'
    labels = [gender, other, 'Unisex', 'Boys', 'Girls', '']
    records = [{'title': f'{label} Black {article}'.strip(), 'category': category,
                'article_type': article, 'color': 'Black', 'gender': label,
                'source': 'test'} for label in labels]
    store.add(records, [Image.new('RGB', (20, 20), 'red')] * len(records))
    for selected_category in ['', category]:
        response = client.post('/api/discovery/search',
                               data={'text': f'black {kind} {gender.lower()}', 'category': selected_category})
        assert response.status_code == 200
        rows = response.json()['results']
        assert len(rows) == 1
        assert rows[0]['gender'] == gender
        assert response.json()['applied_filters']['genders'] == [gender]


def test_gender_aliases_word_boundaries_and_metadata_authority():
    from backend.app.services.search_constraints import genders_for, matches_gender
    assert genders_for('women black tops') == {'Women'}
    assert genders_for("men's black shirt") == {'Men'}
    assert genders_for('chemise noire homme') == {'Men'}
    assert genders_for('robe noire femmes') == {'Women'}
    assert genders_for('womem blue shirt') == {'Women'}
    assert matches_gender({'title': 'Men Black Shirt'}, {'Men'})
    assert not matches_gender({'title': 'Women Black Shirt'}, {'Men'})
    assert not matches_gender({'title': 'Men Black Shirt', 'gender': 'Women'}, {'Men'})
    assert not matches_gender({'title': 'Black Shirt'}, {'Women'})
    assert matches_gender({'title': 'Unisex Black Shirt', 'gender': 'Unisex'}, set())


def test_uploaded_product_gender_label(context):
    client, store, _ = context
    response = client.post('/api/discovery/products', data={'title': 'Black Shirt', 'category': 'Tops',
                           'color': 'Black', 'gender': 'Women'},
                           files={'image': ('shirt.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    assert len(client.post('/api/discovery/search', data={'text': 'black shirts women'}).json()['results']) == 1
    assert client.post('/api/discovery/search', data={'text': 'black shirts men'}).json()['results'] == []


def test_outfit_analysis_endpoint_and_unreadable_image(context, monkeypatch):
    client, _, _ = context
    class Detector:
        def analyze(self, image):
            assert image.size == (20, 20)
            return {'items': [{'id': '0', 'kind': 'jackets', 'color': 'black',
                              'box': [.1, .1, .9, .8]}]}
    monkeypatch.setattr(api, 'get_outfit_detector', lambda: Detector())
    response = client.post('/api/discovery/analyze-outfit', files={'image': ('outfit.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    assert response.json()['items'][0]['kind'] == 'jackets'
    assert client.post('/api/discovery/analyze-outfit', files={'image': ('bad.jpg', b'bad', 'image/jpeg')}).status_code == 400


def test_outfit_search_separates_layered_garments_and_applies_corrections(context):
    client, store, _ = context
    products = [{'title': 'Men Black Jacket', 'article_type': 'Jackets', 'category': 'Outerwear', 'color': 'Black', 'gender': 'Men', 'source': 'test'},
                {'title': 'Men White T-shirt', 'article_type': 'Tshirts', 'category': 'Tops', 'color': 'White', 'gender': 'Men', 'source': 'test'},
                {'title': 'Men Blue Jeans', 'article_type': 'Jeans', 'category': 'Bottoms', 'color': 'Blue', 'gender': 'Men', 'source': 'test'},
                {'title': 'Women Black Jacket', 'article_type': 'Jackets', 'category': 'Outerwear', 'color': 'Black', 'gender': 'Women', 'source': 'test'}]
    store.add(products, [Image.new('RGB', (20, 20), 'red')] * 4)
    parts = [{'kind': 'jackets', 'color': 'black', 'box': [.1, .05, .9, .65]},
             {'kind': 'tshirts', 'color': 'white', 'box': [.3, .1, .65, .6]},
             {'kind': 'jeans', 'color': 'blue', 'box': [.2, .6, .8, 1]}]
    response = client.post('/api/discovery/search-outfit', data={'parts': json.dumps(parts), 'gender': 'Men'},
                           files={'image': ('outfit.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    groups = response.json()['groups']
    assert [group['kind'] for group in groups] == ['jackets', 'tshirts', 'jeans']
    assert [[product['title'] for product in group['results']] for group in groups] == [[row['title']] for row in products[:3]]
    assert all(group['preview'].startswith('data:image/jpeg;base64,') for group in groups)
    parts[0]['color'] = 'red'
    corrected = client.post('/api/discovery/search-outfit', data={'parts': json.dumps(parts), 'gender': 'Men'},
                            files={'image': ('outfit.jpg', jpeg(), 'image/jpeg')})
    assert corrected.json()['groups'][0]['results'] == []


@pytest.mark.parametrize('parts', ['not json', '[]', '[{"kind":"unknown","box":[0,0,1,1]}]',
                                '[{"kind":"jeans","color":"blue","box":[-1,0,1,1]}]',
                                '[{"kind":"jeans","box":[0,0,0,1]}]'])
def test_invalid_outfit_parts_are_rejected(context, parts):
    client, _, _ = context
    response = client.post('/api/discovery/search-outfit', data={'parts': parts},
                           files={'image': ('outfit.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 400


def test_deduplication_preserves_jacket_and_inner_tshirt():
    from ai.vision.outfit_detector import deduplicate
    items = [{'kind': 'jackets', 'box': [.1, .1, .9, .65], 'detection_score': .8},
             {'kind': 'shirts', 'box': [.3, .15, .65, .6], 'detection_score': .7},
             {'kind': 'tshirts', 'box': [.31, .16, .66, .61], 'detection_score': .75}]
    result = deduplicate(items)
    assert {item['kind'] for item in result} == {'jackets', 'tshirts'}


def test_color_disambiguation_keeps_saturated_navy_distinct_from_black():
    from ai.vision.outfit_detector import select_color, COLORS
    scores = np.zeros(len(COLORS)); scores[COLORS.index('navy')] = .4
    black, _ = select_color(Image.new('RGB', (20, 20), (18, 20, 23)), scores)
    navy, _ = select_color(Image.new('RGB', (20, 20), (10, 20, 65)), scores)
    assert COLORS[black] == 'black'
    assert COLORS[navy] == 'navy'


def test_duplicate_outfit_analysis_is_coalesced_and_cached_results_are_independent():
    from ai.vision.outfit_detector import OutfitDetector
    from collections import OrderedDict
    from threading import RLock
    detector = object.__new__(OutfitDetector)
    detector.lock = RLock()
    detector.analysis_cache = OrderedDict()
    calls = []
    def analyze(image):
        calls.append(image.size)
        return {'items': [{'kind': 'jackets', 'color': 'black'}]}
    detector._analyze = analyze
    image = Image.new('RGB', (20, 20), 'black')
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(detector.analyze, [image, image]))
    assert len(calls) == 1
    results[0]['items'][0]['color'] = 'white'
    assert results[1]['items'][0]['color'] == 'black'
    assert detector.analyze(image)['items'][0]['color'] == 'black'
    refreshed = detector.analyze(image, refresh=True)
    assert len(calls) == 2
    assert refreshed['items'][0]['kind'] == 'jackets'
    assert detector.analyze(image)['items'][0]['kind'] == 'jackets'
    assert len(calls) == 2


def test_force_redetection_is_forwarded_to_detector(context, monkeypatch):
    client, _, _ = context
    class Detector:
        def analyze(self, image, refresh=False):
            return {'items': [], 'refreshed': refresh}
    monkeypatch.setattr(api, 'get_outfit_detector', lambda: Detector())
    response = client.post('/api/discovery/analyze-outfit', data={'refresh': 'true'},
                           files={'image': ('watch.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    assert response.json()['refreshed'] is True


def test_outfit_analysis_only_classifies_garments_and_colors(monkeypatch):
    from threading import RLock
    from ai.vision import outfit_detector as module
    detector = object.__new__(module.OutfitDetector)
    detector.lock = RLock()
    detector.prototype_cache = {}
    detector.detect = lambda image: [{'kind': 'shirts', 'box': [.1, .1, .9, .9]}]
    class Encoder:
        def images(self, images):
            assert all(image.size == (16, 16) for image in images)
            return np.ones((len(images), 2))
        def texts(self, prompts):
            assert prompts in ([prompt for values in module.TOP_PROMPTS.values() for prompt in values],
                               [prompt for values in module.KIND_PROMPTS.values() for prompt in values],
                               [f'a {color} shirt' for color in module.COLORS],
                               [f'a black and {color} shirt' for color in module.COLORS],
                               [module.style_prompt('shirt', style) for style in module.styles_for('shirts')])
            return np.ones((len(prompts), 2))
    monkeypatch.setattr(module, 'get_fashion_encoder', lambda: Encoder())
    result = detector._analyze(Image.new('RGB', (20, 20), 'beige'))
    assert result['items'][0]['kind'] == 'shirts'
    assert result['items'][0]['color'] in module.COLORS
    assert not {'suggested_gender', 'audience_margin', 'audience_uncertain'} & result.keys()
    detector.detect = lambda image: []
    assert not {'suggested_gender', 'audience_margin', 'audience_uncertain'} & detector._analyze(Image.new('RGB', (20, 20))).keys()


@pytest.mark.parametrize('target', ['', 'Men', 'Women', 'Unisex'])
def test_outfit_catalogue_target_is_explicit(context, target):
    client, store, _ = context
    labels = ['Men', 'Women', 'Unisex']
    store.add([{'title': f'{label} Black Shirt', 'article_type': 'Shirts',
                'category': 'Tops', 'color': 'Black', 'gender': label,
                'source': 'test'} for label in labels],
              [Image.new('RGB', (20, 20), 'red')] * len(labels))
    data = {'parts': json.dumps([{'kind': 'shirts', 'color': 'black', 'box': [0, 0, 1, 1]}])}
    if target:
        data['gender'] = target
    response = client.post('/api/discovery/search-outfit', data=data,
                           files={'image': ('outfit.jpg', jpeg(), 'image/jpeg')})
    assert response.status_code == 200
    group = response.json()['groups'][0]
    assert group['gender'] == target
    assert {row['gender'] for row in group['results']} == ({target} if target else set(labels))


def test_unisex_is_available_in_discovery_searches(context):
    client, store, _ = context
    records = [{'title': f'{gender} White Watch', 'article_type': 'Watches',
                'category': 'Accessories', 'color': 'White', 'gender': gender,
                'source': 'test', 'source_id': str(index)}
               for index, gender in enumerate(['Men', 'Women', 'Unisex'])]
    store.add(records, [Image.new('RGB', (20, 20), 'white')] * 3)
    files = {'image': ('watch.jpg', jpeg(), 'image/jpeg')}
    for query in ['white watch', '']:
        response = client.post('/api/discovery/search', data={'text': query}, files=files)
        assert {row['gender'] for row in response.json()['results']} == {'Men', 'Women', 'Unisex'}
    assert {row['gender'] for row in client.post('/api/discovery/search', data={'text': 'unisex watch'}).json()['results']} == {'Unisex'}
    parts = json.dumps([{'kind': 'watches', 'color': 'white', 'box': [0, 0, 1, 1]}])
    response = client.post('/api/discovery/search-outfit', data={'parts': parts}, files=files)
    assert {row['gender'] for row in response.json()['groups'][0]['results']} == {'Men', 'Women', 'Unisex'}
    selected = client.post('/api/discovery/search-outfit', data={'parts': parts, 'gender': 'Unisex'}, files=files)
    assert selected.status_code == 200
    assert {row['gender'] for row in selected.json()['groups'][0]['results']} == {'Unisex'}
    assert store.status()['count'] == 3
    assert store.source_ids('test') == {'0', '1', '2'}


def test_duplicate_labels_do_not_prefer_tshirt_over_stronger_shirt():
    from ai.vision.outfit_detector import deduplicate
    result = deduplicate([
        {'kind': 'shirts', 'box': [0, 0, 1, 1], 'detection_score': .8},
        {'kind': 'tshirts', 'box': [0, 0, 1, 1], 'detection_score': .75},
    ])
    assert [item['kind'] for item in result] == ['shirts']


@pytest.mark.parametrize('original,scores,expected', [
    ('tshirts', [.4, .3], 'shirts'),
    ('shirts', [.3, .4], 'tshirts'),
    ('shirts', [.3, .31], 'shirts'),
    ('tshirts', [.31, .3], 'tshirts'),
])
def test_crop_type_refinement_and_ambiguous_fallback(original, scores, expected):
    from ai.vision.outfit_detector import select_top_kind
    assert select_top_kind(original, np.array(scores))[0] == expected


@pytest.mark.parametrize('pixels,leading,expected', [
    ((110, 135, 150), 'grey', 'blue'),
    ((135, 135, 135), 'blue', 'grey'),
    ((150, 120, 110), 'grey', 'grey'),
])
def test_blue_grey_correction_requires_color_evidence(pixels, leading, expected):
    from ai.vision.outfit_detector import select_color, COLORS
    scores = np.zeros(len(COLORS))
    scores[COLORS.index('grey')] = .30
    scores[COLORS.index('blue')] = .30
    scores[COLORS.index(leading)] += .02
    selected, _ = select_color(Image.new('RGB', (40, 40), pixels), scores)
    assert COLORS[selected] == expected


def test_blue_background_does_not_override_neutral_garment_center():
    from ai.vision.outfit_detector import select_color, COLORS
    image = Image.new('RGB', (100, 100), (40, 90, 170))
    image.paste((130, 130, 130), (20, 10, 80, 90))
    scores = np.zeros(len(COLORS))
    scores[COLORS.index('blue')] = .32
    scores[COLORS.index('grey')] = .30
    assert COLORS[select_color(image, scores)[0]] == 'grey'


def test_watch_image_search_is_supported_and_excludes_other_accessories(context):
    from ai.vision.outfit_detector import KINDS
    from backend.app.services.search_constraints import types_in
    assert KINDS['watches'] == ('watch', 'Accessories')
    assert types_in('wristwatch') == {'watches'}
    client, store, _ = context
    records = [
        {'title': 'Blue Watch', 'article_type': 'Watches', 'color': 'Blue', 'category': 'Accessories', 'source': 'test'},
        {'title': 'Blue Bracelet', 'article_type': 'Bracelet', 'color': 'Blue', 'category': 'Accessories', 'source': 'test'},
        {'title': 'Silver Watch', 'article_type': 'Watches', 'color': 'Silver', 'category': 'Accessories', 'source': 'test'},
    ]
    store.add(records, [Image.new('RGB', (20, 20), 'blue')] * len(records))
    for color, expected in [('blue', {'Blue Watch'}), ('', {'Blue Watch', 'Silver Watch'})]:
        parts = [{'kind': 'watches', 'color': color, 'box': [0, 0, 1, 1]}]
        response = client.post('/api/discovery/search-outfit', data={'parts': json.dumps(parts)},
                               files={'image': ('watch.jpg', jpeg(), 'image/jpeg')})
        assert response.status_code == 200
        group = response.json()['groups'][0]
        assert group['category'] == 'Accessories'
        assert {row['title'] for row in group['results']} == expected


def test_required_white_overrides_image_and_text_without_black_fallback(context):
    client, store, _ = context
    store.add([
        {'title': 'White Dial Watch', 'article_type': 'Watches', 'category': 'Accessories', 'color': 'White', 'source': 'test'},
        {'title': 'Fossil Men Black Dial Watch CH2737', 'article_type': 'Watches', 'category': 'Accessories', 'color': 'Black', 'source': 'test'},
        {'title': 'White named watch with black metadata', 'article_type': 'Watches', 'category': 'Accessories', 'color': 'Black', 'source': 'test'},
    ], [Image.new('RGB', (20, 20), 'black')] * 3)
    files = {'image': ('black-watch.jpg', jpeg('black'), 'image/jpeg')}
    for query, required in [('watch blanc', ''), ('montre blanche', ''), ('black watch', 'white')]:
        response = client.post('/api/discovery/search', data={'text': query, 'required_color': required}, files=files)
        assert response.status_code == 200
        assert [row['title'] for row in response.json()['results']] == ['White Dial Watch']
        assert response.json()['applied_filters']['colors'] == ['white']
    parts = json.dumps([{'kind': 'watches', 'color': 'black', 'box': [0, 0, 1, 1]}])
    for required, expected in [('white', ['White Dial Watch']), ('green', [])]:
        response = client.post('/api/discovery/search-outfit',
                               data={'parts': parts, 'required_color': required}, files=files)
        assert response.status_code == 200
        group = response.json()['groups'][0]
        assert group['color'] == required
        assert [row['title'] for row in group['results']] == expected
    assert client.post('/api/discovery/search', data={'text': 'watch', 'required_color': 'invalid'}).status_code == 422
    assert client.post('/api/discovery/search-outfit', data={'parts': parts, 'required_color': 'invalid'}, files=files).status_code == 422


def test_watch_crop_refinement_does_not_force_ambiguous_or_other_items():
    from ai.vision.outfit_detector import refine_watch_kind, KIND_PROMPTS
    keys = list(KIND_PROMPTS)
    scores = np.full(len(keys), .1)
    scores[keys.index('watches')] = .4
    assert refine_watch_kind('jackets', scores)[0] == 'watches'
    scores[keys.index('jackets')] = .38
    assert refine_watch_kind('jackets', scores)[0] == 'jackets'
    scores[keys.index('jackets')] = .5
    assert refine_watch_kind('jackets', scores)[0] == 'jackets'
    scores[:] = .1
    scores[keys.index('watches')] = .2
    assert refine_watch_kind('shirts', scores)[0] == 'shirts'


def test_similar_nearby_sneakers_form_one_pair_but_distinct_items_do_not():
    from ai.vision.outfit_detector import group_footwear
    items = [{'kind': 'sneakers', 'category': 'Shoes', 'box': [.1, .6, .4, .9]},
             {'kind': 'sneakers', 'category': 'Shoes', 'box': [.45, .62, .75, .92]}]
    vectors = {0: np.array([1., 0.]), 1: np.array([1., 0.])}
    result = group_footwear(items, vectors)
    assert len(result) == 1
    assert result[0]['box'] == [.1, .6, .75, .92]
    assert result[0]['grouped_count'] == 2
    vectors[1] = np.array([0., 1.])
    assert len(group_footwear(items, vectors)) == 2
    vectors[1] = vectors[0]
    items[1]['box'] = [.8, .1, 1, .3]
    assert len(group_footwear(items, vectors)) == 2


def test_whole_pair_detection_suppresses_its_individual_shoe_boxes():
    from ai.vision.outfit_detector import group_footwear
    items = [{'kind': 'sneakers', 'box': [0, 0, 1, .5]},
             {'kind': 'sneakers', 'box': [0, 0, .45, .5]},
             {'kind': 'sneakers', 'box': [.55, 0, 1, .5]}]
    assert len(group_footwear(items, {i: np.array([1., 0.]) for i in range(3)})) == 1


def test_staggered_sneaker_views_pair_only_with_confident_color_agreement():
    from ai.vision.outfit_detector import group_footwear
    items = [{'kind': 'sneakers', 'box': [.556, .845, .782, .901]},
             {'kind': 'sneakers', 'box': [.385, .872, .558, .942]}]
    vectors = {0: np.array([1., 0.]), 1: np.array([.7334, np.sqrt(1-.7334**2)])}
    assert len(group_footwear(items, vectors)) == 2
    result = group_footwear(items, vectors, {0: ('white', .048), 1: ('white', .053)})
    assert len(result) == 1
    assert result[0]['pair_color'] == 'white'
    assert len(group_footwear(items, vectors, {0: ('white', .048), 1: ('black', .053)})) == 2
    assert len(group_footwear(items, vectors, {0: ('white', .01), 1: ('white', .053)})) == 2


def test_secondary_color_needs_visible_contrast_and_better_bicolor_score():
    from ai.vision.outfit_detector import secondary_color, COLORS
    image = Image.new('RGB', (64, 64), (35, 70, 180))
    scores = np.zeros(len(COLORS)); scores[COLORS.index('white')] = .35
    assert secondary_color(image, 'blue', scores, .3) == ''
    image.paste((240, 240, 240), (10, 40, 54, 54))
    assert secondary_color(image, 'blue', scores, .3) == 'white'
    assert secondary_color(image, 'blue', scores, .35) == ''


def test_secondary_color_ranks_without_requiring_two_single_value_metadata_colors(context):
    client, store, encoder = context
    store.add([{'title': 'Blue Sneakers', 'article_type': 'Sports Shoes', 'color': 'Blue', 'category': 'Shoes', 'source': 'test'},
               {'title': 'White Sneakers', 'article_type': 'Sports Shoes', 'color': 'White', 'category': 'Shoes', 'source': 'test'}],
              [Image.new('RGB', (20, 20), 'blue')] * 2)
    parts = [{'kind': 'sneakers', 'color': 'blue', 'secondary_color': 'white', 'box': [0, 0, 1, 1]}]
    files = {'image': ('sneakers.jpg', jpeg('blue'), 'image/jpeg')}
    response = client.post('/api/discovery/search-outfit', data={'parts': json.dumps(parts)}, files=files)
    assert response.status_code == 200
    group = response.json()['groups'][0]
    assert group['secondary_color'] == 'white'
    assert [row['title'] for row in group['results']] == ['Blue Sneakers']
    assert 'white details' in encoder.last[0]
    parts[0]['secondary_color'] = 'invalid'
    assert client.post('/api/discovery/search-outfit', data={'parts': json.dumps(parts)}, files=files).status_code == 400


def test_corrected_jacket_watch_overlap_returns_one_watch(monkeypatch):
    from threading import RLock
    from ai.vision import outfit_detector as module
    detector = object.__new__(module.OutfitDetector)
    detector.lock = RLock()
    prototypes = np.tile(np.array([1., -1.])/np.sqrt(2), (len(module.KIND_PROMPTS), 1))
    prototypes[list(module.KIND_PROMPTS).index('watches')] = np.array([1., 1.])/np.sqrt(2)
    detector.prototype_cache = {'watch_check': prototypes, 'watches': np.ones((len(module.COLORS), 2))}
    detector.detect = lambda image: [
        {'kind': 'jackets', 'category': 'Outerwear', 'box': [0, 0, 1, 1], 'detection_score': .7},
        {'kind': 'watches', 'category': 'Accessories', 'box': [.02, .02, .98, .98], 'detection_score': .8}]
    class Encoder:
        def images(self, images):
            return np.ones((len(images), 2))/np.sqrt(2)
        def texts(self, prompts):
            return np.ones((len(prompts), 2))/np.sqrt(2)
    monkeypatch.setattr(module, 'get_fashion_encoder', lambda: Encoder())
    result = detector._analyze(Image.new('RGB', (20, 20), 'black'))
    assert len(result['items']) == 1
    assert result['items'][0]['kind'] == 'watches'


def test_catalogue_colors_can_be_corrected_preserved_on_import_and_restored(context):
    client, store, _ = context
    identity = str(uuid4())
    record = {'id': identity, 'title': 'Highlander Men Blue & Beige Check Shirt',
              'article_type': 'Shirts', 'category': 'Tops', 'color': 'Beige', 'source': 'test'}
    picture = Image.new('RGB', (20, 20), 'red')
    store.add([record], [picture])
    vector = store.client.retrieve(service.COLLECTION, ids=[identity], with_vectors=True)[0].vector
    response = client.patch(f'/api/discovery/products/{identity}/colors', json={'color': 'multicolor', 'secondary_color': 'blue'})
    assert response.status_code == 200
    product = response.json()['product']
    assert product['color'] == 'multicolor'
    assert product['secondary_color'] == 'blue'
    assert product['original_color'] == 'Beige'
    assert product['colors_corrected'] is True
    assert store.client.retrieve(service.COLLECTION, ids=[identity], with_vectors=True)[0].vector == vector
    assert client.post('/api/discovery/search', data={'text': 'beige shirt'}).json()['results'] == []
    assert len(client.post('/api/discovery/search', data={'text': 'chemise multicolore'}).json()['results']) == 1
    client.patch(f'/api/discovery/products/{identity}/colors', json={'color': 'blue', 'secondary_color': 'white'})
    store.add([record], [picture])
    product = store.catalogue()['products'][0]
    assert (product['color'], product['secondary_color'], product['original_color']) == ('blue', 'white', 'Beige')
    response = client.post(f'/api/discovery/products/{identity}/colors/reset')
    assert response.status_code == 200
    product = response.json()['product']
    assert (product['color'], product['secondary_color'], product['colors_corrected']) == ('Beige', '', False)
    assert len(client.post('/api/discovery/search', data={'text': 'beige shirt'}).json()['results']) == 1


def test_catalogue_browsing_and_color_validation(context):
    client, store, _ = context
    records = [{'id': str(uuid4()), 'title': title, 'category': category, 'color': 'White', 'source': 'test'}
               for title, category in [('Alpha Shirt', 'Tops'), ('Beta Shirt', 'Tops'), ('Gamma Shoes', 'Shoes')]]
    store.add(records, [Image.new('RGB', (20, 20), 'red')] * 3)
    response = client.get('/api/discovery/products', params={'query': '  SHIRT  ', 'offset': 1, 'limit': 1})
    assert response.status_code == 200
    assert response.json()['total'] == 2
    assert response.json()['products'][0]['title'] == 'Beta Shirt'
    assert client.get('/api/discovery/products', params={'query': 'Beta   Shirt'}).json()['total'] == 1
    assert client.get('/api/discovery/products', params={'category': 'Shoes'}).json()['total'] == 1
    assert client.get('/api/discovery/products', params={'limit': 101}).status_code == 422
    identity = records[0]['id']
    for body in [{'color': 'invalid'}, {'color': 'white', 'secondary_color': 'invalid'}, {'color': 'white', 'secondary_color': 'white'}]:
        assert client.patch(f'/api/discovery/products/{identity}/colors', json=body).status_code == 422
    assert client.patch(f'/api/discovery/products/{uuid4()}/colors', json={'color': 'blue'}).status_code == 404
    assert client.post(f'/api/discovery/products/{uuid4()}/colors/reset').status_code == 404
    assert client.patch('/api/discovery/products/invalid/colors', json={'color': 'blue'}).status_code == 422


def test_product_color_corrections_survive_store_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'IMAGE_DIR', tmp_path)
    location = str(tmp_path / 'vectors')
    identity = str(uuid4())
    store = service.DiscoveryStore(client=QdrantClient(path=location), encoder=FakeEncoder())
    store.add([{'id': identity, 'title': 'Check Shirt', 'category': 'Tops', 'color': 'Beige', 'source': 'test'}], [Image.new('RGB', (20, 20), 'red')])
    store.update_colors(identity, 'multicolor', 'blue')
    store.client.close()
    reopened = service.DiscoveryStore(client=QdrantClient(path=location), encoder=FakeEncoder())
    product = reopened.catalogue()['products'][0]
    assert (product['color'], product['original_color'], product['secondary_color']) == ('multicolor', 'Beige', 'blue')
    reopened.client.close()


def test_audit_prioritizes_black_watch_body_over_silver_dial():
    from backend.app.services.color_audit import AUDIT_COLORS, audit_proposal
    image = Image.new('RGB', (96, 96), 'white')
    image.paste('black', (25, 8, 71, 88))
    image.paste('silver', (32, 32, 64, 60))
    scores = np.zeros(len(AUDIT_COLORS)); scores[AUDIT_COLORS.index('silver')] = .4
    result = audit_proposal({'title': 'Steel-Toned Dial Watch', 'category': 'Accessories', 'color': 'Silver'}, image, scores)
    assert result['apply'] is True
    assert (result['suggested_color'], result['suggested_secondary_color']) == ('black', 'silver')


def test_audit_requires_agreement_and_leaves_ambiguous_images_for_review():
    from backend.app.services.color_audit import AUDIT_COLORS, audit_proposal
    product = {'title': 'Shirt', 'category': 'Tops', 'color': 'Beige'}
    scores = np.zeros(len(AUDIT_COLORS)); scores[AUDIT_COLORS.index('blue')] = .4
    image = Image.new('RGB', (96, 96), (20, 80, 180))
    assert audit_proposal(product, image, scores)['apply'] is True
    scores[AUDIT_COLORS.index('red')] = .5
    assert audit_proposal(product, image, scores)['apply'] is False
    assert audit_proposal(product, Image.new('RGB', (96, 96), 'white'), scores)['apply'] is False


def test_audit_preserves_originals_manual_choices_and_review_filter(context):
    client, store, _ = context
    identity = str(uuid4())
    record = {'id': identity, 'title': 'Watch', 'category': 'Accessories', 'color': 'Silver', 'source': 'test'}
    image = Image.new('RGB', (20, 20), 'black')
    store.add([record], [image])
    proposal = {'apply': True, 'suggested_color': 'black', 'suggested_secondary_color': 'silver', 'reason': 'Test consensus'}
    assert store.apply_color_audit(identity, proposal, 'test')['status'] == 'corrected'
    assert store.catalogue()['products'][0]['original_color'] == 'Silver'
    store.add([record], [image])
    assert store.catalogue()['products'][0]['color'] == 'black'
    store.apply_color_audit(identity, {**proposal, 'apply': False}, 'test')
    assert client.get('/api/discovery/products?review_only=true').json()['total'] == 1
    store.update_colors(identity, 'white')
    assert store.apply_color_audit(identity, proposal, 'test')['status'] == 'manual'
    assert store.catalogue()['products'][0]['color'] == 'white'
    assert client.get('/api/discovery/products?review_only=true').json()['total'] == 0
    store.update_colors(identity, restore=True)
    store.add([record], [image])
    assert store.apply_color_audit(identity, proposal, 'test')['status'] == 'manual'
    assert store.catalogue()['products'][0]['color'] == 'Silver'


def test_empty_catalogue_audit_completes_without_loading_model(context, tmp_path):
    from backend.app.services.color_audit import run_audit
    _, store, _ = context
    summary = run_audit(store, tmp_path / 'audit', lambda value: None)
    assert summary['state'] == 'complete'
    assert summary['processed'] == 0
    assert json.loads((tmp_path / 'audit' / 'report.json').read_text())['products'] == []


def test_audit_start_is_exclusive_and_persisted_status_survives_restart(context, monkeypatch, tmp_path):
    client, _, _ = context
    monkeypatch.setattr(api, 'audit_job', {'state': 'idle', 'processed': 0, 'total': 0})
    monkeypatch.setattr(api, 'jobs', {'state': 'idle'})
    monkeypatch.setattr(api, 'AUDIT_DIR', tmp_path)
    (tmp_path / 'status.json').write_text(json.dumps({'state': 'running', 'processed': 10, 'total': 20}))
    assert client.get('/api/discovery/color-audit').json()['state'] == 'interrupted'
    submitted = []
    monkeypatch.setattr(api.executor, 'submit', lambda task: submitted.append(task))
    assert client.post('/api/discovery/color-audit').status_code == 202
    assert len(submitted) == 1
    assert client.post('/api/discovery/color-audit').status_code == 409


def test_bo5_capabilities_match_search_vocabulary_and_short_detection_prompts(context):
    from ai.vision.outfit_detector import KINDS, detection_prompts, label_kind
    from backend.app.services.search_constraints import TYPE_CATEGORIES, COLOR_TERMS
    client, _, _ = context
    response = client.get('/api/discovery/capabilities')
    assert response.status_code == 200
    body = response.json()
    assert len(body['supported_types']) == 45
    assert body['gender_inference'] is False
    assert set(body['colors']) <= COLOR_TERMS.keys()
    assert set(KINDS) <= TYPE_CATEGORIES.keys()
    prompts = detection_prompts()
    assert all(len(prompt.split('. ')) <= 12 for prompt in prompts)
    for kind, (label, _) in KINDS.items():
        assert label_kind(label) == kind
        assert any(label in prompt for prompt in prompts)
    assert label_kind('handbag bag') == 'handbags'
    assert label_kind('person') is None


def test_new_supported_accessory_and_clothing_types_search_strictly(context):
    client, store, _ = context
    records = [{'title': 'Red Hooded Sweatshirt', 'article_type': 'Hooded Sweatshirts', 'category': 'Tops', 'color': 'Red', 'source': 'test'},
               {'title': 'Olive Backpack', 'article_type': 'Backpacks', 'category': 'Accessories', 'color': 'Olive', 'source': 'test'}]
    store.add(records, [Image.new('RGB', (20,20), 'red')]*2)
    for kind, color, title in [('hoodies','red',records[0]['title']), ('backpacks','olive',records[1]['title'])]:
        response = client.post('/api/discovery/search-outfit',
                               data={'parts': json.dumps([{'kind': kind, 'color': color, 'box': [0,0,1,1]}])},
                               files={'image': ('look.jpg', jpeg(), 'image/jpeg')})
        assert response.status_code == 200
        assert [row['title'] for row in response.json()['groups'][0]['results']] == [title]


def test_learned_type_head_fit_and_conservative_refinement(tmp_path, monkeypatch):
    from ai.vision import catalogue_head as module
    names, centroids = module.fit_centroids([np.array([1.,0.])]*5+[np.array([0.,1.])]*5,
                                          ['shirts']*5+['tshirts']*5)
    model = tmp_path / 'head.npz'
    np.savez_compressed(model, labels=np.asarray(names), centroids=centroids)
    monkeypatch.setattr(module, 'MODEL_PATH', model)
    module.load_head.cache_clear()
    try:
        predicted = module.predict_kind(np.array([1.,0.]))
        assert predicted['kind'] == 'shirts'
        assert module.supported_refinement('tshirts', predicted) == 'shirts'
        assert module.supported_refinement('watches', predicted) == 'watches'
        assert module.supported_refinement('tshirts', {**predicted, 'margin': .01}) == 'tshirts'
        assert module.predict_kind(np.ones(512)) is None
    finally:
        module.load_head.cache_clear()
    assert module.split_for_image(b'same photo') == module.split_for_image(b'same photo')
    assert {module.split_for_image(str(i).encode()) for i in range(100)} == {'train', 'validation', 'test'}


def test_real_photo_expansion_balances_types_and_colors_without_existing_ids():
    from scripts.expand_bo5_catalogue import choose_candidates
    rows = [{'id': str(index), 'articleType': kind, 'baseColour': color, 'gender': gender}
            for index, (kind, color, gender) in enumerate([
                ('Shirts','Black','Men'), ('Shirts','Red','Men'), ('Shirts','Blue','Men'),
                ('Watches','Silver','Women'), ('Watches','Gold','Women'), ('Backpacks','Black','Unisex')])]
    selected = choose_candidates(rows, {'0'}, 3)
    assert len(selected) == 3
    assert len({row['kind'] for row in selected}) == 3
    assert all(row['id'] != '0' for row in selected)


def test_multi_prompt_fusion_uses_only_proposed_labels_and_preserves_layers():
    from ai.vision.outfit_detector import proposal_groups, resolve_proposal
    proposals = [{'kind':'loafers','box':[0,0,1,1],'detection_score':.55},
                 {'kind':'backpacks','box':[.01,.01,.99,.99],'detection_score':.4}]
    groups = proposal_groups(proposals)
    assert len(groups) == 1
    learned = {'kind':'backpacks','score':.81,'margin':.13}
    assert resolve_proposal(groups[0], learned)['kind'] == 'backpacks'
    assert resolve_proposal(groups[0], {**learned,'kind':'shirts'})['kind'] == 'loafers'
    proposals.append({'kind':'tshirts','box':[.4,.1,.6,.7],'detection_score':.5})
    assert len(proposal_groups(proposals)) == 2


def test_new_dataset_curation_preserves_original_source_annotations():
    from scripts.expand_bo5_catalogue import curate_record
    record = {'source_id':'12348','title':'test dispName','article_type':'Handbags',
              'category':'Accessories','color':'Green'}
    corrected = curate_record(record)
    assert corrected['article_type'] == 'Shirts'
    assert corrected['color'] == 'Blue'
    assert corrected['original_article_type'] == 'Handbags'
    assert corrected['original_color'] == 'Green'
    assert record['color'] == 'Green'
    assert curate_record(corrected)['original_color'] == 'Green'


def test_whole_watch_groups_contained_dial_and_false_strap_labels():
    from ai.vision.outfit_detector import group_watch_components
    watch = {'kind':'watches', 'box':[.28,.07,.76,.9], 'detection_score':.63}
    items = [watch,
             {'kind':'bags','box':[.38,.08,.61,.23]},
             {'kind':'watches','box':[.29,.18,.74,.69], 'detection_score':.33},
             {'kind':'trousers','box':[.38,.65,.62,.89]}]
    result = group_watch_components(items)
    assert len(result) == 1
    assert result[0]['kind'] == 'watches'
    assert result[0]['box'] == watch['box']
    assert result[0]['component_count'] == 4
    assert 'component_count' not in watch


def test_watch_grouping_preserves_other_objects_and_separate_watches():
    from ai.vision.outfit_detector import group_watch_components
    items = [{'kind':'watches','box':[.4,.4,.5,.6], 'detection_score':.7},
             {'kind':'watches','box':[.7,.4,.8,.6], 'detection_score':.8},
             {'kind':'jackets','box':[.1,.1,.9,.8]},
             {'kind':'bags','box':[.1,.4,.3,.6]},
             {'kind':'jeans','box':[.2,.6,.8,1]}]
    assert len(group_watch_components(items)) == 5


def test_uncertain_watch_does_not_erase_contained_product():
    from ai.vision.outfit_detector import group_watch_components
    items = [{'kind':'watches','box':[0,0,1,1], 'detection_score':.3},
             {'kind':'bags','box':[.2,.2,.8,.8]}]
    assert len(group_watch_components(items)) == 2
    items[0].update(learned_kind='watches', learned_type_score=.51, learned_type_margin=.18)
    assert len(group_watch_components(items)) == 1


def test_brown_watch_requires_both_straps_and_excludes_dial_and_background():
    from ai.vision.outfit_detector import watch_strap_colors
    image = Image.new('RGB', (100, 160), 'white')
    image.paste((100, 65, 45), (30, 5, 70, 35))
    image.paste((100, 65, 45), (30, 120, 70, 155))
    image.paste((30, 30, 28), (30, 55, 70, 100))
    result = watch_strap_colors(image)
    assert (result['color'], result['secondary_color']) == ('brown', 'black')
    image.paste('silver', (30, 120, 70, 155))
    assert watch_strap_colors(image) is None
    assert watch_strap_colors(Image.new('RGB', (100, 160), 'silver')) is None
    assert watch_strap_colors(Image.new('RGB', (160, 100), 'brown')) is None


def test_outfit_parts_merge_nested_bag_but_keep_separate_bags():
    from ai.vision.outfit_detector import consolidate_outfit_parts
    items = [dict(kind='handbags', box=[.1,.1,.3,.5], color='brown'),
             dict(kind='handbags', box=[.11,.3,.29,.49], color='black'),
             dict(kind='handbags', box=[.6,.1,.8,.5], color='black')]
    result = consolidate_outfit_parts(items)
    assert len(result) == 2
    assert result[0]['color'] == 'brown'
    assert result[1]['box'] == items[2]['box']
    assert 'component_count' not in items[0]


def test_jacket_panel_needs_type_support_and_does_not_erase_inner_top():
    from ai.vision.outfit_detector import consolidate_outfit_parts
    jacket = dict(kind='sweatshirts', box=[.1,.1,.9,.6], color='brown', proposal_kinds=['jackets','sweatshirts'])
    panel = dict(kind='scarves', box=[.6,.1,.89,.59], color='brown', learned_kind='jackets', learned_type_score=.69)
    top = dict(kind='tank_tops', box=[.3,.12,.6,.4], color='cream')
    cuff = dict(kind='gloves', box=[.8,.5,.89,.59], color='brown', detection_score=.29)
    result = consolidate_outfit_parts([jacket,panel,top,cuff])
    assert [row['kind'] for row in result] == ['jackets','tank_tops']
    assert len(consolidate_outfit_parts([jacket,{**panel,'learned_type_score':.4}])) == 2
    assert len(consolidate_outfit_parts([jacket,{**cuff,'detection_score':.7}])) == 2


def test_whole_outfit_footwear_false_positive_requires_other_localized_items():
    from ai.vision.outfit_detector import consolidate_outfit_parts
    items = [dict(kind='loafers',box=[0,0,1,1],detection_score=.29),
             dict(kind='jackets',box=[.1,.1,.9,.45]),
             dict(kind='jeans',box=[.2,.4,.8,.9]),
             dict(kind='sneakers',box=[.3,.9,.7,.98])]
    assert len(consolidate_outfit_parts(items)) == 3
    assert len(consolidate_outfit_parts(items[:1])) == 1


@pytest.mark.parametrize('pixels,expected', [((230,224,219),'white'),((234,214,175),'cream')])
def test_neutral_white_material_is_not_warm_cream(pixels, expected):
    from ai.vision.outfit_detector import select_color, COLORS
    scores = np.zeros(len(COLORS)); scores[COLORS.index('cream')] = .32; scores[COLORS.index('white')] = .31
    selected, _ = select_color(Image.new('RGB',(100,60),pixels),scores)
    assert COLORS[selected] == expected


def test_style_options_cover_all_types_and_mark_ambiguous_suggestions():
    from ai.vision.outfit_detector import KINDS
    from ai.vision.outfit_styles import styles_for, select_style
    assert all(len(styles_for(kind)) >= 2 for kind in KINDS)
    assert select_style('jeans',np.array([.4,.2,.1,.1,.1,.1]))['style'] == 'baggy'
    assert not select_style('jeans',np.array([.4,.2,.1,.1,.1,.1]))['style_uncertain']
    assert select_style('jeans',np.array([.4,.399,.1,.1,.1,.1]))['style_uncertain']


def test_outfit_search_retains_style_and_secondary_color_for_any_piece(context, monkeypatch):
    client, store, encoder = context
    calls = []
    monkeypatch.setattr(store,'search',lambda text,*args,**kwargs: calls.append((text,kwargs)) or [])
    parts = [{'kind':'jeans','style':'baggy','color':'blue','secondary_color':'white','box':[0,0,1,1]}]
    response = client.post('/api/discovery/search-outfit',data={'parts':json.dumps(parts)},files={'image':('test.jpg',jpeg(),'image/jpeg')})
    assert response.status_code == 200
    group = response.json()['groups'][0]
    assert (group['style'],group['secondary_color']) == ('baggy','white')
    assert 'baggy jeans' in calls[0][0]
    assert calls[0][1]['secondary_color'] == 'white'
    parts[0]['style'] = 'digital'
    response = client.post('/api/discovery/search-outfit',data={'parts':json.dumps(parts)},files={'image':('test.jpg',jpeg(),'image/jpeg')})
    assert response.status_code == 400
    assert len(calls) == 1


def test_review_policy_flags_disagreement_without_overriding_human_choice():
    from ai.vision.outfit_review import assess_piece
    categories = {'jackets':'Outerwear','bags':'Accessories','shirts':'Tops'}
    item = dict(kind='jackets',detection_score=.3,learned_kind='bags',learned_type_score=.8,learned_type_margin=.15)
    result = assess_piece(item,categories)
    assert result['kind'] == 'jackets'
    assert result['type_uncertain'] and result['needs_review'] and result['review_exclude_default']
    assert len(result['review_reasons']) == 2
    assert 'needs_review' not in item
    agreement = assess_piece({**item,'learned_kind':'jackets'},categories)
    assert not agreement['needs_review'] and not agreement['review_exclude_default']


def test_review_quality_warns_without_rejecting_small_or_dark_photos():
    from ai.vision.outfit_review import image_quality
    assert len(image_quality(Image.new('RGB',(60,80),'black'))) == 3
    image = Image.new('RGB',(200,200),'white'); image.paste('blue',(30,30,180,180))
    assert image_quality(image) == []


def test_exact_image_feedback_persists_and_bypasses_model_without_storing_photo(context, monkeypatch, tmp_path):
    from ai.vision import outfit_review as review
    from ai.vision import outfit_detector as detector_module
    monkeypatch.setattr(review,'REVIEW_DIR',tmp_path)
    client, _, _ = context
    raw = jpeg('brown')
    parts = [{'kind':'watches','color':'brown','secondary_color':'black','style':'analog','box':[0,0,1,1]}]
    response = client.post('/api/discovery/outfit-feedback',data={'parts':json.dumps(parts)},files={'image':('original.jpg',raw,'image/jpeg')})
    assert response.status_code == 200 and response.json()['scope'] == 'exact_image'
    image = api.decode_image(raw)
    assert review.load_review(image)[0]['color'] == 'brown'
    assert review.load_review(Image.new('RGB',image.size,'blue')) is None
    files = list(tmp_path.iterdir())
    assert len(files) == 1 and files[0].suffix == '.json'
    assert 'preview' not in files[0].read_text() and 'original.jpg' not in files[0].read_text()
    detector = object.__new__(detector_module.OutfitDetector)
    detector.detect = lambda image: pytest.fail('Saved annotations should bypass inference and stale cache')
    result = detector.analyze(image)
    assert result['feedback_applied'] and result['items'][0]['review_confirmed']
    reset = client.post('/api/discovery/outfit-feedback',data={'reset':'true'},files={'image':('original.jpg',raw,'image/jpeg')})
    assert reset.status_code == 200 and review.load_review(image) is None
    assert json.loads(files[0].read_text())['previous_parts'][0]['kind'] == 'watches'


def test_feedback_validates_every_crop_and_style_before_persistence(context, monkeypatch, tmp_path):
    from ai.vision import outfit_review as review
    monkeypatch.setattr(review,'REVIEW_DIR',tmp_path)
    client,_,_ = context
    for part in [{'kind':'watches','color':'not-a-color','box':[0,0,1,1]},
                 {'kind':'jeans','style':'digital','box':[0,0,1,1]},
                 {'kind':'shirts','box':[.8,0,.2,1]},
                 {'kind':'shirts','box':[0,0,2,1]}]:
        response = client.post('/api/discovery/outfit-feedback',data={'parts':json.dumps([part])},files={'image':('test.jpg',jpeg(),'image/jpeg')})
        assert response.status_code == 400
    assert not list(tmp_path.iterdir())
    response = client.post('/api/discovery/outfit-feedback',data={'parts':'[]'},files={'image':('test.jpg',jpeg(),'image/jpeg')})
    assert response.status_code == 200 and review.load_review(api.decode_image(jpeg())) == []


def test_corrupt_saved_feedback_falls_back_to_models(monkeypatch,tmp_path):
    from ai.vision import outfit_review as review
    monkeypatch.setattr(review,'REVIEW_DIR',tmp_path)
    image = Image.new('RGB',(40,40),'red')
    target = tmp_path / (review.image_key(image)+'.json')
    target.write_text('broken json')
    assert review.load_review(image) is None
    target.write_text(json.dumps({'version':1,'image_key':review.image_key(image),'parts':[{'kind':'invented','box':[0,0,1,1]}]}))
    assert review.load_review(image) is None


def test_candidate_budget_keeps_more_than_twelve_before_final_suppression():
    from ai.vision.outfit_detector import deduplicate
    items = [dict(kind='shirts',box=[0,i/20,.5,(i+.5)/20],detection_score=.9-i*.01) for i in range(15)]
    assert len(deduplicate(items)) == 12
    assert len(deduplicate(items,limit=32)) == 15


def test_strict_fit_never_returns_other_or_uncertain_cuts():
    from ai.vision.garment_fit import filter_fit
    from ai.vision.outfit_styles import styles_for
    products = [dict(id='labelled',title='Blue wide-leg jeans'),
                dict(id='skinny',title='Blue skinny jeans'),
                dict(id='visual',title='Blue jeans'),
                dict(id='uncertain',title='Another blue jeans'),
                dict(id='missing',title='Unknown jeans')]
    prototypes = np.eye(len(styles_for('jeans')))
    vectors = {'visual':np.array([1.,0,0,0,0,0]), 'uncertain':np.array([1.,.999,0,0,0,0])}
    result = filter_fit(products,'jeans','baggy',vectors,prototypes)
    assert [item['id'] for item in result] == ['labelled','visual']
    assert [item['style_match_source'] for item in result] == ['product_title','visual_model']
    assert filter_fit(products,'jeans','flared',vectors,prototypes) == []


def test_fit_query_and_explicit_labels_do_not_turn_slim_into_baggy():
    from ai.vision.garment_fit import query_fit, labelled_fit
    assert query_fit('blue baggy jeans') == ('jeans','baggy')
    assert query_fit('black skinny trousers') == ('trousers','skinny')
    assert query_fit('blue jeans') == (None,None)
    assert query_fit('baggy and skinny jeans') == (None,None)
    assert labelled_fit({'title':'Slim fit blue jeans'}) == ('slim','product_title')
    assert labelled_fit({'fit':'baggy','title':'Blue jeans'}) == ('baggy','catalogue_label')


def test_store_fit_filter_precedes_limit_and_does_not_fall_back(context):
    client,store,encoder = context
    records = [{'title':'Blue Skinny Jeans','article_type':'Jeans','category':'Bottoms','color':'Blue','source':'test'},
               {'title':'Blue Baggy Jeans','article_type':'Jeans','category':'Bottoms','color':'Blue','source':'test'},
               {'title':'Blue Straight Jeans','article_type':'Jeans','category':'Bottoms','color':'Blue','source':'test'}]
    store.add(records,[Image.new('RGB',(20,20),'blue')]*3)
    response = client.post('/api/discovery/search',data={'text':'blue baggy jeans','limit':'1'})
    assert response.status_code == 200
    assert [item['title'] for item in response.json()['results']] == ['Blue Baggy Jeans']
    assert response.json()['applied_filters']['style'] == 'baggy'
    assert client.post('/api/discovery/search',data={'text':'blue flared jeans'}).json()['results'] == []
    assert len(client.post('/api/discovery/search',data={'text':'blue jeans'}).json()['results']) == 3
    parts = [{'kind':'jeans','color':'blue','style':'baggy','box':[0,0,1,1]}]
    response = client.post('/api/discovery/search-outfit',data={'parts':json.dumps(parts)},files={'image':('jeans.jpg',jpeg(),'image/jpeg')})
    group = response.json()['groups'][0]
    assert group['strict_fit']
    assert [item['title'] for item in group['results']] == ['Blue Baggy Jeans']


@pytest.mark.parametrize('kind', list(__import__('ai.vision.outfit_detector',fromlist=['KINDS']).KINDS))
def test_every_product_type_uses_strict_selected_style(context,kind):
    from ai.vision.outfit_detector import KINDS
    from ai.vision.outfit_styles import styles_for
    client,store,_ = context
    label,category = KINDS[kind]
    styles = styles_for(kind)
    records = [{'title':f'Reference {label} A','article_type':label,'category':category,'color':'Blue','source':'test','style':styles[0]},
               {'title':f'Reference {label} B','article_type':label,'category':category,'color':'Blue','source':'test','style':styles[1]}]
    store.add(records,[Image.new('RGB',(20,20),'blue')]*2)
    parts = [{'kind':kind,'color':'blue','style':styles[0],'box':[0,0,1,1]}]
    response = client.post('/api/discovery/search-outfit',data={'parts':json.dumps(parts)},files={'image':('piece.jpg',jpeg(),'image/jpeg')})
    assert response.status_code == 200
    group = response.json()['groups'][0]
    assert group['strict_style']
    assert [item['title'] for item in group['results']] == [f'Reference {label} A']
    assert group['results'][0]['matched_style'] == styles[0]
    parts[0]['style'] = styles[2]
    response = client.post('/api/discovery/search-outfit',data={'parts':json.dumps(parts)},files={'image':('piece.jpg',jpeg(),'image/jpeg')})
    assert response.json()['groups'][0]['results'] == []


@pytest.mark.parametrize('query,expected',[
    ('black oversized jacket',('jackets','oversized')),
    ('white platform sneakers',('sneakers','platform')),
    ('brown cross-body handbag',('handbags','crossbody')),
    ('silver digital watch',('watches','digital')),
    ('blue midi dress',('dresses','midi')),
    ('blue backpack',(None,None)),
])
def test_text_style_filter_is_contextual_for_other_product_types(query,expected):
    from ai.vision.garment_fit import query_fit
    assert query_fit(query) == expected


def test_visual_style_filter_rejects_conflicting_labels_and_weak_predictions():
    from ai.vision.garment_fit import filter_fit
    products = [dict(id='explicit',title='White formal sneakers'),
                dict(id='strong',title='White sneakers'),dict(id='weak',title='White sneakers')]
    vectors = {'strong':np.array([0,0,0,1.]),'weak':np.array([1.,.999,0,0])}
    result = filter_fit(products,'sneakers','platform',vectors,np.eye(4))
    assert [row['id'] for row in result] == ['strong']


def test_compound_types_and_styles_are_not_rewritten_as_colors():
    from backend.app.services.search_constraints import corrected_query_tokens, constraints_for
    assert corrected_query_tokens('blue oversized tank top') == ['blue','oversized','tank','top']
    assert constraints_for('blue oversized tank top') == ({'tank_tops'},{'blue'})
    assert constraints_for('white mini dress') == ({'dresses'},{'white'})
    assert constraints_for('blue wide leg jeans') == ({'jeans'},{'blue'})


def test_accessory_consensus_corrects_belt_without_overriding_weak_or_unrelated_votes():
    from ai.vision.outfit_detector import refine_accessory_kind,KIND_PROMPTS
    scores = np.full(len(KIND_PROMPTS),.1)
    scores[list(KIND_PROMPTS).index('belts')] = .34
    prediction = {'kind':'belts','score':.75,'margin':.146}
    assert refine_accessory_kind('handbags',prediction,scores,1.5) == 'belts'
    assert refine_accessory_kind('handbags',{**prediction,'margin':.03},scores,1.5) == 'handbags'
    assert refine_accessory_kind('handbags',prediction,scores,.3) == 'handbags'
    assert refine_accessory_kind('jackets',prediction,scores,1.5) == 'jackets'
    scores[list(KIND_PROMPTS).index('handbags')] = .5
    assert refine_accessory_kind('handbags',prediction,scores,1.5) == 'handbags'
