"""Application boundary for the existing agent, never a new orchestrator.

Authentication/session verification and candidate ownership are supplied by the
hosting application's trusted AccessProvider. No JWT secret, HTTP endpoint or
free-form owner override is introduced here. Imports perform no I/O.
"""
from dataclasses import dataclass
import os
from pathlib import Path
from threading import RLock
from typing import Protocol

from .bo4_farah_agent import BO4FarahAgent
from .bo4_farah_schemas import ShoppingRequest,ShoppingProduct,WardrobeItem
from .bo4_farah_visual_index import BO4VisualIndex
from .bo4_farah_wardrobe_tool import WardrobeProvider
from .data.bo4_farah_dataset_validator import BO4_ROOT
from .data.bo4_farah_polyvore_parquet_inspector import _local


@dataclass(frozen=True)
class BO4Principal:
    subject: str

    def __post_init__(self):
        if not isinstance(self.subject,str) or not self.subject.strip() or len(self.subject)>256:
            raise ValueError('Invalid authenticated principal')


class AccessProvider(Protocol):
    def authenticate(self, session_context: object) -> BO4Principal | None:
        """Verify the application's session/token; never trust a request owner."""
        ...

    def authorize_candidate(self, principal: BO4Principal, product: ShoppingProduct) -> bool:
        """Check ownership/access to the uploaded candidate before image I/O."""
        ...


class BO4ApplicationService:
    def __init__(self, *, access:AccessProvider, wardrobe:WardrobeProvider, visual_index,
                 encoder, compatibility_engine=None, load_trained=False,
                 artifact_directory=None, local_model=None, groq_factory=None, owns_client=False):
        if access is None or wardrobe is None:raise ValueError('Trusted access and wardrobe interfaces required')
        self.access,self.wardrobe=access,wardrobe
        self.visual_index,self.encoder=visual_index,encoder
        self.compatibility_engine=compatibility_engine
        self.load_trained=load_trained
        self.artifact_directory=artifact_directory
        self.local_model,self.groq_factory=local_model,groq_factory
        self.owns_client=owns_client
        self.closed=False
        self.lock=RLock()

    @classmethod
    def persistent(cls, *, access, wardrobe, storage_path=None, encoder=None, **kwargs):
        """Explicit local persistent Qdrant, separate from all shared collections.

        One service/process owns this directory. Multiple workers must instead
        inject a configured Qdrant server client; never disable the file lock.
        """
        from qdrant_client import QdrantClient
        from .vision.bo4_farah_clip_adapter import OfflineClipEncoder
        path=_local(Path(storage_path) if storage_path is not None else
                    BO4_ROOT/'bo4_farah_storage/.cache/bo4_farah_qdrant_visual')
        if not path.name.startswith('bo4_farah_'):raise ValueError('BO4-prefixed persistent directory required')
        path.mkdir(parents=True,exist_ok=True)
        client=QdrantClient(path=str(path))
        try:
            encoder=encoder if encoder is not None else OfflineClipEncoder()
            index=BO4VisualIndex(client,encoder=encoder)
            index.ensure_collection()
            return cls(access=access,wardrobe=wardrobe,visual_index=index,encoder=encoder,owns_client=True,**kwargs)
        except Exception:
            client.close()
            raise

    def _principal(self, session_context):
        if self.closed:raise RuntimeError('BO4 service is closed')
        principal=self.access.authenticate(session_context)
        if not isinstance(principal,BO4Principal):raise PermissionError('Verified session required')
        return principal

    def authenticate_context(self, session_context):
        """Public adapter boundary; validates through the injected verifier only."""
        with self.lock:
            return self._principal(session_context)

    def _snapshot(self, principal):
        rows=self.wardrobe.read(principal.subject)
        if rows is None:return None
        items=[WardrobeItem.model_validate(item.model_dump()) for item in rows]
        if len({item.product_id for item in items})!=len(items):raise ValueError('Duplicate authorized wardrobe IDs')
        return items

    def sync_wardrobe(self, session_context):
        """Explicit indexing of the authenticated snapshot; never a bulk wipe.

        Missing/invalid images fail clearly. Stale indexed IDs cannot enter an
        agent result: the agent joins hits to its current authorized snapshot.
        """
        with self.lock:
            principal=self._principal(session_context)
            items=self._snapshot(principal)
            if items is None:return {'status':'unavailable','indexed_count':0,'reason':'wardrobe_unavailable'}
            # Validate all local references before starting bounded writes.
            for item in items:
                if not item.image_path or not _local(Path(item.image_path)).is_file():
                    raise FileNotFoundError('Authorized wardrobe image missing')
            for item in items:
                self.visual_index.index_image(owner_id=principal.subject,item_id=item.product_id,
                    image_path=item.image_path,category=item.category or 'unknown',
                    image_reference=item.image_reference or 'bo4-item:'+item.product_id,
                    metadata={'source':'authorized_wardrobe_snapshot'})
            return {'status':'indexed','indexed_count':len(items),'collection':self.visual_index.collection_name}

    def analyze(self, session_context, request:ShoppingRequest, *, provider='local', cloud_consent=False):
        with self.lock:
            principal=self._principal(session_context)
            request=ShoppingRequest.model_validate(request.model_dump())
            if request.user_id!=principal.subject:raise PermissionError('Request owner mismatch')
            if self.access.authorize_candidate(principal,request.product) is not True:
                raise PermissionError('Candidate image access denied')
            if provider not in ('local','groq'):raise ValueError('Unsupported provider')
            if provider=='groq' and (os.environ.get('BO4_FARAH_ALLOW_GROQ_API')!='1' or cloud_consent is not True):
                raise PermissionError('Groq requires server permission and explicit cloud consent')
            items=self._snapshot(principal)
            # Freeze one authorized snapshot for this invocation. Check access to
            # context IDs before loading a model or creating a cloud client.
            by_id={item.product_id:item for item in items or []}
            if any(item.product_id not in by_id for item in (request.wardrobe_items or [])+(request.outfit_context or [])):
                raise PermissionError('Item outside authorized wardrobe')
            subject=principal.subject
            class Snapshot:
                def read(self, owner):
                    if owner!=subject:raise PermissionError('Snapshot owner mismatch')
                    return items
            engine=self.compatibility_engine
            model_status='injected' if engine is not None else 'not_configured'
            if engine is None and self.load_trained:
                try:
                    from .vision.bo4_farah_trained_compatibility import load_local_trained_engine
                    engine=load_local_trained_engine(self.encoder,self.artifact_directory or
                        BO4_ROOT/'models/bo4_farah_compatibility_model_v1')
                    self.compatibility_engine=engine
                    model_status='ready'
                except Exception:
                    model_status='unavailable'
            if provider=='groq':
                if self.groq_factory is None:
                    from .bo4_farah_groq_client import create_groq_model,load_groq_settings
                    model=create_groq_model(load_groq_settings())
                else:model=self.groq_factory()
            else:
                from .bo4_farah_run_real_data import LocalToolDriver
                model=self.local_model if self.local_model is not None else LocalToolDriver()
            result=BO4FarahAgent(model=model,wardrobe_provider=Snapshot(),encoder=self.encoder,
                visual_index=self.visual_index,compatibility_engine=engine,authenticated_owner_id=subject).run(request)
            result['application_context']={'owner_verified_by_injected_access_provider':True,
                'execution_mode':'local_technical_tool_driver_not_llm' if provider=='local' else 'groq_explicit_consent',
                'trained_model_status':model_status,'collection':self.visual_index.collection_name}
            return result

    def close(self):
        with self.lock:
            if not self.closed and self.owns_client:self.visual_index.client.close()
            self.closed=True

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
