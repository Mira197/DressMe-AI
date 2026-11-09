"""LangGraph tool-calling loop; the LLM reasons and decides, Python enforces hard safety constraints."""
import json
from typing import Any, TypedDict

from .bo4_farah_state import BO4FarahState
from .bo4_farah_schemas import ShoppingRequest, WardrobeItem, ShoppingDecision
from .bo4_farah_decision_tool import decision_tool
from .bo4_farah_llm_verdict import (
    extract_json_block,
    validate_llm_verdict,
    apply_hard_overrides,
    verdict_to_recommendation,
)


class AgentState(BO4FarahState):
    messages: list[Any]
    iterations: int
    stop_reason: str | None
    observations: dict[str, dict]
    output: dict | None
    evidence_requests: int
    verdict_reviewed: bool


DESCRIPTIONS = {
    'bo4_farah_wardrobe': 'Read the authorized user wardrobe and report any separately provided dataset reference outfit. Reference items are never personal possessions. Unknown is different from empty.',
    'bo4_farah_budget': 'Compare supplied price and budget exactly; no currency conversion.',
    'bo4_farah_redundancy': 'Measure raw visual resemblance among same-category wardrobe or explicitly scoped reference-outfit items if an encoder is available. Reference similarity is not personal wardrobe redundancy.',
    'bo4_farah_compatibility': 'Evaluate the explicitly selected outfit with the configured compatibility engine, or use exploratory context similarity when unavailable. Learned rankings are not calibrated probabilities or validated style/occasion judgments.',
    'bo4_farah_knowledge': 'Retrieve only from the BO4 knowledge collection if a reader is configured.',
    'bo4_farah_decision': 'Read hard safety constraints. The Python purchase recommendation is retained internally and never supplied as evidence for your own verdict.',
}


def effective_request(state):
    request = state['request'].model_copy(deep=True)
    request.wardrobe_items = state['wardrobe_context']
    return request


def _detect_hard_constraints(state) -> tuple[bool, bool]:
    """Detect Python-enforced hard constraints from validated tool observations."""
    budget_obs = state['observations'].get('bo4_farah_budget', {})
    budget_exceeded = budget_obs.get('status') == 'exceeded'

    redundancy_obs = state['observations'].get('bo4_farah_redundancy', {})
    exact_ids = redundancy_obs.get('exact_image_match_ids', [])
    # Handle nested measurement structure (reference outfit scope)
    if not exact_ids and 'measurement' in redundancy_obs:
        exact_ids = redundancy_obs['measurement'].get('exact_image_match_ids', [])
    exact_duplicate = bool(exact_ids)

    return budget_exceeded, exact_duplicate


def _extract_llm_verdict_from_messages(messages) -> dict | None:
    """Find the last AI message with no tool calls and parse its JSON verdict."""
    for msg in reversed(messages):
        msg_type = getattr(msg, 'type', None)
        if msg_type != 'ai':
            continue
        calls = getattr(msg, 'tool_calls', [])
        if calls:
            continue
        content = getattr(msg, 'content', '')
        if not content or not content.strip():
            continue
        raw = extract_json_block(content)
        if raw is None:
            continue
        verdict = validate_llm_verdict(raw)
        if verdict is not None:
            return verdict
    return None


def _fallback_from_policy(state, reason=None) -> dict:
    """Use the conservative policy engine as fallback when LLM verdict is unavailable."""
    report = decision_tool(
        effective_request(state),
        state['observations'].get('bo4_farah_redundancy'),
        compatibility=state['observations'].get('bo4_farah_compatibility'),
        wardrobe_proposals=state['observations'].get('bo4_farah_wardrobe', {}).get('outfit_proposals'),
    )
    decision = ShoppingDecision.model_validate(report['decision'])
    observed = state['observations'].get('bo4_farah_compatibility', {})
    if observed.get('status') in ('evaluated', 'ranked') and observed.get('evaluation_scope') == 'held_out_polyvore_fitb':
        report['observed_compatibility'] = observed
        report['compatibility_policy_use'] = 'ranking_observation_used_as_evidence'
        if decision.recommendation == 'insufficient_information':
            decision = decision.model_copy(update={'explanation': (
                report['measured_budget']['explanation'] +
                ' Un classement relatif Polyvore Type-Aware est disponible ; il ne valide pas le style personnel ni la pertinence de cet achat.'
            )})
        report['decision'] = decision.model_dump(mode='json')
    return report, decision


def finalize(state, reason=None):
    """
    LLM verdict is the primary decision source.
    Python only enforces two hard safety constraints:
      - budget exceeded → always SKIP
      - exact duplicate photo → always SKIP
    Falls back to conservative policy engine when LLM verdict is unavailable.
    """
    messages = state.get('messages', [])
    budget_exceeded, exact_duplicate = _detect_hard_constraints(state)

    llm_verdict = _extract_llm_verdict_from_messages(messages)
    decision_source = 'llm_agent'

    if llm_verdict is not None:
        # Apply hard safety overrides on top of LLM verdict
        llm_verdict, overrides = apply_hard_overrides(
            llm_verdict,
            budget_exceeded=budget_exceeded,
            exact_duplicate=exact_duplicate,
        )
        recommendation = verdict_to_recommendation(llm_verdict['verdict'])
        explanation = llm_verdict['reasoning_summary']

        decision = ShoppingDecision(
            user_id=state['request'].user_id,
            product_id=state['request'].product.product_id,
            recommendation=recommendation,
            explanation=explanation,
            compatibility_score=state['observations'].get('bo4_farah_compatibility', {}).get('score'),
            redundancy_score=None,
            budget_score=None,
            confidence=None,
        )
        # Baseline policy assessment provides exact arithmetic, budget measurement, and criteria
        policy_assessment, _ = _fallback_from_policy(state, reason)
        report = {
            **policy_assessment,
            'decision_source': decision_source,
            'llm_verdict': llm_verdict,
            'hard_overrides_applied': overrides,
            'decision': decision.model_dump(mode='json'),
        }
        # Also include policy tool result if it was called, for transparency
        if 'bo4_farah_decision' in state['observations']:
            report['policy_tool_observation'] = state['observations']['bo4_farah_decision']
    else:
        # Fallback: no parseable LLM verdict found
        decision_source = 'policy_fallback'
        report, decision = _fallback_from_policy(state, reason)
        report['decision_source'] = decision_source
        if reason:
            report['fallback_reason'] = reason

    missing = []
    if state['wardrobe_context'] is None:
        missing.append('wardrobe_unavailable')
    for name in DESCRIPTIONS:
        value = state['observations'].get(name)
        if value is None:
            missing.append(name + ':not_called')
        elif value.get('status') in ('unavailable', 'not_evaluated', 'unknown', 'incompatible_currency'):
            missing.append(name + ':' + value['status'])

    limitations = [
        'Raw visual cosine is not a probability of redundancy or compatibility.',
        'Polyvore Type-Aware ranking is a relative signal, not a calibrated probability.',
        'BUY/SKIP/REVIEW is the LLM agent reasoning over real tool outputs.',
    ]
    if decision_source == 'policy_fallback':
        limitations.append('LLM verdict unavailable; conservative policy fallback applied.')
    if reason:
        limitations.append(reason)

    return {'decision': decision, 'output': {
        'provided_data': state['request'].model_dump(mode='json'),
        'tool_results': state['tool_results'], 'missing_information': missing,
        'decision_report': report, 'decision': decision.model_dump(mode='json'),
        'explanation': decision.explanation, 'limitations': limitations,
        'errors': state['errors'], 'execution_steps': state['execution_steps'],
        'stop_reason': reason, 'iterations': state['iterations'],
        'decision_source': decision_source,
        'evidence_review':{'performed':state.get('verdict_reviewed',False),
            'completion_requests':state.get('evidence_requests',0),
            'missing_observations':[name for name in ('bo4_farah_wardrobe','bo4_farah_budget','bo4_farah_redundancy','bo4_farah_compatibility')
                                    if name not in state['observations']]},
    }}


def build_graph(model, tools, *, max_iterations=6, require_evidence_review=False):
    """No provider selection. Requires an injected bind_tools/invoke chat model."""
    if type(max_iterations) is not int or not 1 <= max_iterations <= 20:
        raise ValueError('max_iterations must be between one and twenty')
    from langgraph.graph import StateGraph, START, END
    from langchain_core.messages import ToolMessage, HumanMessage
    schemas = [{'type': 'function', 'function': {'name': name, 'description': DESCRIPTIONS[name],
               'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False}}}
               for name in tools]
    bound = model.bind_tools(schemas)

    def reason(state):
        try:
            reply = bound.invoke(state['messages'])
            calls = getattr(reply, 'tool_calls', [])
            if getattr(reply, 'invalid_tool_calls', []) or not isinstance(calls, list) or any(
                not isinstance(c, dict) or not isinstance(c.get('name'), str) or
                not isinstance(c.get('id'), str) or not c['id'] or
                not isinstance(c.get('args'), dict) for c in calls):
                return {'stop_reason': 'invalid_tool_call_schema',
                        'errors': state['errors']+['invalid_tool_call_schema']}
            return {'messages': state['messages']+[reply], 'iterations': state['iterations']+1}
        except Exception as error:
            codes = {'invalid_api_key','permission_denied','unknown_model_or_endpoint','rate_limit_or_quota',
                     'invalid_model_or_tool_request','provider_timeout','provider_unavailable',
                     'invalid_tool_call_schema','unsupported_message_type',
                     'provider_connection_error','provider_adapter_error'}
            code = getattr(error, 'code', None)
            return {'errors': state['errors']+['model:'+(code if code in codes else type(error).__name__)],
                    'stop_reason': 'model_error'}

    def route(state):
        if state.get('stop_reason'):
            return 'finish'
        calls = getattr(state['messages'][-1], 'tool_calls', [])
        if not calls:
            if require_evidence_review and state['iterations'] < max_iterations:
                mandatory=('bo4_farah_wardrobe','bo4_farah_budget','bo4_farah_redundancy','bo4_farah_compatibility')
                missing=[name for name in mandatory if name in tools and name not in state['observations']]
                if (missing and state.get('evidence_requests',0)<2) or not state.get('verdict_reviewed'):
                    return 'review_evidence'
            return 'finish'
        return 'tools'

    def review_evidence(state):
        mandatory=('bo4_farah_wardrobe','bo4_farah_budget','bo4_farah_redundancy','bo4_farah_compatibility')
        missing=[name for name in mandatory if name in tools and name not in state['observations']]
        if missing and state.get('evidence_requests',0)<2:
            instruction=('Collecte incomplète. Consulte ces outils avant de conclure : '+', '.join(missing)+
                         '. N’attribue aucune mesure à un outil non exécuté. Une indisponibilité est une incertitude, jamais une preuve d’absence.')
            return {'messages':state['messages']+[HumanMessage(content=instruction)],
                    'evidence_requests':state.get('evidence_requests',0)+1}
        instruction=('Relecture indépendante des preuves avant ta conclusion finale : '
            'identifie une valeur ajoutée concrète distincte du budget et de l’absence de photo identique ; '
            'distingue besoin déclaré, observation et hypothèse. Les attributs visuels sont des estimations, '
            'pas une nouveauté vérifiée. Une garde-robe indisponible ne prouve pas l’absence de doublon. '
            'Une composition générée ne prouve pas un accord stylistique. '
            'N’utilise aucun seuil de similarité et ne recopie aucun avis de la politique Python. '
            'Si les éléments positifs manquent, reconnais ce manque dans ton raisonnement au lieu de le combler. '
            'Émets maintenant ton propre verdict JSON ; reasoning_summary : deux phrases client maximum, sans jargon.')
        return {'messages':state['messages']+[HumanMessage(content=instruction,
            additional_kwargs={'bo4_final_review':True})],'verdict_reviewed':True}

    def execute(state):
        messages = list(state['messages'])
        results, errors, steps = list(state['tool_results']), list(state['errors']), list(state['execution_steps'])
        observations = dict(state['observations'])
        wardrobe = state['wardrobe_context']
        seen = {r['call_id'] for r in results}
        calls = state['messages'][-1].tool_calls
        if len(calls) > 6:
            return {'stop_reason': 'tool_call_limit', 'errors': errors+['Too many calls in one turn']}
        for call in calls:
            name, args, identifier = call['name'], call.get('args', {}), call['id']
            error = None
            try:
                if identifier in seen or name not in tools or not isinstance(args, dict) or args:
                    raise ValueError('Unknown tool, duplicate call ID or unsupported arguments')
                seen.add(identifier)
                current = dict(state, wardrobe_context=wardrobe, observations=observations)
                value = tools[name](effective_request(current), observations)
                # Restrict stored/tool-message outputs to valid JSON; no arbitrary objects.
                json.dumps(value, allow_nan=False)
                if not isinstance(value, dict):
                    raise ValueError('Tool must return structured JSON')
                if name == 'bo4_farah_redundancy' and 'product_id' in value:
                    from .scoring.bo4_farah_redundancy import RedundancyResult
                    measured = RedundancyResult.model_validate_json(json.dumps(value))
                    if measured.product_id != state['request'].product.product_id:
                        raise ValueError('Observation belongs to another product')
                if name == 'bo4_farah_wardrobe' and value.get('status') == 'available':
                    wardrobe = [WardrobeItem.model_validate(row) for row in value['items']]
                    observations.pop('bo4_farah_compatibility', None)
                    observations.pop('bo4_farah_redundancy', None)
                observations[name] = value
                status = value.get('status', 'completed')
            except Exception as exc:
                error = type(exc).__name__
                errors.append(name+':'+error)
                value, status = {'status': 'unavailable', 'reason': 'tool_error', 'error_type': error}, 'error'
                observations[name] = value
            results.append({'call_id': identifier, 'tool_name': name, 'arguments': args,
                            'status': status, 'result': value, 'error': error})
            steps.append({'step_name': name, 'status': status, 'tool_call_id': identifier, 'details': error})
            from .bo4_farah_groq_client import public_observation
            messages.append(ToolMessage(content=json.dumps(public_observation(name, value)), tool_call_id=identifier))
        return {'messages': messages, 'tool_results': results, 'observations': observations,
                'wardrobe_context': wardrobe, 'errors': errors, 'execution_steps': steps,
                'computed_scores': {'compatibility_score': observations.get('bo4_farah_compatibility', {}).get('score'),
                                    'redundancy_score': None, 'budget_score': None}}

    def after_tools(state):
        return 'finish' if state.get('stop_reason') or state['iterations'] >= max_iterations else 'reason'

    def finish(state):
        reason = state.get('stop_reason')
        if reason is None and state['iterations'] >= max_iterations and getattr(state['messages'][-1], 'type', None) == 'tool':
            reason = 'iteration_limit'
        return finalize(state, reason)

    graph = StateGraph(AgentState)
    for name, node in [('reason', reason), ('tools', execute), ('review_evidence',review_evidence), ('finish', finish)]:
        graph.add_node(name, node)
    graph.add_edge(START, 'reason')
    graph.add_conditional_edges('reason', route)
    graph.add_conditional_edges('tools', after_tools)
    graph.add_edge('review_evidence','reason')
    graph.add_edge('finish', END)
    return graph.compile()
