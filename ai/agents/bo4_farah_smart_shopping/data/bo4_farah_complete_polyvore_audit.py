"""Local complete-data audit. Sources are read-only; no network or training."""
import hashlib,json
from pathlib import Path
from collections import Counter
from .bo4_farah_polyvore_loader import load_polyvore
from .bo4_farah_dataset_schemas import Provenance
from .bo4_farah_polyvore_protocol import image_inventory,audit_protocol,derive_disjoint_protocol
from .bo4_farah_polyvore_parquet_inspector import _hash
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/bo4_farah_polyvore'
REVISION='22cc0c748c293a598e1df561a76abe96273cb76a'
def main():
    sources={p.name:_hash(p) for p in DATA.iterdir() if p.is_file()}
    parquets={'train':DATA/'train.parquet','valid':DATA/'bo4_farah_validation.parquet','test':DATA/'test.parquet'}
    previous=json.loads((ROOT/'evaluation/bo4_farah_colab_readiness_results.json').read_text())
    print('Hashing finished; decoding all images locally.',flush=True)
    images,issues=image_inventory(parquets,pixel_hashes=True)
    bundle=load_polyvore(DATA,provenance=Provenance(is_synthetic=False,source_reference='https://huggingface.co/datasets/mvasil/polyvore-outfits/tree/'+REVISION))
    report,questions,quarantine=audit_protocol(bundle,images)
    selected,excluded=derive_disjoint_protocol(bundle,images,questions)
    summaries={}
    for split,refs in images.items():
        ids=set(bundle.lookup(split).values());needed={i for q in selected[split] for i in q['context_ids']+q['option_ids']}
        summaries[split]={'rows':len(refs),'missing_outfit_ids':len(ids-refs.keys()),'extra_ids':len(refs.keys()-ids),'missing_metadata':len(refs.keys()-bundle.metadata.keys()),'eligible_questions':len(selected[split]),'required_images':len(needed),'repeated_byte_hash_groups':sum(n>1 for n in Counter(r['sha256'] for r in refs.values()).values()),'repeated_pixel_hash_groups':sum(n>1 for n in Counter(r['pixel_sha256'] for r in refs.values()).values())}
    overlap={}
    for a,b in [('train','valid'),('train','test'),('valid','test')]:
        aid={i for q in selected[a] for i in q['context_ids']+q['option_ids']};bid={i for q in selected[b] for i in q['context_ids']+q['option_ids']}
        overlap[a+'-'+b]={'items':len(aid&bid),'pixels':len({images[a][i]['pixel_sha256'] for i in aid}&{images[b][i]['pixel_sha256'] for i in bid})}
    unchanged=all(_hash(DATA/name)==digest for name,digest in sources.items())
    result={'revision_claim':REVISION,'source_sha256':sources,'sources_unchanged':unchanged,'original_protocol':report,'image_issues':issues,'derived_protocol':'bo4_polyvore_derived_v2_test_first_pixel_disjoint','partitions':summaries,'derived_overlaps':overlap,'exclusions':dict(Counter(r['reason'] for r in excluded)),'near_duplicate_status':'not_evaluated','usage_status':'authorized_download_reported_by_user_cloud_use_conditions_must_be_retained'}
    out=ROOT/'evaluation'
    (out/'bo4_farah_complete_polyvore_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (out/'bo4_farah_derived_v2_manifest.json').write_text(json.dumps({'protocol':result['derived_protocol'],'source_revision':REVISION,'source_sha256':sources,'questions':selected,'exclusions':quarantine+excluded},indent=2),encoding='utf-8')
    print(json.dumps({'partitions':summaries,'overlaps':overlap,'image_errors':len(issues),'unchanged':unchanged},indent=2))
if __name__=='__main__':main()
