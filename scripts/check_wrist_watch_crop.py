"""Inspect type evidence on the reported low-resolution wristwatch crop."""
import json
import sys
from pathlib import Path
from threading import RLock

import numpy as np
from PIL import Image

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'DressMe-AI'))
from ai.vision.fashion_encoder import get_fashion_encoder, normalized
from ai.vision.outfit_detector import KIND_PROMPTS, OutfitDetector

source = Path('C:/Users/kasrawi/AppData/Local/Temp/codex-clipboard-79677798-a6a2-468a-93f0-26004ebcd7f9.png')
image = Image.open(source).convert('RGB').crop((51, 69, 234, 245))
image.save(root / 'work/wrist-watch-reference.png')
encoder = get_fashion_encoder()
prompts = [prompt for values in KIND_PROMPTS.values() for prompt in values]
prototypes = normalized(encoder.texts(prompts).reshape(len(KIND_PROMPTS), 2, -1).mean(axis=1))
scores = prototypes @ encoder.images([image])[0]
ranking = [{'kind': list(KIND_PROMPTS)[int(index)], 'score': float(scores[index])} for index in np.argsort(-scores)[:5]]
print(json.dumps(ranking, indent=2), flush=True)
detector = object.__new__(OutfitDetector)
detector.lock = RLock(); detector.prototype_cache = {}
detector.detect = lambda picture: [{'kind': 'jackets', 'category': 'Outerwear', 'box': [0, 0, 1, 1]}]
result = detector._analyze(image)
assert result['items'][0]['kind'] == 'watches', result
for item in result['items']:
    item.pop('preview', None)
report = {'top_candidates': ranking, 'forced_jacket_result': result}
(root / 'outputs/wrist-watch-check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2), flush=True)
