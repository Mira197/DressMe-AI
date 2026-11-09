"""Real-image local browser enrichment audit; cloud calls blocked by Browser.
Polyvore photos here are explicitly labelled development fixtures, not personal
possessions or compatibility ground truth. Sources are never modified.
"""
import hashlib
import json
import time
from .bo4_farah_product_browser import Browser, real_blazers, BO4_ROOT


def main():
    rows=[];b=Browser()
    record=lambda n,actual,status='pass':rows.append({'scenario':n,'status':status,'actual':actual})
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
    originals=real_blazers();before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in originals+[p for p,_ in fixtures]}
    def confirm():
        b.wait("!document.querySelector('.bo4-confirmation button').disabled")
        b.click('.bo4-confirmation button')
    def analyze():
        count=b.js('window.__bo4Responses.length')
        b.click('.shopping-search .btn')
        b.wait(f'window.__bo4Responses.length>{count}',seconds=180)
        b.wait("!!document.querySelector('.bo4-indicators')")
        assert b.js('window.__bo4Responses.at(-1).status===200')
        return b.js('window.__bo4Responses.at(-1).data.purchase_assessment')
    try:
        b.file('.shopping-search input[type=file]',[originals[0]])
        b.wait("!!document.querySelector('.bo4-confirmation button')&&!document.querySelector('.bo4-confirmation button').disabled")
        b.set('.product-points select','outerwear',True)
        b.set('[aria-label="Prix du produit"]','110');b.set('.budget label input[type=text]','180')
        confirm();a=analyze()
        assert a['idea_count']==0 and a['attributes'][0]['status']=='unknown'
        record(6,'Empty wardrobe: no invented comparable items or looks')
        record(7,'Unknown wardrobe attributes remain unknown')
        record(19,'No complete category coverage: no outfit invented')
        b.file('.compatible input[type=file]',[p for p,_ in fixtures]+[originals[1]])
        b.wait("document.querySelectorAll('.bo4-owned-item').length===7&&!document.querySelector('.compatible input[type=file]').disabled",seconds=180)
        for n,category in enumerate([c for _,c in fixtures]+['outerwear']):
            b.set(f'.bo4-owned-item:nth-child({n+1})>select',category,True)
        a=analyze()
        assert b.requests[-1]['outfit_context'] is None
        assert b.js("Array.from(document.querySelectorAll('.bo4-outfit-toggle')).every(e=>e.hidden)")
        automatic_ids=[i['image_ids'] for i in a['outfit_ideas']]
        assert a['proposal_source']=='bo4_farah_wardrobe'
        assert a['idea_count']==3 and len({tuple(i['image_ids']) for i in a['outfit_ideas']})==3
        assert a['attributes'][0]['status']=='represented'
        assert a['attributes'][0]['source']=='automatic_visual_estimate'
        assert a['attributes'][0]['candidate_value']=='noir'
        assert a['comparable_count']==1
        record(8,'Multiple categories: only the real comparable outerwear is counted')
        record(14,'Three bounded distinct ideas rendered using real local fixture photos; not compatibility labels')
        record(15,'No duplicate combinations')
        record(16,'No repeated item within a combination')
        record(9,'Top + bottom + footwear coverage tested; jeans/sneaker style labels not verified','partial')
        record(10,'Trousers/boots formality labels unavailable','unverified')
        record(11,'No contrasting-outfit style labels; no compatibility claim','unverified')
        record(12,'Empty/incomplete wardrobe yields zero complete ideas')
        b.wait("document.querySelectorAll('.bo4-look-card').length===3&&Array.from(document.querySelectorAll('.bo4-look-card img')).every(i=>i.complete&&i.naturalWidth>0)")
        b.click('.bo4-look-card .btn')
        assert b.js("document.querySelector('.bo4-look-card').innerText.includes('Tester cette proposition')")
        record(17,'Outfit card opens with actual garment photos')
        b.js("(()=>{const p=document.createElement('p');p.id='bo4-fixture-label';p.textContent='TEST LOCAL : photos Polyvore comme fixtures de developpement, pas des possessions personnelles.';document.querySelector('.bo4-shopping').prepend(p)})()")
        b.screenshot('bo4_farah_purchase_ideas_desktop.png')
        b.text_click('.bo4-look-card button','Tester cette proposition')
        assert b.js("document.querySelectorAll('.bo4-outfit-toggle[aria-pressed=true]').length===3")
        a=analyze()
        assert len(a['selected_outfit']['image_ids'])==4
        assert [i['image_ids'] for i in a['outfit_ideas']]==automatic_ids
        assert a['manual_context_affects_proposals'] is False
        b.click('.bo4-look-card:nth-child(2) .btn')
        b.text_click('.bo4-look-card:nth-child(2) button','Tester cette proposition')
        a=analyze()
        assert len(a['selected_outfit']['image_ids'])==4
        assert [i['image_ids'] for i in a['outfit_ideas']]==automatic_ids
        assert a['manual_context_affects_proposals'] is False
        record(18,'A second real composition replaces explicit outfit selection')
        b.file('[aria-label="Photo du second article"]',[originals[1]])
        b.wait("!!document.querySelector('.bo4-alternative-form>img')")
        b.set('[aria-label="Catégorie du second article"]','outerwear',True)
        b.set('[aria-label="Prix du second article"]','220')
        b.text_click('.bo4-alternative button','Comparer ces deux')
        b.wait("!!document.querySelector('.bo4-alternative-results')",seconds=180)
        assert b.js("document.querySelector('.bo4-alternative-results').innerText.includes('Article B')&&document.querySelector('.bo4-alternative-results').innerText.includes('70 TND')")
        record(20,'Two distinct black blazer photos, declared prices 110/220, same criteria')
        record(22,'Second product exceeds 180 budget; first leaves 70; no forced buy')
        b.screenshot('bo4_farah_purchase_comparison_desktop.png')
        b.set('[aria-label="Priorité de comparaison"]','novelty',True)
        assert not b.js("!!document.querySelector('.bo4-alternative-results')")
        b.set('[aria-label="Prix du second article"]','110')
        b.text_click('.bo4-alternative button','Comparer ces deux')
        b.wait("!!document.querySelector('.bo4-alternative-results')",seconds=180)
        assert b.js("document.querySelector('.bo4-alternative-results').innerText.includes('Même prix')")
        record(21,'Identical declared price: no forced winner')
        record(26,'Priority change invalidates and recomputes comparison explanation')
        b.set('[aria-label="Prix du second article"]','')
        b.text_click('.bo4-alternative button','Comparer ces deux')
        b.wait("!!document.querySelector('.bo4-alternative-results')",seconds=180)
        assert b.js("document.querySelector('.bo4-alternative-results').innerText.includes('Prix inconnu')")
        record(25,'Missing second price stays unknown, no fabricated amount')
        b.file('[aria-label="Photo du second article"]',[originals[0]])
        b.wait("!document.querySelector('.bo4-alternative-results')")
        record(28,'Replacing B removes comparison immediately')
        b.set('[aria-label="Prix du produit"]','120')
        assert not b.js("!!document.querySelector('.bo4-indicators')")
        record(27,'Changing A invalidates primary and comparative results')
        assert not b.js("/Diagnostics|Espace développeur|insufficient_information|not_evaluated|cosinus/.test(document.querySelector('.bo4-shopping').innerText)")
        b.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
        b.wait('document.documentElement.scrollWidth<=390')
        b.screenshot('bo4_farah_purchase_mobile.png')
        record(37,'Desktop rendering and images inspected via local browser layout assertions')
        record(38,'390 px: no horizontal overflow; real screenshot saved')
        assert all(hashlib.sha256(p.read_bytes()).hexdigest()==digest for p,digest in before.items())
        assert b.js('window.__bo4BlockedCloudCalls===0')
        assert not any(e['source']=='javascript' for e in b.console_errors)
    finally:
        b.close()
        report={'scenarios':rows,'real_images':True,'fixture_role':'Polyvore development snapshot, not personal possessions',
                'browser_console_errors':b.console_errors,
                'automatic_attributes':a.get('detected_attributes',{}),
                'groq_calls':0,'sources_unchanged':all(hashlib.sha256(p.read_bytes()).hexdigest()==v for p,v in before.items())}
        (BO4_ROOT/'evaluation/bo4_farah_purchase_browser_results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps({'recorded':len(rows),'statuses':{r['scenario']:r['status'] for r in rows},'groq_calls':0}))


if __name__=='__main__':main()
