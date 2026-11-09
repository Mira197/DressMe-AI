"""Independent BO4 entry API; all infrastructure and models are explicit injections."""
from .bo4_farah_state import create_bo4_farah_state
from .bo4_farah_schemas import ShoppingRequest
from .bo4_farah_wardrobe_tool import wardrobe_tool
from .bo4_farah_budget_tool import budget_tool
from .bo4_farah_redundancy_tool import redundancy_tool
from .bo4_farah_compatibility_tool import compatibility_tool
from .bo4_farah_knowledge_tool import knowledge_tool
from .bo4_farah_decision_tool import decision_tool
from .bo4_farah_graph import build_graph, finalize
from .bo4_farah_agent_prompt import SYSTEM_PROMPT


class BO4FarahAgent:
    def __init__(self, *, model=None, wardrobe_provider=None, encoder=None,
                 compatibility_engine=None, compatibility_encoder=None, knowledge_reader=None, max_iterations=6,
                 tool_overrides=None, reference_context=None, visual_index=None, authenticated_owner_id=None,
                 require_evidence_review=False):
        if authenticated_owner_id is not None and (not isinstance(authenticated_owner_id,str) or not authenticated_owner_id.strip()):
            raise ValueError('Explicit authenticated owner required')
        if visual_index is not None and (authenticated_owner_id is None or wardrobe_provider is None):
            raise ValueError('Visual retrieval requires an authenticated owner and authoritative wardrobe provider')
        self.authenticated_owner_id=authenticated_owner_id
        self.wardrobe_provider=wardrobe_provider
        if reference_context is not None:
            from .data.bo4_farah_real_data_adapter import ReferenceOutfitContext
            reference_context = ReferenceOutfitContext.model_validate(reference_context.model_dump())
        self.reference_context = reference_context
        self.model, self.max_iterations = model, max_iterations
        self.require_evidence_review=require_evidence_review
        self.compatibility_encoder = compatibility_encoder
        if type(max_iterations) is not int or not 1 <= max_iterations <= 20:
            raise ValueError('max_iterations must be between one and twenty')
        self.tools = {
            'bo4_farah_wardrobe': lambda r, o: wardrobe_tool(r, None if authenticated_owner_id else wardrobe_provider, reference_context=self.reference_context,
                                                         compatibility_engine=compatibility_engine,
                                                         occasion_ranker=getattr(encoder,'rank_occasion',None)),
            'bo4_farah_budget': lambda r, o: budget_tool(r),
            'bo4_farah_redundancy': lambda r, o: redundancy_tool(r, encoder, reference_context=self.reference_context,
                visual_index=visual_index, authenticated_owner_id=authenticated_owner_id),
            'bo4_farah_compatibility': lambda r, o: compatibility_tool(
                r, compatibility_engine, reference_context=self.reference_context,
                exploratory_encoder=self.compatibility_encoder),
            'bo4_farah_knowledge': lambda r, o: knowledge_tool(r, knowledge_reader),
            'bo4_farah_decision': lambda r, o: decision_tool(
                r, o.get('bo4_farah_redundancy'),
                compatibility=o.get('bo4_farah_compatibility'),
                wardrobe_proposals=o.get('bo4_farah_wardrobe', {}).get('outfit_proposals'),
            ),
        }
        if tool_overrides:
            if not set(tool_overrides) <= self.tools.keys():
                raise ValueError('Unknown tool override')
            self.tools.update(tool_overrides)

    def run(self, request: ShoppingRequest):
        request = ShoppingRequest.model_validate(request.model_dump())
        if self.authenticated_owner_id is not None:
            # Principal comes from the caller's authentication boundary, never
            # from an LLM/tool argument or an owner field in a visual payload.
            if request.user_id!=self.authenticated_owner_id:
                raise PermissionError('Request owner does not match authenticated principal')
            if self.wardrobe_provider is not None:
                from .bo4_farah_schemas import WardrobeItem
                rows=self.wardrobe_provider.read(self.authenticated_owner_id)
                canonical=None if rows is None else [WardrobeItem.model_validate(i.model_dump()) for i in rows]
                by_id={i.product_id:i for i in canonical or []}
                if len(by_id)!=len(canonical or []):raise ValueError('Duplicate authorized wardrobe IDs')
                for item in (request.wardrobe_items or [])+(request.outfit_context or []):
                    if item.product_id not in by_id:
                        raise PermissionError('Item outside authorized wardrobe snapshot')
                request.wardrobe_items=canonical
                if request.outfit_context is not None:
                    request.outfit_context=[by_id[item.product_id] for item in request.outfit_context]
        state = dict(create_bo4_farah_state(request), messages=[], iterations=0,
                     observations={}, stop_reason=None, output=None, evidence_requests=0, verdict_reviewed=False)
        if self.model is None:
            state['errors'] = ['llm_not_configured']
            output = finalize(state, 'llm_not_configured')['output']
            output['autonomy_status'] = 'unavailable'
            if self.reference_context is not None:
                output['reference_context_role'] = self.reference_context.role
            return output
        from langchain_core.messages import SystemMessage, HumanMessage
        import json
        from .bo4_farah_groq_client import public_request
        public = public_request(request)
        if self.reference_context is not None:
            public['reference_outfit'] = {'role': self.reference_context.role, 'split': self.reference_context.split,
                                         'visible_item_count': len(self.reference_context.visible_items)}
        state['messages'] = [SystemMessage(content=SYSTEM_PROMPT),
                             HumanMessage(content=json.dumps(public, ensure_ascii=False))]
        graph = build_graph(self.model, self.tools, max_iterations=self.max_iterations,
                            require_evidence_review=self.require_evidence_review)
        result = graph.invoke(state, config={'recursion_limit': 3*self.max_iterations+5})
        output = result['output']
        output['autonomy_status'] = result.get('output', {}).get('decision_source', 'tool_calling_model_injected')
        if self.reference_context is not None:
            output['reference_context_role'] = self.reference_context.role
            output['limitations'].append('Reference outfit is not a personal wardrobe or a current merchant catalogue.')
        return output

