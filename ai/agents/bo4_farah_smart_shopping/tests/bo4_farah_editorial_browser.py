"""Explicit local-image UI regression. No external provider calls or fake outputs."""
import json
import re
import base64
from .bo4_farah_product_browser import Browser, real_blazers
from ..data.bo4_farah_dataset_validator import BO4_ROOT


def main():
    records = json.loads((BO4_ROOT/'evaluation/bo4_farah_photo_categories.json').read_text())
    context = [BO4_ROOT/'bo4_farah_image_uploads'/next(
        r['filename'] for r in records if r['sha256'].startswith(prefix))
        for prefix in ('b4665679', '2ce95cd3', '7cb99220')]
    blazers = real_blazers()
    b = Browser(viewport=(1600,1050))
    try:
        b.file('.shopping-search input[type=file]', blazers[:1])
        b.wait("!!document.querySelector('.product-photo img') && !document.querySelector('.shopping-search .btn').disabled",180)
        b.set('[aria-label="Item price"]', '110')
        b.set('[aria-label="Available budget"]', '180')
        b.js("document.querySelector('.bo4-wardrobe-drawer').open=true")
        b.file('.bo4-wardrobe-drawer input[type=file]', blazers[1:]+context)
        b.wait("document.querySelectorAll('.bo4-owned-item').length===4 && !document.querySelector('.bo4-wardrobe-drawer input[type=file]').disabled",180)
        b.js("(()=>{const e=document.querySelector('.bo4-agent-toggle-label input');if(e.checked)e.click()})()")
        b.click('.shopping-search .btn')
        b.wait('window.__bo4Responses.length===1',240)
        b.wait("!document.querySelector('.shopping-search .btn').disabled",30)
        response = b.js('window.__bo4Responses[0]')
        assert response['status']==200, response
        assert response['data']['budget']['amount_difference']=='70'
        assert b.js('window.__bo4BlockedCloudCalls===0')
        b.click('.bo4-wardrobe-filters button:nth-child(2)')
        assert b.js("document.querySelectorAll('.bo4-owned-item').length") == 1
        b.click('.bo4-wardrobe-filters button:first-child')
        assert b.js("document.querySelectorAll('.bo4-owned-item').length") == 4
        tiles = b.js("Array.from(document.querySelectorAll('.bo4-style-tile strong'),e=>e.textContent)")
        translations={'noir':'Black','uni':'Solid','droite':'Straight','moyenne':'Mid-length','courte':'Short','ample':'Relaxed'}
        expected = [translations.get(a['candidate_value'],a['candidate_value']) for a in response['data']['purchase_assessment']['attributes'] if a['candidate_value']]
        assert tiles==expected, (tiles,expected)
        assert b.js("document.querySelectorAll('.bo4-style-grid .bo4-style-tile>.bo4-style-swatch').length") == len(expected)
        visible = b.js("document.querySelector('.bo4-shopping').innerText")
        assert not re.search(r'cosine|embedding|LangGraph|Qdrant|Type-Aware|not_evaluated',visible,re.I)
        assert not any(t in visible for t in ('\u00c3','\ufffd'))
        assert 'Leur cat\u00e9gorie ne suffit pas' not in visible
        assert not re.search(r'\b(votre|pièces|vêtements|détecté|tenue|garde-robe|couleur|motif)\b',visible,re.I), visible
        assert b.js("document.querySelectorAll('.bo4-look-card').length")>0
        b.click('.bo4-look-card .btn')
        assert b.js("document.querySelector('.bo4-look-card .btn').getAttribute('aria-expanded')")=='true'
        b.click('.bo4-look-card .btn')
        b.click('.evaluation>.btn')
        assert b.js("document.querySelector('.evaluation>.btn').innerText.includes('Saved')")
        b.click('.bo4-alternative>summary')
        assert b.js("document.querySelector('.bo4-alternative').open")
        b.file('[aria-label="Second piece photo"]', blazers[1:2])
        b.wait("!!document.querySelector('.bo4-alternative-form>img') && !document.querySelector('.bo4-alternative>.btn').disabled",180)
        b.set('[aria-label="Second piece price"]','120')
        b.click('.bo4-alternative>.btn')
        b.wait("!!document.querySelector('.bo4-alternative-results') || !!document.querySelector('.bo4-alternative [role=alert]')",240)
        assert b.js("!!document.querySelector('.bo4-shortlist-grid')"), b.js("document.querySelector('.bo4-alternative').innerText")
        b.click('.bo4-alternative>summary')
        b.wait("!document.querySelector('.toast')",10)
        b.js("document.querySelector('.bo4-shopping').scrollIntoView();window.scrollTo(0,0)")
        b.screenshot('bo4_farah_fashion_edit_desktop.png')
        def viewport(name):
            image=b.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':False})
            (BO4_ROOT/'evaluation'/name).write_bytes(base64.b64decode(image['data']))
        viewport('bo4_farah_fashion_edit_hero.png')
        b.js("document.querySelector('.bo4-wardrobe-drawer').scrollIntoView({block:'start'})")
        viewport('bo4_farah_fashion_edit_cards.png')
        b.js('window.scrollTo(0,0)')
        b.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
        b.wait("document.querySelector('.sidebar').getBoundingClientRect().right<=1",5)
        assert b.js("document.documentElement.scrollWidth<=window.innerWidth"), 'mobile overflow'
        b.screenshot('bo4_farah_fashion_edit_mobile.png')
        # The studio uses the same real wardrobe and actual trained endpoint.
        b.call('Emulation.setDeviceMetricsOverride',{'width':1600,'height':1050,'deviceScaleFactor':1,'mobile':False})
        b.text_click('.sample-switch button','Outfit studio')
        b.click('.bo4-studio-section .bo4-studio-grid>div:nth-child(2) .bo4-garment-media>button')
        b.click('.bo4-studio-section .bo4-studio-grid>div:nth-child(3) .bo4-garment-media>button')
        assert b.js("document.querySelectorAll('.bo4-studio-selection-grid article').length") == 2
        shoes=[]; seen=set()
        for record in records:
            path=BO4_ROOT/'bo4_farah_image_uploads'/record['filename']
            if record['category']=='footwear' and record['sha256'] not in seen and path.is_file():
                seen.add(record['sha256']);shoes.append(path)
            if len(shoes)==4:break
        assert len(shoes)==4
        option_input='.bo4-studio-section + .bo4-studio-section input[type=file]'
        for index,path in enumerate(shoes):
            b.file(option_input,[path])
            b.wait(f"document.querySelectorAll('.bo4-slot-progress .filled').length==={index+1} && !document.querySelector('.bo4-studio-action button').disabled",180)
        b.js("window.__studioResponses=[];const studioFetch=window.fetch.bind(window);window.fetch=async(...args)=>{const r=await studioFetch(...args);if(String(args[0]).endsWith('/studio/type-aware'))r.clone().json().then(data=>window.__studioResponses.push({status:r.status,data}));return r}")
        b.click('.bo4-studio-action button')
        b.wait('window.__studioResponses.length===1',240)
        studio=b.js('window.__studioResponses[0]')
        assert studio['status']==200,studio
        assert studio['data']['method']=='trained_type_aware_ranker'
        assert b.js("document.querySelectorAll('.bo4-studio-ranking .bo4-garment-card').length") == 4
        b.wait("!document.querySelector('.bo4-studio-action button').disabled",30)
        b.wait("Array.from(document.querySelectorAll('.bo4-studio-ranking .bo4-garment-card')).every(e=>e.getAnimations().every(a=>a.playState!=='running'))",5)
        b.js('window.scrollTo(0,0)')
        b.screenshot('bo4_farah_fashion_edit_studio.png')
        b.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
        b.wait("document.querySelector('.sidebar').getBoundingClientRect().right<=1",5)
        assert b.js("document.documentElement.scrollWidth<=window.innerWidth"),'studio mobile overflow'
        b.screenshot('bo4_farah_fashion_edit_studio_mobile.png')
        b.click('.bo4-hero-wardrobe')
        b.wait("document.querySelector('.sample-switch button.active').textContent==='Shopping advisor'",5)
        # Editing the price must still invalidate every previous observation.
        b.set('[aria-label="Item price"]', '220')
        assert b.js("document.querySelectorAll('.bo4-style-tile').length===0")
        assert b.js("document.querySelectorAll('.bo4-look-card').length===0")
        b.set('[aria-label="Product link"]','https://example.com/new-piece')
        assert b.js("!document.querySelector('.product-photo img')"),'URL change must clear the old candidate'
        b.file('.shopping-search input[type=file]',blazers[1:2])
        b.wait("!!document.querySelector('.bo4-link-association') && !document.querySelector('.bo4-link-association').disabled",180)
        assert b.js("document.querySelector('.shopping-search .btn').disabled")
        b.click('.bo4-link-association')
        assert b.js("!document.querySelector('.shopping-search .btn').disabled")
        report={'http':200,'mode':'real_local_models_no_groq','budget_remaining':'70',
            'attributes_displayed':tiles,'outfit_count':response['data']['purchase_assessment']['idea_count'],
            'look_disclosure':True,'wishlist':True,'comparison_disclosure':True,'price_invalidates_results':True,
            'mobile_no_overflow':True,'console_errors':b.console_errors}
        report['wardrobe_filters']=True
        report['english_customer_copy']=True
        report['two_piece_comparison']=True
        report['studio_http']=studio['status']
        report['studio_method']=studio['data']['method']
        report['studio_mobile_no_overflow']=True
        report['hero_wardrobe_navigation']=True
        report['url_change_clears_photo']=True
        report['explicit_photo_link_association']=True
        (BO4_ROOT/'evaluation/bo4_farah_fashion_edit_browser_results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
    finally:b.close()


if __name__=='__main__':main()
