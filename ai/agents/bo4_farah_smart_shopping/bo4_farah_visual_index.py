"""Owner-scoped CLIP retrieval, using the public Qdrant SDK only.

No client, server, encoder, collection or network is created on import. The
caller must supply an authenticated owner ID and an explicitly configured
client. This module is not an authentication boundary or a duplicate classifier.
"""
import json
import math
import uuid
from pathlib import Path

from .data.bo4_farah_polyvore_parquet_inspector import _local
from .scoring.bo4_farah_redundancy import validate_embedding

COLLECTION = 'dressme_bo4_farah_visual_clip_v1'
DIMENSION = 512
ENCODER = 'openai/clip-vit-base-patch32'
SCHEMA = 'bo4_visual_v1'
_METADATA_KEYS = {'title', 'color', 'pattern', 'silhouette', 'length', 'usage', 'style', 'source', 'provenance'}
_CATEGORIES = {'unknown', 'tops', 'bottoms', 'dresses', 'outerwear', 'footwear', 'bags', 'accessories'}


def _identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value)>256:
        raise ValueError('Nonempty bounded owner/item identifier required')
    return value


def _vector(values):
    result=list(validate_embedding(values, expected_dimension=DIMENSION))
    if not math.isclose(math.hypot(*result), 1.0, abs_tol=1e-5):
        raise ValueError('Expected normalized CLIP embedding')
    return result


class BO4VisualIndex:
    collection_name = COLLECTION

    def __init__(self, client, *, encoder=None):
        self.client=client
        self.encoder=encoder

    @staticmethod
    def _models():
        try:
            from qdrant_client import models
        except ImportError as error:
            raise RuntimeError('bo4_qdrant_client_not_installed') from error
        return models

    def _check_schema(self):
        config=self.client.get_collection(COLLECTION).config.params.vectors
        if isinstance(config, dict) or config.size!=DIMENSION or config.distance!=self._models().Distance.COSINE:
            raise ValueError('BO4 visual collection must use unnamed cosine 512D vectors')

    def ensure_collection(self):
        """Explicit setup; never recreate/delete or silently repair a collection."""
        models=self._models()
        if not self.client.collection_exists(COLLECTION):
            self.client.create_collection(collection_name=COLLECTION,
                vectors_config=models.VectorParams(size=DIMENSION, distance=models.Distance.COSINE))
        self._check_schema()

    def _filter(self, owner_id, *, item_id=None, category=None):
        models=self._models()
        pairs={'owner_id':_identifier(owner_id), 'schema':SCHEMA, 'encoder_model':ENCODER}
        if item_id is not None: pairs['item_id']=_identifier(item_id)
        if category is not None:
            if category not in _CATEGORIES: raise ValueError('Unknown garment category')
            pairs['category']=category
        return models.Filter(must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))
                                   for key,value in pairs.items()])

    def upsert_embedding(self, *, owner_id, item_id, embedding, category, image_reference, metadata=None):
        owner_id,item_id=_identifier(owner_id),_identifier(item_id)
        if category not in _CATEGORIES: raise ValueError('Known BO4 category required; use unknown explicitly')
        if not isinstance(image_reference,str) or not image_reference.strip() or len(image_reference)>2048:
            raise ValueError('Bounded image reference required, never image bytes')
        if image_reference.lower().startswith(('data:', 'file:')):
            raise ValueError('Use an opaque image reference, not inline data or file URI')
        metadata={} if metadata is None else metadata
        if not isinstance(metadata,dict) or set(metadata)-_METADATA_KEYS:
            raise ValueError('Unsupported visual metadata keys')
        # Keep payload small and JSON-only. Nested data cannot override owner/schema.
        try:
            encoded=json.dumps(metadata,allow_nan=False)
        except (TypeError,ValueError) as error:
            raise ValueError('Metadata must contain finite JSON values, not binary images') from error
        if len(encoded.encode('utf-8'))>8192: raise ValueError('Metadata size limit')
        vector=_vector(embedding)
        self._check_schema()
        point_id=str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps([SCHEMA,owner_id,item_id],ensure_ascii=True)))
        payload={'owner_id':owner_id,'item_id':item_id,'category':category,'image_reference':image_reference,
                 'metadata':metadata,'schema':SCHEMA,'encoder_model':ENCODER}
        point=self._models().PointStruct(id=point_id,vector=vector,payload=payload)
        self.client.upsert(collection_name=COLLECTION,points=[point],wait=True)
        return point_id

    def index_image(self, *, owner_id, item_id, image_path, category, image_reference, metadata=None):
        # Validate the owner before accessing images or loading the offline model.
        _identifier(owner_id);_identifier(item_id)
        return self.upsert_embedding(owner_id=owner_id,item_id=item_id,embedding=self._encode(image_path),
            category=category,image_reference=image_reference,metadata=metadata)

    def _encode(self, image_path):
        path=_local(Path(image_path))
        if not path.is_file(): raise FileNotFoundError('BO4 image missing')
        if self.encoder is None:
            from .vision.bo4_farah_clip_adapter import OfflineClipEncoder
            self.encoder=OfflineClipEncoder()
        return self.encoder(str(path))

    def search_image(self, *, owner_id, image_path, top_k=5, category=None, item_ids=None):
        _identifier(owner_id)
        return self.search_embedding(owner_id=owner_id,embedding=self._encode(image_path),
                                     top_k=top_k,category=category,item_ids=item_ids)

    def search_embedding(self, *, owner_id, embedding, top_k=5, category=None, item_ids=None):
        query_filter=self._filter(owner_id, category=category)
        if type(top_k) is not int or not 1<=top_k<=50: raise ValueError('top_k must be between 1 and 50')
        if item_ids is not None:
            if not isinstance(item_ids,(list,tuple)) or len(item_ids)>500:raise ValueError('Bounded item ID list required')
            selected=[_identifier(value) for value in item_ids]
            if not selected:return []
            models=self._models()
            query_filter.must.append(models.FieldCondition(key='item_id',match=models.MatchAny(any=selected)))
        vector=_vector(embedding)
        self._check_schema()
        response=self.client.query_points(collection_name=COLLECTION,query=vector,
            query_filter=query_filter,limit=top_k,with_payload=True,with_vectors=False)
        rows=[]
        for point in response.points:
            payload=point.payload or {}
            if (payload.get('owner_id')!=owner_id or payload.get('schema')!=SCHEMA
                    or payload.get('encoder_model')!=ENCODER
                    or category is not None and payload.get('category')!=category):
                raise RuntimeError('bo4_visual_owner_or_schema_isolation_failure')
            if not math.isfinite(point.score): raise ValueError('Nonfinite retrieval score')
            rows.append({'item_id':payload['item_id'],'category':payload['category'],
                'image_reference':payload['image_reference'],'metadata':payload.get('metadata',{}),
                'cosine_similarity':float(point.score)})
        return rows

    def delete(self, *, owner_id, item_id):
        selector=self._models().FilterSelector(filter=self._filter(owner_id,item_id=item_id))
        self._check_schema()
        self.client.delete(collection_name=COLLECTION,points_selector=selector,wait=True)

    # Full replacement uses the same deterministic owner/item ID; obsolete fields
    # are removed, rather than merged into a stale product payload.
    update_embedding = upsert_embedding
