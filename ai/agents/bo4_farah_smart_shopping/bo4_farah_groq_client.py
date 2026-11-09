"""Explicit Groq adapter, safe configuration, no API calls at construction/import."""
import os
import json
import re
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .data.bo4_farah_polyvore_parquet_inspector import _local
from .bo4_farah_agent_prompt import SYSTEM_PROMPT


class GroqConfigurationError(RuntimeError):
    pass


class GroqProviderError(RuntimeError):
    """Message is a fixed code, never the original provider exception body."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class GroqSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    api_key: SecretStr = Field(repr=False, exclude=True)
    model: str = Field(min_length=1)
    temperature: float = Field(default=0, ge=0, le=2, allow_inf_nan=False)
    timeout: float = Field(default=30, gt=0, le=300, allow_inf_nan=False)
    max_retries: int = Field(default=2, ge=0, le=5)


def assert_private_env(path: Path):
    """Reject tracked or nonignored secrets before reading anything."""
    path = _local(path)
    tracked = subprocess.run(['git', 'ls-files', '--error-unmatch', '--', str(path)],
                             cwd=path.parent, capture_output=True)
    ignored = subprocess.run(['git', 'check-ignore', '--quiet', '--', str(path)],
                             cwd=path.parent, capture_output=True)
    if tracked.returncode != 1 or ignored.returncode != 0:
        raise GroqConfigurationError('private_env_must_be_untracked_and_git_ignored')
    return path


def load_groq_settings(env_path: Path | None = None) -> GroqSettings:
    """dotenv values remain local; existing environment always takes precedence."""
    from .data.bo4_farah_dataset_validator import BO4_ROOT
    path = _local(env_path if env_path is not None else BO4_ROOT/'bo4_farah.env')
    values = {}
    if path.is_file():
        assert_private_env(path)
        from dotenv import dotenv_values
        values = dotenv_values(path, interpolate=False)
    def get(name, default=None):
        return os.environ[name] if name in os.environ else values.get(name, default)
    key, model = get('GROQ_API_KEY'), get('BO4_FARAH_GROQ_MODEL')
    if not key or not key.strip():
        raise GroqConfigurationError('missing_groq_api_key')
    if not model or not model.strip():
        raise GroqConfigurationError('missing_groq_model')
    try:
        return GroqSettings(api_key=SecretStr(key), model=model,
                            temperature=get('BO4_FARAH_GROQ_TEMPERATURE', '0'),
                            timeout=get('BO4_FARAH_GROQ_TIMEOUT', '30'),
                            max_retries=get('BO4_FARAH_GROQ_MAX_RETRIES', '2'))
    except Exception:
        raise GroqConfigurationError('invalid_groq_configuration') from None


def safe_text(value: str, *, secrets=()) -> str:
    """Best-effort redaction for explicit free text; structured data is allowlisted."""
    text = value
    for secret in secrets:
        if secret:
            text = text.replace(secret, '[secret removed]')
    text = re.sub(r'(?:gsk_|sk-)[A-Za-z0-9_\-]+', '[token removed]', text)
    text = re.sub(r'(?i)(?:api[_ -]?key|token|password|secret)\s*[:=]\s*\S+', '[secret removed]', text)
    text = re.sub(r'[A-Za-z]:[\\/][^\s"\']+|\\\\[^\s"\']+|(?:https?://|/)[^\s"\']+', '[path or URL removed]', text)
    return text[:4000]


def public_request(request):
    """No user/item IDs, files, image references, embeddings or wardrobe records."""
    product = request.product
    identifiers = (request.user_id, product.product_id, *(i.product_id for i in request.wardrobe_items or []))
    result = {'user': 'request-user', 'product': 'candidate', 'intent': safe_text(request.intent or '', secrets=identifiers),
              'price': None if product.price is None else str(product.price), 'currency': product.currency,
              'category': safe_text(product.category or ''),
              'budget': None if request.budget is None else request.budget.model_dump(mode='json'),
              'intended_occasion': request.intended_occasion,
              'wardrobe_available': request.wardrobe_items is not None,
              'wardrobe_count': None if request.wardrobe_items is None else len(request.wardrobe_items)}
    result['outfit_context_available'] = request.outfit_context is not None
    result['outfit_context_count'] = None if request.outfit_context is None else len(request.outfit_context)
    # Coverage is not resemblance: a first accessory is an expansion opportunity,
    # not missing wardrobe access or evidence of an unsuitable purchase.
    known_categories = {item.category for item in request.wardrobe_items or [] if item.category}
    result['category_coverage'] = (
        'wardrobe_unavailable' if request.wardrobe_items is None else
        'empty_wardrobe' if not request.wardrobe_items else
        'candidate_category_unknown' if not product.category else
        'already_represented' if product.category in known_categories else
        'new_category_in_provided_wardrobe')
    profile=product.garment_evidence
    if profile is not None:
        result['candidate_attributes']={k:safe_text(str(v)) for k,v in profile.model_dump().items()
            if k in ('garment_type','usage','color','pattern','silhouette','length','source') and v is not None}
        result['candidate_confirmed_fields']=profile.confirmed_fields
    if request.purchase_assessment is not None:
        declared=request.purchase_assessment
        result['user_declared_purchase_evidence']={
            'source':'user_confirmed',
            'added_value_reason':safe_text(declared.added_value_reason or '',secrets=identifiers),
            'outfit_acceptable':declared.outfit_acceptable,
            'concerning_overlap':declared.concerning_overlap}
    return result


def public_observation(name, value):
    """Fixed projection, not generic serialization of private tool output."""
    status = value.get('status', 'completed')
    allowed = {'available','unavailable','not_evaluated','evaluated','completed','ranked',
               'wardrobe_unavailable','empty_wardrobe','no_comparable_items','affordable',
               'exceeded','unknown','incompatible_currency'}
    result = {'status': status if status in allowed else 'unknown'}
    if name == 'bo4_farah_budget':
        for field in ['price','price_currency','available_budget','budget_currency','amount_difference','overrun']:
            result[field] = value.get(field)
    elif name == 'bo4_farah_wardrobe':
        rows = value.get('items')
        result['item_count'] = None if rows is None else len(rows)
        proposals=value.get('outfit_proposals',{})
        result['outfit_idea_count']=len(proposals.get('ideas',[]))
        result['outfit_proposal_scope']='entire_authorized_wardrobe'
        result['outfit_compatibility_validated']=False
        result['outfit_ranking_evaluated']=proposals.get('ranking_evaluated',False)
        result['outfit_ideas_are_generated_compositions_not_validated_compatibility']=True
        result['wardrobe_categories']=[safe_text(row.get('category') or 'unknown') for row in rows or []]
        result['wardrobe_attributes']=[{k:safe_text(str(v)) for k,v in (row.get('garment_evidence') or {}).items()
            if k in ('garment_type','usage','color','pattern','silhouette','length','source') and v is not None}
            for row in rows or []]
        result['outfit_ideas']=[{'categories':idea.get('categories',[]),
            'ranking_evaluated':idea.get('ranking_evaluated',False),
            'candidate_rank':idea.get('candidate_rank'), 'candidate_count':idea.get('candidate_count'),
            'style_validated':False} for idea in proposals.get('ideas',[])[:3]]
        if value.get('reference_outfit_available'):
            result['reference_outfit'] = {'role': 'dataset_reference_outfit_not_user_possessions',
                                         'visible_item_count': len(value['reference_outfit']['visible_items'])}
    elif name == 'bo4_farah_redundancy':
        if value.get('comparison_scope') == 'dataset_reference_outfit_not_user_possessions':
            result['comparison_scope'] = value['comparison_scope']
            value = value['measurement']
        result['exact_image_match_count']=(len(value['exact_image_match_ids'])
            if value.get('status')=='ranked' and 'exact_image_match_ids' in value else None)
        result['comparison_available']=value.get('status')=='ranked'
        result['unknown_is_not_absence_of_duplicate']=True
        result['catalog_identity_status']='not_established'
        result['redundancy_status']='not_established'
        result['matches'] = [{'rank': row['rank'], 'cosine_similarity': row['cosine_similarity']}
                             for row in value.get('matches', [])]
    elif name == 'bo4_farah_compatibility':
        result['score'] = value.get('score')
        ranking=value.get('relative_ranking')
        if ranking is not None:
            result['relative_ranking']=[{'candidate_index':row['candidate_index'],'rank':row['rank'],'score':row['score']}
                                        for row in ranking['ranking']]
            result['output_semantics']='raw_ranking_logit_not_probability'

        if value.get('evaluation_scope') == 'held_out_polyvore_fitb':
            result.update(evaluation_scope='held_out_polyvore_fitb',
                          output_semantics=value.get('output_semantics','ranking_utility_not_probability'),
                          calibrated=False,style_occasion_validated=False)
        result['exploratory_status'] = value.get('status')
        result['exploratory_context_similarity'] = value.get('exploratory_context_similarity')
        result['method'] = value.get('method')
        result['context_item_count'] = len(value.get('context_items', []))
        if value.get('context_role') == 'dataset_reference_outfit_not_user_possessions':
            result['context_role'] = value['context_role']
    elif name == 'bo4_farah_knowledge':
        result['document_count'] = len(value.get('documents', []))
    elif name == 'bo4_farah_decision' and 'decision' in value:
        # Avoid anchoring the LLM on a Python BUY/SKIP/REVIEW. Keep the original
        # full assessment in internal tool_results, but send only safety facts.
        measured=value.get('measured_budget',{})
        result['policy_role']='hard_constraints_only_not_purchase_evidence'
        result['budget_exceeded']=measured.get('status')=='exceeded'
        result['exact_image_match']=value.get('criteria',{}).get('exact_image_requires_review',False)
        result['policy_is_not_independent_evidence']=True
    return result


def provider_code(error):
    status = getattr(error, 'status_code', None)
    name = type(error).__name__.lower()
    if status == 401: return 'invalid_api_key'
    if status == 403: return 'permission_denied'
    if status == 404: return 'unknown_model_or_endpoint'
    if status == 429: return 'rate_limit_or_quota'
    if status == 400: return 'invalid_model_or_tool_request'
    if 'timeout' in name: return 'provider_timeout'
    if 'connection' in name or 'connecterror' in name: return 'provider_connection_error'
    if isinstance(status, int) and status >= 500: return 'provider_unavailable'
    return 'provider_adapter_error'


class GroqToolModel:
    """Small injectable wrapper; not a second agent. Graph remains authoritative."""
    def __init__(self, client, settings, runtime=None):
        self.client, self.settings = client, settings
        self.runtime = runtime if runtime is not None else {'attempts':0, 'successful_calls':0,
            'last_error':None, 'model':settings.model}

    def bind_tools(self, tools):
        # GPT-OSS documentation does not advertise parallel tool use.
        # ChatGroq 1.1.3 rewrites constructor temperature=0 to 1e-8. Explicit
        # binding preserves the user's supported 0.0 request parameter.
        return GroqToolModel(self.client.bind_tools(tools, tool_choice='auto', parallel_tool_calls=False,
                                                   temperature=self.settings.temperature), self.settings, self.runtime)

    def invoke(self, messages):
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
        outbound = []
        for message in messages:
            if message.type == 'system':
                outbound.append(SystemMessage(content=SYSTEM_PROMPT))
            elif message.type in ('human', 'tool'):
                content = safe_text(message.content, secrets=(self.settings.api_key.get_secret_value(),))
                if message.type == 'human':
                    outbound.append(HumanMessage(content=content))
                else:
                    outbound.append(ToolMessage(content=content, tool_call_id=message.tool_call_id))
            elif message.type == 'ai':
                # Never resend provider reasoning/content, metadata or invalid arguments.
                calls = [{'name': c['name'], 'id': c['id'], 'args': {}} for c in message.tool_calls]
                if calls:
                    outbound.append(AIMessage(content='', tool_calls=calls))
            else:
                raise GroqProviderError('unsupported_message_type')
        names={call['id']:call['name'] for message in outbound if message.type=='ai' for call in message.tool_calls}
        def diagnostic_observation(content):
            try:return json.loads(content)
            except (ValueError,TypeError):return {'status':'non_structured_tool_message'}
        self.runtime['tool_observations']=[{'tool':names.get(message.tool_call_id,'unknown'),
            'observation':diagnostic_observation(message.content)} for message in outbound if message.type=='tool']
        self.runtime['attempts'] += 1
        try:
            final_review=bool(messages and messages[-1].additional_kwargs.get('bo4_final_review'))
            reply = self.client.invoke(outbound, config={'callbacks': []},
                **({'tool_choice':'none'} if final_review else {}))
        except Exception as error:
            self.runtime['last_error'] = provider_code(error)
            body=getattr(error,'body',None)
            detail=body.get('error',body) if isinstance(body,dict) else {}
            code=detail.get('code') if isinstance(detail,dict) else None
            self.runtime['last_error_details']={'http_status':getattr(error,'status_code',None),
                'provider_code':code if isinstance(code,str) and re.fullmatch(r'[a-z_]{1,60}',code) else None}
            raise GroqProviderError(provider_code(error)) from None
        self.runtime['successful_calls'] += 1
        if getattr(reply, 'invalid_tool_calls', []):
            raise GroqProviderError('invalid_tool_call_schema')
        return reply


def create_groq_model(settings: GroqSettings, *, factory=None):
    """Explicit construction only; no automatic provider activation or fallback."""
    os.environ['LANGSMITH_TRACING'] = 'false'
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    if factory is None:
        from langchain_groq import ChatGroq
        factory = ChatGroq
    try:
        client = factory(model=settings.model, api_key=settings.api_key,
                         temperature=settings.temperature, timeout=settings.timeout,
                         max_retries=settings.max_retries)
    except Exception:
        raise GroqConfigurationError('groq_client_initialization_failed') from None
    return GroqToolModel(client, settings)
