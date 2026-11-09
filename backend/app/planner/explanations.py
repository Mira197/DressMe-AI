"""Allowed factual summaries, computed from tool output rather than LLM guesses."""


def allowed_explanations(role, request, result):
    if role == 'context':
        if result.get('needs_input'):
            return ['Des informations météo manquent. Complétez la saisie avant la planification.']
        contexts = result.get('contexts', [])
        sources = {c['weather'].get('source') for c in contexts}
        if not contexts:
            return ['Aucun contexte météo exploitable n’est disponible.']
        if sources == {'manual'}:
            base = 'La météo saisie manuellement est utilisée pour les activités.'
        elif sources == {'open-meteo'}:
            base = 'Les prévisions Open-Meteo sont utilisées pour les activités.'
        elif sources == {'manual', 'open-meteo'}:
            base = 'Le contexte combine des prévisions Open-Meteo et des météos saisies manuellement.'
        else:
            base = 'Le contexte météo disponible est associé aux activités.'
        has_documents = any(c.get('sources') for c in contexts)
        return [base, base + (' Les conseils retrouvés sont consultables dans ce plan.' if has_documents else
                              ' Aucun conseil documentaire n’a été retrouvé.')]
    status = result.get('status')
    if status == 'infeasible':
        return ['Aucune solution ne satisfait les contraintes fournies. Consultez les blocages indiqués.']
    if status not in ('optimal', 'feasible'):
        return ['Le calcul n’a pas abouti à une solution complète validée. Consultez le statut du solveur.']
    count = sum(bool(a.get('selected_outfit_id')) for a in result.get('assignments', []))
    activities = f'{count} activité' + ('s' if count != 1 else '')
    if request.get('mode') == 'packing':
        pieces = len(result.get('packing_item_ids', []))
        base = f'La valise contient {pieces} pièce' + ('s' if pieces != 1 else '') + f' pour {activities}.'
        detail = result.get('plan_b')
        if detail:
            return [base + f" {detail['covered_pairs']}/{detail['total_pairs']} couples activité/scénario sont couverts.",
                    base + ' La couverture concerne uniquement les scénarios listés, dont deux simulations manuelles.']
        suffix = ' Le solveur a prouvé l’optimalité pour les candidats et contraintes fournis.' if status == 'optimal' else ' La solution est réalisable ; l’optimalité n’est pas prouvée.'
        return [base, base + suffix]
    base = f'{activities} ' + ('est planifiée.' if count == 1 else 'sont planifiées.')
    variety = result.get('variety')
    if request.get('mode') == 'week' and variety:
        return [base, base + f" Bases de tenue distinctes : {variety['distinct_bases']} ; réutilisations : {variety['reuses']}."]
    return [base, base + ' Les propositions respectent les contraintes fournies.']
