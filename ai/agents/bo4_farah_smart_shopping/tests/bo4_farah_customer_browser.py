"""Explicit real Groq/UI matrix; not collected by pytest. Requires user permission."""
import hashlib
import json
import re
import time
import urllib.request
from .bo4_farah_product_browser import Browser, real_blazers
from ..data.bo4_farah_dataset_validator import BO4_ROOT


def main(only=None):
    for _ in range(90):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8764/bo4/readiness',timeout=2) as response:
                if json.load(response)['groq']['server_enabled']:break
        except OSError:pass
        time.sleep(.5)
    else:raise RuntimeError('Authorized BO4 API unavailable')
    blazers=real_blazers()
    records=json.loads((BO4_ROOT/'evaluation/bo4_farah_photo_categories.json').read_text())
    selected=[next(r for r in records if r['sha256'].startswith(prefix))
              for prefix in ('b4665679','2ce95cd3','7cb99220')]
    context=[]
    for row in selected:
        path=BO4_ROOT/'bo4_farah_image_uploads'/row['filename']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        context.append(path)
    reports=[]
    scenarios=[('high_similarity',200,1000,blazers[1:]),
               ('budget_exceeded',220,150,blazers[1:]),
               ('empty_wardrobe',110,180,[]),
               ('affordable_context',110,180,context),
               ('outfit_suggestions',200,1000,blazers[1:]+context)]
    for name,price,budget,wardrobe in scenarios:
        if only and name not in only:continue
        browser=Browser(allow_groq=True, viewport=(1440,1000))
        try:
            browser.file('.shopping-search input[type=file]',blazers[:1])
            browser.wait("!!document.querySelector('.product-photo img') && !document.querySelector('.shopping-search .btn').disabled",seconds=180)
            browser.set('[aria-label="Prix du produit"]',str(price))
            browser.set('[aria-label="Budget disponible"]',str(budget))
            if wardrobe:
                browser.js("document.querySelector('.bo4-wardrobe-drawer').open=true")
                browser.file('.bo4-wardrobe-drawer input[type=file]',wardrobe)
                browser.wait(f"document.querySelectorAll('.bo4-owned-item').length==={len(wardrobe)} && !document.querySelector('.bo4-wardrobe-drawer input[type=file]').disabled",seconds=180)
            browser.js("(()=>{const e=document.querySelector('.bo4-agent-toggle-label input');if(!e.checked)e.click()})()")
            browser.click('.shopping-search .btn')
            browser.wait('window.__bo4Responses.length===1',seconds=480)
            response=browser.js('window.__bo4Responses[0]');data=response['data']
            browser.wait("!document.querySelector('.shopping-search .btn').disabled",seconds=30)
            display=browser.js("document.querySelector('.bo4-shopping').innerText")
            panel=browser.js("document.querySelector('.evaluation').innerText")
            report={'scenario':name,'response':response,'visible_panel':panel,
                    'jargon_in_visible_page':re.findall(r'Groq|LangGraph|CLIP|Qdrant|Type-Aware|cosin|bo4_farah_',display,re.I),
                    'mojibake_in_visible_page':any(token in display for token in ('\u00c3','\u00c2','\ufffd')),
                    'console_errors':browser.console_errors,
                    'source':'existing_uploaded_photos_in_controlled_test_wardrobe_not_verified_physical_ownership'}
            reports.append(report)
            browser.screenshot('bo4_farah_customer_'+name+'.png')
            if name=='high_similarity':
                browser.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
                browser.wait("document.querySelector('.sidebar').getBoundingClientRect().right<=1",seconds=5)
                browser.screenshot('bo4_farah_customer_mobile.png')
            output=BO4_ROOT/'evaluation/bo4_farah_customer_browser_results.json'
            output.write_text(json.dumps(reports,indent=2,ensure_ascii=False),encoding='utf-8')
            print(json.dumps({'scenario':name,'http':response['status'],'verdict':data.get('shopping_verdict'),
                'source':data.get('decision_source'),'calls':data.get('agent_execution',{}).get('groq',{}).get('successful_calls'),
                'outfit_ideas':data.get('purchase_assessment',{}).get('idea_count'),
                'jargon':report['jargon_in_visible_page'],'bad_encoding':report['mojibake_in_visible_page']},ensure_ascii=True),flush=True)
            assert response['status']==200 and data.get('decision_source')=='llm_agent'
            assert data['agent_execution']['groq']['successful_calls']>0
            assert data['agent_execution']['evidence_review']['performed'] is True
            assert data['agent_execution']['evidence_review']['missing_observations']==[]
            assert not report['jargon_in_visible_page'] and not report['mojibake_in_visible_page']
            assert len(re.findall(r'(?<=[.!?])\s+',data['customer_summary']['explanation']))<=1
            if name=='budget_exceeded':assert data['shopping_verdict']=='SKIP' and data['budget']['overrun']=='70'
            if name=='outfit_suggestions':assert data['purchase_assessment']['idea_count']>0
        finally:browser.close()


def mobile_local():
    """Actual local ML/budget request; no cloud call needed for layout validation."""
    for _ in range(90):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8764/bo4/health',timeout=2):break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('BO4 API unavailable')
    browser=Browser(viewport=(390,844))
    try:
        browser.file('.shopping-search input[type=file]',real_blazers()[:1])
        browser.wait("!!document.querySelector('.product-photo img') && !document.querySelector('.shopping-search .btn').disabled",seconds=180)
        browser.set('[aria-label="Prix du produit"]','220')
        browser.set('[aria-label="Budget disponible"]','150')
        browser.js("(()=>{const e=document.querySelector('.bo4-agent-toggle-label input');if(e.checked)e.click()})()")
        browser.click('.shopping-search .btn')
        browser.wait('window.__bo4Responses.length===1',seconds=240)
        browser.wait("!document.querySelector('.shopping-search .btn').disabled",seconds=30)
        browser.wait("document.querySelector('.sidebar').getBoundingClientRect().right<=1",seconds=5)
        response=browser.js('window.__bo4Responses[0]')
        assert response['status']==200 and response['data']['shopping_verdict']=='SKIP'
        assert response['data']['budget']['overrun']=='70'
        assert browser.js('window.__bo4BlockedCloudCalls===0')
        assert browser.js("document.querySelector('.bo4-shopping').scrollWidth<=window.innerWidth")
        browser.screenshot('bo4_farah_customer_mobile_verified.png')
        (BO4_ROOT/'evaluation/bo4_farah_customer_mobile_results.json').write_text(json.dumps({
            'test':'actual_mobile_local_pipeline_not_groq','viewport':[390,844],
            'response':response,'sidebar_hidden':True,'horizontal_overflow':False}),encoding='utf8')
        print('Mobile 390px: actual local analysis SKIP, overrun 70 TND, no overflow, sidebar hidden, no Groq call.')
    finally:browser.close()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--cases',nargs='+',choices=['high_similarity','budget_exceeded','empty_wardrobe','affordable_context','outfit_suggestions'])
    parser.add_argument('--mobile-local',action='store_true')
    args=parser.parse_args()
    mobile_local() if args.mobile_local else main(args.cases)
