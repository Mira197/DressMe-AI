"""Offline BO4 bridge for tensor (Transformers 4) and projected pooling (5).

Reuse shared model/processor loaders without modifying them. In Transformers 5.5.4,
get_image_features().pooler_output is ALREADY visually projected: no second projection.
No inference on import, model download, training or embedding substitution.
"""
import math
import os
from pathlib import Path

from ..data.bo4_farah_dataset_validator import BO4_ROOT
from ..data.bo4_farah_polyvore_parquet_inspector import _local
from ..scoring.bo4_farah_redundancy import validate_embedding

MODEL_NAME = 'openai/clip-vit-base-patch32'
EMBEDDING_DIMENSION = 512


class ClipUnavailableError(RuntimeError):
    pass


def local_snapshot(cache_root: Path | None = None) -> Path:
    """Inspect standard cache references locally; never query Hugging Face."""
    root = _local(cache_root or BO4_ROOT/'bo4_farah_hf_cache')
    if not root.is_dir():
        raise ClipUnavailableError('bo4_cache_absent')
    repo = root/'bo4_farah_hub/models--openai--clip-vit-base-patch32'
    ref = repo/'refs/main'
    if not ref.is_file():
        raise ClipUnavailableError('model_revision_reference_absent')
    revision = ref.read_text(encoding='utf-8').strip()
    if len(revision) != 40 or any(c not in '0123456789abcdef' for c in revision):
        raise ClipUnavailableError('invalid_model_revision_reference')
    snapshot = _local(repo/'snapshots'/revision)
    required = ['config.json','preprocessor_config.json','tokenizer_config.json',
                'special_tokens_map.json','vocab.json','merges.txt']
    if any(not (snapshot/name).is_file() for name in required):
        raise ClipUnavailableError('model_or_processor_files_absent')
    if not any((snapshot/name).is_file() and (snapshot/name).stat().st_size > 0
               for name in ['pytorch_model.bin','model.safetensors']):
        raise ClipUnavailableError('model_weights_absent')
    return snapshot


def normalized_features(output, *, dimension: int = EMBEDDING_DIMENSION) -> list[float]:
    """Validate and normalize a single already-projected image feature tensor."""
    import torch
    features = output if isinstance(output, torch.Tensor) else getattr(output, 'pooler_output', None)
    if not isinstance(features, torch.Tensor):
        raise ClipUnavailableError('unsupported_get_image_features_output')
    if features.ndim != 2 or tuple(features.shape) != (1, dimension):
        raise ValueError('Unexpected projected embedding shape')
    vector = validate_embedding(features[0].detach().float().cpu().tolist(), expected_dimension=dimension)
    # Reuse coordinate validation; stable L2 computation independent of ambient dtype.
    scale = max(abs(v) for v in vector)
    scaled = [v/scale for v in vector]
    norm = math.hypot(*scaled)
    result = [v/norm for v in scaled]
    if not math.isclose(math.hypot(*result), 1.0, abs_tol=1e-6):
        raise ValueError('Normalized embedding is not unit length')
    return result


class OfflineClipEncoder:
    """Callable dependency injection, lazy offline loading, no image persistence.

    Inject loaders/device for unit tests. The real path inspects weights, configures
    the BO4 process cache before imports and reuses ai.vision.clip_model.
    """
    def __init__(self, *, cache_root: Path | None = None, model_loader=None,
                 processor_loader=None, device=None):
        if (model_loader is None) != (processor_loader is None):
            raise ValueError('Both component loaders must be provided together')
        self.cache_root = cache_root
        self.model_loader, self.processor_loader = model_loader, processor_loader
        self.device, self.model, self.processor = device, None, None
        self.snapshot = None
        self._label_vectors = None
        self._attribute_vectors = {}
        self._occasion_vectors = {}
        self._occasion_images = {}
        self._profile_vectors = {}

    def describe_garment(self, image_path, *, category):
        """Hierarchical closed vocabulary; alternatives retained, no confidence.

        These are estimates, not product identity, textile or dress-code labels.
        Usage is never inferred from the broad category or a filename.
        """
        types={
            'tops':['dress shirt','casual shirt','t-shirt','sports jersey','blouse','sweater','hoodie','tank top'],
            'bottoms':['tailored trousers','casual trousers','jeans','athletic shorts','casual shorts','skirt','leggings','joggers'],
            'outerwear':['tailored blazer','casual jacket','sports jacket','coat','denim jacket','leather jacket'],
            'footwear':['loafers','dress shoes','ankle boots','boots','high heels','sandals','running shoes','casual sneakers'],
            'dresses':['formal dress','casual dress','sports dress','jumpsuit'],
            'bags':['handbag','backpack','sports bag'],
            'accessories':['scarf','hat','belt','sunglasses','jewelry'],
        }
        if category not in types:
            return {'status':'unavailable','values':{}}
        import torch
        from ..scoring.bo4_farah_redundancy import cosine_similarity
        image=self(image_path)
        vocab={'garment_type':types[category],
               'usage':['business clothing','formal occasion clothing','casual everyday clothing',
                        'athletic exercise clothing','outdoor activity clothing','experimental streetwear clothing']}
        values={};alternatives={}
        for axis,labels in vocab.items():
            key=(category,axis)
            if key not in self._profile_vectors:
                prompts=[f'A product photo of {label}.' for label in labels]
                inputs={k:v.to(self.device) for k,v in self.processor(text=prompts,return_tensors='pt',padding=True).items()}
                with torch.inference_mode():output=self.model.get_text_features(**inputs)
                features=output if isinstance(output,torch.Tensor) else getattr(output,'pooler_output',None)
                if not isinstance(features,torch.Tensor) or tuple(features.shape)!=(len(labels),EMBEDDING_DIMENSION):
                    raise ClipUnavailableError('unsupported_profile_text_features')
                self._profile_vectors[key]=[normalized_features(features[i:i+1]) for i in range(len(labels))]
            scores=[cosine_similarity(image,v) for v in self._profile_vectors[key]]
            order=sorted(range(len(labels)),key=lambda i:-scores[i])
            values[axis]=labels[order[0]]
            alternatives[axis]=[{'label':labels[i],'cosine':scores[i]} for i in order[:2]]
        return {'status':'estimated','values':values,'alternatives':alternatives,
                'method':'hierarchical_clip_garment_profile_v1','calibrated':False,
                'limitations':['closed_vocabulary','not_style_ground_truth','background_not_segmented']}

    def rank_occasion(self, occasion, paths):
        """Exploratory image/text relevance, NOT fashion compatibility.

        Equal mean of constituent image/text cosines. Same fixed prompt for
        every candidate; no source answers, occasion labels or fitted thresholds.
        Experimental explicitly keeps category/diversity order without filtering.
        """
        descriptions = {
            'work': 'clothing for a work outfit',
            'formal': 'clothing for a formal occasion outfit',
            'everyday': 'clothing for a casual everyday outfit',
            'casual': 'clothing for a casual everyday outfit',
            'weekend': 'clothing for a casual weekend outfit',
            'sport': 'athletic clothing for exercising and playing sports',
        }
        if occasion not in descriptions or not paths:
            raise ValueError('occasion_relevance_not_available')
        import torch
        from ..scoring.bo4_farah_redundancy import cosine_similarity
        self.load()
        if occasion not in self._occasion_vectors:
            prompts = ['A photo of ' + descriptions[occasion] + '.']
            inputs = {k:v.to(self.device) for k,v in self.processor(
                text=prompts, return_tensors='pt', padding=True).items()}
            with torch.inference_mode():
                output = self.model.get_text_features(**inputs)
            features = output if isinstance(output, torch.Tensor) else getattr(output,'pooler_output',None)
            self._occasion_vectors[occasion] = normalized_features(features)
        import hashlib
        scores=[]
        for path in paths:
            local=_local(path)
            digest=hashlib.sha256(local.read_bytes()).hexdigest()
            if digest not in self._occasion_images:
                if len(self._occasion_images)>=128:
                    self._occasion_images.pop(next(iter(self._occasion_images)))
                self._occasion_images[digest]=self(str(local))
            scores.append(cosine_similarity(self._occasion_images[digest], self._occasion_vectors[occasion]))
        return {'score':sum(scores)/len(scores), 'item_scores':scores,
                'weakest_item_score':min(scores),
                'method':'frozen_clip_occasion_text_relevance_v1',
                'compatibility_validated':False}

    def detect_attributes(self, image_path: str, *, category: str | None, item_label=None) -> dict:
        """Closed-vocabulary zero-shot estimates; no calibrated confidence.

        Category-conditioned descriptions reduce background-only color prompts.
        They do not isolate foreground pixels or prove a fabric/cut attribute.
        No filename, metadata price, external API or new checkpoint is used.
        """
        garments = {'tops':'shirt or top', 'bottoms':'shorts, trousers or skirt',
                    'dresses':'dress', 'outerwear':'jacket or coat',
                    'footwear':'shoes', 'bags':'bag', 'accessories':'fashion accessory'}
        if category not in garments:
            return {'status':'unavailable', 'values':{}, 'method':'clip_attributes_v1'}
        # A resolved subtype conditions the prompt, while the canonical category
        # still controls structural outfit slots. Never derive it from a filename.
        subtypes={'short':('bottoms','shorts'),'jean':('bottoms','jeans'),
                  'pantalon':('bottoms','trousers'),'jupe':('bottoms','skirt'),
                  'blazer':('outerwear','blazer'),'chemise':('tops','shirt'),
                  'pull':('tops','sweater'),'cardigan':('tops','cardigan'),
                  't-shirt':('tops','t-shirt'),'blouse':('tops','blouse'),
                  'robe':('dresses','dress'),'sandales':('footwear','sandals'),
                  'écharpe':('accessories','scarf'),'scarf':('accessories','scarf'),
                  'chapeau':('accessories','hat'),'ceinture':('accessories','belt')}
        subtype=subtypes.get(item_label)
        if subtype and subtype[0]==category:
            garments[category]=subtype[1]
        vocab = {
            'color':[('black','noir'),('white','blanc'),('beige','beige'),('blue','bleu'),
                     ('brown','marron'),('gray','gris'),('red','rouge'),('pink','rose'),
                     ('green','vert'),('yellow','jaune'),('multicolored','multicolore')],
            'pattern':[('solid-colored','uni'),('striped','rayé'),('checkered','carreaux'),('printed','imprimé')],
            'texture':[('smooth-surfaced','smooth'),('visibly grainy-textured','grainy'),
                       ('visibly knitted','knitted'),('ribbed-textured','ribbed'),('quilted','quilted')],
        }
        # Laces, stitching and sole panels are not textile prints. This baseline
        # has no evaluated footwear-pattern detector; retain only colour here.
        # Explicit merchant/user pattern metadata is handled separately by API.
        if category == 'footwear':
            vocab.pop('pattern')
        if category in ('tops','bottoms','dresses','outerwear'):
            vocab['silhouette']=[('fitted','ajustée'),('straight-cut','droite'),('oversized','ample')]
            vocab['length']=[('short-length','courte'),('medium-length','moyenne'),('long-length','longue')]
        image = self(image_path)
        import torch
        from ..scoring.bo4_farah_redundancy import cosine_similarity
        values, measurements = {}, {}
        for attribute, options in vocab.items():
            key=(category,garments[category],attribute)
            if key not in self._attribute_vectors:
                prompts=[f'A product photo of a {english} {garments[category]}.' for english,_ in options]
                inputs=self.processor(text=prompts, return_tensors='pt', padding=True)
                inputs={k:v.to(self.device) for k,v in inputs.items()}
                with torch.inference_mode():
                    output=self.model.get_text_features(**inputs)
                features=output if isinstance(output,torch.Tensor) else getattr(output,'pooler_output',None)
                if not isinstance(features,torch.Tensor) or tuple(features.shape)!=(len(options),EMBEDDING_DIMENSION):
                    raise ClipUnavailableError('unsupported_attribute_text_features')
                self._attribute_vectors[key]=[normalized_features(features[i:i+1]) for i in range(len(options))]
            scores=[cosine_similarity(image,text) for text in self._attribute_vectors[key]]
            winner=max(range(len(scores)),key=lambda i:scores[i])
            values[attribute]=options[winner][1]
            measurements[attribute]={'cosine':scores[winner], 'confidence':None}
        return {'status':'estimated','values':values,'measurements':measurements,
                'method':'clip_attributes_v1','calibrated':False,
                'limitations':['closed_vocabulary','background_not_segmented','single_garment_assumption']}

    def identify(self, image_path: str) -> dict:
        """Local zero-shot label suggestion, not calibrated object detection.

        Closed vocabulary, one main article assumed. No brand, identity, price,
        color or material inference. Similarities are not confidence values.
        """
        labels = [
            ('blazer','blazer','outerwear'), ('coat','manteau','outerwear'),
            ('jacket','veste','outerwear'), ('t-shirt','t-shirt','tops'),
            ('shirt','chemise','tops'), ('blouse','blouse','tops'),
            ('sweater','pull','tops'), ('trousers','pantalon','bottoms'),
            ('jeans','jean','bottoms'), ('shorts','short','bottoms'),
            ('skirt','jupe','bottoms'), ('dress','robe','dresses'),
            ('jumpsuit','combinaison','dresses'), ('sneakers','baskets','footwear'),
            ('sandals','sandales','footwear'), ('flip-flops','tongs','footwear'),
            ('boots','bottes','footwear'), ('shoes','chaussures','footwear'),
            ('handbag','sac','bags'), ('backpack','sac à dos','bags'),
            ('sunglasses','lunettes de soleil','accessories'),
            ('scarf','écharpe','accessories'), ('hat','chapeau','accessories'),
            ('belt','ceinture','accessories'), ('jewelry','bijou','accessories'),
            ('an object that is not clothing or a fashion accessory','article non reconnu',None),
        ]
        image = self(image_path)
        import torch
        if self._label_vectors is None:
            prompts = [f'A photo of {english}.' for english,_,_ in labels]
            inputs = self.processor(text=prompts, return_tensors='pt', padding=True)
            inputs = {name:value.to(self.device) for name,value in inputs.items()}
            with torch.inference_mode():
                output = self.model.get_text_features(**inputs)
            features = output if isinstance(output, torch.Tensor) else getattr(output,'pooler_output',None)
            if not isinstance(features, torch.Tensor) or tuple(features.shape) != (len(labels), EMBEDDING_DIMENSION):
                raise ClipUnavailableError('unsupported_get_text_features_output')
            self._label_vectors = [normalized_features(features[i:i+1]) for i in range(len(labels))]
        from ..scoring.bo4_farah_redundancy import cosine_similarity
        scores = [cosine_similarity(image, text) for text in self._label_vectors]
        index = max(range(len(labels)), key=lambda i:scores[i])
        _,label,category = labels[index]
        return {'status':'suggested' if category is not None else 'unknown',
                'item_label':label if category is not None else None, 'category':category,
                'method':'clip_zero_shot_closed_vocabulary_v1', 'confidence':None,
                'limitations':['uncalibrated_suggestion_requires_user_verification',
                               'single_main_article_assumption','unknown_objects_may_be_misclassified']}

    def load(self):
        if self.model is not None and self.processor is not None:
            return self
        if self.model_loader is None:
            self.snapshot = local_snapshot(self.cache_root)
            root = self.snapshot.parents[3]
            os.environ['HF_HOME'] = str(root)
            os.environ['HF_HUB_CACHE'] = str(root/'bo4_farah_hub')
            os.environ['HF_XET_CACHE'] = str(root/'bo4_farah_xet')
            os.environ['HF_HUB_OFFLINE'] = '1'
            os.environ['TRANSFORMERS_OFFLINE'] = '1'
            os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
            from ai.vision.clip_model import get_clip_model, get_clip_processor, get_device
            from huggingface_hub import constants
            self.device = get_device()
            if constants.HF_HUB_OFFLINE and Path(constants.HF_HUB_CACHE).resolve() == (root/'bo4_farah_hub').resolve():
                self.model_loader, self.processor_loader = get_clip_model, get_clip_processor
            else:
                # Transformers may already have imported cache constants elsewhere.
                # Explicit snapshot avoids changing globals or consulting another cache.
                from ai.vision.clip_model import CLIPModel, CLIPProcessor
                self.model_loader = lambda: CLIPModel.from_pretrained(str(self.snapshot), local_files_only=True).to(self.device)
                self.processor_loader = lambda: CLIPProcessor.from_pretrained(str(self.snapshot), local_files_only=True)
        try:
            model, processor = self.model_loader(), self.processor_loader()
            if getattr(model.config, 'projection_dim', None) != EMBEDDING_DIMENSION:
                raise ClipUnavailableError('model_projection_dimension_incompatible')
            model.eval()
            self.model, self.processor = model, processor
            if self.device is None:
                self.device = next(model.parameters()).device
        except ClipUnavailableError:
            raise
        except Exception as error:
            raise ClipUnavailableError('offline_model_loading_failed:'+type(error).__name__) from None
        return self

    def __call__(self, image_path: str) -> list[float]:
        from PIL import Image
        path = _local(image_path)
        if not path.is_file():
            raise FileNotFoundError('Local BO4 image absent')
        try:
            with Image.open(path) as image:
                image.load()
                rgb = image.convert('RGB')
        except (OSError, ValueError) as error:
            raise ValueError('Local BO4 image unreadable:'+type(error).__name__) from None
        self.load()
        import torch
        inputs = self.processor(images=rgb, return_tensors='pt')
        inputs = {name: value.to(self.device) for name, value in inputs.items()}
        with torch.inference_mode():
            features = self.model.get_image_features(**inputs)
        return normalized_features(features)
