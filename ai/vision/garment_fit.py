"""Strict product-style filtering: explicit labels first, confident visual vote otherwise."""
import numpy as np
from ai.vision.outfit_styles import styles_for, STYLE_GROUPS
from backend.app.services.search_constraints import words, types_in, TYPE_CHILDREN

STYLE_KINDS = set().union(*(kinds for kinds, _ in STYLE_GROUPS))
FIT_KINDS = STYLE_KINDS  # Backwards-compatible name for existing callers.
FIT_TERMS = {'baggy':['baggy','wide leg','wideleg'], 'straight':['straight','straight leg'],
             'slim':['slim','slim fit'], 'skinny':['skinny'],
             'bootcut':['bootcut','boot cut'], 'flared':['flared','flare','bell bottom']}

STYLE_ALIASES = {
    **FIT_TERMS,
    'oversized':['oversized','oversize','over sized'],
    'regular fit':['regular fit','regular-fit'],
    'cropped':['cropped','crop'], 'fitted':['fitted','bodycon'],
    'maxi':['maxi','long length'], 'midi':['midi'], 'mini':['mini','mini length'],
    'sporty':['sporty','sport','sports','athletic','running','training'],
    'sport':['sport','sporty','sports'], 'analog':['analog','analogue'],
    'shoulder':['shoulder'], 'crossbody':['crossbody','cross body','cross-body'],
    'wide brim':['wide brim','wide brimmed'], 'cat eye':['cat eye','cat-eye'],
    'knitted':['knitted','knit'], 'knee high':['knee high','knee-high'],
}


def fits_in(text, kind=None):
    sentence = ' '+' '.join(words(str(text or '')))+' '
    options = styles_for(kind) if kind else list(FIT_TERMS)
    return {style for style in options if any(
        ' '+' '.join(words(term))+' ' in sentence
        for term in STYLE_ALIASES.get(style,[style]))}


def query_fit(text):
    kinds = types_in(text) & STYLE_KINDS
    for parent,children in TYPE_CHILDREN.items():
        if kinds & children:
            kinds.discard(parent)
    if len(kinds) != 1:
        return None,None
    kind = next(iter(kinds))
    styles = fits_in(text,kind)
    # A plain type name is not an explicit style request.
    if kind == 'backpacks':
        styles.discard('backpack')
    return (kind,next(iter(styles))) if len(styles)==1 else (None,None)


def labelled_fit(product, kind=None):
    for field in ['fit','style']:
        explicit = fits_in(product.get(field,''),kind)
        if explicit:
            return (next(iter(explicit)) if len(explicit)==1 else 'ambiguous'), 'catalogue_label'
    title = fits_in(product.get('title',''),kind)
    if title:
        return (next(iter(title)) if len(title)==1 else 'ambiguous'), 'product_title'
    return None,None


def filter_fit(products, kind, requested, vectors, prototypes):
    result = []
    styles = styles_for(kind)
    for product in products:
        label,source = labelled_fit(product,kind)
        margin = None
        if label is None:
            vector = vectors.get(product['id'])
            if vector is None or prototypes is None:
                continue
            vector = np.asarray(vector,dtype=np.float32)
            scores = prototypes @ (vector/max(float(np.linalg.norm(vector)),1e-8))
            order = np.argsort(-scores)
            label = styles[int(order[0])]
            margin = float(scores[order[0]]-scores[order[1]])
            from ai.vision.real_photo_head import predict_style
            learned = predict_style(kind,vector,baseline_style=label,requested_style=requested)
            if learned:
                if learned['label'] != label:
                    continue  # Model disagreement is not a reliable hard style filter.
                if label == requested:
                    result.append({**product,'matched_style':requested,'style_match_source':'visual_model_and_real_photos',
                                   'style_match_margin':margin})
                continue
            # A slight style preference cannot justify a hard catalogue label.
            if margin < .015:
                continue
            source = 'visual_model'
        if label == requested:
            result.append({**product,'matched_style':requested,'style_match_source':source,
                           'style_match_margin':margin})
    return result
