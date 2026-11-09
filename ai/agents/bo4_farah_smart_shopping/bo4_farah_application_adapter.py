"""Translate the current BO4 wire contract without trusting browser ownership.

The hosting application supplies access/session and image ACL implementations.
No endpoint is mounted, no token parsed, no user/session invented on import.
"""
import os
import re
from types import SimpleNamespace
from typing import Protocol
from urllib.parse import urlsplit
from fastapi import HTTPException
from pydantic import ValidationError

from .bo4_farah_api_schemas import AnalyzeInput
from .bo4_farah_application_service import BO4Principal
from .bo4_farah_schemas import ShoppingProduct,ShoppingRequest,WardrobeItem,BudgetContext,ShoppingDecision,GarmentEvidence
from .bo4_farah_groq_client import GroqConfigurationError
from .data.bo4_farah_polyvore_parquet_inspector import _local,_hash


class AuthorizedImageResolver(Protocol):
    def candidate(self, principal:BO4Principal, image_id:str) -> ShoppingProduct:
        """Check image ACL and return canonical stable ID plus local image path."""
        ...
    def owned(self, principal:BO4Principal, image_id:str) -> WardrobeItem:
        """Resolve a wire image ID to an item actually owned by this principal."""
        ...
    def public_image_id(self, principal:BO4Principal, product_id:str) -> str:
        """Return this owner's authorized opaque image ID, never a local path."""
        ...


class BO4ApplicationAdapter:
    def __init__(self, service, *, images:AuthorizedImageResolver):
        self.service,self.images=service,images

    def handle(self, session_context, body):
        try:
            principal=self.service.authenticate_context(session_context)
        except PermissionError:
            raise HTTPException(401,'authentication_required') from None
        except Exception:
            raise HTTPException(503,'bo4_service_unavailable') from None
        try:
            body=AnalyzeInput.model_validate(body.model_dump() if isinstance(body,AnalyzeInput) else body)
        except ValidationError:
            raise HTTPException(422,'validation_error') from None
        try:
            self._validate_link(body)
            if body.provider=='groq':
                if os.environ.get('BO4_FARAH_ALLOW_GROQ_API')!='1':raise HTTPException(403,'groq_server_disabled')
                if body.cloud_consent is not True:raise HTTPException(403,'groq_consent_required')
            candidate=ShoppingProduct.model_validate(self.images.candidate(principal,body.candidate.image_id).model_dump())
            if not candidate.image_path:raise FileNotFoundError()
            _local(candidate.image_path)
            candidate=candidate.model_copy(update={'price':body.price,'currency':body.currency,
                'category':body.candidate.category or candidate.category})
            declared=body.candidate.confirmed_attributes.model_dump(exclude_none=True)
            if declared:
                evidence=candidate.garment_evidence.model_dump() if candidate.garment_evidence else {}
                candidate=candidate.model_copy(update={'garment_evidence':GarmentEvidence.model_validate({
                    **evidence,**declared,'source':'user_confirmed','confirmed_fields':list(declared)})})
            supplied=None if body.wardrobe is None else [self.images.owned(principal,i.image_id) for i in body.wardrobe]
            context=None if body.outfit_context is None else [self.images.owned(principal,i.image_id) for i in body.outfit_context]
            request=ShoppingRequest(user_id=principal.subject,product=candidate,
                wardrobe_items=supplied,outfit_context=context,budget=BudgetContext(budget=body.budget,currency=body.currency),
                intent=body.intent,intended_occasion=body.intended_occasion)
            result=self.service.analyze(session_context,request,provider=body.provider,cloud_consent=body.cloud_consent)
            if result.get('stop_reason')=='model_error':
                code=next((c for c in result.get('errors',[]) if re.fullmatch('model:[a-z_]{1,80}',c)), 'model:provider_unavailable')
                raise HTTPException(504 if code=='model:provider_timeout' else 502,code)
            return self._response(principal,body,result)
        except HTTPException:
            raise
        except GroqConfigurationError as error:
            code=str(error)
            allowed={'missing_groq_api_key','missing_groq_model','invalid_groq_configuration',
                     'private_env_must_be_untracked_and_git_ignored'}
            raise HTTPException(503,code if code in allowed else 'groq_configuration_unavailable') from None
        except PermissionError:
            raise HTTPException(403,'bo4_access_denied') from None
        except FileNotFoundError:
            raise HTTPException(404,'unknown_or_expired_image') from None
        except (ValidationError,ValueError,TypeError):
            raise HTTPException(422,'bo4_mapping_invalid') from None
        except Exception:
            # Do not expose paths, credentials or repository/SDK exception text.
            raise HTTPException(503,'bo4_service_unavailable') from None

    @staticmethod
    def _validate_link(body):
        if body.product_link:
            try:
                url=urlsplit(body.product_link)
                valid=url.scheme in ('http','https') and url.hostname and not url.username and not url.password
                valid=valid and not any(c.isspace() for c in body.product_link)
                url.port
            except ValueError:valid=False
            if not valid:raise HTTPException(422,'invalid_product_link')
            if not body.product_confirmation:raise HTTPException(409,'product_link_unconfirmed')

    def _response(self, principal, body, result):
        from .bo4_farah_advice import build_advice,shopping_summary
        from .scoring.bo4_farah_purchase_assessment import assess
        request=ShoppingRequest.model_validate(result['provided_data'])
        observations={row['tool_name']:row['result'] for row in result['tool_results']}
        budget=result['decision_report']['measured_budget']
        compatibility=observations.get('bo4_farah_compatibility',{'status':'not_evaluated'})
        visual=observations.get('bo4_farah_redundancy',{'status':'unavailable'})
        cache={request.product.product_id:body.candidate.image_id}
        def public(identifier):
            if identifier not in cache:
                token=self.images.public_image_id(principal,identifier)
                if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{32}',token):
                    raise ValueError('Invalid public image mapping')
                cache[identifier]=token
            return cache[identifier]
        items=request.wardrobe_items
        def view(item):
            # Reuse canonical attributes; browser attributes are declarations,
            # never proof of ownership or verified retailer facts.
            profile=item.garment_evidence
            return SimpleNamespace(image_id=public(item.product_id),category=item.category,
                confirmed_attributes=SimpleNamespace(**{key:getattr(profile,key) if profile and key in profile.confirmed_fields else None
                                                       for key in ('color','pattern','silhouette','length')}))
        hashes={public(i.product_id):_hash(_local(i.image_path)) for i in [request.product]+(items or []) if i.image_path}
        candidate_hash=hashes.get(body.candidate.image_id)
        exact=[public(i.product_id) for i in items or [] if candidate_hash and hashes.get(public(i.product_id))==candidate_hash]
        detected={public(i.product_id):i.garment_evidence.model_dump() for i in [request.product]+(items or []) if i.garment_evidence}
        assessment=assess(view(request.product),None if items is None else [view(i) for i in items],hashes,
            selected=None if request.outfit_context is None else [view(i) for i in request.outfit_context],detected_attributes=detected)
        proposals=observations.get('bo4_farah_wardrobe',{}).get('outfit_proposals',{})
        if proposals.get('status')=='available':
            # Project explicitly; raw tool records contain private paths/IDs.
            assessment['outfit_ideas']=[{'image_ids':[public(i) for i in idea['image_ids']],
                **{key:idea[key] for key in ('title','explanation','categories','candidate_rank','candidate_count',
                    'ranking_evaluated','ranking_comparison','output_semantics','evaluation_scope') if key in idea},
                'compatibility_validated':False} for idea in proposals.get('ideas',[])]
            assessment['idea_count']=len(assessment['outfit_ideas'])
        assessment.update(intended_occasion=body.intended_occasion,
            occasion_status=proposals.get('occasion_status','unavailable'),
            proposal_ranking_status=proposals.get('ranking_status','not_evaluated'),
            proposal_ranking_comparison=proposals.get('ranking_comparison'),
            proposal_scope='entire_authorized_wardrobe',manual_context_affects_proposals=False)
        if proposals.get('ranking_evaluated'):
            assessment['limitations']=[text for text in assessment.get('limitations',[]) if not text.startswith('Idées non classées')]
            assessment['limitations'].append('Classement relatif appris sur Polyvore ; style personnel et occasion non validés.')
        matches=[{'product_id':public(row['product_id']),'rank':row['rank'],
                  'cosine_similarity':row['cosine_similarity']} for row in visual.get('matches',[])]
        safe_compatibility={'status':compatibility['status'],'score':compatibility.get('score'),
            'exploratory_context_similarity':compatibility.get('exploratory_context_similarity'),
            'evaluation_scope':compatibility.get('evaluation_scope'),'calibrated':False,'style_occasion_validated':False}
        ranked=compatibility.get('relative_ranking')
        if ranked:
            safe_compatibility['relative_ranking']=[{'image_id':public(row['product_id']),
                'rank':row['rank'],'raw_logit':row['score']} for row in ranked['ranking']]
            safe_compatibility['output_semantics']='raw_ranking_logit_not_probability'
        decision=ShoppingDecision.model_validate(result['decision'])
        missing=result['missing_information']
        advice=build_advice(decision.recommendation,budget,visual,compatibility,missing)
        fields=[label for label,absent in (('le prix',body.price is None),('votre budget',body.budget is None),
            ('la catégorie du produit',request.product.category is None),('des vêtements à comparer',not items)) if absent]
        summary=shopping_summary(budget,visual,compatibility,exact)
        summary['missing_fields']=fields
        return {'mode':result.get('application_context',{}).get('execution_mode','local_tools'),
            'decision':{key:getattr(decision,key) for key in ('recommendation','compatibility_score','confidence')},
            'explanation':advice,'explanation_fr':advice,'budget':{key:budget.get(key) for key in
                ('status','price','price_currency','available_budget','budget_currency','amount_difference','overrun')},
            'redundancy':{'status':visual['status'],'matches':matches,'catalog_identity_status':'not_established',
                          'redundancy_status':'not_established'},
            'compatibility':safe_compatibility,'rag':{'status':observations.get('bo4_farah_knowledge',{}).get('status','unavailable')},
            'candidate_source':{'image_id':body.candidate.image_id,'image_sha256':candidate_hash,'source':'manual_upload',
                'category':request.product.category,'title':body.product_title,'retailer_verified':False,'price_source':'user_entered'},
            'image_evidence':{'exact_match_image_ids':exact,'product_identity_verified':False},
            'purchase_assessment':assessment,'shopping_summary':summary,
            'tool_calls':[{'name':row['tool_name'],'status':row['status'],'error':row.get('error')} for row in result['tool_results']],
            'errors':result['errors'],'stop_reason':result.get('stop_reason'),'missing_information':missing,
            'limitations':['Relative ranking is not validated personal style, occasion suitability or purchase probability.']}
