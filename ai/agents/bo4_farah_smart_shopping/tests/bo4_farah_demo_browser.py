"""Explicit local browser test, existing real blazer uploads; no Groq."""
import json
import time
import urllib.request
from .bo4_farah_product_browser import Browser,real_blazers
from ..data.bo4_farah_dataset_validator import BO4_ROOT


def main():
    for attempt in range(60):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8764/bo4/health',timeout=2) as response:
                if response.status==200:break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('Start the BO4 demo API and wait for readiness before browser testing')
    browser=Browser()
    try:
        pictures=real_blazers()
        browser.file('.shopping-search input[type=file]',pictures[:1])
        browser.wait("!!document.querySelector('.product-photo img') && !document.querySelector('.shopping-search .btn').disabled",seconds=180)
        browser.set('[aria-label="Prix du produit"]','110')
        browser.set('[aria-label="Budget disponible"]','180')
        browser.js("document.querySelector('.bo4-wardrobe-drawer').open=true")
        browser.file('.bo4-wardrobe-drawer input[type=file]',pictures[1:])
        browser.wait("document.querySelectorAll('.bo4-owned-item').length===1 && !document.querySelector('.bo4-wardrobe-drawer input[type=file]').disabled",seconds=180)
        browser.click('.shopping-search .btn')
        browser.wait('window.__bo4Responses.length===1',seconds=240)
        first=browser.js('window.__bo4Responses[0]')
        assert first['status']==200
        data=first['data']
        assert data['local_demo']['visual_index_status']=='ready'
        assert data['redundancy']['source']=='bo4_owner_scoped_visual_index' and data['redundancy']['matches']
        assert data['budget']['amount_difference']=='70' and data['shopping_verdict']=='REVIEW'
        browser.screenshot('bo4_farah_demo_review_browser.png')
        browser.set('[aria-label="Prix du produit"]','220')
        browser.set('[aria-label="Budget disponible"]','150')
        browser.click('.shopping-search .btn')
        browser.wait('window.__bo4Responses.length===2',seconds=240)
        second=browser.js('window.__bo4Responses[1]')
        assert second['status']==200 and second['data']['shopping_verdict']=='SKIP'
        assert second['data']['budget']['overrun']=='70'
        browser.screenshot('bo4_farah_demo_skip_browser.png')
        assert browser.js('window.__bo4BlockedCloudCalls===0')
        evidence={'browser':'Edge actual localhost UI','images':'two existing user-provided blazers',
            'first_verdict':data['shopping_verdict'],'remaining':data['budget']['amount_difference'],
            'cosine':data['redundancy']['matches'][0]['cosine_similarity'],
            'second_verdict':'SKIP','overrun':'70','groq_calls':0}
        (BO4_ROOT/'evaluation/bo4_farah_demo_browser_results.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        print(json.dumps(evidence))
    finally:browser.close()


if __name__=='__main__':main()
