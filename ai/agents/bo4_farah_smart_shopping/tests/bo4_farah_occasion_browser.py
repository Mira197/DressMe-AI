"""Local real-image occasion replay. Dataset fixtures are not user possessions."""
import hashlib,json,sys
from .bo4_farah_product_browser import Browser,real_blazers,BO4_ROOT

def main():
    before='--before' in sys.argv
    prefix='bo4_farah_general_' if '--general' in sys.argv else 'bo4_farah_occasion_'
    sample=BO4_ROOT/'data/bo4_farah_polyvore_compatibility_sample'
    index=json.loads((sample/'bo4_farah_compatibility_sample_index.json').read_text(encoding='utf-8'))
    meta=json.loads((BO4_ROOT/'data/bo4_farah_polyvore/bo4_farah_polyvore_item_metadata.json').read_text(encoding='utf-8'))
    records={i:r for q in index['questions'] for i,r in q['images'].items()}
    fixtures=[]
    for source,category in [('tops','tops'),('bottoms','bottoms'),('shoes','footwear')]:
        for i in sorted(records):
            if meta.get(i,{}).get('semantic_category')==source:
                path=(sample/records[i]['relative_path']).resolve()
                assert path.is_relative_to(sample.resolve())
                assert hashlib.sha256(path.read_bytes()).hexdigest()==records[i]['sha256']
                fixtures.append((path,category))
                if sum(c==category for _,c in fixtures)==2:break
    candidate=real_blazers()[0]
    if '--uploads' in sys.argv:
        # A diagnostic corpus, never claimed to be the current user's possessions.
        inventory=json.loads((BO4_ROOT/'evaluation/bo4_farah_general_profiles.json').read_text(encoding='utf-8'))
        root=BO4_ROOT/'bo4_farah_image_uploads'
        paths={}
        for metadata in root.glob('bo4_farah_*.json'):
            entry=json.loads(metadata.read_text(encoding='utf-8'))
            path=(root/entry['filename']).resolve()
            if path.is_relative_to(root.resolve()) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==entry['sha256']:
                paths[entry['sha256']]=path
        candidate_hash=hashlib.sha256(candidate.read_bytes()).hexdigest()
        fixtures=[(paths[r['sha256']],r['category_estimate']) for r in inventory['rows']
                  if r['sha256']!=candidate_hash and r['width']!=300 and r['category_estimate']][:12]
        prefix='bo4_farah_general_uploads_'
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [candidate]+[p for p,_ in fixtures]}
    b=Browser();rows=[]
    try:
        b.file('.shopping-search input[type=file]',[candidate])
        b.wait("!!document.querySelector('.bo4-confirmation button')&&!document.querySelector('.bo4-confirmation button').disabled",seconds=180)
        b.set('.product-points select','outerwear',True)
        b.set('[aria-label="Prix du produit"]','110');b.set('.budget label input[type=text]','180')
        b.click('.bo4-confirmation button')
        b.file('.compatible input[type=file]',[p for p,_ in fixtures])
        b.wait(f"document.querySelectorAll('.bo4-owned-item').length==={len(fixtures)}&&!document.querySelector('.compatible input[type=file]').disabled",seconds=180)
        for n,(_,category) in enumerate(fixtures):b.set(f'.bo4-owned-item:nth-child({n+1})>select',category,True)
        for occasion in (['work','everyday'] if before else ['work','casual','sport','experimental_streetwear']):
            b.set('[aria-label="Occasion souhaitée"]',occasion,True)
            n=b.js('window.__bo4Responses.length');b.click('.shopping-search .btn')
            b.wait(f'window.__bo4Responses.length>{n}',seconds=240)
            response=b.js('window.__bo4Responses.at(-1)')
            assert response['status']==200
            a=response['data']['purchase_assessment']
            assert b.requests[-1]['intended_occasion']==occasion
            assert a['intended_occasion']==occasion
            rows.append({'occasion':occasion,'request_occasion':b.requests[-1]['intended_occasion'],
                'occasion_status':a.get('occasion_status'),'selection_method':a.get('proposal_selection_method'),
                'ideas':[{'ids':i['image_ids'],'categories':i['categories'],'evidence':i.get('occasion_evidence'),
                          'explanation':i.get('occasion_explanation'),'profiles':i.get('garment_evidence'),
                          'observations':i.get('observations'),'presentation_layer':i.get('presentation_layer'),
                          'compatibility_validated':i.get('compatibility_validated')} for i in a['outfit_ideas']]})
            b.wait("document.querySelectorAll('.bo4-look-card img').length>0&&Array.from(document.querySelectorAll('.bo4-look-card img')).every(i=>i.complete&&i.naturalWidth>0)")
            b.screenshot(prefix+('before_' if before else 'after_')+occasion+'.png')
        b.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':False})
        b.wait('document.documentElement.scrollWidth<=window.innerWidth')
        b.screenshot(prefix+'after_narrow.png')
        assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in hashes.items())
        report={'fixture_scope':'authorized local diagnostic images, not a personal wardrobe claim; no style ground truth',
            'input_sha256':list(hashes.values()),
            'before':before,'rows':rows,'cloud_calls':b.js('window.__bo4BlockedCloudCalls'),
            'narrow_no_horizontal_overflow':b.js('document.documentElement.scrollWidth<=window.innerWidth'),
            'console_errors':b.console_errors,'source_hashes_unchanged':True}
        out=BO4_ROOT/'evaluation'/(prefix+('before' if before else 'after')+'.json')
        out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps({'occasions':[r['occasion'] for r in rows],'compositions':[[x['ids'] for x in r['ideas']] for r in rows],
            'scores':[[x['evidence'] for x in r['ideas']] for r in rows],'cloud_calls':report['cloud_calls'],'source_hashes_unchanged':True}))
    finally:b.close()

from pathlib import Path
if __name__=='__main__':main()
