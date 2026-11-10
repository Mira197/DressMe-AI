"""Persistent local Qdrant catalogue, independent of PostgreSQL and cloud secrets."""
import numpy as np
from pathlib import Path
from threading import RLock
from uuid import uuid4
from datetime import datetime, timezone

from qdrant_client import QdrantClient, models

from ai.vision.fashion_encoder import DIMENSION, MODEL_ID, get_fashion_encoder
from backend.app.services.search_constraints import constraints_for, matches_constraints, genders_for, matches_gender, COLOR_TERMS

PROJECT_ROOT = Path(__file__).resolve().parents[3]
IMAGE_DIR = PROJECT_ROOT / "data" / "processed" / "discovery_images"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
STORE_DIR = PROJECT_ROOT / "qdrant_storage" / "bo5"
COLLECTION = "fashionclip_products_v1"
CATEGORIES = ["Tops", "Bottoms", "Dresses", "Outerwear", "Shoes", "Accessories"]




















class DiscoveryStore:
    def __init__(self, client=None, encoder=None):
        self.lock = RLock()
        # All client access is serialized below, including calls from import workers.
        self.client = client or QdrantClient(path=str(STORE_DIR), force_disable_check_same_thread=True)
        self.encoder = encoder
        self.fit_prototypes = {}
        if not self.client.collection_exists(COLLECTION):
            self.client.create_collection(COLLECTION, vectors_config=models.VectorParams(
                size=DIMENSION, distance=models.Distance.COSINE))

    def status(self):
        with self.lock:
            count = self.client.count(COLLECTION, exact=True).count
            points, _ = self.client.scroll(COLLECTION, limit=max(count, 1), with_vectors=False)
        return {"count": count, "model": MODEL_ID,
                "categories": sorted({p.payload['category'] for p in points}),
                "sources": sorted({p.payload['source'] for p in points})}

    def add(self, records, images):
        encoder = self.encoder or get_fashion_encoder()
        vectors = encoder.images(images)
        points = []
        for record, image, vector in zip(records, images, vectors):
            identity = record.get("id") or str(uuid4())
            # Point IDs and filenames are generated locally, never supplied as paths.
            from uuid import UUID
            UUID(identity)
            filename = f"{identity}.jpg"
            image.convert("RGB").save(IMAGE_DIR / filename, format="JPEG", quality=95)
            payload = {**record, "id": identity, "image": f"/api/discovery/images/{filename}"}
            points.append(models.PointStruct(id=identity, vector=vector.tolist(), payload=payload))
        with self.lock:
            existing = {str(point.id): point.payload for point in self.client.retrieve(
                COLLECTION, ids=[point.id for point in points], with_vectors=False)}
            for point in points:
                previous = existing.get(str(point.id), {})
                if previous.get('colors_corrected') or previous.get('color_locked') or previous.get('color_audit_version'):
                    for key in ['color', 'secondary_color', 'original_color', 'original_secondary_color', 'colors_corrected', 'colors_updated_at', 'color_origin', 'color_locked', 'color_review_required', 'color_audit_status', 'color_audit_version', 'color_audit_reason', 'suggested_color', 'suggested_secondary_color']:
                        if key in previous:
                            point.payload[key] = previous[key]
            self.client.upsert(COLLECTION, points=points, wait=True)
        return len(points)

    def catalogue(self, query='', category='', offset=0, limit=24, review_only=False):
        with self.lock:
            count = self.client.count(COLLECTION, exact=True).count
            points, _ = self.client.scroll(COLLECTION, limit=max(count, 1), with_vectors=False)
        normalized_query = ' '.join(query.split()).casefold()
        products = [point.payload for point in points if (not category or point.payload['category'] == category)
                    and (not review_only or point.payload.get('color_review_required'))
                    and normalized_query in ' '.join(point.payload['title'].split()).casefold()]
        products.sort(key=lambda product: (product['title'].casefold(), product['id']))
        return {'products': products[offset:offset+limit], 'total': len(products), 'offset': offset, 'limit': limit}

    def update_colors(self, identity, color='', secondary_color='', restore=False):
        from uuid import UUID
        UUID(identity)
        if not restore and (color not in COLOR_TERMS or (secondary_color and secondary_color not in COLOR_TERMS)):
            raise ValueError('Choose supported catalogue colors.')
        if not restore and color == secondary_color:
            raise ValueError('Primary and secondary colors must be different.')
        with self.lock:
            points = self.client.retrieve(COLLECTION, ids=[identity], with_vectors=False)
            if not points:
                raise KeyError(identity)
            payload = dict(points[0].payload)
            original = payload.get('original_color', payload.get('color', ''))
            original_secondary = payload.get('original_secondary_color', payload.get('secondary_color', ''))
            patch = {'original_color': original, 'original_secondary_color': original_secondary,
                     'color': original if restore else color,
                     'secondary_color': original_secondary if restore else secondary_color,
                     'colors_corrected': not restore,
                     'color_origin': 'manual', 'color_locked': True, 'color_review_required': False,
                     'color_audit_status': 'manual',
                     'colors_updated_at': datetime.now(timezone.utc).isoformat()}
            self.client.set_payload(COLLECTION, payload=patch, points=[identity], wait=True)
        return {**payload, **patch}

    def apply_color_audit(self, identity, proposal, version):
        from backend.app.services.color_audit import canonical_color
        with self.lock:
            points = self.client.retrieve(COLLECTION, ids=[identity], with_vectors=False)
            if not points:
                raise KeyError(identity)
            payload = points[0].payload
            manual = payload.get('color_locked') or (payload.get('colors_corrected') and payload.get('color_origin') != 'automatic')
            patch = {'color_audit_version': version, 'color_audit_reason': proposal['reason'],
                     'suggested_color': proposal['suggested_color'],
                     'suggested_secondary_color': proposal['suggested_secondary_color']}
            if manual:
                status = 'manual'
            elif proposal['apply']:
                secondary = proposal['suggested_secondary_color']
                changed = canonical_color(payload.get('color')) != proposal['suggested_color'] or (secondary and secondary != payload.get('secondary_color', ''))
                status = 'corrected' if changed else 'verified'
                if changed:
                    patch.update(original_color=payload.get('original_color', payload.get('color', '')),
                                 original_secondary_color=payload.get('original_secondary_color', payload.get('secondary_color', '')),
                                 color=proposal['suggested_color'], secondary_color=secondary,
                                 colors_corrected=True, color_origin='automatic', color_locked=False,
                                 colors_updated_at=datetime.now(timezone.utc).isoformat())
            else:
                status = 'review'
            patch.update(color_audit_status=status, color_review_required=status == 'review')
            self.client.set_payload(COLLECTION, payload=patch, points=[identity], wait=True)
        return {'status': status, 'color': patch.get('color', payload.get('color', ''))}

    def source_ids(self, source):
        with self.lock:
            count = self.client.count(COLLECTION, exact=True).count
            points, _ = self.client.scroll(COLLECTION, limit=max(count, 1), with_vectors=False)
        return {str(point.payload['source_id']) for point in points
                if point.payload.get('source') == source and point.payload.get('source_id') is not None}

    def search(self, text, image, category=None, limit=None, image_weight=0.7, required_color=None, secondary_color=None, style_kind=None, style=None):
        from ai.vision.garment_fit import FIT_KINDS, query_fit, labelled_fit, filter_fit
        from ai.vision.outfit_styles import styles_for, style_prompt
        from ai.vision.outfit_detector import KINDS
        from ai.vision.fashion_encoder import normalized
        inferred_kind, inferred_style = query_fit(text)
        style_kind, style = style_kind or inferred_kind, style or inferred_style
        strict_fit = style_kind in FIT_KINDS and bool(style)
        if strict_fit and style not in styles_for(style_kind):
            raise ValueError('Unsupported product style.')
        if required_color and required_color not in COLOR_TERMS:
            raise ValueError('Unknown required color.')
        if secondary_color and secondary_color not in COLOR_TERMS:
            raise ValueError('Unknown secondary color.')
        if self.status()['count'] == 0:
            raise ValueError("The catalogue is empty. Import products or add a garment first.")
        encoder = self.encoder or get_fashion_encoder()
        ranking_text = f'{text} with {secondary_color} details' if secondary_color else text
        vector = encoder.query(ranking_text, image, image_weight)
        filters = models.Filter(must=[models.FieldCondition(key="category",
                   match=models.MatchValue(value=category))]) if category else None
        with self.lock:
            available = self.client.count(COLLECTION, count_filter=filters, exact=True).count
            if available == 0:
                return []
            response = self.client.query_points(COLLECTION, query=vector.tolist(),
                       query_filter=filters, limit=available, with_payload=True)
        constraints = constraints_for(text)
        if required_color:
            constraints = (constraints[0], {required_color})
        genders = genders_for(text)
        results = [{**point.payload, "score": point.score} for point in response.points
                   if matches_constraints(point.payload, constraints) and matches_gender(point.payload, genders)]
        if strict_fit:
            unknown_ids = [product['id'] for product in results if labelled_fit(product,style_kind)[0] is None]
            vectors = {}
            prototypes = None
            if unknown_ids:
                with self.lock:
                    points = self.client.retrieve(COLLECTION,ids=unknown_ids,with_vectors=True,with_payload=False)
                vectors = {str(point.id):point.vector for point in points}
                with self.lock:
                    if style_kind not in self.fit_prototypes:
                        self.fit_prototypes[style_kind] = normalized(encoder.texts([
                            style_prompt(KINDS[style_kind][0],fit) for fit in styles_for(style_kind)]))
                    prototypes = self.fit_prototypes[style_kind]
            results = filter_fit(results,style_kind,style,vectors,prototypes)
        return results if limit is None else results[:limit]


_store = None
_store_lock = RLock()


def get_store():
    global _store
    with _store_lock:
        if _store is None:
            _store = DiscoveryStore()
        return _store
