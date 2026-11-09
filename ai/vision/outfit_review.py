"""Prediction review policy and exact-image human correction memory.

Scores are model similarities/heuristics, never calibrated probabilities.
Corrections are local annotations, not training or gender inference.
"""
import hashlib
import json
import logging
from pathlib import Path
from threading import RLock
from uuid import uuid4
from datetime import datetime, timezone
import numpy as np
from PIL import ImageOps

REVIEW_DIR = Path(__file__).resolve().parents[2] / 'data/processed/outfit-feedback'
_lock = RLock()
logger = logging.getLogger(__name__)


def image_key(image):
    image = ImageOps.exif_transpose(image).convert('RGB')
    return hashlib.sha256(str(image.size).encode()+image.tobytes()).hexdigest()


def save_review(image, parts):
    identity = image_key(image)
    record = {'version':1, 'image_key':identity, 'updated_at':datetime.now(timezone.utc).isoformat(),
              'parts':parts, 'source':'user_confirmed'}
    with _lock:
        REVIEW_DIR.mkdir(parents=True,exist_ok=True)
        target = REVIEW_DIR / (identity+'.json')
        # Keep the previous annotations available when resetting/replacing.
        if target.is_file():
            try:
                previous = json.loads(target.read_text(encoding='utf-8'))
                record['previous_parts'] = previous.get('parts') or previous.get('previous_parts')
            except (OSError,ValueError,AttributeError):
                pass
        temporary = REVIEW_DIR / (identity+'.'+uuid4().hex+'.tmp')
        try:
            temporary.write_text(json.dumps(record,indent=2),encoding='utf-8')
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return record


def load_review(image):
    identity = image_key(image)
    with _lock:
        target = REVIEW_DIR / (identity+'.json')
        if not target.is_file():
            return None
        try:
            record = json.loads(target.read_text(encoding='utf-8'))
            if record.get('version') != 1 or record.get('image_key') != identity:
                return None
            parts = record.get('parts')
            if not isinstance(parts,list) or len(parts) > 12:
                return None
            # Revalidate saved annotations; corrupt files cannot break inference.
            from backend.app.api.discovery import OutfitPart, validate_styles
            checked = [OutfitPart.model_validate(part) for part in parts]
            validate_styles(checked)
            from ai.vision.outfit_detector import crop_box
            for part in checked:
                crop_box(image,part.box)
            return [part.model_dump() for part in checked]
        except (OSError,ValueError,TypeError,AttributeError):
            logger.warning('Ignoring an unreadable outfit correction record')
            return None


def image_quality(image):
    rgb = np.asarray(image.convert('RGB').resize((64,64)),dtype=np.float32)/255
    warnings = []
    if min(image.size) < 128:
        warnings.append('Low-resolution photo: small details and colors may be unreliable.')
    if float(rgb.mean()) < .07:
        warnings.append('Very dark photo: use better lighting before relying on colors.')
    if float(rgb.std()) < .015:
        warnings.append('Very little visible detail: try a sharper, closer product photo.')
    return warnings


def assess_piece(item, categories):
    result = dict(item)
    reasons = []
    score = item.get('detection_score')
    learned_kind = item.get('learned_kind')
    learned_score = item.get('learned_type_score',0)
    learned_margin = item.get('learned_type_margin',0)
    strong_agreement = ((learned_kind == item['kind'] and learned_score >= .65 and learned_margin >= .08)
                        or item.get('real_type_agrees') is True)
    verified_watch = item['kind'] == 'watches' and item.get('type_refined') and item.get('type_margin',0) >= .04
    low_detection = score is not None and score < .4 and not strong_agreement and not verified_watch
    conflict = (learned_kind in categories and learned_score >= .65 and learned_margin >= .08
                and categories[learned_kind] != categories[item['kind']])
    if low_detection:
        reasons.append('Weak object localization; confirm that this crop contains a complete product.')
    if conflict:
        reasons.append('The detector and catalogue classifier disagree about this object type.')
    if item.get('real_type_agrees') is False:
        reasons.append('The classifier trained on real outfit photos suggests a different product family; confirm this crop.')
        conflict = True
    if low_detection or conflict:
        result['type_uncertain'] = True
    if result.get('type_uncertain') and not reasons:
        reasons.append('Similar garment types are difficult to distinguish in this crop.')
    if result.get('color_uncertain'):
        reasons.append('Color is ambiguous under this lighting or crop.')
    if result.get('style_uncertain'):
        reasons.append('Style or fit is a suggestion; check the visible shape.')
    result['review_reasons'] = reasons
    result['needs_review'] = bool(reasons)
    result['review_exclude_default'] = bool(low_detection and conflict)
    return result
