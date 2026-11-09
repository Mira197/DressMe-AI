"""Local multi-garment and color detection, without inferring catalogue gender."""
import base64
import io
import hashlib
from copy import deepcopy
from collections import OrderedDict
from pathlib import Path
from threading import RLock

import numpy as np
from PIL import ImageOps

from ai.vision.fashion_encoder import get_fashion_encoder, normalized
from ai.vision.outfit_styles import styles_for, style_prompt, select_style

DETECTOR_ID = 'IDEA-Research/grounding-dino-tiny'
DETECTOR_REVISION = 'a2bb814dd30d776dcf7e30523b00659f4f141c71'
KINDS = {
    'jackets': ('jacket', 'Outerwear'), 'blazers': ('blazer', 'Outerwear'),
    'coats': ('coat', 'Outerwear'), 'tshirts': ('t-shirt', 'Tops'),
    'shirts': ('shirt', 'Tops'), 'sweaters': ('sweater', 'Tops'),
    'jeans': ('jeans', 'Bottoms'), 'trousers': ('trousers', 'Bottoms'),
    'shorts': ('shorts', 'Bottoms'), 'skirts': ('skirt', 'Bottoms'),
    'dresses': ('dress', 'Dresses'), 'shoes': ('shoes', 'Shoes'),
    'sneakers': ('sneakers', 'Shoes'), 'boots': ('boots', 'Shoes'),
    'sandals': ('sandals', 'Shoes'), 'slippers': ('slippers', 'Shoes'),
    'bags': ('bag', 'Accessories'), 'hats': ('hat', 'Accessories'),
    'watches': ('watch', 'Accessories'),
    'hoodies': ('hoodie', 'Tops'), 'sweatshirts': ('sweatshirt', 'Tops'),
    'cardigans': ('cardigan', 'Tops'), 'blouses': ('blouse', 'Tops'),
    'tank_tops': ('tank top', 'Tops'), 'kurtas': ('kurta', 'Tops'),
    'leggings': ('leggings', 'Bottoms'), 'track_pants': ('track pants', 'Bottoms'),
    'capris': ('capri pants', 'Bottoms'), 'heels': ('heels', 'Shoes'),
    'flats': ('flat shoes', 'Shoes'), 'loafers': ('loafers', 'Shoes'),
    'backpacks': ('backpack', 'Accessories'), 'handbags': ('handbag', 'Accessories'),
    'wallets': ('wallet', 'Accessories'), 'belts': ('belt', 'Accessories'),
    'caps': ('cap', 'Accessories'), 'sunglasses': ('sunglasses', 'Accessories'),
    'scarves': ('scarf', 'Accessories'), 'gloves': ('gloves', 'Accessories'),
    'socks': ('socks', 'Accessories'), 'necklaces': ('necklace', 'Accessories'),
    'earrings': ('earrings', 'Accessories'), 'bracelets': ('bracelet', 'Accessories'),
    'rings': ('ring', 'Accessories'), 'pendants': ('pendant', 'Accessories'),
}
COLORS = ['black', 'white', 'blue', 'navy', 'grey', 'brown', 'beige', 'red',
          'green', 'yellow', 'pink', 'purple', 'orange', 'cream', 'silver', 'gold',
          'multicolor', 'charcoal', 'khaki', 'magenta', 'teal', 'maroon', 'olive']
PROFILE = 'bo5-fashion-v2.7'
FOOTWEAR = {'shoes', 'sneakers', 'boots', 'sandals', 'slippers', 'heels', 'flats', 'loafers'}
SMALL_ACCESSORIES = {'watches', 'earrings', 'necklaces', 'pendants', 'bracelets', 'rings'}


def capabilities():
    from ai.vision.catalogue_head import load_head
    learned = load_head()
    from ai.vision.real_photo_head import load_heads
    real_heads = load_heads()
    return {'profile': PROFILE, 'detector': DETECTOR_ID, 'revision': DETECTOR_REVISION,
            'supported_types': {kind: label for kind, (label, _) in KINDS.items()},
            'supported_styles': {kind: styles_for(kind) for kind in KINDS},
            'categories': {kind: category for kind, (_, category) in KINDS.items()},
            'colors': COLORS, 'human_review': True, 'correction_memory': 'exact_image', 'max_pieces': 12, 'gender_inference': False,
            'trained_type_classes': learned[0] if learned else [],
            'real_photo_heads': {task: {'dataset':'Fashionpedia','allowed_labels':config['allowed_labels']} for task,(_,config) in real_heads.items()}}


def detection_prompts():
    # Short prompts prevent late labels being silently lost at the text-token limit.
    groups = [[label for label, category in KINDS.values() if category in categories]
              for categories in [{'Tops', 'Bottoms', 'Dresses', 'Outerwear'}, {'Shoes'}, {'Accessories'}]]
    return ['. '.join(group[offset:offset+12])+'.' for group in groups
            for offset in range(0, len(group), 12)]


def label_kind(label):
    from backend.app.services.search_constraints import types_in, TYPE_CHILDREN
    exact = next((kind for kind, (name, _) in KINDS.items() if name == str(label).strip().lower()), None)
    if exact:
        return exact
    found = types_in(str(label).replace(' - ', '-')) & KINDS.keys()
    # Prefer a specific accessory/shoe over the generic parent in compound labels.
    for parent, children in TYPE_CHILDREN.items():
        if found & children:
            found.discard(parent)
    return next((key for key in KINDS if key in found), None)
TOP_PROMPTS = {
    'shirts': ['a button-up shirt with a collar and buttons down the front',
               'a woven button-down shirt', 'a long or short sleeved collared dress shirt'],
    'tshirts': ['a cotton t-shirt with a round neckline',
                'a crew neck or v-neck tee shirt without front buttons', 'a casual jersey t-shirt'],
}
KIND_PROMPTS = {
    kind: [f'a photo of a {label}', f'a {label} fashion product']
    for kind, (label, _) in KINDS.items()
}
KIND_PROMPTS['watches'] = ['a wristwatch with a dial and a wrist strap',
                           'a close-up product photo of a wrist watch']


def refine_watch_kind(original, scores):
    """Correct a watch only when it beats every supported garment by a clear margin."""
    ranking = np.argsort(-scores)
    candidate = list(KIND_PROMPTS)[int(ranking[0])]
    margin = float(scores[ranking[0]] - scores[ranking[1]])
    if candidate == 'watches' and float(scores[ranking[0]]) >= .25 and margin >= .04:
        return 'watches', margin
    return original, margin


def refine_accessory_kind(original, learned, semantic_scores, aspect_ratio):
    """Correct accessory confusions only with two strong independent votes."""
    family = {'bags','handbags','backpacks','wallets','belts'}
    if original not in family or not learned or learned.get('kind') not in family:
        return original
    if learned.get('score',0) < .7 or learned.get('margin',0) < .12:
        return original
    order = np.argsort(-semantic_scores)
    candidate = list(KIND_PROMPTS)[int(order[0])]
    margin = float(semantic_scores[order[0]]-semantic_scores[order[1]])
    if (candidate != learned['kind'] or float(semantic_scores[order[0]]) < .25 or margin < .04):
        return original
    # A hanging bag strap is not a separate belt. Restrict automatic belt
    # corrections to a compact rolled belt or a horizontal worn belt.
    if candidate == 'belts' and aspect_ratio < .85:
        return original
    return candidate


def select_top_kind(original, scores):
    """Keep the detector's label when the crop comparison is ambiguous."""
    order = np.argsort(-scores)
    margin = float(scores[order[0]] - scores[order[1]])
    candidate = list(TOP_PROMPTS)[int(order[0])]
    return (candidate if margin >= .015 else original), margin


def crop_box(image, bounds):
    if len(bounds) != 4 or not all(np.isfinite(x) and 0 <= x <= 1 for x in bounds):
        raise ValueError('Crop bounds must be four numbers between 0 and 1.')
    left, top, right, bottom = bounds
    width, height = image.size
    box = (int(left * width), int(top * height), int(right * width), int(bottom * height))
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError('The garment crop is empty.')
    return image.crop(box)


def iou(left, right):
    x1, y1 = max(left[0], right[0]), max(left[1], right[1])
    x2, y2 = min(left[2], right[2]), min(left[3], right[3])
    intersection = max(0, x2-x1) * max(0, y2-y1)
    area_left = (left[2]-left[0]) * (left[3]-left[1])
    area_right = (right[2]-right[0]) * (right[3]-right[1])
    return intersection / max(area_left + area_right - intersection, 1e-8)


def proposal_groups(items):
    groups = []
    for item in sorted(items, key=lambda row: row.get('detection_score', 0), reverse=True):
        group = next((group for group in groups if iou(item['box'], group[0]['box']) >= .85), None)
        if group is None:
            groups.append([item])
        else:
            group.append(item)
    return groups


def resolve_proposal(group, learned):
    selected = group[0]
    if learned and learned['score'] >= .65 and learned['margin'] >= .015:
        supported = [item for item in group if item['kind'] == learned['kind']]
        if supported:
            selected = max(supported, key=lambda item: item.get('detection_score', 0))
    return {**selected, 'proposal_kinds': sorted({item['kind'] for item in group})}


def group_watch_components(items):
    """A verified whole watch owns its contained dial and strap detections.

    Cropped leather straps resemble wallets/bags/pants in isolation. Spatial
    containment is required: nearby accessories and surrounding clothes remain.
    """
    def area(item):
        left, top, right, bottom = item['box']
        return max(0, right-left)*max(0, bottom-top)

    def verified(item):
        return item['kind'] == 'watches' and (
            item.get('detection_score', 0) >= .5
            or (item.get('type_refined') and item.get('type_margin', 0) >= .04)
            or (item.get('learned_kind') == 'watches'
                and item.get('learned_type_score', 0) >= .45
                and item.get('learned_type_margin', 0) >= .08))

    result = [dict(item) for item in items]
    watches = sorted([index for index, item in enumerate(result) if verified(item)],
                     key=lambda index: area(result[index]), reverse=True)
    removed = set()
    for index in watches:
        if index in removed:
            continue
        watch = result[index]
        left, top, right, bottom = watch['box']
        for other_index, part in enumerate(result):
            if other_index == index or other_index in removed:
                continue
            x, y, z, w = part['box']
            intersection = max(0, min(right,z)-max(left,x))*max(0, min(bottom,w)-max(top,y))
            part_area = area(part)
            ratio = part_area/max(area(watch), 1e-8)
            if part_area <= 0 or intersection/part_area < .9:
                continue
            if ratio > (1 if part['kind'] == 'watches' else .8):
                continue
            removed.add(other_index)
            watch['component_count'] = watch.get('component_count', 1)+part.get('component_count', 1)
    return [item for index, item in enumerate(result) if index not in removed]


def consolidate_outfit_parts(items):
    """Use containment and independent type evidence to reject object fragments."""
    result = [dict(item) for item in items]
    removed = set()
    bags = {'bags', 'handbags', 'backpacks'}
    outer = {'jackets', 'hoodies', 'sweatshirts', 'coats', 'blazers', 'cardigans'}

    def area(item):
        a, b, c, d = item['box']
        return max(0, c-a)*max(0, d-b)

    def inside(part, whole):
        a, b, c, d = part['box']
        x, y, z, w = whole['box']
        return max(0, min(c,z)-max(a,x))*max(0, min(d,w)-max(b,y))/max(area(part), 1e-8)

    for index, part in enumerate(result):
        if part['kind'] in bags:
            for other_index, whole in enumerate(result):
                if (other_index != index and whole['kind'] in bags
                        and area(whole) > area(part)*1.15 and inside(part, whole) >= .92):
                    removed.add(index)
                    whole['component_count'] = whole.get('component_count', 1)+1
                    break
        # Reject a low-confidence shoe covering an entire layered outfit only
        # when actual shoes, a top and pants have independently been localized.
        if part['kind'] in FOOTWEAR and part.get('detection_score', 0) < .35:
            others = [other for j, other in enumerate(result) if j != index
                      and inside(other, part) > .9 and area(other) < area(part)*.85]
            if (part['box'][3]-part['box'][1] > .65
                    and any(row['kind'] in FOOTWEAR for row in others)
                    and any(row['kind'] in outer for row in others)
                    and any(row['kind'] in {'jeans', 'trousers'} for row in others)):
                removed.add(index)
        for other_index, whole in enumerate(result):
            if other_index == index or whole['kind'] not in outer or inside(part, whole) < .95:
                continue
            if (part['kind'] == 'scarves' and part.get('learned_kind') in outer
                    and part.get('learned_type_score', 0) >= .65
                    and part['box'][3]-part['box'][1] > (whole['box'][3]-whole['box'][1])*.65
                    and part.get('learned_kind') in whole.get('proposal_kinds', [])):
                # A long side panel confirmed as outerwear belongs to the
                # already localized jacket; keep its full box and inner top.
                whole.update(kind=part['learned_kind'], category=KINDS[part['learned_kind']][1],
                             type_refined=True)
                removed.add(index)
            if (part['kind'] == 'gloves' and part.get('detection_score', 0) < .35
                    and part.get('color') == whole.get('color')
                    and area(part) < area(whole)*.08):
                removed.add(index)
    return [item for index, item in enumerate(result) if index not in removed]


def deduplicate(items, limit=12):
    groups = {'jeans': 'pants', 'trousers': 'pants', 'tshirts': 'shirt', 'shirts': 'shirt',
              'shoes': 'footwear', 'sneakers': 'footwear', 'boots': 'footwear',
              'sandals': 'footwear', 'slippers': 'footwear',
              'jackets': 'outer', 'blazers': 'outer', 'coats': 'outer'}
    groups.update({kind: 'footwear' for kind in FOOTWEAR})
    groups.update({'hoodies': 'knit', 'sweatshirts': 'knit', 'sweaters': 'knit',
                   'blouses': 'shirt',
                   'bags': 'bag', 'handbags': 'bag', 'backpacks': 'bag',
                   'hats': 'hat', 'caps': 'hat', 'trousers': 'pants',
                   'track_pants': 'pants', 'leggings': 'pants', 'capris': 'pants'})
    items = sorted(items, key=lambda x: x.get('detection_score', 0), reverse=True)
    result = []
    for item in items:
        duplicate = next((old for old in result if groups.get(old['kind'], old['kind']) ==
                         groups.get(item['kind'], item['kind']) and iou(old['box'], item['box']) > .65), None)
        if duplicate is None:
            result.append(item)
        elif duplicate['kind'] in ['trousers', 'shoes', 'bags', 'hats'] and item['kind'] not in ['trousers', 'shoes', 'bags', 'hats'] and item.get('detection_score', 0) >= duplicate.get('detection_score', 0) - .12:
            result[result.index(duplicate)] = item
    return sorted(result[:limit] if limit is not None else result, key=lambda item: (item['box'][1], item['box'][0]))


def group_footwear(items, vectors, color_evidence=None):
    """Join at most two nearby, visually similar shoes into one outfit slot."""
    used, result = set(), []
    # A detector may emit the whole pair as well as boxes for individual shoes.
    for index, item in enumerate(items):
        if item['kind'] not in FOOTWEAR:
            continue
        a, b, c, d = item['box']
        area = (c-a)*(d-b)
        for other_index, other in enumerate(items):
            if other_index == index or other['kind'] != item['kind']:
                continue
            x, y, z, w = other['box']
            ratio = ((z-x)*(w-y))/max(area, 1e-8)
            intersection = max(0, min(c, z)-max(a, x))*max(0, min(d, w)-max(b, y))
            if 1.5 <= ratio <= 3.2 and intersection/max(area, 1e-8) > .9 and float(vectors[index] @ vectors[other_index]) >= .85:
                used.add(index)
                break
    for index, item in enumerate(items):
        if index in used:
            continue
        item = dict(item)
        if item['kind'] in FOOTWEAR:
            left, top, right, bottom = item['box']
            width, height = right-left, bottom-top
            candidates = []
            for other_index in range(index+1, len(items)):
                other = items[other_index]
                if other_index in used or other['kind'] not in FOOTWEAR:
                    continue
                if item['kind'] != other['kind'] and 'shoes' not in [item['kind'], other['kind']]:
                    continue
                x1, y1, x2, y2 = other['box']
                other_width, other_height = x2-x1, y2-y1
                if min(width, other_width, height, other_height) <= 0:
                    continue
                similar_size = .4 <= width/other_width <= 2.5 and .4 <= height/other_height <= 2.5
                near_level = abs((top+bottom-y1-y2)/2) <= .65*max(height, other_height)
                gap = max(0, max(left, x1)-min(right, x2))
                nearby = gap <= .8*max(width, other_width)
                similarity = float(vectors[index] @ vectors[other_index])
                shared_color = False
                if color_evidence and index in color_evidence and other_index in color_evidence:
                    color, margin = color_evidence[index]
                    other_color, other_margin = color_evidence[other_index]
                    shared_color = color == other_color and min(margin, other_margin) >= .025
                # Front/side views of one shoe can have lower embedding similarity.
                # Relax only when both individual crops clearly agree on color.
                threshold = .72 if shared_color else .85
                if similar_size and near_level and nearby and similarity >= threshold:
                    candidates.append((similarity, other_index))
            if candidates:
                _, other_index = max(candidates)
                other = items[other_index]
                used.add(other_index)
                item['box'] = [min(left, other['box'][0]), min(top, other['box'][1]),
                               max(right, other['box'][2]), max(bottom, other['box'][3])]
                if item['kind'] == 'shoes':
                    item['kind'] = other['kind']
                item['grouped_count'] = 2
                if color_evidence and index in color_evidence and other_index in color_evidence:
                    if color_evidence[index][0] == color_evidence[other_index][0]:
                        item['pair_color'] = color_evidence[index][0]
        result.append(item)
    return result


def secondary_color(image, primary, scores, mono_score):
    """Propose a contrasting second color only with visual and pixel evidence."""
    families = [{'blue', 'navy'}, {'grey', 'silver'}, {'white', 'cream'}, {'brown', 'beige', 'gold'}]
    same_family = next((family for family in families if primary in family), {primary})
    # Interior pixels reduce white studio backgrounds around a product.
    rgb = np.asarray(image.convert('RGB').resize((64, 64)), dtype=np.float32)/255
    rgb = rgb[10:54, 10:54]
    value, low = rgb.max(axis=-1), rgb.min(axis=-1)
    saturation = (value-low)/np.maximum(value, 1e-6)
    masks = {
        'white': (low > .78) & (saturation < .15),
        'black': value < .22,
        'grey': (saturation < .15) & (value >= .22) & (value < .78),
        'blue': (rgb[..., 2]-rgb[..., 0] > .07) & (rgb[..., 2]-rgb[..., 1] > .02),
        'red': (rgb[..., 0]-rgb[..., 1] > .15) & (rgb[..., 0]-rgb[..., 2] > .1),
        'green': (rgb[..., 1]-rgb[..., 0] > .08) & (rgb[..., 1]-rgb[..., 2] > .03),
        'yellow': (rgb[..., 0] > .6) & (rgb[..., 1] > .5) & (rgb[..., 2] < .4),
    }
    candidates = [color for color, mask in masks.items() if color not in same_family and mask.mean() >= .12]
    if not candidates:
        return ''
    selected = max(candidates, key=lambda color: float(scores[COLORS.index(color)]))
    return selected if float(scores[COLORS.index(selected)])-mono_score >= .015 else ''


def preview(image):
    thumbnail = image.copy()
    thumbnail.thumbnail((220, 240))
    raw = io.BytesIO()
    thumbnail.save(raw, format='JPEG', quality=85)
    return 'data:image/jpeg;base64,' + base64.b64encode(raw.getvalue()).decode()


def watch_strap_colors(image):
    """Conservative brown-leather correction for upright, full product watches.

    Require brown evidence on BOTH strap ends, excluding the white background
    and metallic case. Other watch layouts retain the model suggestion.
    """
    if image.height < image.width * 1.2:
        return None
    rgb = np.asarray(image.convert('RGB').resize((100, 160)), dtype=np.float32) / 255
    straps = [rgb[5:35, 30:70], rgb[120:155, 30:70]]
    for strap in straps:
        red, green, blue = strap.transpose(2, 0, 1)
        value = strap.max(axis=-1)
        saturation = (value - strap.min(axis=-1)) / np.maximum(value, 1e-6)
        brown = ((red > green * 1.12) & (green > blue * 1.08)
                 & (red - green > .06) & (red - blue > .055)
                 & (value > .12) & (value < .8) & (saturation > .2))
        if float(brown.mean()) < .55:
            return None
    dial = rgb[55:100, 30:70]
    black_share = float((dial.max(axis=-1) < .27).mean())
    return {'color': 'brown', 'secondary_color': 'black' if black_share > .5 else '',
            'color_method': 'watch_strap_pixels', 'color_uncertain': True}


def select_color(image, scores):
    ranking = np.argsort(-scores)
    selected = int(ranking[0])
    rgb = np.asarray(image.convert('RGB'), dtype=np.float32) / 255
    value = rgb.max(axis=-1)
    saturation = (value - rgb.min(axis=-1)) / np.maximum(value, 1e-6)
    # Dark neutral fabric can be confused with navy by CLIP. Use pixel evidence
    # only for this ambiguity; do not turn saturated navy fabric into black.
    neutral_dark = float(((value < .25) & (saturation < .4)).mean())
    if COLORS[selected] in ['navy', 'blue', 'grey'] and neutral_dark > .4:
        selected = COLORS.index('black')
    if COLORS[selected] in ['navy', 'blue', 'grey', 'charcoal']:
        height, width = value.shape
        central_value = value[int(height*.2):max(1,int(height*.8)), int(width*.2):max(1,int(width*.8))]
        central_sat = saturation[int(height*.2):max(1,int(height*.8)), int(width*.2):max(1,int(width*.8))]
        fabric = (central_value > .025) & (central_value < .85)
        dark_share = float(((central_value < .28) & (central_sat < .45) & fabric).sum())/max(int(fabric.sum()), 1)
        if dark_share > .55:
            selected = COLORS.index('black')
    # Use the interior of the garment, reducing wall/background and skin pixels.
    # Restrict corrections to close blue/grey comparisons, never other colors.
    if COLORS[selected] in ['blue', 'grey']:
        height, width = rgb.shape[:2]
        center = rgb[int(height*.2):max(int(height*.8), int(height*.2)+1),
                     int(width*.25):max(int(width*.75), int(width*.25)+1)]
        red, green, blue = center[..., 0], center[..., 1], center[..., 2]
        brightness = center.max(axis=-1)
        usable = (brightness > .15) & (brightness < .95)
        denominator = max(int(usable.sum()), 1)
        blue_share = float((usable & (blue-red > .045) & (blue-green > .015)).sum()) / denominator
        neutral_share = float((usable & (center.max(axis=-1)-center.min(axis=-1) < .045)).sum()) / denominator
        blue_id, grey_id = COLORS.index('blue'), COLORS.index('grey')
        if abs(float(scores[blue_id]-scores[grey_id])) < .06:
            if blue_share > .35:
                selected = blue_id
            elif neutral_share > .75 and blue_share < .1:
                selected = grey_id
    # A weak cream prediction should not override predominantly neutral-white
    # material. Warm ivory/cream retains its visible yellow tint.
    if COLORS[selected] == 'cream' and float(scores[selected]-scores[COLORS.index('white')]) < .04:
        height, width = rgb.shape[:2]
        center = rgb[int(height*.15):max(1,int(height*.85)), int(width*.15):max(1,int(width*.85))]
        value = center.max(axis=-1)
        sat = (value-center.min(axis=-1))/np.maximum(value, 1e-6)
        light = (value > .6) & (sat < .18)
        if (float(light.mean()) > .55 and float(np.median(sat[light])) < .12
                and float(np.median((center[...,0]-center[...,2])[light])) < .055):
            selected = COLORS.index('white')
    return selected, ranking


class OutfitDetector:
    def __init__(self):
        import torch
        from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
        self.torch = torch
        self.lock = RLock()
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        cache = Path(__file__).resolve().parents[2] / 'models' / 'outfit_detector' / DETECTOR_REVISION
        source = str(cache) if (cache / 'model.safetensors').is_file() else DETECTOR_ID
        options = {'local_files_only': True} if source != DETECTOR_ID else {'revision': DETECTOR_REVISION}
        self.processor = AutoProcessor.from_pretrained(source, **options)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(source, **options).to(self.device).eval()
        self.model.config.disable_custom_kernels = True
        self.prototype_cache = {}
        self.analysis_cache = OrderedDict()

    def detect(self, image):
        image = ImageOps.exif_transpose(image).convert('RGB')
        items = []
        with self.lock, self.torch.inference_mode():
            for prompt in detection_prompts():
                inputs = self.processor(images=image, text=prompt, return_tensors='pt',
                                        size={'shortest_edge': 640, 'longest_edge': 1024}).to(self.device)
                outputs = self.model(**inputs)
                detections = self.processor.post_process_grounded_object_detection(
                    outputs, inputs.input_ids, box_threshold=.28, text_threshold=.23,
                    target_sizes=[image.size[::-1]])[0]
                labels = detections.get('text_labels', detections.get('labels', []))
                for label, box, score in zip(labels, detections['boxes'], detections['scores']):
                    kind = label_kind(label)
                    if kind is None or (kind in SMALL_ACCESSORIES and float(score) < .35):
                        continue
                    box = box.detach().cpu().numpy() / np.array([image.width, image.height, image.width, image.height])
                    box = np.clip(box, 0, 1).tolist()
                    if (box[2]-box[0]) * (box[3]-box[1]) < (.0004 if kind in SMALL_ACCESSORIES else .002):
                        continue
                    items.append({'kind': kind, 'category': KINDS[kind][1], 'box': box,
                                  'detection_score': float(score)})
        return sorted(items, key=lambda item: item['detection_score'], reverse=True)[:128]

    def analyze(self, image, refresh=False):
        image = ImageOps.exif_transpose(image).convert('RGB')
        from ai.vision.outfit_review import load_review, image_quality
        reviewed = load_review(image)
        if reviewed is not None:
            items = [{**part, 'id':str(index), 'category':KINDS[part['kind']][1],
                      'preview':preview(crop_box(image,part['box'])), 'review_confirmed':True,
                      'type_uncertain':False, 'color_uncertain':False, 'style_uncertain':False,
                      'needs_review':False, 'review_reasons':[]} for index,part in enumerate(reviewed)]
            return {'items':items, **capabilities(), 'feedback_applied':True,
                    'quality_warnings':image_quality(image),
                    'message':'Using your saved corrections for this exact image.'}
        identity = hashlib.sha256(PROFILE.encode() + str(image.size).encode() + image.tobytes()).hexdigest()
        # Coalesce duplicate development-mode uploads without retaining originals.
        with self.lock:
            if not refresh and identity in self.analysis_cache:
                self.analysis_cache.move_to_end(identity)
                return deepcopy(self.analysis_cache[identity])
            result = self._analyze(image)
            self.analysis_cache[identity] = result
            while len(self.analysis_cache) > 4:
                self.analysis_cache.popitem(last=False)
            return deepcopy(result)

    def _analyze(self, image):
        items = self.detect(image)
        if not items:
            from ai.vision.outfit_review import image_quality
            return {'items': [], **capabilities(), 'feedback_applied':False, 'quality_warnings':image_quality(image),
                    'message': 'No garment or supported accessory was detected with sufficient confidence. You can add a piece manually.'}
        encoder = get_fashion_encoder()
        with self.lock:
            # Scores from disjoint text prompts are not directly comparable. Merge
            # near-identical regions before suppression, using a learned vote only
            # among labels that the localizer actually proposed for that region.
            from ai.vision.catalogue_head import predict_kind, supported_refinement
            groups = proposal_groups(items)
            if any(len(group) > 1 for group in groups):
                vectors = encoder.images([crop_box(image, group[0]['box']) for group in groups])
                items = [resolve_proposal(group, predict_kind(vector)) for group, vector in zip(groups, vectors)]
            items = deduplicate(items, limit=32)
            footwear_indices = [index for index, item in enumerate(items) if item['kind'] in FOOTWEAR]
            if len(footwear_indices) >= 2:
                crops = [crop_box(image, items[index]['box']) for index in footwear_indices]
                vectors = encoder.images(crops)
                evidence = {}
                for index, piece, vector in zip(footwear_indices, crops, vectors):
                    kind = items[index]['kind']
                    if kind not in self.prototype_cache:
                        self.prototype_cache[kind] = encoder.texts([f'a {color} {KINDS[kind][0]}' for color in COLORS])
                    scores = self.prototype_cache[kind] @ vector
                    selected, _ = select_color(piece, scores)
                    evidence[index] = (COLORS[selected], float(scores[selected]-np.delete(scores, selected).max()))
                items = group_footwear(items, dict(zip(footwear_indices, vectors)), evidence)
            for index, item in enumerate(items):
                piece = crop_box(image, item['box'])
                vector = encoder.images([piece])[0]
                kind = item['kind']
                if kind != 'watches':
                    if 'watch_check' not in self.prototype_cache:
                        prompts = [prompt for values in KIND_PROMPTS.values() for prompt in values]
                        vectors = encoder.texts(prompts).reshape(len(KIND_PROMPTS), 2, -1).mean(axis=1)
                        self.prototype_cache['watch_check'] = normalized(vectors)
                    checked, margin = refine_watch_kind(kind, self.prototype_cache['watch_check'] @ vector)
                    if checked != kind:
                        item.update(detector_kind=kind, kind=checked, category=KINDS[checked][1],
                                    type_refined=True, type_margin=margin)
                        kind = checked
                if kind in TOP_PROMPTS:
                    if 'top_types' not in self.prototype_cache:
                        prompts = [prompt for values in TOP_PROMPTS.values() for prompt in values]
                        vectors = encoder.texts(prompts).reshape(2, 3, -1).mean(axis=1)
                        self.prototype_cache['top_types'] = normalized(vectors)
                    type_scores = self.prototype_cache['top_types'] @ vector
                    kind, margin = select_top_kind(kind, type_scores)
                    item.update(kind=kind, category=KINDS[kind][1], type_margin=margin,
                                type_uncertain=margin < .015)
                from ai.vision.catalogue_head import predict_kind, supported_refinement
                learned = predict_kind(vector)
                if learned and learned['kind'] in KINDS:
                    item.update(learned_kind=learned['kind'], learned_type_score=learned['score'],
                                learned_type_margin=learned['margin'])
                    refined = supported_refinement(kind, learned)
                    if 'watch_check' in self.prototype_cache:
                        refined = refine_accessory_kind(refined,learned,self.prototype_cache['watch_check'] @ vector,piece.width/max(piece.height,1))
                    if refined != kind:
                        item.update(detector_kind=kind, kind=refined, category=KINDS[refined][1],
                                    type_refined=True, type_uncertain=False)
                        kind = refined
                if kind not in self.prototype_cache:
                    self.prototype_cache[kind] = encoder.texts([f'a {color} {KINDS[kind][0]}' for color in COLORS])
                scores = self.prototype_cache[kind] @ vector
                color_index, _ = select_color(piece, scores)
                if item.get('pair_color') in COLORS:
                    color_index = COLORS.index(item['pair_color'])
                # Margins refer to the selected label, including pixel corrections.
                alternatives = np.delete(scores, color_index)
                color_margin = float(scores[color_index] - alternatives.max())
                item.update(id=str(index), color=COLORS[color_index], preview=preview(piece),
                            color_score=float(scores[color_index]),
                            color_margin=color_margin, color_uncertain=color_margin < .015)
                item['secondary_color'] = ''
                if kind in KINDS:
                    key = ('secondary', kind, item['color'])
                    if key not in self.prototype_cache:
                        self.prototype_cache[key] = encoder.texts([
                            f'a {item["color"]} and {color} {KINDS[kind][0]}' for color in COLORS])
                    secondary_scores = self.prototype_cache[key] @ vector
                    item['secondary_color'] = secondary_color(piece, item['color'], secondary_scores, float(scores[color_index]))
        # Refinement can turn overlapping Jacket and Watch boxes into two Watches.
        # Run suppression again using the corrected types before returning cards.
        items = deduplicate(consolidate_outfit_parts(group_watch_components(items)))
        for index, item in enumerate(items):
            if item['kind'] == 'watches':
                correction = watch_strap_colors(crop_box(image, item['box']))
                if correction:
                    item['model_color'] = item['color']
                    item['model_color_score'] = item.pop('color_score',None)
                    item['model_color_margin'] = item.pop('color_margin',None)
                    item.update(correction)
            piece = crop_box(image, item['box'])
            kind = item['kind']
            styles = styles_for(kind)
            final_vector = encoder.images([piece])[0]
            from ai.vision.real_photo_head import verify_kind, predict_style
            verification = verify_kind(kind,final_vector,item.get('learned_kind'),item.get('learned_type_score',0),item.get('learned_type_margin',0))
            if verification:
                item.update(real_type_label=verification['label'], real_type_agrees=verification['agrees'], real_type_margin=verification['margin'])
            if styles:
                key = ('style', kind)
                if key not in self.prototype_cache:
                    self.prototype_cache[key] = encoder.texts([style_prompt(KINDS[kind][0], style) for style in styles])
                item.update(select_style(kind, self.prototype_cache[key] @ final_vector))
                real_style = predict_style(kind,final_vector,baseline_style=item['style'])
                if real_style:
                    item.update(real_style_label=real_style['label'], real_style_margin=real_style['margin'],
                                style_uncertain=real_style['label'] != item['style'])
            item['id'] = str(index)
        from ai.vision.outfit_review import assess_piece, image_quality
        items = [assess_piece(item,{kind:category for kind,(_,category) in KINDS.items()}) for item in items]
        return {'items': items, 'feedback_applied':False, 'quality_warnings':image_quality(image), **capabilities(),
                'message': 'Check the suggested types and colors. Choose a catalogue target manually to filter products. Only visible garments are detected.'}


_detector = None
_load_lock = RLock()


def get_outfit_detector():
    global _detector
    with _load_lock:
        if _detector is None:
            _detector = OutfitDetector()
        return _detector
