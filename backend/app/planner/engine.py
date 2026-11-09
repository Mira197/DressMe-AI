"""Ranking and constrained optimisation, independent of LLM prose.

Weather limits and ranking weights are transparent demonstration heuristics,
not learned medical or safety advice. All scores use a 0..100 scale.
"""

from math import isfinite

from .catalog import DemoOutfitProvider, DemoWardrobeProvider, OutfitProvider, WardrobeProvider
from .schemas import PlannerRequest
from .variety import base_items, summary


WEIGHTS = {"occasion": 0.35, "weather": 0.30, "preferences": 0.20, "visual": 0.15}
REPEAT_PENALTY = 15


def _empty(request, constraints, status="infeasible", solver_status="INFEASIBLE"):
    return {
        "mode": request.mode, "status": status, "assignments": [],
        "packing_item_ids": [], "constraints": list(dict.fromkeys(constraints)),
        "solver": {"status": solver_status},
    }


def _valid_items(outfit, garments):
    items = outfit.get("item_ids", [])
    if not items or len(items) != len(set(items)):
        return "La tenue contient une liste de vêtements vide ou des doublons."
    unknown = sorted(set(items) - garments.keys())
    if unknown:
        return f"Vêtements inconnus dans la tenue : {', '.join(unknown)}."
    categories = {garments[item]["category"] for item in items}
    if "shoes" not in categories or not ("dress" in categories or {"top", "bottom"} <= categories):
        return "La tenue doit comprendre des chaussures et une robe ou un haut avec un bas."
    return None


def _blocked(outfit, event, weather, garments, excluded):
    invalid = _valid_items(outfit, garments)
    if invalid:
        return invalid
    unavailable = [item for item in outfit["item_ids"] if not garments[item].get("available", False)]
    if unavailable:
        return f"Vêtements indisponibles : {', '.join(unavailable)}."
    rejected = sorted(set(outfit["item_ids"]) & excluded)
    if rejected:
        return f"Vêtements exclus : {', '.join(rejected)}."
    if event.occasion in ("formal", "wedding", "henna") and not outfit.get("formal_appropriate", False):
        return "Aucune tenue admissible pour une occasion strictement formelle (chaussures et ensemble adaptés requis)."
    if event.occasion not in outfit.get("occasions", []):
        return f"Tenue inadaptée à l'occasion « {event.occasion} »."
    if event.outdoor or event.occasion == "outdoor":
        temperature = weather["temperature_c"]
        if temperature < 5 or temperature > 36:
            return "La garde-robe de démonstration ne couvre pas cette température extérieure extrême (< 5 °C ou > 36 °C)."
        if not outfit["temperature_min_c"] - 5 <= temperature <= outfit["temperature_max_c"] + 5:
            return "Couverture thermique insuffisante pour cette activité extérieure."
        if weather["rain_probability"] >= 60 and not outfit.get("waterproof", False):
            return "Activité extérieure avec pluie probable : aucune protection imperméable dans cette tenue."
        if temperature < 12 and weather["wind_kph"] >= 40 and not outfit.get("windproof", False):
            return "Activité extérieure froide et venteuse : protection coupe-vent requise."
    return None


def _score(outfit, event, weather, preferred_styles, visual):
    temperature = weather["temperature_c"]
    low, high = outfit["temperature_min_c"], outfit["temperature_max_c"]
    middle = (low + high) / 2
    distance_outside = max(low - temperature, temperature - high, 0)
    weather_score = max(0, 100 - 3 * abs(temperature - middle) - 7 * distance_outside)
    if event.outdoor or event.occasion == "outdoor":
        weather_score = max(0, weather_score - weather["rain_probability"] * 0.15)
    styles = {style.casefold() for style in preferred_styles}
    matched_styles = styles & {style.casefold() for style in outfit["styles"]}
    preferences = 100 * len(matched_styles) / len(styles) if styles else 75
    if visual is not None and (not isfinite(visual) or not 0 <= visual <= 100):
        raise ValueError("Les scores visuels doivent être finis et compris entre 0 et 100.")
    scores = {"occasion": 100.0, "weather": round(weather_score, 2), "preferences": round(preferences, 2), "visual": round(visual, 2) if visual is not None else None}
    available_weight = sum(WEIGHTS[key] for key, value in scores.items() if value is not None)
    total = sum(WEIGHTS[key] * value for key, value in scores.items() if value is not None) / available_weight
    reasons = [
        "Occasion présente dans les usages annotés de cette tenue.",
        f"Plage de confort indicative : {low} à {high} °C ; météo : {temperature:g} °C ({weather.get('source', 'source non indiquée')}).",
    ]
    if styles:
        reasons.append(f"Styles correspondants : {', '.join(sorted(matched_styles)) or 'aucun' }.")
    else:
        reasons.append("Aucune préférence de style fournie : score neutre de 75/100.")
    if visual is None:
        reasons.append("CLIP indisponible pour cette tenue : poids redistribués sur les 85 % non visuels, sans score visuel inventé.")
    else:
        reasons.append("Similarité CLIP calculée sur les images des pièces ; elle ne prouve pas leur compatibilité ni votre préférence.")
    return {
        "outfit_id": outfit["id"], "name": outfit["name"], "item_ids": list(outfit["item_ids"]),
        "score": round(total, 2), "scores": scores, "reasons": reasons,
    }


def _solver(max_seconds):
    from ortools.sat.python import cp_model

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    return solver


def _selection(solver, variables):
    return {event_id: next(outfit_id for outfit_id, variable in choices.items() if solver.Value(variable)) for event_id, choices in variables.items()}


def _optimise(request, options, max_seconds, repair=None):
    from ortools.sat.python import cp_model

    model = cp_model.CpModel()
    variables = {
        event_id: {option["outfit_id"]: model.NewBoolVar(f"{event_id}__{option['outfit_id']}") for option in candidates}
        for event_id, candidates in options.items()
    }
    for choices in variables.values():
        model.AddExactlyOne(list(choices.values()))
    total_score = sum(round(option["score"] * 100) * variables[event_id][option["outfit_id"]] for event_id, candidates in options.items() for option in candidates)
    if request.mode == "week":
        repeated = []
        bases = sorted({tuple(option['base_item_ids']) for candidates in options.values() for option in candidates})
        for index, base in enumerate(bases):
            uses = [variables[event_id][option['outfit_id']] for event_id, candidates in options.items()
                    for option in candidates if tuple(option['base_item_ids']) == base]
            extra = model.NewIntVar(0, len(request.events) - 1, f"repeats__base_{index}")
            model.Add(extra >= sum(uses) - 1)
            repeated.append(extra)
        quality = total_score - REPEAT_PENALTY * 100 * sum(repeated)
        if repair:
            baseline = repair['selections']
            for event_id in repair['locked_event_ids']:
                model.Add(variables[event_id].get(baseline[event_id], 0) == 1)
            changes = sum(1 - choices.get(baseline[event_id], 0) for event_id, choices in variables.items())
            # Quality lies within [-1500*n, 10000*n]; a saved selection dominates it.
            model.Maximize(-changes * (len(request.events) * 11500 + 1) + quality)
        else:
            model.Maximize(quality)
        solver = _solver(max_seconds)
        status = solver.Solve(model)
        metadata = {"status": solver.StatusName(status), "objective": "min_changes_then_quality" if repair else "score_minus_15_per_main_garment_repeat", "wall_time_seconds": solver.WallTime()}
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None, [], metadata
        metadata["objective_value"] = solver.ObjectiveValue() / 100
        if repair:
            metadata['weighted_objective_value'] = metadata.pop('objective_value')
            metadata['changed_selections'] = sum(solver.Value(choices.get(repair['selections'][event_id], 0)) == 0 for event_id, choices in variables.items())
        return _selection(solver, variables), [], metadata

    item_ids = sorted({item for candidates in options.values() for option in candidates for item in option["item_ids"]})
    packed = {item: model.NewBoolVar(f"packed__{item}") for item in item_ids}
    for item, packed_variable in packed.items():
        uses = [variables[event_id][option["outfit_id"]] for event_id, candidates in options.items() for option in candidates if item in option["item_ids"]]
        for use in uses:
            model.Add(packed_variable >= use)
        model.Add(packed_variable <= sum(uses))
    piece_count = sum(packed.values())
    model.Add(piece_count <= request.max_pieces)
    model.Minimize(piece_count)
    first_solver = _solver(max_seconds)
    first_status = first_solver.Solve(model)
    metadata = {"status": first_solver.StatusName(first_status), "objective": "min_pieces_then_max_score", "piece_optimisation_status": first_solver.StatusName(first_status), "wall_time_seconds": first_solver.WallTime()}
    if first_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, [], metadata
    selection = _selection(first_solver, variables)
    selected_items = [item for item, variable in packed.items() if first_solver.Value(variable)]
    metadata["piece_count"] = len(selected_items)
    if first_status != cp_model.OPTIMAL:
        return selection, selected_items, metadata
    model.Add(piece_count == len(selected_items))
    model.Maximize(total_score)
    second_solver = _solver(max_seconds)
    second_status = second_solver.Solve(model)
    metadata["score_optimisation_status"] = second_solver.StatusName(second_status)
    metadata["wall_time_seconds"] += second_solver.WallTime()
    if second_status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        selection = _selection(second_solver, variables)
        selected_items = [item for item, variable in packed.items() if second_solver.Value(variable)]
        metadata["status"] = second_solver.StatusName(second_status)
        metadata["objective_value"] = second_solver.ObjectiveValue() / 100
    else:
        # A proven feasible first-stage solution survives a second-stage timeout.
        metadata["status"] = "FEASIBLE"
    return selection, selected_items, metadata


def _plan(
    request: PlannerRequest,
    contexts: list[dict],
    visual_scores: dict[str, dict[str, float]] | None = None,
    *,
    wardrobe_provider: WardrobeProvider | None = None,
    outfit_provider: OutfitProvider | None = None,
    max_solver_seconds: float = 5.0,
    repair=None,
) -> dict:
    """Return only complete assignments; never fabricate weather or garments.

    An infeasible result means the supplied candidate wardrobe and constraints
    cannot cover every event. UNKNOWN means the optimiser did not prove this.
    Providers return independent snapshots; no mutation or I/O is performed here.
    """
    if not isfinite(max_solver_seconds) or max_solver_seconds <= 0:
        raise ValueError("Le délai du solveur doit être positif et fini.")
    clothes = (wardrobe_provider or DemoWardrobeProvider()).get_garments()
    outfits = (outfit_provider or DemoOutfitProvider()).get_outfits()
    garments = {garment["id"]: garment for garment in clothes}
    if len(garments) != len(clothes) or len({outfit["id"] for outfit in outfits}) != len(outfits):
        raise ValueError("Les fournisseurs doivent retourner des identifiants uniques.")
    unknown = sorted(set(request.excluded_item_ids) - garments.keys())
    if unknown:
        return _empty(request, [f"Identifiants de vêtements exclus inconnus : {', '.join(unknown)}."])
    by_event = {context["event_id"]: context for context in contexts}
    if len(by_event) != len(contexts) or set(by_event) != {event.id for event in request.events}:
        raise ValueError("Un contexte unique est requis pour chaque activité, sans contexte supplémentaire.")
    options = {}
    constraints = []
    for event in request.events:
        weather = by_event[event.id].get("weather")
        if weather is None or not all(key in weather for key in ("temperature_c", "rain_probability", "wind_kph")):
            raise ValueError(f"Météo manquante pour {event.id} : une saisie manuelle est nécessaire.")
        if not all(isinstance(weather[key], (int, float)) and isfinite(weather[key]) for key in ("temperature_c", "rain_probability", "wind_kph")):
            raise ValueError(f"Valeurs météo invalides pour {event.id}.")
        if not (-60 <= weather["temperature_c"] <= 60 and 0 <= weather["rain_probability"] <= 100 and 0 <= weather["wind_kph"] <= 250):
            raise ValueError(f"Valeurs météo hors limites pour {event.id}.")
        candidates, blocked_reasons = [], []
        for outfit in outfits:
            reason = _blocked(outfit, event, weather, garments, set(request.excluded_item_ids))
            if request.packing_scenarios and not reason and not outfit['temperature_min_c'] <= weather['temperature_c'] <= outfit['temperature_max_c']:
                reason = 'Température hors de la plage de confort annotée (règle Plan B).'
            if reason:
                blocked_reasons.append(reason)
                continue
            visual = (visual_scores or {}).get(event.id, {}).get(outfit["id"])
            candidate = _score(outfit, event, weather, request.preferred_styles, visual)
            candidate['base_item_ids'] = base_items(candidate['item_ids'], garments)
            candidates.append(candidate)
        candidates.sort(key=lambda candidate: (-candidate["score"], candidate["outfit_id"]))
        options[event.id] = candidates
        if not candidates:
            constraints.append(f"{event.title} ({event.date}) : aucune tenue admissible.")
            constraints.extend(f"{event.id} : {reason}" for reason in dict.fromkeys(blocked_reasons))
    if request.packing_scenarios:
        from .robust import robust_packing
        return robust_packing(request, contexts, outfits, garments, options, constraints, visual_scores, max_solver_seconds)
    if repair:
        for event_id in repair['locked_event_ids']:
            options[event_id] = [o for o in options[event_id] if o['outfit_id'] == repair['selections'][event_id]]
            if not options[event_id]:
                constraints.append(f"{event_id} : la tenue verrouillée utilise une pièce exclue ou n’est plus admissible. Déverrouillez cette activité pour réparer la semaine.")
    if constraints:
        return _empty(request, constraints)
    if request.mode == "event":
        event_id = request.events[0].id
        return {
            "mode": request.mode, "status": "optimal", "assignments": [{"event_id": event_id, "selected_outfit_id": options[event_id][0]["outfit_id"], "options": options[event_id][:3]}],
            "packing_item_ids": [], "constraints": [], "solver": {"status": "OPTIMAL", "objective": "rank_all_admissible_candidates", "candidate_count": len(options[event_id])},
        }
    selected, packing_items, metadata = _optimise(request, options, max_solver_seconds, repair)
    if selected is None:
        if metadata["status"] == "MODEL_INVALID":
            raise RuntimeError("Le modèle d'optimisation est invalide ; consulter les traces du solveur.")
        impossible = metadata["status"] == "INFEASIBLE"
        if impossible:
            constraint = f"Impossible de couvrir toutes les activités avec {request.max_pieces} pièces au maximum." if request.mode == "packing" else "Impossible d'affecter une tenue admissible à chaque activité."
        else:
            constraint = "Le solveur n'a pas trouvé de solution dans le délai ; l'impossibilité n'est pas prouvée."
        result = _empty(request, [constraint], "infeasible" if impossible else "unknown", metadata["status"])
        result["solver"] = metadata
        return result
    if request.mode == "packing":
        # Manual selections stay inside the existing bag, preserving coverage
        # and the piece cap. Replanning is required to add a new garment.
        packed_set = set(packing_items)
        options = {event_id: [option for option in candidates if set(option["item_ids"]) <= packed_set] for event_id, candidates in options.items()}
    return {
        "mode": request.mode, "status": "optimal" if metadata["status"] == "OPTIMAL" else "feasible",
        "assignments": [{"event_id": event.id, "selected_outfit_id": selected[event.id], "options": options[event.id]} for event in request.events],
        "packing_item_ids": packing_items, "constraints": [], "solver": metadata,
    }


def plan(request, contexts, visual_scores=None, *, wardrobe_provider=None, outfit_provider=None, max_solver_seconds=5.0, repair=None):
    wardrobe = wardrobe_provider or DemoWardrobeProvider()
    outfits = outfit_provider or DemoOutfitProvider()
    result = _plan(request, contexts, visual_scores, wardrobe_provider=wardrobe,
        outfit_provider=outfits, max_solver_seconds=max_solver_seconds, repair=repair)
    if request.mode == 'week' and result['assignments']:
        result['variety'] = summary(result['assignments'], {g['id']: g for g in wardrobe.get_garments()})
    if repair:
        result['repair'] = dict(locked_event_ids=repair['locked_event_ids'], changes=[
            dict(event_id=a['event_id'], before=repair['selections'][a['event_id']], after=a['selected_outfit_id'])
            for a in result['assignments'] if a['selected_outfit_id'] != repair['selections'][a['event_id']]],
            minimum_changes_proven=result['status'] == 'optimal', weather_source='parent_snapshot')
    if result['status'] == 'infeasible' and not repair:
        from .diagnostics import diagnose
        result['suggestions'] = diagnose(request, contexts, visual_scores, wardrobe, outfits, _plan)
    return result
