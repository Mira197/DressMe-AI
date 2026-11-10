"""Editable zero-shot style suggestions; catalogue type remains separate."""
import numpy as np

STYLE_GROUPS = [
    ({'jeans','trousers','track_pants','capris','leggings'}, ['baggy','straight','slim','skinny','bootcut','flared']),
    ({'shorts'}, ['cargo','denim','tailored','athletic']),
    ({'jackets','hoodies','sweatshirts','sweaters','cardigans','coats','blazers'}, ['oversized','regular fit','cropped','fitted']),
    ({'shirts','tshirts','blouses','tank_tops','kurtas'}, ['oversized','regular fit','fitted','cropped']),
    ({'skirts','dresses'}, ['maxi','midi','mini']),
    ({'shoes','sneakers','boots','sandals','slippers','heels','flats','loafers'}, ['sporty','casual','formal','platform']),
    ({'bags','handbags','backpacks','wallets'}, ['shoulder','crossbody','tote','clutch','backpack']),
    ({'watches'}, ['analog','digital','sport']),
    ({'hats','caps'}, ['baseball','beanie','bucket','wide brim']),
    ({'sunglasses'}, ['aviator','round','rectangular','cat eye']),
    ({'belts'}, ['leather','woven','chain']),
    ({'scarves'}, ['knitted','silk','woven']),
    ({'gloves'}, ['leather','knitted','sport']),
    ({'socks'}, ['ankle','crew','knee high']),
    ({'necklaces','earrings','bracelets','rings','pendants'}, ['minimalist','statement','chain','beaded']),
]

def styles_for(kind):
    return next((styles for kinds, styles in STYLE_GROUPS if kind in kinds), [])

def style_prompt(kind_label, style):
    # Short fashion labels match CLIP's training captions better than long
    # anatomical descriptions (which can overemphasize the hem alone).
    descriptions = {'baggy':'wide leg baggy', 'straight':'straight leg',
                    'slim':'slim fit', 'skinny':'skinny', 'bootcut':'bootcut',
                    'flared':'flared'}
    return f'a photo of {descriptions.get(style, style)} {kind_label}'


def select_style(kind, scores):
    styles = styles_for(kind)
    if len(styles) != len(scores) or len(styles) < 2:
        return {'style':'', 'style_uncertain':True}
    order = np.argsort(-scores)
    margin = float(scores[order[0]]-scores[order[1]])
    return {'style':styles[int(order[0])], 'style_score':float(scores[order[0]]),
            'style_margin':margin, 'style_uncertain':margin < .015}
