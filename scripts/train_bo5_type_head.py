"""Fit and evaluate a catalogue type head on frozen FashionCLIP embeddings.

This trains a classifier, not the Grounding DINO box detector. No pseudo boxes.
Run with the API stopped, because local Qdrant has a single owner.
"""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

from ai.vision.catalogue_head import MODEL_PATH, split_for_image, fit_centroids
from ai.vision.outfit_detector import KINDS
from backend.app.services.discovery import DiscoveryStore, COLLECTION, IMAGE_DIR
from backend.app.services.search_constraints import types_in


def train():
    store = DiscoveryStore()
    try:
        count = store.client.count(COLLECTION, exact=True).count
        points, _ = store.client.scroll(COLLECTION, limit=max(1, count), with_vectors=True)
    finally:
        store.client.close()
    samples = []
    kind_cache = {}
    for point in points:
        payload = point.payload
        article = payload.get('article_type') or payload['title']
        if article not in kind_cache:
            kind_cache[article] = types_in(article) & KINDS.keys()
        kinds = kind_cache[article]
        if len(kinds) != 1:
            continue
        path = IMAGE_DIR / f'{point.id}.jpg'
        if not path.is_file():
            continue
        # Hash normalized image pixels; JPEG metadata cannot defeat duplicate grouping.
        from PIL import Image
        with Image.open(path) as image:
            normalized_photo = image.convert('RGB').resize((60,80)).tobytes()
        samples.append({'id': str(point.id), 'label': next(iter(kinds)),
                        'split': split_for_image(normalized_photo), 'vector': point.vector})
    training = [row for row in samples if row['split'] == 'train']
    names, centroids = fit_centroids([row['vector'] for row in training], [row['label'] for row in training])
    report = {'created_at': datetime.now(timezone.utc).isoformat(),
              'model': 'Frozen FashionCLIP + learned cosine-centroid classifier',
              'localization_model_retrained': False, 'trained_classes': names,
              'split_strategy': '70/15/15 by hash of normalized photo pixels; identical images stay together',
              'training_counts': dict(Counter(row['label'] for row in training)),
              'limitations': 'Catalogue metadata labels; low-resolution product photos. Not a benchmark on real-world outfits or bounding boxes.',
              'evaluation': {}}
    for split in ['validation', 'test']:
        rows = [row for row in samples if row['split'] == split]
        supported = [row for row in rows if row['label'] in names]
        scores = np.asarray([row['vector'] for row in supported]) @ centroids.T
        predicted = [names[index] for index in scores.argmax(axis=1)] if supported else []
        correct = [guess == row['label'] for row, guess in zip(supported, predicted)]
        recalls = [np.mean([ok for row, ok in zip(supported, correct) if row['label'] == name])
                   for name in names if any(row['label'] == name for row in supported)]
        report['evaluation'][split] = {'samples': len(rows), 'supported_samples': len(supported),
                                      'top1_accuracy': float(np.mean(correct)) if correct else None,
                                      'macro_recall': float(np.mean(recalls)) if recalls else None}
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(MODEL_PATH, labels=np.asarray(names), centroids=centroids)
    (MODEL_PATH.parent / 'training-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    output = Path(__file__).resolve().parents[2] / 'outputs'
    output.mkdir(exist_ok=True)
    (output / 'bo5-type-model-training.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    (MODEL_PATH.parent / 'split-manifest.json').write_text(json.dumps([{key: value for key, value in row.items() if key != 'vector'} for row in samples], indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    train()
