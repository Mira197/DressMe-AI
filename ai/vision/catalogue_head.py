"""Learned cosine-centroid type classifier; supports, never replaces, localization."""
from functools import lru_cache
from pathlib import Path
import hashlib
import numpy as np

MODEL_PATH = Path(__file__).resolve().parents[2] / 'models/bo5/catalogue-type-head.npz'


def split_for_image(raw):
    # Identical photo content can never leak across train/validation/test splits.
    bucket = int(hashlib.sha256(raw).hexdigest()[:8], 16) % 100
    return 'train' if bucket < 70 else 'validation' if bucket < 85 else 'test'


def fit_centroids(vectors, labels, minimum=5):
    names = sorted({label for label in labels if labels.count(label) >= minimum})
    if not names:
        raise ValueError('Not enough labelled real photos to train the type head')
    centroids = np.stack([np.mean([vector for vector, label in zip(vectors, labels) if label == name], axis=0) for name in names])
    norms = np.linalg.norm(centroids, axis=1, keepdims=True)
    if np.any(norms < 1e-8):
        raise ValueError('Invalid training centroid')
    return names, (centroids / norms).astype(np.float32)


@lru_cache(maxsize=1)
def load_head():
    if not MODEL_PATH.is_file():
        return None
    with np.load(MODEL_PATH, allow_pickle=False) as model:
        names = model['labels'].tolist(); centroids = model['centroids'].copy()
    if centroids.ndim != 2 or len(names) != len(centroids) or not np.isfinite(centroids).all():
        raise ValueError('Invalid BO5 type model')
    return names, centroids


def predict_kind(vector):
    model = load_head()
    if model is None or model[1].shape[1] != len(vector) or len(model[0]) < 2:
        return None
    names, centroids = model
    vector = np.asarray(vector, dtype=np.float32)
    scores = centroids @ (vector / max(float(np.linalg.norm(vector)), 1e-8))
    order = np.argsort(-scores)
    return {'kind': names[int(order[0])], 'score': float(scores[order[0]]),
            'margin': float(scores[order[0]]-scores[order[1]])}


def supported_refinement(current, prediction):
    # Only closely related classes with a strong learned margin may be changed.
    families = [{'shirts', 'tshirts', 'blouses', 'tank_tops'},
                {'hoodies', 'sweaters', 'sweatshirts', 'cardigans'},
                {'jeans', 'trousers', 'leggings', 'track_pants', 'capris'},
                {'shoes', 'sneakers', 'heels', 'flats', 'loafers', 'boots', 'sandals', 'slippers'},
                {'bags', 'backpacks', 'handbags'}, {'hats', 'caps'}]
    if prediction and prediction['score'] >= .65 and prediction['margin'] >= .12:
        if any(current in family and prediction['kind'] in family for family in families):
            return prediction['kind']
    return current
