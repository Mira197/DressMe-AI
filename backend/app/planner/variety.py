"""BO6 variety uses existing garment IDs, never generates new outfits."""
from collections import Counter


def base_items(item_ids, garments):
    return sorted(item for item in item_ids if garments[item]['category'] in ('top', 'bottom', 'dress'))


def summary(assignments, garments):
    counts = Counter()
    for assignment in assignments:
        selected = next(o for o in assignment['options'] if o['outfit_id'] == assignment['selected_outfit_id'])
        counts[tuple(base_items(selected['item_ids'], garments))] += 1
    return {'definition': 'main_garment_ids_v1', 'distinct_bases': len(counts),
            'reuses': sum(max(0, count - 1) for count in counts.values()),
            'repeat_penalty': 15}
