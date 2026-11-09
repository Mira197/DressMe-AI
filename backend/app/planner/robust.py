"""One bag chosen before the scenario, outfits selected after it is observed.

Finite manual scenarios are stress tests, not probabilities or forecasts.
Thermal ranges are manually annotated comfort heuristics, not safety guarantees.
"""
from .engine import _blocked, _score, _optimise, _empty


def robust_packing(request, contexts, outfits, garments, primary_options, primary_constraints, visual_scores, max_seconds):
    primary_weather = {c['event_id']: c['weather'] for c in contexts}
    scenarios = [dict(id='primary', label='Scénario principal', kind='primary', weather_by_event=primary_weather)]
    scenarios += [dict(id=s.id, label=s.label, kind='manual_simulation',
                       weather_by_event={key: dict(value.model_dump(), source='manual_simulation') for key, value in s.weather_by_event.items()})
                  for s in request.packing_scenarios]
    options, constraints, keys = {}, list(primary_constraints), {}
    for index, scenario in enumerate(scenarios):
        availability = []
        scenario['assignments'] = []
        for event_index, event in enumerate(request.events):
            key = f's{index}e{event_index}'
            keys[(scenario['id'], event.id)] = key
            weather = scenario['weather_by_event'][event.id]
            blocked = []
            if index == 0:
                candidates = primary_options[event.id]
            else:
                candidates = []
                for outfit in outfits:
                    reason = _blocked(outfit, event, weather, garments, set(request.excluded_item_ids))
                    if not reason and not outfit['temperature_min_c'] <= weather['temperature_c'] <= outfit['temperature_max_c']:
                        reason = 'Température hors de la plage de confort annotée (règle Plan B).'
                    if reason:
                        blocked.append(reason)
                        continue
                    candidates.append(_score(outfit, event, weather, request.preferred_styles,
                        (visual_scores or {}).get(event.id, {}).get(outfit['id'])))
                candidates.sort(key=lambda option: (-option['score'], option['outfit_id']))
            options[key] = candidates
            availability.append(dict(event_id=event.id, admissible_count=len(candidates),
                                     reasons=list(dict.fromkeys(blocked)) if not candidates else []))
            if not candidates:
                constraints.append(f'{scenario["label"]} — {event.title} : aucune tenue admissible.')
                constraints.extend(f'{scenario["label"]} — {reason}' for reason in dict.fromkeys(blocked))
        scenario['availability'] = availability

    def assignments(scenario, selected, bag):
        return [dict(event_id=event.id, selected_outfit_id=selected[keys[(scenario['id'], event.id)]],
                     options=[o for o in options[keys[(scenario['id'], event.id)]] if set(o['item_ids']) <= set(bag)])
                for event in request.events]

    baseline = dict(status='infeasible', packing_item_ids=[], assignments=[], solver={'status': 'INFEASIBLE'}, covered_pairs=0)
    if not primary_constraints:
        selected, bag, solver = _optimise(request, {keys[('primary', e.id)]: primary_options[e.id] for e in request.events}, min(max_seconds, 1.0))
        if selected is not None:
            baseline.update(status='optimal' if solver['status'] == 'OPTIMAL' else 'feasible', packing_item_ids=bag,
                            solver=solver, assignments=assignments(scenarios[0], selected, bag))
        else:
            if solver['status'] == 'MODEL_INVALID':
                raise RuntimeError('Modèle de valise minimale invalide.')
            baseline.update(status='infeasible' if solver['status'] == 'INFEASIBLE' else 'unknown', solver=solver)
    baseline['covered_pairs'] = sum(any(set(o['item_ids']) <= set(baseline['packing_item_ids']) for o in candidates) for candidates in options.values())
    details = dict(source='manual_simulations', coverage_scope='listed_scenarios_only',
                   thermal_rule='annotated_range_required', total_pairs=len(options), covered_pairs=0,
                   scenarios=scenarios, baseline=baseline, additional_item_ids=[], removed_item_ids=[])
    if constraints:
        result = _empty(request, constraints)
    else:
        selected, bag, solver = _optimise(request, options, max_seconds)
        solver['objective'] = 'min_shared_bag_then_max_total_scenario_score'
        if selected is None:
            if solver['status'] == 'MODEL_INVALID':
                raise RuntimeError('Modèle Valise Plan B invalide.')
            impossible = solver['status'] == 'INFEASIBLE'
            result = _empty(request, [f'Impossible de couvrir les trois scénarios avec {request.max_pieces} pièces.' if impossible else
                                     'Le solveur n’a pas trouvé de valise commune dans le délai ; l’impossibilité n’est pas prouvée.'],
                            'infeasible' if impossible else 'unknown', solver['status'])
            result['solver'] = solver
        else:
            for scenario in scenarios:
                scenario['assignments'] = assignments(scenario, selected, bag)
            result = dict(mode='packing', status='optimal' if solver['status'] == 'OPTIMAL' else 'feasible',
                          assignments=scenarios[0]['assignments'], packing_item_ids=bag, constraints=[], solver=solver)
            details['covered_pairs'] = len(options)
            if baseline['status'] in ('optimal', 'feasible'):
                details['additional_item_ids'] = sorted(set(bag) - set(baseline['packing_item_ids']))
                details['removed_item_ids'] = sorted(set(baseline['packing_item_ids']) - set(bag))
                details['piece_delta'] = len(bag) - len(baseline['packing_item_ids'])
    result['plan_b'] = details
    return result
