"""Read-only adapter from audited local FITB cases to explicitly scoped demos.

No personal wardrobe, merchant price, color/style inference or answer leakage.
Source answer is an excluded offline-only field, never passed to the agent.
"""
from pathlib import Path
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, JsonValue, model_validator

from ..bo4_farah_schemas import (
    BO4Contract, ShoppingRequest, ShoppingProduct, WardrobeItem, BudgetContext, NonEmptyText,
)
from .bo4_farah_dataset_validator import BO4_ROOT
from .bo4_farah_polyvore_parquet_inspector import _local, _hash, _decode
from .bo4_farah_polyvore_loader import _read_json, PolyvoreMetadata
from .bo4_farah_compatibility_sample import resolve_questions


class ReferenceItem(BO4Contract):
    position: Annotated[int, Field(ge=1)]
    item: WardrobeItem
    original_category_id: str | None = None


class ReferenceOutfitContext(BO4Contract):
    """Reuses item representation, never asserts ownership of these items."""
    model_config = ConfigDict(strict=True, extra='forbid', frozen=True)
    role: Literal['dataset_reference_outfit_not_user_possessions'] = 'dataset_reference_outfit_not_user_possessions'
    source_dataset: Literal['polyvore'] = 'polyvore'
    split: Literal['validation'] = 'validation'
    question_id: NonEmptyText
    source_outfit_id: NonEmptyText
    blank_position: Annotated[int, Field(ge=1)]
    visible_items: tuple[ReferenceItem, ...]
    provenance: dict[str, JsonValue]

    @model_validator(mode='after')
    def visible_only(self):
        positions = [m.position for m in self.visible_items]
        identifiers = [m.item.product_id for m in self.visible_items]
        if not positions or self.blank_position in positions or len(set(positions)) != len(positions):
            raise ValueError('Reference must contain only unique visible positions')
        if len(set(identifiers)) != len(identifiers):
            raise ValueError('Repeated reference items are not supported by this demo')
        return self


class RealDataDemo(BO4Contract):
    request: ShoppingRequest
    reference_context: ReferenceOutfitContext
    candidate_option: Literal['A','B','C','D']
    candidate_original_category_id: str | None
    monetary_provenance: Literal['unknown_no_polyvore_price','user_entered_scenario_amounts_not_polyvore_prices']
    verified_case_image_count: int
    used_image_count: int
    # Private to local evaluation: excluded from JSON, repr and agent parameters.
    offline_source_answer: dict[str, str] = Field(exclude=True, repr=False)


def prepare_real_demo(*, case_number: int = 0, candidate_option: str = 'A',
                      price=None, budget=None, index_path: Path | None = None,
                      metadata_path: Path | None = None) -> RealDataDemo:
    """Fixed indexed case and explicit option; no model-based selection.

    All case images verified against their original Parquet rows and SHA256.
    Price/budget are explicit scenario inputs in TND, never catalogue observations.
    """
    index_path = _local(index_path or BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_compatibility_sample_index.json')
    metadata_path = _local(metadata_path or BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json')
    index_hash, metadata_hash = _hash(index_path), _hash(metadata_path)
    index = _read_json(index_path)
    cases = index['questions']
    if type(case_number) is not int or not 0 <= case_number < len(cases) or case_number >= 5:
        raise ValueError('Select an existing case from zero to four')
    if candidate_option not in ('A','B','C','D'):
        raise ValueError('Select an explicit option A/B/C/D')
    source_paths = {}
    for name, source in index['sources'].items():
        path = _local(BO4_ROOT/source['path'])
        if _hash(path) != source['sha256']:
            raise ValueError('Historical source hash mismatch')
        source_paths[name] = path
    verified_cases, _ = resolve_questions(_read_json(source_paths['outfits']), _read_json(source_paths['fitb']))
    case = cases[case_number]
    resolved = next((c for c in verified_cases if c['question_id'] == case['question_id']), None)
    if resolved is None or any(case.get(k) != value for k, value in resolved.items()):
        raise ValueError('FITB case differs from verified historical references')
    needed = {m['item_id'] for m in case['members']} | {o['item_id'] for o in case['options']}
    if set(case['images']) != needed:
        raise ValueError('Incomplete or extra case image references')
    images, row_map = {}, {}
    for identifier, record in case['images'].items():
        relative = Path(record['relative_path'])
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Image must stay inside sample directory')
        path = _local(index_path.parent/relative)
        if not path.is_relative_to(index_path.parent) or _hash(path) != record['sha256']:
            raise ValueError('Sample image path or hash mismatch')
        blob, fmt, error = _decode(path.read_bytes())
        if error or fmt != record['format']:
            raise ValueError('Invalid sample image')
        row = record['parquet_row']
        if type(row) is not int or row < 0 or row in row_map:
            raise ValueError('Invalid or duplicate Parquet row')
        images[identifier], row_map[row] = path, identifier
    import pyarrow.parquet as pq
    parquet = pq.ParquetFile(source_paths['parquet'])
    found, offset = set(), 0
    for batch in parquet.iter_batches(batch_size=64, columns=['item_id','image']):
        for row in batch.to_pylist():
            if offset in row_map:
                identifier = row_map[offset]
                blob, _, error = _decode(row['image'])
                import hashlib
                if row['item_id'] != identifier or error or hashlib.sha256(blob).hexdigest() != case['images'][identifier]['sha256']:
                    raise ValueError('Parquet item/image linkage mismatch')
                found.add(offset)
            offset += 1
        if len(found) == len(row_map):
            break
    if found != row_map.keys():
        raise ValueError('Missing source Parquet rows')
    raw_metadata = _read_json(metadata_path)
    metadata = {identifier: PolyvoreMetadata.model_validate(raw_metadata[identifier])
                for identifier in needed if identifier in raw_metadata}
    def item(identifier):
        observed = metadata.get(identifier)
        return WardrobeItem(product_id=identifier, image_path=str(images[identifier]),
                            category=None if observed is None or not observed.semantic_category else observed.semantic_category)
    visible = tuple(ReferenceItem(position=m['position'], item=item(m['item_id']),
                                  original_category_id=None if m['item_id'] not in metadata else metadata[m['item_id']].category_id)
                    for m in case['members'] if m['position'] != case['blank_position'])
    candidate_id = next(o['item_id'] for o in case['options'] if o['letter'] == candidate_option)
    candidate = item(candidate_id)
    product = ShoppingProduct.model_validate(candidate.model_dump())
    if price is not None:
        product.price, product.currency = price, 'TND'
    monetary = price is not None or budget is not None
    request = ShoppingRequest(user_id='bo4-polyvore-experiment-not-a-person', product=product,
        budget=None if budget is None else BudgetContext(budget=budget, currency='TND'), wardrobe_items=None,
        intent='Expérience locale sur une tenue de référence Polyvore, pas une garde-robe personnelle ni une offre marchande. '
               'Consulte le contexte disponible, le budget et les outils visuels. Signale les analyses indisponibles. '
               + ('Les montants sont saisis pour ce scénario, pas des prix Polyvore.' if monetary else 'Prix et budget inconnus.'))
    used_ids = {candidate_id, *(m.item.product_id for m in visible)}
    provenance = {'sample_index_sha256': index_hash, 'sources': index['sources'],
                  'metadata_sha256': metadata_hash, 'source_revision': index.get('source_revision'),
                  'source_revision_status': index.get('source_revision_status','not_verified'),
                  'images': {i: {'path': images[i].relative_to(BO4_ROOT).as_posix(), **case['images'][i]} for i in sorted(used_ids)}}
    if _hash(index_path) != index_hash or _hash(metadata_path) != metadata_hash or any(
        _hash(path) != index['sources'][name]['sha256'] for name, path in source_paths.items()):
        raise ValueError('Source changed during preparation')
    context = ReferenceOutfitContext(question_id=case['question_id'], source_outfit_id=case['source_outfit_id'],
                                    blank_position=case['blank_position'], visible_items=visible, provenance=provenance)
    return RealDataDemo(request=request, reference_context=context, candidate_option=candidate_option,
                        candidate_original_category_id=None if candidate_id not in metadata else metadata[candidate_id].category_id,
                        monetary_provenance='user_entered_scenario_amounts_not_polyvore_prices' if monetary else 'unknown_no_polyvore_price',
                        verified_case_image_count=len(images),
                        used_image_count=len({candidate_id, *(m.item.product_id for m in visible)}),
                        offline_source_answer=case['source_answer'])
