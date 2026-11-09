"""Bounded local FITB demonstration; no scoring, training or invented labels."""

from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import shutil

from .bo4_farah_polyvore_loader import PolyvoreOutfit, PolyvoreFITB
from .bo4_farah_polyvore_parquet_inspector import _local, _hash, _decode
from .bo4_farah_dataset_validator import BO4_ROOT


def resolve_questions(outfits: list, questions: list, *, split: str = "validation", rejection_records: list | None = None) -> tuple[list[dict], dict]:
    """Resolve all questions in source order; reject ambiguous catalogue answers."""
    if split not in ("train","valid","validation","test"):
        raise ValueError("Unknown FITB partition")
    tag="validation" if split in ("valid","validation") else split
    def reject(reason, number):
        rejected[reason] += 1
        if rejection_records is not None:
            rejection_records.append({'kind':'fitb','split':split,'row_zero_based':number,'reason':reason})
    outfits = [PolyvoreOutfit.model_validate(row) for row in outfits]
    counts = Counter(row.set_id for row in outfits)
    sources = {row.set_id: row for row in outfits if counts[row.set_id] == 1}
    lookup = {row.set_id + '_' + str(m.index): m.item_id for row in sources.values() for m in row.items}
    accepted, rejected = [], Counter()
    for number, raw in enumerate(questions):
        q = PolyvoreFITB.model_validate(raw)
        ids = {token.rsplit('_', 1)[0] for token in q.question}
        if len(ids) != 1 or next(iter(ids)) not in sources:
            reject('source_unresolved', number)
            continue
        source_id = next(iter(ids))
        source = sources[source_id]
        target_token = source_id + '_' + str(q.blank_position)
        expected = {source_id + '_' + str(m.index) for m in source.items} - {target_token}
        if set(q.question) != expected or len(q.question) != len(expected) or target_token not in lookup:
            reject('context_mismatch', number)
            continue
        if any(t not in lookup for t in q.answers):
            reject('option_unresolved', number)
            continue
        options = [lookup[t] for t in q.answers]
        target = lookup[target_token]
        if options.count(target) != 1:
            reject('ambiguous_source_answer', number)
            continue
        if len(set(options)) != 4:
            reject('duplicate_options', number)
            continue
        accepted.append({'question_id': f'{tag}_fitb_row_{number}', 'fitb_row': number,
                         'source_outfit_id': source_id, 'blank_position': q.blank_position,
                         'members': [{'position': m.index, 'item_id': m.item_id} for m in source.items],
                         'question_tokens': q.question, 'options': [
                             {'letter': chr(65+i), 'source_token': t, 'item_id': options[i]}
                             for i, t in enumerate(q.answers)],
                         'source_answer': {'letter': chr(65+options.index(target)), 'item_id': target}})
    return accepted, dict(rejected)


def _board(case: dict, images: dict, output: Path, *, reveal: bool) -> None:
    """Render locally; distractors are candidates, never proven incompatibilities."""
    from PIL import Image, ImageDraw, ImageOps
    members = sorted(case['members'], key=lambda m: m['position'])
    width = max(len(members), 4) * 180
    board = Image.new('RGB', (width, 480), 'white')
    draw = ImageDraw.Draw(board)
    draw.text((10, 5), 'Validation FITB - local demonstration', fill='black')
    def tile(identifier, x, y):
        with Image.open(io.BytesIO(images[identifier][1])) as image:
            thumb = ImageOps.contain(image.convert('RGB'), (160, 160))
            board.paste(thumb, (x+10, y))
    for i, member in enumerate(members):
        x = i * 180
        if member['position'] == case['blank_position']:
            draw.rectangle((x+10, 30, x+170, 190), outline='black')
            draw.text((x+50, 100), 'MASKED', fill='black')
        else:
            tile(member['item_id'], x, 30)
        draw.text((x+10, 195), f"Position {member['position']}", fill='black')
    for i, option in enumerate(case['options']):
        tile(option['item_id'], i*180, 245)
        draw.text((i*180+10, 410), 'Candidate '+option['letter'], fill='black')
    text = 'Source answer: '+case['source_answer']['letter'] if reveal else 'Source answer: hidden'
    draw.text((10, 440), text+' | Alternatives are not incompatibility labels.', fill='black')
    board.save(output, format='PNG')


def build_sample(root: Path, output: Path, *, limit: int = 5) -> dict:
    """Select first complete unambiguous cases, at most five; preserve image bytes."""
    root, output = _local(root), _local(output)
    if type(limit) is not int or not 1 <= limit <= 5:
        raise ValueError('Limit must be an integer from one to five')
    if output.exists() or not output.name.startswith('bo4_farah_') or not output.parent.is_dir():
        raise ValueError('Output must be a new prefixed BO4 directory')
    paths = {name: _local(root / filename) for name, filename in {
        'outfits': 'bo4_farah_valid.json', 'fitb': 'bo4_farah_fill_in_blank_valid.json',
        'parquet': 'bo4_farah_validation.parquet'}.items()}
    hashes = {name: _hash(path) for name, path in paths.items()}
    def read(name):
        with paths[name].open(encoding='utf-8-sig') as stream:
            return json.load(stream)
    cases, rejected = resolve_questions(read('outfits'), read('fitb'))
    needed = {m['item_id'] for c in cases for m in c['members']} | {o['item_id'] for c in cases for o in c['options']}
    import pyarrow.parquet as pq
    parquet = pq.ParquetFile(paths['parquet'])
    images, duplicate, row_number = {}, set(), 0
    for batch in parquet.iter_batches(batch_size=64, columns=['item_id', 'image']):
        for row in batch.to_pylist():
            identifier = row['item_id']
            if identifier in needed:
                if identifier in images:
                    duplicate.add(identifier)
                blob, fmt, error = _decode(row['image'])
                if not error:
                    images[identifier] = (row_number, blob, fmt)
            row_number += 1
    selected = []
    missing = 0
    for case in cases:
        ids = {m['item_id'] for m in case['members']} | {o['item_id'] for o in case['options']}
        if not ids <= images.keys() or ids & duplicate:
            missing += 1
            continue
        if len(selected) < limit:
            selected.append(case)
    if not selected:
        return {'questions': 0, 'rejected': rejected, 'image_incomplete_questions': missing}
    used = sorted({m['item_id'] for c in selected for m in c['members']} | {o['item_id'] for c in selected for o in c['options']})
    output.mkdir()
    try:
        records = {}
        for i, identifier in enumerate(used):
            row, blob, fmt = images[identifier]
            ext = {'JPEG': 'jpg', 'TIFF': 'tiff'}.get(fmt, fmt.lower())
            filename = f'bo4_farah_item_{i:03d}.{ext}'
            with (output / filename).open('xb') as stream:
                stream.write(blob)
            records[identifier] = {'relative_path': filename, 'parquet_row': row,
                                   'sha256': hashlib.sha256(blob).hexdigest(), 'format': fmt}
        boards = []
        for i, case in enumerate(selected):
            case['images'] = {identifier: records[identifier] for identifier in sorted(
                {m['item_id'] for m in case['members']} | {o['item_id'] for o in case['options']})}
            case['boards'] = {}
            for reveal in (False, True):
                name = f"bo4_farah_question_{i:02d}_{'solution' if reveal else 'hidden'}.png"
                _board(case, images, output / name, reveal=reveal)
                case['boards']['solution' if reveal else 'hidden'] = name
                boards.append((output / name).relative_to(BO4_ROOT).as_posix())
        if any(_hash(paths[name]) != digest for name, digest in hashes.items()):
            raise ValueError('Source changed during processing')
        index = {'purpose': 'validation_visual_demonstration_only_no_training_or_calibration',
                 'selection': 'first_complete_unambiguous_questions_in_source_order_no_model_scores',
                 'source_revision': None, 'source_revision_status': 'not_verified',
                 'sources': {name: {'path': path.relative_to(BO4_ROOT).as_posix(), 'sha256': hashes[name]}
                             for name, path in paths.items()},
                 'row_numbering': 'zero_based', 'rejections': rejected,
                 'image_incomplete_questions': missing,
                 'option_semantics': 'source_choice_only_other_options_not_proven_incompatible',
                 'questions': selected}
        with (output / 'bo4_farah_compatibility_sample_index.json').open('x', encoding='utf-8') as stream:
            json.dump(index, stream, indent=2)
    except Exception:
        shutil.rmtree(output)
        raise
    return {'questions': len(selected), 'distinct_images': len(used), 'boards': boards,
            'rejected': rejected, 'image_incomplete_questions': missing, 'sources_unchanged': True}
