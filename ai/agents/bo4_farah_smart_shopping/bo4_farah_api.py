"""Independent localhost BO4 API. No shared backend, startup inference or cloud calls."""
import json
from contextlib import asynccontextmanager
import os
import hashlib
import re
from functools import lru_cache
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError

from .bo4_farah_api_schemas import AnalyzeInput, CompareInput, TypeAwareStudioInput
from .bo4_farah_image_service import ImageStore, MAX_UPLOAD_BYTES
from .bo4_farah_schemas import ShoppingRequest, ShoppingProduct, BudgetContext, WardrobeItem
from .bo4_farah_agent import BO4FarahAgent
from .bo4_farah_link_import import LinkInput, LinkImportError, import_link
from .bo4_farah_run_real_data import LocalToolDriver
from .data.bo4_farah_dataset_validator import BO4_ROOT
from .data.bo4_farah_polyvore_parquet_inspector import _local, _hash
from .data.bo4_farah_polyvore_loader import _read_json

# Populate process environment from bo4_farah.env if not already set
_env_path = BO4_ROOT / 'bo4_farah.env'
if _env_path.is_file():
    try:
        from dotenv import dotenv_values
        for _k, _v in dotenv_values(_env_path, interpolate=False).items():
            if _k not in os.environ and _v is not None:
                os.environ[_k] = _v
    except Exception:
        pass


def create_app(*, store=None, encoder_factory=None, model_factory=None, origins=None, compatibility_engine=None,
               load_trained_compatibility=False, artifact_directory=None,
               local_visual_demo=False, visual_storage_path=None):
    os.environ['LANGSMITH_TRACING']='false'
    os.environ['LANGCHAIN_TRACING_V2']='false'
    origins = origins if origins is not None else os.environ.get('BO4_FARAH_CORS_ORIGINS','http://localhost:8443,http://127.0.0.1:8443,http://localhost:5173,http://127.0.0.1:5173').split(',')
    origins = [o.strip() for o in origins if o.strip()]
    if any(o=='*' or urlsplit(o).scheme not in ('http','https') or not urlsplit(o).netloc or urlsplit(o).path for o in origins):
        raise ValueError('CORS requires explicit HTTP origins without paths')
    store = store or ImageStore(BO4_ROOT/'bo4_farah_image_uploads')
    encoder, lock, dataset_images = None, RLock(), {}
    detections = {}
    visual_index = None
    trained_attempted = False
    trained_error = None
    @asynccontextmanager
    async def lifespan(app):
        nonlocal visual_index
        try:yield
        finally:
            if visual_index is not None:
                visual_index.client.close()
                visual_index=None
    app = FastAPI(title='DressMe BO4 Farah',version='1.0',debug=False,lifespan=lifespan)

    @app.get('/bo4/readiness')
    def readiness():
        """Safe process-local configuration diagnostics; no inference or network."""
        from .bo4_farah_groq_client import load_groq_settings, GroqConfigurationError
        groq = {'server_enabled': os.environ.get('BO4_FARAH_ALLOW_GROQ_API') == '1',
                'configuration_valid': False}
        try:
            settings = load_groq_settings()
            groq.update(configuration_valid=True, model=settings.model)
        except GroqConfigurationError as error:
            groq['error_code'] = str(error)
        except Exception:
            groq['error_code'] = 'groq_configuration_unavailable'
        return {'groq': groq, 'visual_index_configured': local_visual_demo,
                'agent':{'primary_mode':'groq_when_authorized_and_consented',
                         'groq_max_turns':10,'local_recovery':'explicit_provider_warning'},
                'trained_model_loading_enabled': load_trained_compatibility or compatibility_engine is not None,
                'purchase_policy': {'buy_enabled': True, 'buy_requires': 'explicit_user_confirmed_evidence', 'budget_overrun': 'SKIP',
                                    'otherwise': 'REVIEW'},
                'experiments': {'abo': 'evaluation_only', 'fashioniq': 'evaluation_only'}}
    def get_visual_index():
        nonlocal visual_index
        if not local_visual_demo:return None
        if visual_index is None:
            from qdrant_client import QdrantClient
            from .bo4_farah_visual_index import BO4VisualIndex
            path=_local(Path(visual_storage_path) if visual_storage_path else
                BO4_ROOT/'bo4_farah_storage/.cache/bo4_farah_demo_qdrant')
            if not path.name.startswith('bo4_farah_'):raise ValueError('BO4 demo storage required')
            path.mkdir(parents=True,exist_ok=True)
            client=QdrantClient(path=str(path))
            try:
                configured=BO4VisualIndex(client,encoder=get_encoder())
                configured.ensure_collection()
                visual_index=configured
            except Exception:
                client.close()
                raise
        return visual_index

    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','DELETE'],allow_headers=['Content-Type'],allow_credentials=False)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,error):
        field_labels = {
            'candidate': 'produit candidat',
            'wardrobe': 'garde-robe',
            'outfit_context': 'tenue de référence',
            'image_id': 'référence d’image',
            'category': 'catégorie',
            'price': 'prix',
            'budget': 'budget',
            'currency': 'devise',
            'provider': 'fournisseur',
            'cloud_consent': 'consentement cloud',
            'body': 'requête',
        }
        messages = {
            'extra_forbidden': 'champ non reconnu par le serveur actif',
            'string_pattern_mismatch': 'référence d’image invalide',
            'string_too_short': 'valeur obligatoire',
            'decimal_parsing': 'montant décimal invalide',
            'value_error': 'valeur invalide',
            'list_too_long': 'trop d’éléments',
            'json_invalid': 'JSON invalide',
        }
        errors = []
        for item in error.errors():
            location = item.get('loc', ())
            field = next((str(part) for part in reversed(location) if isinstance(part, str)), 'requête')
            error_type = item.get('type', 'value_error')
            message = messages.get(error_type, 'valeur invalide')
            if error_type in ('too_long','list_too_long') and field in ('wardrobe','outfit_context'):
                maximum = item.get('ctx',{}).get('max_length')
                if type(maximum) is int:
                    message = f'{maximum} vêtements maximum' if field=='wardrobe' else f'{maximum} pièces maximum dans une tenue'
            errors.append({
                'loc': list(location),
                'field': field,
                'label_fr': field_labels.get(field, field),
                'type': error_type,
                'message_fr': message,
            })
        return JSONResponse({'detail': 'validation_error', 'errors': errors}, status_code=422)

    @app.middleware('http')
    async def origin_guard(request, call_next):
        origin=request.headers.get('origin')
        if origin and origin not in origins:
            return JSONResponse({'detail':'origin_not_allowed'},status_code=403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    def get_encoder():
        nonlocal encoder
        with lock:
            if encoder is None:
                if encoder_factory is None:
                    from .vision.bo4_farah_clip_adapter import OfflineClipEncoder
                    candidate = OfflineClipEncoder().load()
                else:
                    candidate = encoder_factory()
                encoder = candidate
            return encoder

    def get_compatibility_engine():
        nonlocal compatibility_engine, trained_attempted, trained_error
        with lock:
            if compatibility_engine is not None or not load_trained_compatibility or trained_attempted:
                return compatibility_engine
            trained_attempted = True
            try:
                from .vision.bo4_farah_trained_compatibility import load_local_trained_engine
                compatibility_engine = load_local_trained_engine(get_encoder(), artifact_directory)
            except FileNotFoundError:
                trained_error = 'trained_artifacts_missing'
            except Exception:
                # Never return filesystem paths or arbitrary exception text over HTTP.
                trained_error = 'trained_artifact_or_encoder_validation_failed'
            return compatibility_engine

    @lru_cache(maxsize=5)
    def dataset_case(number):
        if not 0<=number<5:
            raise HTTPException(404,'unknown_polyvore_case')
        from .data.bo4_farah_real_data_adapter import prepare_real_demo
        try:
            demo = prepare_real_demo(case_number=number)
        except FileNotFoundError:
            raise HTTPException(503,'polyvore_local_files_unavailable') from None
        except ValueError:
            raise HTTPException(409,'polyvore_source_integrity_error') from None
        index = BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_compatibility_sample_index.json'
        raw = _read_json(index)['questions'][number]
        metadata = _read_json(BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json')
        def item(identifier,letter=None):
            path=_local(index.parent/raw['images'][identifier]['relative_path'])
            token='pv-'+hashlib.sha256(path.name.encode()).hexdigest()[:24]
            dataset_images[token]=(path,raw['images'][identifier]['sha256'])
            return {'item_id':identifier,'category':metadata.get(identifier,{}).get('semantic_category'),
                    'image_url':f'/bo4/images/{token}','option':letter}
        return {'case':number,'question_id':demo.reference_context.question_id,'split':'validation',
                'context_role':demo.reference_context.role,'blank_position':demo.reference_context.blank_position,
                'visible_items':[item(m.item.product_id) for m in demo.reference_context.visible_items],
                'candidates':[item(o['item_id'],o['letter']) for o in raw['options']],
                'price':None,'merchant_available':None}

    def uploaded_path(token):
        try:
            return store.resolve(token)[0]
        except FileNotFoundError:
            raise HTTPException(404,'unknown_or_expired_image') from None
        except ValueError:
            raise HTTPException(409,'image_integrity_error') from None

    def local_detection(token, category=None):
        path=uploaded_path(token)
        linked=getattr(store,'linked_product',lambda token:None)(token)
        if linked:
            # Keep page identity; condition existing visual prompts on this item,
            # rather than first classifying every garment in the styled photo.
            linked_key=('linked_attributes',token,category)
            with lock:
                if linked_key in detections:return detections[linked_key]
                from .bo4_farah_link_import import declared_attributes
                declared=linked.get('attributes') or declared_attributes(linked)
                visual={}
                title=linked.get('title') or ''
                subtype=next((label for pattern,label in (
                    (r'\b(sweater|pullover|pull)\b','pull'),(r'\bcardigan\b','cardigan'),
                    (r'\b(t-shirt|tee)\b','t-shirt'),(r'\bblouse\b','blouse'),
                    (r'\b(shirt|chemise)\b','chemise'),(r'\bblazer\b','blazer'),
                    (r'\b(scarf|écharpe|foulard)\b','scarf'),
                    (r'\b(sandal|sandals|sandales)\b','sandales')) if re.search(pattern,title,re.I)),None)
                try:
                    attributes=getattr(get_encoder(),'detect_attributes',None)
                    if attributes and linked.get('category'):
                        visual=attributes(str(path),category=category or linked['category'],item_label=subtype)
                except Exception:
                    visual={'status':'unavailable','values':{}}
                values={**visual.get('values',{}),**declared}
                result={'item_label':linked.get('title'),'fine_item_label':linked.get('title'),
                    'category':linked.get('category'),
                    'status':'suggested' if linked.get('category') else 'unknown',
                    'confidence':None,'identity_source':'product_page',
                    'detected_attributes':{**visual,'status':'estimated' if values else 'unavailable','values':values,
                        'measurements':{key:value for key,value in visual.get('measurements',{}).items() if key not in declared},
                        'visual_observations':visual,
                        'sources':{key:'product_page' if key in declared else 'automatic_visual_estimate' for key in values}},
                    'garment_profile':{'status':'unavailable','values':{}}}
                from .bo4_farah_link_import import declared_garment_type
                named_type=declared_garment_type(linked.get('title'))
                if named_type:
                    result['garment_profile']={'status':'estimated','values':{'garment_type':named_type},
                                               'source':'product_page'}
                if len(detections)>=128:detections.pop(next(iter(detections)))
                detections[linked_key]=result
                return result
        key=(_hash(path),category,token if linked else None)
        with lock:
            if key in detections:
                return detections[key]
            detector=get_encoder()
            identify=getattr(detector,'identify',None)
            if identify is None:
                return {}
            result=dict(identify(str(path)))
            profile=getattr(detector,'describe_garment',None)
            if profile is not None:
                try: result['garment_profile']=profile(str(path),category=category or result.get('category'))
                except Exception: result['garment_profile']={'status':'unavailable','values':{}}
            attributes=getattr(detector,'detect_attributes',None)
            if attributes is not None:
                import inspect
                subtype_args={'item_label':result.get('item_label')} if 'item_label' in inspect.signature(attributes).parameters else {}
                result['detected_attributes']=attributes(str(path),category=category or result.get('category'),**subtype_args)
            from .scoring.bo4_farah_purchase_assessment import GARMENT_LABELS
            result['fine_item_label']=GARMENT_LABELS.get(result.get('garment_profile',{}).get('values',{}).get('garment_type'))
            if len(detections)>=128:
                detections.pop(next(iter(detections)))
            detections[key]=result
            return result

    @app.get('/bo4/health')
    def health():
        return {'status':'ok','agent':'bo4_farah','groq_api_enabled':os.environ.get('BO4_FARAH_ALLOW_GROQ_API')=='1'}

    @app.get('/bo4/tools')
    def tools_status():
        from .vision.bo4_farah_clip_adapter import local_snapshot, ClipUnavailableError
        try:
            local_snapshot()
            clip='local_weights_present_not_yet_loaded' if encoder is None else 'loaded'
        except ClipUnavailableError:
            clip='unavailable'
        engine = get_compatibility_engine()
        meta = getattr(engine,'metadata',None)
        trained = {'status':'ready' if meta else 'injected' if engine else 'unavailable',
                   'reason':trained_error,'model_version':meta.get('model_version') if meta else None,
                   'weights_sha256':meta.get('weights_sha256') if meta else None,
                   'evaluation_scope':'held_out_polyvore_fitb' if meta else None,
                   'output_semantics':'ranking_utility_not_probability' if meta else None,
                   'style_occasion_validated':False,'purchase_policy_changed':False}
        return {'budget':'available','wardrobe':'user_supplied_only','clip':'loaded' if encoder is not None else clip,
                'compatibility':'trained_polyvore_ranker' if engine else 'clip_context_baseline_exploratory',
                'evaluated_compatibility':'available' if engine else 'not_evaluated',
                'trained_compatibility':trained,'rag':'unavailable',
                'groq':'explicit_provider_and_consent_required','merchant_connector':'unavailable'}

    @app.post('/bo4/product-link')
    def product_link(body:LinkInput):
        # Explicit button action only. Public HTTPS, bounded and DNS-pinned.
        try:
            return import_link(body.url, store)
        except LinkImportError as error:
            raise HTTPException(422, str(error)) from None
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @app.post('/bo4/images',status_code=201)
    async def upload(request:Request):
        # Raw bounded stream avoids UploadFile spooling outside the BO4 directory.
        blob=bytearray()
        async for chunk in request.stream():
            blob.extend(chunk)
            if len(blob)>MAX_UPLOAD_BYTES:
                raise HTTPException(413,'upload_size_limit')
        try:
            return store.save(bytes(blob),request.headers.get('content-type','').split(';')[0])
        except ValueError as error:
            raise HTTPException(422,str(error)) from None

    @app.get('/bo4/images/{token}')
    def image(token:str):
        if token.startswith('pv-'):
            if not re.fullmatch(r'pv-[0-9a-f]{24}',token):
                raise HTTPException(404,'unknown_image')
            if token not in dataset_images:
                for n in range(5): dataset_case(n)
            entry=dataset_images.get(token)
            if entry is None:
                raise HTTPException(404,'unknown_image')
            path,digest=entry
            if _hash(path)!=digest:
                raise HTTPException(409,'image_integrity_error')
            return FileResponse(path,media_type='image/jpeg')
        try:
            path,mime=store.resolve(token)
        except FileNotFoundError:
            raise HTTPException(404,'unknown_or_expired_image') from None
        except ValueError:
            raise HTTPException(409,'image_integrity_error') from None
        return FileResponse(path,media_type=mime)

    @app.delete('/bo4/images/{token}',status_code=204)
    def delete_image(token:str):
        try: store.delete(token)
        except FileNotFoundError: raise HTTPException(404,'unknown_image') from None

    @app.post('/bo4/images/{token}/identify')
    def identify_image(token:str):
        path = uploaded_path(token)
        try:
            with lock:
                result = local_detection(token)
                if not result:
                    raise RuntimeError('No local classifier configured')
                return result
        except Exception:
            raise HTTPException(503,'local_category_detection_unavailable') from None

    @app.post('/bo4/analyze')
    def analyze(body:AnalyzeInput):
        # No merchant connector exists: a typed URL is never verified metadata.
        if body.product_link:
            try:
                source=urlsplit(body.product_link)
                valid=(source.scheme in ('http','https') and bool(source.hostname)
                       and not source.username and not source.password
                       and not any(c.isspace() for c in body.product_link))
                source.port  # Reject malformed ports without resolving DNS.
            except ValueError:
                valid=False
            if not valid:
                raise HTTPException(422,'invalid_product_link')
            if not body.product_confirmation:
                raise HTTPException(409,'product_link_unconfirmed')
        # Independent controls, checked before uploads/model loading/client creation.
        provider_warning = None
        use_groq = body.provider == 'groq'
        if use_groq and os.environ.get('BO4_FARAH_ALLOW_GROQ_API')!='1':
            use_groq = False
            provider_warning = 'groq_server_disabled'
        if use_groq and not body.cloud_consent:
            use_groq = False
            provider_warning = 'groq_consent_required'
        if body.wardrobe and (len({i.image_id for i in body.wardrobe})!=len(body.wardrobe) or any(i.image_id==body.candidate.image_id for i in body.wardrobe)):
            raise HTTPException(422,'duplicate_or_candidate_wardrobe_image')
        if body.outfit_context and (
            len({i.image_id for i in body.outfit_context}) != len(body.outfit_context)
            or any(i.image_id == body.candidate.image_id for i in body.outfit_context)
        ):
            raise HTTPException(422,'duplicate_or_candidate_outfit_context_image')
        # Automatic local detection; never substitute missing model output.
        detected_attributes={}
        detected_labels={}
        garment_profiles={}
        def detected_item(item):
            try: detection=local_detection(item.image_id,item.category)
            except Exception: detection={}
            detected_labels[item.image_id]=detection.get('item_label')
            from .bo4_farah_schemas import GarmentEvidence
            profile=detection.get('garment_profile',{})
            try:
                declared=item.confirmed_attributes.model_dump(exclude_none=True)
                attribute_result=detection.get('detected_attributes',{})
                visual_values={key:value for key,value in attribute_result.get('values',{}).items()
                               if attribute_result.get('sources',{}).get(key)!='product_page'}
                attributes={**visual_values,**declared}
                garment_profiles[item.image_id]=GarmentEvidence(
                    **{key:value for key,value in {**profile.get('values',{}),**attributes}.items()
                       if key in GarmentEvidence.model_fields},
                    confirmed_fields=list(declared),source='local_visual_estimate') if profile.get('status')=='estimated' or attributes else None
            except (ValueError,TypeError):
                garment_profiles[item.image_id]=None
            values=detection.get('detected_attributes',{}).get('values',{})
            from .bo4_farah_api_schemas import ConfirmedAttributes
            # Validate model vocabulary before it participates in any insight.
            try: detected_attributes[item.image_id]=ConfirmedAttributes(**values).model_dump()
            except ValueError: detected_attributes[item.image_id]={}
            if item.category is None and detection.get('category') in ('tops','bottoms','dresses','outerwear','footwear','bags','accessories'):
                return item.model_copy(update={'category':detection['category'],'category_source':'suggested'})
            return item
        body=body.model_copy(update={
            'candidate':detected_item(body.candidate),
            'wardrobe':None if body.wardrobe is None else [detected_item(i) for i in body.wardrobe],
            'outfit_context':None if body.outfit_context is None else [detected_item(i) for i in body.outfit_context]})
        candidate=ShoppingProduct(product_id=body.candidate.image_id,image_path=str(uploaded_path(body.candidate.image_id)),
                                  garment_evidence=garment_profiles.get(body.candidate.image_id),
                                  category=body.candidate.category,price=body.price,currency=body.currency if body.price is not None else None)
        wardrobe=None if body.wardrobe is None else [WardrobeItem(product_id=i.image_id,image_path=str(uploaded_path(i.image_id)),category=i.category,
            garment_evidence=garment_profiles.get(i.image_id)) for i in body.wardrobe]
        outfit_context=None if body.outfit_context is None else [
            WardrobeItem(product_id=i.image_id, image_path=str(uploaded_path(i.image_id)),
                         garment_evidence=garment_profiles.get(i.image_id),
                         image_reference=f'/bo4/images/{i.image_id}', category=i.category)
            for i in body.outfit_context
        ]
        request=ShoppingRequest(user_id='request-user',product=candidate,wardrobe_items=wardrobe,
                                outfit_context=outfit_context,
                                intended_occasion=body.intended_occasion, purchase_assessment=body.purchase_assessment,
                                budget=None if body.budget is None else BudgetContext(budget=body.budget,currency=body.budget_currency or body.currency),intent=body.intent)
        model=LocalToolDriver()
        mode='local_tools_no_llm'
        if use_groq:
            try:
                if model_factory is None:
                    from .bo4_farah_groq_client import load_groq_settings,create_groq_model
                    model=create_groq_model(load_groq_settings())
                else: model=model_factory()
            except Exception as error:
                from .bo4_farah_groq_client import GroqConfigurationError
                if isinstance(error, GroqConfigurationError):
                    provider_warning = str(error)
                else:
                    provider_warning = 'groq_configuration_unavailable'
                model = LocalToolDriver()
            else:
                mode='groq_tool_calling'
        try: current_encoder=get_encoder()
        except Exception: current_encoder=None
        # Serialize model inference to keep local CPU/memory usage bounded.
        with lock:
            overrides=None
            visual_status='not_configured'
            if local_visual_demo:
                try:
                    index=get_visual_index()
                    for item in wardrobe or []:
                        index.index_image(owner_id=request.user_id,item_id=item.product_id,
                            image_path=item.image_path,category=item.category or 'unknown',
                            image_reference=f'/bo4/images/{item.product_id}')
                    from .bo4_farah_redundancy_tool import redundancy_tool
                    overrides={'bo4_farah_redundancy':lambda r,o:redundancy_tool(
                        r,current_encoder,visual_index=index,authenticated_owner_id=request.user_id)}
                    visual_status='ready'
                except Exception:
                    visual_status='unavailable'
                    overrides={'bo4_farah_redundancy':lambda r,o:{'status':'unavailable','score':None,
                        'matches':[],'reason':'persistent_visual_index_unavailable'}}
            result=BO4FarahAgent(model=model,encoder=current_encoder,tool_overrides=overrides,
                                 compatibility_engine=get_compatibility_engine(),
                                 compatibility_encoder=current_encoder if outfit_context is not None else None,
                                 require_evidence_review=mode=='groq_tool_calling',
                                 max_iterations=10 if mode=='groq_tool_calling' else 6).run(request)
        if result['stop_reason']=='model_error':
            code=result['errors'][-1]
            provider_warning = code
            mode='local_tools_no_llm'
            # Explicit recovery runs the same graph with the local tool driver.
            # No synthetic observations and no retry against the provider.
            with lock:
                result=BO4FarahAgent(model=LocalToolDriver(),encoder=current_encoder,tool_overrides=overrides,
                    compatibility_engine=get_compatibility_engine(),
                    compatibility_encoder=current_encoder if outfit_context is not None else None,
                    max_iterations=6).run(request)
        groq_runtime = dict(getattr(model, 'runtime', {}))
        if mode=='groq_tool_calling' and result.get('decision_source')!='llm_agent' and provider_warning is None:
            provider_warning = ('groq_iteration_limit' if result.get('stop_reason')=='iteration_limit'
                                else 'groq_final_verdict_missing_or_invalid')
        observations={t['tool_name']:t['result'] for t in result['tool_results']}
        measured_budget=result['decision_report']['measured_budget']
        from .bo4_farah_advice import build_advice, shopping_summary
        compatibility=observations.get('bo4_farah_compatibility',
                                       result['decision_report']['measured_compatibility'])
        explanation_fr=build_advice(
            result['decision']['recommendation'], measured_budget,
            observations.get('bo4_farah_redundancy', {'status': 'unavailable'}),
            compatibility, result['missing_information'])
        # Byte identity is evidence about an image, never about a physical product.
        candidate_hash = _hash(Path(candidate.image_path))
        linked_source=getattr(store,'linked_product',lambda token:None)(candidate.product_id) or {}
        exact_matches = [i.product_id for i in wardrobe or [] if _hash(Path(i.image_path)) == candidate_hash]
        missing_fields = [label for label, missing in (
            ('le prix', body.price is None), ('votre budget', body.budget is None),
            ('la catégorie du produit', body.candidate.category is None),
            ('des vêtements à comparer', not wardrobe)) if missing]
        from .scoring.bo4_farah_purchase_assessment import assess
        from .bo4_farah_diagnostics import log_analysis
        all_items = [body.candidate]+(body.wardrobe or [])+(body.outfit_context or [])
        hashes = {i.image_id:_hash(uploaded_path(i.image_id)) for i in all_items}
        assessment = assess(body.candidate, body.wardrobe, hashes, selected=body.outfit_context,
                            detected_attributes=detected_attributes,
                            garment_types={key:profile.garment_type for key,profile in garment_profiles.items() if profile},
                            garment_profiles={key:profile.model_dump() for key,profile in garment_profiles.items() if profile})
        linked_details=getattr(store,'linked_product',lambda token:None)(body.candidate.image_id)
        if linked_details:
            from .bo4_farah_link_import import declared_attributes
            declared=linked_details.get('attributes') or declared_attributes(linked_details)
            for detail in assessment['attributes']:
                if detail['attribute'] in declared and not getattr(body.candidate.confirmed_attributes,detail['attribute']):
                    detail['source']='product_page'
        proposals=observations.get('bo4_farah_wardrobe',{}).get('outfit_proposals',{})
        if proposals.get('status')=='available':
            assessment['outfit_ideas']=proposals['ideas']
            assessment['idea_count']=len(proposals['ideas'])
            assessment['proposal_source']='bo4_farah_wardrobe'
        else:
            assessment['proposal_source']='request_wardrobe_snapshot'
            from .scoring.bo4_farah_purchase_assessment import select_diverse_ideas
            assessment['outfit_ideas']=select_diverse_ideas(assessment['outfit_ideas'])
            assessment['idea_count']=len(assessment['outfit_ideas'])
        assessment['proposal_scope']='entire_authorized_wardrobe'
        assessment['manual_context_affects_proposals']=False
        assessment['idea_limit']=3
        assessment['proposal_pool_count']=proposals.get('candidate_pool_count')
        assessment['proposal_ranking_status']=proposals.get('ranking_status','not_evaluated')
        assessment['proposal_ranking_comparison']=proposals.get('ranking_comparison')
        assessment['proposal_ranking_reason']=proposals.get('ranking_reason')
        assessment['intended_occasion']=body.intended_occasion
        assessment['occasion_status']=proposals.get('occasion_status','unavailable')
        assessment['occasion_reason']=proposals.get('occasion_reason')
        assessment['proposal_selection_method']=proposals.get('selection_method')
        assessment['proposal_ranking_evaluated']=proposals.get('ranking_evaluated',False)
        if proposals.get('ranking_evaluated'):
            assessment['limitations']=[text for text in assessment.get('limitations',[]) if not text.startswith('Idées non classées')]
            assessment['limitations'].append('Classement appris sur Polyvore ; accord stylistique personnel et occasion non validés.')
        if assessment['occasion_status']=='exploratory_relevance':
            assessment['limitations']=[text for text in assessment.get('limitations',[]) if not text.startswith('Idées non classées')]
            assessment['limitations'].append('Ordre exploratoire pour l’occasion, sans compatibilité stylistique validée.')
        from .scoring.bo4_farah_purchase_assessment import LABELS, GARMENT_LABELS, outfit_observations
        by_id={i.image_id:i for i in all_items}
        occasion_labels={'everyday':'quotidien','work':'travail','formal':'occasion habillée','weekend':'week-end','other':'autre occasion','casual':'casual','sport':'sport','experimental_streetwear':'streetwear expérimental'}
        for idea in assessment['outfit_ideas']:
            parts=[]
            precise_labels=[]
            for identifier in idea['image_ids']:
                item=by_id[identifier]
                color=item.confirmed_attributes.color or detected_attributes.get(identifier,{}).get('color')
                profile=garment_profiles.get(identifier)
                label=GARMENT_LABELS.get(profile.garment_type) if profile else None
                label=label or detected_labels.get(identifier) or LABELS.get(item.category,'pièce')
                precise_labels.append(label)
                parts.append(label+(f' ({color})' if color else ''))
            idea['explanation']=' + '.join(parts)+'.'
            idea['item_labels']=precise_labels
            idea['observations']=outfit_observations(idea.get('garment_evidence',[]))
            components=(idea.get('occasion_evidence') or {}).get('item_scores',[])
            if components and len(components)==len(precise_labels) and body.intended_occasion:
                weakest=min(range(len(components)),key=lambda n:components[n])
                idea['observations'].append(
                    f'Dans cette proposition, la pièce la moins associée visuellement au contexte {occasion_labels[body.intended_occasion]} est : {precise_labels[weakest]}. Ce constat ne prouve pas son inadéquation.')
            idea['occasion_explanation']=(
                'Ordre indicatif selon la ressemblance visuelle avec le contexte demandé ; ce n’est pas une validation de tenue.'
                if proposals.get('occasion_status')=='exploratory_relevance' else
                'Les conflits certains ont été écartés ; les autres détails de l’occasion restent à vérifier.'
                if proposals.get('occasion_status')=='constraint_filter_only' else
                'Aucun classement stylistique fiable pour cette occasion ; ces idées illustrent les pièces disponibles.')
            if body.intended_occasion:
                idea['intended_occasion_label']=occasion_labels[body.intended_occasion]
        log_analysis(result, assessment)
        summary = shopping_summary(measured_budget,
            observations.get('bo4_farah_redundancy', {}), compatibility, exact_matches)
        resemblance = observations.get('bo4_farah_redundancy', {})
        resemblance_rows = [{**row, 'image_url': '/bo4/images/' + row['product_id']}
                            for row in resemblance.get('matches', []) if row.get('product_id')]
        resemblance_state = ('empty_wardrobe' if wardrobe == [] else
                             'unavailable' if resemblance.get('status') in (None, 'unavailable', 'wardrobe_unavailable', 'not_called') else
                             'resemblances_ranked' if resemblance_rows else 'no_comparable_results')
        if body.outfit_context is None:
            count=assessment['idea_count']
            summary['outfit']=(f'{count} idée(s) proposée(s) avec vos vêtements. Leur accord stylistique n’est pas validé.'
                               if count else assessment['outfit_guidance'])
        novelty = [a for a in assessment['attributes'] if a['status'] == 'new_in_snapshot']
        if novelty and not exact_matches and measured_budget['status'] != 'exceeded':
            summary['advice'] = (('' if novelty[0]['source']=='automatic_visual_estimate' else 'D’après vos indications : ')
                                 + novelty[0]['observation'])
        if assessment['idea_count'] and measured_budget['status'] != 'exceeded':
            summary['outfit'] = (f"{assessment['idea_count']} compositions à essayer avec vos photos. "
                                 'Leur accord stylistique reste à vérifier.')
        if result['decision']['recommendation'] in ('buy', 'skip'):
            summary['headline'] = result['decision']['explanation']
            summary['advice'] = result['decision']['explanation']
        from .bo4_farah_advice import customer_summary
        customer=customer_summary(result['decision'],measured_budget,resemblance,compatibility,assessment,exact_matches,
                                  result.get('decision_source','policy_fallback'))
        return {'customer_summary':customer,'local_demo':{'enabled':local_visual_demo,'authentication':'none','scope':'single_local_profile' if local_visual_demo else 'legacy_demo','visual_index_status':visual_status},
                'shopping_verdict':{'buy':'BUY','skip':'SKIP','insufficient_information':'REVIEW','consider':'REVIEW'}.get(result['decision']['recommendation'],'REVIEW'),
                'decision_source':result.get('decision_source','policy_fallback'),
                'llm_verdict':result.get('decision_report',{}).get('llm_verdict'),
                'provider_warning':provider_warning,
                'agent_execution':{'requested_provider':body.provider,'execution_mode':mode,
                    'decision_source':result.get('decision_source','policy_fallback'),
                    'iterations':result.get('iterations'), 'groq':groq_runtime,
                    'evidence_review':result.get('evidence_review')},
                'decision_criteria':result['decision_report']['criteria'],
                'decision_rules':result['decision_report']['applied_rules'],
                'policy_version':result['decision_report']['policy_version'],
                'decision_explanation':result['decision']['explanation'],
                'wardrobe_comparison':{'state':resemblance_state,'items':resemblance_rows,
                    'exact_image_match_ids':exact_matches,'product_identity_verified':False,
                    'notable_similarity_threshold':None,
                    'interpretation':'Raw visual ranking; no validated duplicate threshold.'},
                'purchase_assessment':assessment,'mode':mode,'decision':result['decision'],'explanation':result['explanation'],
                'candidate_source': {'image_id':candidate.product_id, 'image_sha256':candidate_hash,
                    'source':'product_link' if linked_source else 'manual_upload', 'title':body.product_title,
                    'category':body.candidate.category,
                    'title_source':'product_page' if body.product_title and body.product_title==linked_source.get('title') else 'user_entered' if body.product_title else 'unknown',
                    'price_source':'product_page' if body.price is not None and str(body.price)==linked_source.get('price') and body.currency==linked_source.get('currency') else 'user_entered' if body.price is not None else 'unknown',
                    'retailer_price':None, 'retailer_verified':False,
                    'category_source':body.candidate.category_source,
                    'user_confirmed':body.product_confirmation},
                'image_evidence': {'exact_match_image_ids': exact_matches, 'product_identity_verified': False},
                'shopping_summary': summary | {'missing_fields': missing_fields},
                'wardrobe':{'source':'user_supplied','status':'unavailable' if wardrobe is None else 'available',
                            'items':[] if wardrobe is None else [{'image_id':i.product_id,'category':i.category} for i in wardrobe]},
                'budget':measured_budget,'redundancy':observations.get('bo4_farah_redundancy',{'status':'not_called','matches':[]}),
                'compatibility':compatibility,
                'explanation_fr': explanation_fr,
                'rag':observations.get('bo4_farah_knowledge',{'status':'unavailable','reason':'reader_not_configured'}),
                'tool_calls':[{'name':t['tool_name'],'status':t['status'],'error':t['error']} for t in result['tool_results']],
                'missing_information':result['missing_information'],'errors':result['errors'],
                'stop_reason':result['stop_reason'],'product_link_status':'entered_not_verified' if body.product_link else 'not_supplied',
                'merchant_metadata':None}

    @app.post('/bo4/outfits/evaluate')
    def evaluate_outfit(body:AnalyzeInput):
        """Explicit local candidate-context inference; never regenerates wardrobe ideas.

        A single learned utility is not an absolute outfit grade. No Groq, purchase
        action or new graph is involved in this user-requested tool operation.
        """
        if body.provider!='local' or body.cloud_consent:
            raise HTTPException(422,'outfit_evaluation_is_local_only')
        if not body.outfit_context:
            raise HTTPException(422,'outfit_context_required')
        ids=[i.image_id for i in body.outfit_context]
        if len(set(ids))!=len(ids) or body.candidate.image_id in ids:
            raise HTTPException(422,'duplicate_or_candidate_outfit_context_image')
        if body.wardrobe is not None and not set(ids)<={i.image_id for i in body.wardrobe}:
            raise HTTPException(422,'outfit_item_not_in_supplied_wardrobe')
        product=ShoppingProduct(product_id=body.candidate.image_id,
            image_path=str(uploaded_path(body.candidate.image_id)),category=body.candidate.category)
        items=[WardrobeItem(product_id=i.image_id,image_path=str(uploaded_path(i.image_id)),category=i.category)
               for i in body.outfit_context]
        pool=None if body.wardrobe is None else [WardrobeItem(product_id=i.image_id,
            image_path=str(uploaded_path(i.image_id)),category=i.category) for i in body.wardrobe]
        request=ShoppingRequest(user_id='request-user',product=product,outfit_context=items,wardrobe_items=pool)
        with lock:
            engine=get_compatibility_engine()
            if product.category is None or any(i.category is None for i in items):
                measured={'product_id':product.product_id,'status':'not_evaluated','score':None,'reasons':['categories_missing']}
            elif engine is None:
                measured={'product_id':product.product_id,'status':'unavailable','score':None,
                          'reasons':[trained_error or 'trained_model_not_configured']}
            else:
                from .bo4_farah_compatibility_tool import compatibility_tool
                measured=compatibility_tool(request,engine)
        evaluated=measured.get('status') in ('evaluated','ranked')
        return {'candidate_image_id':body.candidate.image_id,'context_image_ids':ids,
                'compatibility':measured,'method':'trained' if evaluated else 'not_evaluated',
                'global_compatibility_status':'not_evaluated',
                'occasion':{'requested':body.intended_occasion,'status':'not_validated_by_fitb'},
                'interpretation_fr':('Le modèle appris sur Polyvore a examiné cet article avec les pièces choisies. '
                    'Ce calcul ne fournit pas de note absolue pour la tenue ni de validation de l’occasion.' if evaluated else
                    'Cette tenue n’a pas été évaluée par le modèle entraîné. Sa composition reste visible.')}

    @app.post('/bo4/compare')
    def compare(body:CompareInput):
        if body.a.currency != body.b.currency:
            raise HTTPException(422, 'comparison_currency_mismatch')
        # The same wardrobe/budget and local methods are mandatory for both sides.
        if body.a.provider != 'local' or body.b.provider != 'local':
            raise HTTPException(422,'comparison_local_only')
        if body.a.wardrobe != body.b.wardrobe or body.a.budget != body.b.budget:
            raise HTTPException(422,'comparison_context_mismatch')
        categories = [body.a.candidate.category, body.b.candidate.category]
        if all(categories) and categories[0] != categories[1]:
            raise HTTPException(422, 'comparison_category_mismatch')
        profiles = []
        for item in (body.a.candidate, body.b.candidate):
            try:
                detection = local_detection(item.image_id, item.category)
            except HTTPException:
                raise
            except Exception:
                detection = {}
            profiles.append(detection)
        resolved = [category or profile.get('category') for category, profile in zip(categories, profiles)]
        if all(resolved) and resolved[0] != resolved[1]:
            raise HTTPException(422, 'comparison_category_mismatch')
        # Usage is an existing local visual estimate, not a validated style label.
        usages = [profile.get('garment_profile', {}).get('values', {}).get('usage') for profile in profiles]
        if all(usages) and usages[0] != usages[1]:
            raise HTTPException(422, 'comparison_style_mismatch')
        from .scoring.bo4_farah_purchase_assessment import compare_assessments
        return compare_assessments(analyze(body.a), analyze(body.b), body.priority)

    @app.post('/bo4/studio/type-aware')
    def type_aware_studio(body:TypeAwareStudioInput):
        """Rank exactly four user candidates against one explicit local context.

        This is the same trained compatibility engine used by FITB; it never
        substitutes CLIP similarity or converts ranking utility to probability.
        """
        engine = get_compatibility_engine()
        if engine is None:
            raise HTTPException(503, {'code': 'trained_compatibility_unavailable',
                                      'reason': trained_error or 'trained_model_not_configured'})
        context_ids = [item.image_id for item in body.context]
        candidate_ids = [item.image_id for item in body.candidates]
        all_ids = context_ids + candidate_ids
        if len(set(context_ids)) != len(context_ids) or len(set(candidate_ids)) != 4:
            raise HTTPException(422, 'duplicate_studio_image')
        if set(context_ids) & set(candidate_ids):
            raise HTTPException(422, 'candidate_in_context')
        try:
            context_items = [WardrobeItem(
                product_id=item.image_id, image_path=str(uploaded_path(item.image_id)),
                category=item.category) for item in body.context]
            if any(item.category is None for item in context_items):
                raise HTTPException(422, 'studio_context_categories_required')
            candidates = [ShoppingProduct(
                product_id=item.image_id, image_path=str(uploaded_path(item.image_id)),
                category=item.category) for item in body.candidates]
            if any(item.category is None for item in candidates):
                raise HTTPException(422, 'studio_candidate_categories_required')
        except HTTPException:
            raise
        except FileNotFoundError:
            raise HTTPException(404, 'unknown_or_expired_image') from None
        rows = []
        with lock:
            if callable(getattr(engine, 'rank_items', None)):
                try:
                    ranked = engine.rank_items(candidates, context_items)
                except ValueError:
                    raise HTTPException(422, 'invalid_ranking_context') from None
                except Exception:
                    raise HTTPException(503, 'trained_ranker_inference_unavailable') from None
                for row in ranked['ranking']:
                    candidate = candidates[row['candidate_index']]
                    rows.append({'image_id': candidate.product_id, 'category': candidate.category,
                                 'score': row['score'], 'method_reference': ranked['method_reference'],
                                 'evaluation_scope': ranked['evaluation_scope'],
                                 'output_semantics': ranked['output_semantics']})
            from .bo4_farah_compatibility_tool import compatibility_tool
            for candidate in ([] if rows else candidates):
                request = ShoppingRequest(user_id='request-user', product=candidate,
                                          outfit_context=context_items)
                measured = compatibility_tool(request, engine)
                if measured.get('status') != 'evaluated' or measured.get('score') is None:
                    raise HTTPException(503, 'trained_compatibility_unavailable')
                rows.append({
                    'image_id': candidate.product_id,
                    'category': candidate.category,
                    'score': measured['score'],
                    'method_reference': measured.get('method_reference'),
                    'evaluation_scope': measured.get('evaluation_scope', engine.evaluation_scope),
                    'output_semantics': measured.get('output_semantics', engine.output_semantics),
                })
        rows.sort(key=lambda row: (-row['score'], row['image_id']))
        for rank, row in enumerate(rows, 1):
            row['rank'] = rank
        method_references = {row['method_reference'] for row in rows}
        if len(method_references) != 1:
            raise HTTPException(503, 'inconsistent_compatibility_methods')
        return {
            'method': 'trained_type_aware_ranker',
            'model_status': 'ready',
            'model_version': (engine.metadata or {}).get('model_version', 'injected_type_aware_engine'),
            'method_reference': rows[0]['method_reference'],
            'evaluation_scope': engine.evaluation_scope,
            'output_semantics': rows[0]['output_semantics'],
            'calibrated': False,
            'context_image_ids': context_ids,
            'context_categories': [item.category for item in body.context],
            'ranking': rows,
            'limitations': [
                'Classement appris sur Polyvore FITB ; ce résultat n’est pas une probabilité.',
                'Le rang ne constitue pas un verdict d’achat ni une validation d’occasion.',
            ],
        }

    @app.get('/bo4/polyvore/cases')
    def cases():
        return [dataset_case(n) for n in range(5)]

    @app.post('/bo4/polyvore/cases/{number}/fitb')
    def fitb(number:int, method:str='clip'):
        case=dataset_case(number)
        if method not in ('clip','trained'):
            raise HTTPException(422,'unknown_compatibility_method')
        if method=='trained':
            engine = get_compatibility_engine()
            if engine is None:
                raise HTTPException(503,{'code':'trained_compatibility_unavailable','reason':trained_error})
            from .data.bo4_farah_real_data_adapter import prepare_real_demo
            from .bo4_farah_compatibility_tool import compatibility_tool
            rows=[]
            with lock:
                for letter in ('A','B','C','D'):
                    demo=prepare_real_demo(case_number=number,candidate_option=letter)
                    try:
                        result=compatibility_tool(demo.request,engine,reference_context=demo.reference_context)
                    except Exception:
                        raise HTTPException(503,'trained_compatibility_unavailable') from None
                    if result.get('status')!='evaluated':
                        raise HTTPException(503,'trained_compatibility_unavailable')
                    rows.append({'letter':letter,'ranking_utility':result['score'],'method_reference':result['method_reference']})
            if len({r['method_reference'] for r in rows})!=1:
                raise HTTPException(503,'inconsistent_compatibility_methods')
            rows.sort(key=lambda r:-r['ranking_utility'])
            for rank,row in enumerate(rows,1):row['rank']=rank
            # Read target only AFTER all four candidate evaluations finish.
            target=demo.offline_source_answer['letter']
            target_score=next(r['ranking_utility'] for r in rows if r['letter']==target)
            above=sum(r['ranking_utility']>target_score for r in rows)
            tied=sum(r['ranking_utility']==target_score for r in rows)
            return {'case':number,'method':'trained_ranker','ranking':rows,'source_answer':target,
                    'source_answer_rank':1+above+(tied-1)/2,'source_answer_tie_count':tied,
                    'output_semantics':'ranking_utility_not_probability','provider':'local_no_groq'}
        try:
            with lock:
                from .scoring.bo4_farah_clip_fitb_baseline import rank_sample
                result=rank_sample(BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_compatibility_sample_index.json',
                                   get_encoder(),question_id=case['question_id'])
            return {'case':number,'method':result['method'],'interpretation':result['interpretation'],
                    'ranking':result['questions'][0],'encoded_images':result['encoded_distinct_images'],
                    'limitations':result['limitations'],'provider':'local_clip_no_groq'}
        except Exception:
            raise HTTPException(503,'local_clip_fitb_unavailable') from None
    return app


# This independent localhost API is an anonymous single-profile demo, not the
# shared application's authentication boundary. Keep persistent retrieval active
# for the documented uvicorn entry point as well as the local launcher.
app=create_app(load_trained_compatibility=True, local_visual_demo=True)

