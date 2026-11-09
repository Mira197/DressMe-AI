"""Optional safe artifact adapter for the ONE existing Compatibility Tool.

No artifact loaded on import. No downloader, new graph or network. Missing or
mismatched artifacts return explicit unavailable results, never predictions.
"""
import hashlib
import json
import math
from pathlib import Path
from ..data.bo4_farah_polyvore_parquet_inspector import _local
from ..scoring.bo4_farah_compatibility import CompatibilityResult,CompatibilityFactor


def load_local_trained_engine(encoder, artifact=None):
    """Explicit lazy API injection, bound to actual offline encoder fingerprints."""
    from ..data.bo4_farah_dataset_validator import BO4_ROOT
    artifact = _local(Path(artifact) if artifact is not None else
                      BO4_ROOT/'bo4_farah_models/bo4_farah_compatibility_model_v1')
    if not all((artifact/name).is_file() for name in ('bo4_farah_ranker.safetensors','bo4_farah_ranker_metadata.json')):
        raise FileNotFoundError('trained_artifacts_missing')
    encoder.load()
    snapshot = _local(encoder.snapshot)
    weights = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(snapshot.iterdir())
               if p.suffix in ('.bin','.safetensors')}
    revision = hashlib.sha256(json.dumps(weights,sort_keys=True).encode()).hexdigest()
    preprocessing = hashlib.sha256((snapshot/'preprocessor_config.json').read_bytes()).hexdigest()
    engine = TrainedCompatibilityEngine(artifact,encoder,encoder_revision=revision,preprocessing_sha256=preprocessing)
    engine._load()
    if engine.metadata.get('encoder_model') != 'openai/clip-vit-base-patch32':
        raise ValueError('Encoder model identifier mismatch')
    return engine


class TrainedCompatibilityEngine:
    supports_reference_outfit = True
    evaluation_scope = 'held_out_polyvore_fitb'
    output_semantics = 'ranking_utility_not_probability'
    def __init__(self,artifact,encoder,*,encoder_revision,preprocessing_sha256):
        self.artifact=Path(artifact);self.encoder=encoder
        self.encoder_revision=encoder_revision;self.preprocessing_sha256=preprocessing_sha256
        self.model=None;self.metadata=None
        self._embedding_cache={}

    def _load(self):
        if self.model is not None:return
        import torch
        from safetensors.torch import load_file
        from ..scoring.bo4_farah_compatibility_ranker import TypeAwareRanker,CATEGORIES,SOURCE_CATEGORY_MAP
        root=_local(self.artifact)
        meta=json.loads((root/'bo4_farah_ranker_metadata.json').read_text(encoding='utf-8'))
        weights=_local(root/'bo4_farah_ranker.safetensors')
        if meta.get('artifact_schema')!='bo4_ranker_v1' or meta.get('output_semantics')!='sigmoid_ranking_logit_not_probability':
            raise ValueError('Unsupported artifact schema')
        if meta.get('category_vocabulary')!=CATEGORIES or meta.get('source_category_map')!=SOURCE_CATEGORY_MAP:
            raise ValueError('Category/preprocessing mismatch')
        if meta.get('encoder_revision')!=self.encoder_revision or meta.get('preprocessing_sha256')!=self.preprocessing_sha256:
            raise ValueError('Encoder/preprocessing mismatch')
        if hasattr(self.encoder,'snapshot') and hasattr(self.encoder,'load'):
            self.encoder.load()
            snapshot=_local(self.encoder.snapshot)
            actual={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(snapshot.iterdir())
                    if p.suffix in ('.bin','.safetensors')}
            fingerprint=hashlib.sha256(json.dumps(actual,sort_keys=True).encode()).hexdigest()
            processor=hashlib.sha256((snapshot/'preprocessor_config.json').read_bytes()).hexdigest()
            if not actual or fingerprint!=self.encoder_revision or processor!=self.preprocessing_sha256:
                raise ValueError('Actual encoder snapshot mismatch')
        if meta.get('protocol') not in ('bo4_polyvore_v1','bo4_polyvore_derived_v2_test_first_pixel_disjoint') or not meta.get('strict_product_disjoint') or not meta.get('independent_test_count',0)>0:
            raise ValueError('Artifact lacks independent evaluation')
        metrics=meta.get('metrics',{})
        if metrics.get('n')!=meta['independent_test_count'] or any(
            type(metrics.get(name)) not in (float,int) or not 0<=metrics[name]<=1 for name in ('top1_accuracy','mrr')):
            raise ValueError('Artifact evaluation metrics invalid')
        if not meta.get('rights_evidence') or not meta.get('source_revision') or meta.get('calibrated') is not False:
            raise ValueError('Artifact provenance unavailable')
        architecture=meta['architecture']
        if architecture.get('dimension')!=512 or not 1<=architecture.get('hidden',0)<=1024 or not 1<=architecture.get('type_dimension',0)<=128:
            raise ValueError('Unsupported architecture')
        if weights.stat().st_size>64*1024*1024 or hashlib.sha256(weights.read_bytes()).hexdigest()!=meta['weights_sha256']:
            raise ValueError('Weight integrity/resource failure')
        model=TypeAwareRanker(**architecture)
        model.load_state_dict(load_file(str(weights),device='cpu'),strict=True)
        model.eval();self.model=model;self.metadata=meta

    def embedding_for(self, item):
        """Reuse the exact local encoder and bounded content-addressed cache."""
        from ..scoring.bo4_farah_redundancy import validate_embedding
        path=_local(Path(item.image_path))
        key=hashlib.sha256(path.read_bytes()).hexdigest()
        if key in self._embedding_cache:return self._embedding_cache[key]
        values=validate_embedding(self.encoder(str(path)),expected_dimension=512)
        if not math.isclose(math.hypot(*values),1.0,abs_tol=1e-5):raise ValueError('Non-unit encoder output')
        if len(self._embedding_cache)>=256:self._embedding_cache.pop(next(iter(self._embedding_cache)))
        self._embedding_cache[key]=values
        return values

    def rank_items(self, candidates, context):
        """Substitute actual items in one shared context; no sigmoid conversion."""
        if not 2<=len(candidates)<=256 or not 1<=len(context)<=12:
            raise ValueError('Ranking needs multiple candidates and a bounded nonempty context')
        self._load()
        ids=[i.product_id for i in candidates]
        context_ids=[i.product_id for i in context]
        if len(set(ids))!=len(ids) or len(set(context_ids))!=len(context_ids) or set(ids)&set(context_ids):
            raise ValueError('Self/duplicate ranking items')
        hashes=lambda items:[hashlib.sha256(_local(Path(i.image_path)).read_bytes()).hexdigest() for i in items]
        reference_hashes=hashes(context)
        if len(set(reference_hashes))!=len(reference_hashes) or set(hashes(candidates))&set(reference_hashes):
            raise ValueError('Self/duplicate ranking context images')
        result=self.rank_embeddings([self.embedding_for(i) for i in candidates],
            [self.embedding_for(i) for i in context],[i.category for i in candidates],[i.category for i in context])
        result['candidate_ids']=ids
        result['context_ids']=context_ids
        result['method_reference']=result['model_version']+':'+result['weights_sha256']
        for row in result['ranking']:row['product_id']=ids[row['candidate_index']]
        return result

    def rank_embeddings(self, candidates, context, candidate_categories, context_categories):
        """Rank candidates against ONE shared context, using frozen unit CLIP features.

        Category aliases match the training notebook; missing categories map to
        unknown, but misspellings are rejected. Logits are relative utilities,
        comparable only within this call, never purchase probabilities.
        """
        import torch
        from ..scoring.bo4_farah_compatibility_ranker import CATEGORIES, SOURCE_CATEGORY_MAP, category_index
        self._load()
        def features(values, limit):
            try:
                result=torch.as_tensor(values,dtype=torch.float32,device='cpu').detach()
            except (ValueError,TypeError,RuntimeError) as error:
                raise ValueError('Invalid embedding input') from error
            if result.ndim!=2 or result.shape[1]!=512 or not 1<=result.shape[0]<=limit:
                raise ValueError('Expected bounded nonempty [items,512] embeddings')
            if not bool(torch.isfinite(result).all()):
                raise ValueError('Nonfinite embeddings')
            if not bool(torch.isclose(result.norm(dim=1),torch.ones(result.shape[0]),atol=1e-5,rtol=1e-5).all()):
                raise ValueError('Expected L2-normalized CLIP embeddings')
            return result
        options=features(candidates,256)
        reference=features(context,12)
        def types(values, count):
            if not isinstance(values,(list,tuple)) or len(values)!=count:
                raise ValueError('Category count mismatch')
            if any(value is not None and (not isinstance(value,str) or value not in CATEGORIES and value not in SOURCE_CATEGORY_MAP) for value in values):
                raise ValueError('Unknown category label')
            return torch.tensor([category_index(value) for value in values],dtype=torch.long)
        option_types=types(candidate_categories,len(options))
        reference_types=types(context_categories,len(reference))
        with torch.inference_mode():
            logits=self.model(options,reference.unsqueeze(0).expand(len(options),-1,-1),option_types,
                              reference_types.unsqueeze(0).expand(len(options),-1),
                              torch.ones((len(options),len(reference)),dtype=torch.bool))
        if not bool(torch.isfinite(logits).all()):
            raise ValueError('Nonfinite ranking output')
        scores=logits.tolist()
        order=sorted(range(len(scores)),key=lambda index:-scores[index])
        return {'scores':scores,'ranking':[{'candidate_index':index,'score':scores[index],
                    'rank':1+sum(value>scores[index] for value in scores)} for index in order],
                'model_version':self.metadata['model_version'],'weights_sha256':self.metadata['weights_sha256'],
                'output_semantics':'raw_ranking_logit_not_probability','calibrated':False,
                'evaluation_scope':self.evaluation_scope}

    def evaluate(self,context):
        product=context.candidate
        items=context.wardrobe_items
        if items is None and context.metadata.get('context_role')=='dataset_reference_outfit_not_user_possessions':
            from ..bo4_farah_schemas import WardrobeItem
            try:items=[WardrobeItem.model_validate(row) for row in context.metadata.get('reference_items',[])]
            except (ValueError,TypeError):
                return CompatibilityResult(product_id=product.product_id,status='unavailable',reasons=('reference_context_invalid',))
        if not items:
            return CompatibilityResult(product_id=product.product_id,status='not_evaluated',reasons=('outfit_context_missing',))
        if len(items)>12:
            return CompatibilityResult(product_id=product.product_id,status='unavailable',reasons=('context_limit',))
        try:
            self._load()
            import torch
            from ..scoring.bo4_farah_compatibility_ranker import category_index
            from ..scoring.bo4_farah_redundancy import validate_embedding
            vector=self.embedding_for
            identifiers=[i.product_id for i in items]
            paths=[_local(Path(i.image_path)) for i in [product]+items]
            hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            if len(set(identifiers))!=len(identifiers) or product.product_id in identifiers or len(set(hashes))!=len(hashes):
                raise ValueError('Self/duplicate context')
            candidate=torch.tensor([vector(product)],dtype=torch.float32)
            reference=torch.tensor([[vector(i) for i in items]],dtype=torch.float32)
            with torch.inference_mode():
                logit=self.model(candidate,reference,torch.tensor([category_index(product.category)]),
                    torch.tensor([[category_index(i.category) for i in items]]),
                    torch.ones((1,len(identifiers)),dtype=torch.bool))
                value=float(torch.sigmoid(logit).item())
            return CompatibilityResult(product_id=product.product_id,status='evaluated',score=value,
                method_reference=self.metadata['model_version']+':'+self.metadata['weights_sha256'],
                factors=(CompatibilityFactor(name='ranking_utility',source=self.metadata['model_version'],
                    explanation='Utility learned on training data and evaluated on held-out Polyvore rankings; not calibrated probability. Personal style/occasion generalization is not established.'),))
        except Exception:
            return CompatibilityResult(product_id=product.product_id,status='unavailable',reasons=('artifact_or_input_unavailable',))
