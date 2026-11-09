"""Verified counterfactuals; never relax weather or occasion requirements."""
from time import perf_counter


def diagnose(request, contexts, visual_scores, wardrobe_provider, outfit_provider, calculate, budget=5.0):
    started = perf_counter()
    garments = wardrobe_provider.get_garments()
    names = {item['id']: item['name'] for item in garments}
    suggestions = []
    if set(request.excluded_item_ids) - names.keys():
        return suggestions

    def check(changes):
        remaining = budget - (perf_counter() - started)
        if remaining <= 0:
            return None
        changed = request.model_copy(update=changes)
        result = calculate(changed, contexts, visual_scores, wardrobe_provider=wardrobe_provider,
            outfit_provider=outfit_provider, max_solver_seconds=min(1.0, remaining / 2))
        return result if result['status'] in ('optimal', 'feasible') else None

    if request.mode == 'packing':
        relaxed = check({'max_pieces': min(100, len(garments))})
        if relaxed and relaxed['solver'].get('piece_optimisation_status') == 'OPTIMAL':
            minimum = len(relaxed['packing_item_ids'])
            if minimum > request.max_pieces:
                scope = 'toutes les activités dans les trois scénarios' if request.packing_scenarios else 'toutes les activités'
                suggestions.append(dict(id='packing-limit', title=f'Prévoir au moins {minimum} pièces',
                    description=f'{minimum} pièces suffisent pour couvrir {scope}, avec vos autres contraintes inchangées. Minimum prouvé pour les tenues candidates.',
                    changes={'max_pieces': minimum}, verified=True, minimum_proven=True))
    excluded = list(request.excluded_item_ids)
    trials = [[item] for item in excluded[:8]]
    if len(excluded) > 1:
        trials.append(excluded)
    for restored in trials:
        if len(suggestions) >= 3:
            break
        remaining = [item for item in excluded if item not in restored]
        if check({'excluded_item_ids': remaining}):
            label = ', '.join(names.get(item, item) for item in restored)
            suggestions.append(dict(id='restore-' + '-'.join(restored), title=f'Réinclure : {label}',
                description='Cet ajustement couvre toutes les activités sans changer la météo, les occasions ni la limite de bagage.',
                changes={'excluded_item_ids': remaining}, verified=True))
    return suggestions
