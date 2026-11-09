"""Read-only scientific audit and fail-closed Colab preparation.

Quarantine contains source row references and reasons, not repaired labels.
Original official splits and files are never changed. No network or pickle.
"""
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
from .bo4_farah_compatibility_sample import resolve_questions
from .bo4_farah_polyvore_loader import PARTITIONS
from .bo4_farah_polyvore_parquet_inspector import _local, _hash, _decode


def image_inventory(parquets, *, pixel_hashes=False):
    """Explicit split->local Parquet paths; observed item_id/image schema only."""
    import pyarrow.parquet as pq
    result={};issues=[]
    for split,path in parquets.items():
        if split not in PARTITIONS:raise ValueError('Unknown image partition')
        path=_local(Path(path));source=pq.ParquetFile(path)
        if not {'item_id','image'} <= set(source.schema_arrow.names):
            raise ValueError('Unsupported image schema: item_id/image required')
        entries={};duplicates=set();row=0
        for batch in source.iter_batches(batch_size=64,columns=['item_id','image']):
            for record in batch.to_pylist():
                identifier=record['item_id'];blob,_,error=_decode(record['image'])
                if not isinstance(identifier,str) or not identifier:
                    error='invalid_image_item_id'
                if error:
                    issues.append({'kind':'image','split':split,'row_zero_based':row,'reason':error})
                elif identifier in entries:
                    duplicates.add(identifier)
                    issues.append({'kind':'image','split':split,'row_zero_based':row,'reason':'duplicate_image_item_id'})
                else:
                    entries[identifier]={'parquet':str(path),'row':row,'sha256':hashlib.sha256(blob).hexdigest()}
                    if pixel_hashes:
                        import io
                        from PIL import Image, ImageOps
                        with Image.open(io.BytesIO(blob)) as picture:
                            rgb=ImageOps.exif_transpose(picture).convert('RGB')
                            entries[identifier]['pixel_sha256']=hashlib.sha256(
                                str(rgb.size).encode()+b'\0'+rgb.tobytes()).hexdigest()
                row+=1
        for identifier in duplicates:entries.pop(identifier,None)
        result[split]=entries
    return result,issues


def audit_protocol(bundle, images=None):
    """Aggregate report + local clean FITB view + row-level quarantine.

    Clean view is not training permission: require_training_ready remains mandatory.
    Cross-split products/images block strict generalization, never get reassigned.
    """
    images=images or {};quarantine=[];clean={};splits={};ids={};canonical={}
    groups=defaultdict(list)
    excluded_outfits={s:set() for s in PARTITIONS}
    for split in PARTITIONS:
        for row in bundle.outfits[split]:
            groups[tuple(sorted(m.item_id for m in row.items))].append((split,row.set_id))
    for members in groups.values():
        if len(members)>1:
            reason='outfit_content_cross_split' if len({s for s,_ in members})>1 else 'outfit_content_repeated_within_split'
            for split,identifier in members:
                excluded_outfits[split].add(identifier)
                quarantine.append({'kind':'outfit','split':split,'source_outfit_id':identifier,'reason':reason})
    for split in PARTITIONS:
        rows=bundle.outfits[split];lookup=bundle.lookup(split)
        ids[split]=set(lookup.values())
        canonical[split]={tuple(sorted(m.item_id for m in row.items)) for row in rows}
        repeated={row.set_id for row in rows if len({m.item_id for m in row.items})!=len(row.items)}
        accepted,rejected=resolve_questions([r.model_dump() for r in rows],
            [r.model_dump() for r in bundle.fitb[split]],split=split,rejection_records=quarantine)
        clean[split]=[]
        for question in accepted:
            reason=None
            if question['source_outfit_id'] in excluded_outfits[split]:reason='duplicated_outfit_content'
            if question['source_outfit_id'] in repeated:reason='repeated_item_in_source_outfit'
            context=[lookup[t] for t in question['question_tokens']]
            options=[o['item_id'] for o in question['options']]
            if len(set(context))!=len(context):reason='repeated_context_item'
            if set(context)&set(options):reason='candidate_already_in_context'
            refs=images.get(split,{})
            if set(context+options)<=refs.keys():
                digests=[refs[i]['sha256'] for i in context+options]
                if len(digests)!=len(set(digests)):reason='candidate_or_context_image_duplicate'
            if reason:
                quarantine.append({'kind':'fitb','split':split,'row_zero_based':question['fitb_row'],'reason':reason})
                continue
            clean[split].append({'question_id':question['question_id'],'source_outfit_id':question['source_outfit_id'],
                'row_zero_based':question['fitb_row'],'context_ids':context,'option_ids':options,
                'target_index':next(i for i,o in enumerate(question['options']) if o['letter']==question['source_answer']['letter'])})
        labels=defaultdict(list)
        for record in bundle.compatibility[split]:
            if any(t not in lookup for t in record.tokens):
                quarantine.append({'kind':'compatibility','split':split,'line_one_based':record.source_line,'reason':'unresolved_token'})
                continue
            key=tuple(sorted(lookup[t] for t in record.tokens));labels[key].append(record)
        contradictions=0
        for key,records in labels.items():
            conflicting=len({r.source_label for r in records})>1
            negative_source=key in canonical[split] and any(r.source_label==0 for r in records)
            if conflicting or negative_source:
                contradictions+=1
                for record in records:
                    quarantine.append({'kind':'compatibility','split':split,'line_one_based':record.source_line,
                        'reason':'conflicting_labels_same_item_multiset' if conflicting else 'negative_matches_source_outfit',
                        'canonical_items_sha256':hashlib.sha256(repr(key).encode()).hexdigest()})
            elif len(records)>1:
                for record in records:
                    quarantine.append({'kind':'compatibility','split':split,'line_one_based':record.source_line,'reason':'duplicate_labelled_item_multiset'})
        needed={identifier for q in clean[split] for identifier in q['context_ids']+q['option_ids']}
        available=set(images.get(split,{}))
        splits[split]={'outfits':len(rows),'item_ids':len(ids[split]),'fitb_source':len(bundle.fitb[split]),
            'fitb_eligible':len(clean[split]),'fitb_resolver_rejections':rejected,
            'label_conflict_groups':contradictions,'required_fitb_images':len(needed),
            'validated_images':len(available),'missing_fitb_images':len(needed-available)}
    overlaps={};outfit_overlaps={};image_overlaps={}
    for n,left in enumerate(PARTITIONS):
        for right in PARTITIONS[n+1:]:
            name=left+'-'+right
            overlaps[name]=len(ids[left]&ids[right])
            outfit_overlaps[name]=len(canonical[left]&canonical[right])
            ha={r['sha256'] for r in images.get(left,{}).values()};hb={r['sha256'] for r in images.get(right,{}).values()}
            image_overlaps[name]=len(ha&hb)
    report={'protocol_version':'bo4_polyvore_v1','partitions':splits,'item_overlaps':overlaps,
        'outfit_content_overlaps':outfit_overlaps,'known_image_hash_overlaps':image_overlaps,
        'strict_product_disjoint':not any(overlaps.values()),'quarantine_counts':dict(Counter(q['reason'] for q in quarantine)),
        'rights_status':'not_verified_by_this_audit','source_revision':None,'training_ready':False,
        'split_policy':'original_splits_unchanged_no_automatic_repair',
        'negative_semantics':'candidate alternatives are not universal incompatibility labels',
        'style_occasion_labels':'not_established_by_observed_source_schemas'}
    return report,clean,quarantine


def derive_disjoint_protocol(bundle, images, questions):
    """v2: test-first exclusions against ALL raw higher-priority items/images.

    No reassignments or label changes. Uses every option, including distractors.
    Exact RGB pixels catch lossless re-encodings; near-duplicates remain unverified.
    """
    reserved_ids=set();reserved_hashes=set();selected={};exclusions=[]
    for split in ('test','valid','train'):
        selected[split]=[]
        for q in questions[split]:
            identifiers=q['context_ids']+q['option_ids']
            reason=None
            if any(i not in images.get(split,{}) for i in identifiers):reason='missing_image'
            elif reserved_ids.intersection(identifiers):reason='higher_priority_raw_item_overlap'
            else:
                fingerprints=[images[split][i].get('pixel_sha256',images[split][i]['sha256']) for i in identifiers]
                if len(set(fingerprints))!=len(fingerprints):reason='repeated_pixels_within_question'
                elif reserved_hashes.intersection(fingerprints):reason='higher_priority_raw_image_overlap'
            if reason:exclusions.append({'split':split,'row_zero_based':q['row_zero_based'],'reason':reason})
            else:selected[split].append(q)
        reserved_ids.update(bundle.lookup(split).values())
        reserved_hashes.update(r.get('pixel_sha256',r['sha256']) for r in images.get(split,{}).values())
    return selected,exclusions


def require_training_ready(report, *, rights_evidence, source_revision):
    problems=[]
    if not isinstance(rights_evidence,str) or not rights_evidence.strip():problems.append('supply written permitted-use evidence, including Colab processing')
    if not isinstance(source_revision,str) or not source_revision.strip():problems.append('supply a verified source revision/provenance record')
    if not report['strict_product_disjoint']:problems.append('official item splits overlap; obtain verified disjoint source or separately approve a derived protocol')
    if any(report['outfit_content_overlaps'].values()):problems.append('outfit content overlaps across splits')
    if any(report['known_image_hash_overlaps'].values()):problems.append('identical image bytes overlap across splits')
    for split,row in report['partitions'].items():
        if row['missing_fitb_images']:problems.append(f'{split}: authorized images missing for {row["missing_fitb_images"]} FITB items')
        if not row['fitb_eligible']:problems.append(f'{split}: no eligible FITB questions')
    if problems:raise ValueError('NO-GO: '+'; '.join(problems))


def require_derived_training_ready(questions, images, *, rights_evidence, source_revision, image_issues):
    """Independently validate v2 outputs rather than overriding official audit flags."""
    if not rights_evidence or not str(rights_evidence).strip() or not source_revision:
        raise ValueError('Supply public license/access evidence applicable to this Colab use and pinned revision')
    if image_issues:raise ValueError('Unresolved image inventory issues')
    used_ids=set();used_pixels=set()
    for split in ('test','valid','train'):
        if not questions.get(split):raise ValueError('Empty derived partition')
        ids={i for q in questions[split] for i in q['context_ids']+q['option_ids']}
        if not ids<=images.get(split,{}).keys():raise ValueError('Missing derived images')
        if any('pixel_sha256' not in images[split][i] for i in ids):raise ValueError('Pixel audit required')
        pixels={images[split][i]['pixel_sha256'] for i in ids}
        if ids&used_ids or pixels&used_pixels:raise ValueError('Derived split leakage')
        used_ids.update(ids);used_pixels.update(pixels)


def read_indexed_image(reference):
    """Read only an explicitly inventoried Parquet row and verify exact bytes."""
    import pyarrow.parquet as pq
    source=pq.ParquetFile(_local(Path(reference['parquet'])));offset=0
    for group in range(source.num_row_groups):
        count=source.metadata.row_group(group).num_rows
        if offset<=reference['row']<offset+count:
            record=source.read_row_group(group,columns=['image']).slice(reference['row']-offset,1).to_pylist()[0]
            blob,_,error=_decode(record['image'])
            if error or hashlib.sha256(blob).hexdigest()!=reference['sha256']:raise ValueError('Image hash mismatch')
            return blob
        offset+=count
    raise ValueError('Image row absent')
