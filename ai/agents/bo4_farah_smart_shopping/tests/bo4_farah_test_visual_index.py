"""BO4 isolation tests. Synthetic vectors; SDK memory tests run if installed."""
from types import SimpleNamespace as NS
import os
import pytest
from ai.agents.bo4_farah_smart_shopping.bo4_farah_visual_index import BO4VisualIndex,COLLECTION,SCHEMA


def vector(axis=0):
    result=[0.0]*512;result[axis]=1.0
    return result


class FakeClient:
    """Explicit test double, not a Qdrant integration test."""
    def __init__(self):
        self.collections={'other_bo':{}}
        self.config={}
    def collection_exists(self,name):return name in self.collections
    def create_collection(self,collection_name,vectors_config):
        assert collection_name==COLLECTION
        self.collections[collection_name]={};self.config[collection_name]=vectors_config
    def get_collection(self,name):return NS(config=NS(params=NS(vectors=self.config[name])))
    def upsert(self,collection_name,points,wait):
        assert collection_name==COLLECTION and wait
        self.collections[collection_name].update({point.id:point for point in points})
    def matches(self,point,query_filter):
        return all(point.payload.get(condition.key) in condition.match.any if hasattr(condition.match,'any') else
                   point.payload.get(condition.key)==condition.match.value for condition in query_filter.must)
    def query_points(self,collection_name,query,query_filter,limit,with_payload,with_vectors):
        assert with_payload and not with_vectors
        points=[NS(payload=p.payload,score=sum(a*b for a,b in zip(p.vector,query)))
                for p in self.collections[collection_name].values() if self.matches(p,query_filter)]
        return NS(points=sorted(points,key=lambda p:-p.score)[:limit])
    def delete(self,collection_name,points_selector,wait):
        self.collections[collection_name]={key:p for key,p in self.collections[collection_name].items()
                                           if not self.matches(p,points_selector.filter)}


@pytest.fixture(params=['fake','sdk_memory'])
def index(request,monkeypatch):
    if request.param=='sdk_memory':
        sdk=pytest.importorskip('qdrant_client',reason='qdrant-client missing; installation requires approval')
        client=sdk.QdrantClient(':memory:')
        value=BO4VisualIndex(client)
    else:
        client=FakeClient();value=BO4VisualIndex(client)
        models=NS(**{name:lambda **kwargs:NS(**kwargs) for name in
            ['VectorParams','Filter','FieldCondition','MatchValue','MatchAny','PointStruct','FilterSelector']},Distance=NS(COSINE='Cosine'))
        monkeypatch.setattr(value,'_models',lambda:models)
    value.ensure_collection()
    yield value
    if hasattr(client,'close'):client.close()


def put(index,owner='alice',item='blazer',axis=0,category='outerwear',**kwargs):
    return index.upsert_embedding(owner_id=owner,item_id=item,embedding=vector(axis),category=category,
                                  image_reference='bo4/image-reference',**kwargs)


def test_owner_isolation_update_delete_top_k(index):
    first=put(index)
    assert first!=put(index,owner='bob')
    put(index,item='shirt',axis=1,category='tops')
    rows=index.search_embedding(owner_id='alice',embedding=vector(),top_k=1)
    assert [r['item_id'] for r in rows]==['blazer'] and rows[0]['cosine_similarity']==pytest.approx(1)
    assert index.search_embedding(owner_id='nobody',embedding=vector())==[]
    assert index.update_embedding(owner_id='alice',item_id='blazer',embedding=vector(2),category='outerwear',
        image_reference='replacement',metadata={'color':'beige'})==first
    rows=index.search_embedding(owner_id='alice',embedding=vector(2),category='outerwear')
    assert rows[0]['image_reference']=='replacement' and rows[0]['metadata']=={'color':'beige'}
    index.delete(owner_id='bob',item_id='blazer')
    assert len(index.search_embedding(owner_id='alice',embedding=vector()))==2
    index.delete(owner_id='alice',item_id='blazer')
    assert [r['item_id'] for r in index.search_embedding(owner_id='alice',embedding=vector())]==['shirt']


@pytest.mark.parametrize('bad',[[],[1.0]*511,[0.0]*512,[float('nan')]*512,[float('inf')]*512,[1.0]*512])
def test_invalid_embeddings(index,bad):
    with pytest.raises(ValueError):index.search_embedding(owner_id='alice',embedding=bad)
    with pytest.raises(ValueError):index.upsert_embedding(owner_id='alice',item_id='x',embedding=bad,
        category='tops',image_reference='ref')


def test_invalid_filters_and_metadata(index):
    for owner in ['',None,' '*3]:
        with pytest.raises(ValueError):index.search_embedding(owner_id=owner,embedding=vector())
        with pytest.raises(ValueError):index.delete(owner_id=owner,item_id='x')
    for k in [0,51,True]:
        with pytest.raises(ValueError):index.search_embedding(owner_id='alice',embedding=vector(),top_k=k)
    with pytest.raises(ValueError):put(index,metadata={'owner_id':'bob'})
    with pytest.raises(ValueError):put(index,metadata={'source':b'no image bytes'})
    with pytest.raises(ValueError):put(index,category='invented')


def test_schema_mismatch_never_recreates(index):
    if isinstance(index.client,FakeClient):
        index.client.config[COLLECTION].size=384
    else:
        # Separate memory database only, no existing collection is modified.
        from qdrant_client import QdrantClient,models
        client=QdrantClient(':memory:')
        client.create_collection(COLLECTION,vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE))
        index=BO4VisualIndex(client)
    with pytest.raises(ValueError):index.ensure_collection()
    assert index.client.get_collection(COLLECTION).config.params.vectors.size==384


def test_other_collections_untouched(index):
    if isinstance(index.client,FakeClient):
        before=dict(index.client.collections['other_bo'])
        put(index);index.delete(owner_id='alice',item_id='blazer')
        assert index.client.collections['other_bo']==before
    else:
        from qdrant_client import models
        # Sentinel exists only in this fresh, disposable in-memory client.
        index.client.create_collection('other_bo',vectors_config=models.VectorParams(size=3,distance=models.Distance.DOT))
        index.client.upsert('other_bo',points=[models.PointStruct(id=1,vector=[1.,0.,0.],payload={'sentinel':True})])
        before=index.client.retrieve('other_bo',[1],with_vectors=True)
        put(index);index.delete(owner_id='alice',item_id='blazer')
        assert index.client.retrieve('other_bo',[1],with_vectors=True)==before


def test_bad_client_cannot_leak_other_owner(index,monkeypatch):
    monkeypatch.setattr(index.client,'query_points',lambda **kwargs:NS(points=[
        NS(payload={'owner_id':'bob','schema':SCHEMA,'encoder_model':'openai/clip-vit-base-patch32'},score=1.0)]))
    with pytest.raises(RuntimeError,match='isolation_failure'):
        index.search_embedding(owner_id='alice',embedding=vector())


def test_client_failure_is_not_a_fake_empty_result(index,monkeypatch):
    def failed(**kwargs):raise ConnectionError('synthetic client failure')
    monkeypatch.setattr(index.client,'query_points',failed)
    with pytest.raises(ConnectionError):index.search_embedding(owner_id='alice',embedding=vector())


def test_injected_encoder_uses_local_image(index):
    from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
    image=next((BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample').rglob('*.jpg'),None)
    if image is None:pytest.skip('No local sample JPEG')
    calls=[]
    index.encoder=lambda path:(calls.append(path) or vector())
    index.index_image(owner_id='development',item_id='reference',image_path=image,category='tops',image_reference='reference-only')
    assert index.search_image(owner_id='development',image_path=image)[0]['item_id']=='reference'
    assert len(calls)==2


@pytest.mark.skipif(os.environ.get('BO4_FARAH_RUN_VISUAL_INTEGRATION')!='1',reason='Real offline CLIP is opt-in')
def test_actual_clip_and_memory_qdrant():
    import hashlib
    sdk=pytest.importorskip('qdrant_client')
    from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT
    from ai.agents.bo4_farah_smart_shopping.vision.bo4_farah_clip_adapter import OfflineClipEncoder
    pictures=sorted((BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample').rglob('*.jpg'))[:2]
    if len(pictures)!=2:pytest.skip('Two real local sample JPEGs unavailable')
    before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in pictures]
    client=sdk.QdrantClient(':memory:')
    try:
        value=BO4VisualIndex(client,encoder=OfflineClipEncoder().load())
        value.ensure_collection()
        for i,picture in enumerate(pictures):
            value.index_image(owner_id='development-reference',item_id=f'reference-{i}',image_path=picture,
                category='unknown',image_reference=f'local-reference-{i}',metadata={'source':'polyvore_reference_not_user_possessions'})
        rows=value.search_image(owner_id='development-reference',image_path=pictures[0],top_k=2)
        assert rows[0]['item_id']=='reference-0' and rows[0]['cosine_similarity']==pytest.approx(1,abs=1e-5)
        assert value.search_image(owner_id='different-owner',image_path=pictures[0])==[]
        print({'real_clip_qdrant_scores':[row['cosine_similarity'] for row in rows]})
    finally:
        client.close()
    assert before==[hashlib.sha256(p.read_bytes()).hexdigest() for p in pictures]


def test_authorized_snapshot_filter_excludes_stale_points(index):
    put(index,item='stale')
    put(index,item='current',axis=1)
    rows=index.search_embedding(owner_id='alice',embedding=vector(),top_k=1,item_ids=['current'])
    assert [row['item_id'] for row in rows]==['current']
