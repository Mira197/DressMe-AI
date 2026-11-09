"""Explicitly authorized real Groq browser smoke test. Never run in pytest."""
import json
import time
import urllib.request
from .bo4_farah_product_browser import Browser, real_blazers
from ..data.bo4_farah_dataset_validator import BO4_ROOT


def main(price='110', budget='180', tag='bo4_farah_groq_browser'):
    for _ in range(90):
        try:
            with urllib.request.urlopen('http://127.0.0.1:8764/bo4/readiness', timeout=2) as response:
                readiness = json.load(response)
            if readiness['groq']['server_enabled']: break
        except OSError: pass
        time.sleep(.5)
    else: raise RuntimeError('Groq authorization unavailable in running API')
    browser = Browser(allow_groq=True, viewport=(1440,1000))
    try:
        images = real_blazers()
        browser.file('.shopping-search input[type=file]', images[:1])
        browser.wait("!!document.querySelector('.product-photo img') && !document.querySelector('.shopping-search .btn').disabled", seconds=180)
        browser.set('[aria-label="Prix du produit"]', price)
        browser.set('[aria-label="Budget disponible"]', budget)
        browser.js("document.querySelector('.bo4-wardrobe-drawer').open=true")
        browser.file('.bo4-wardrobe-drawer input[type=file]', images[1:])
        browser.wait("document.querySelectorAll('.bo4-owned-item').length===1 && !document.querySelector('.bo4-wardrobe-drawer input[type=file]').disabled", seconds=180)
        browser.js("(()=>{const e=document.querySelector('.bo4-agent-toggle-label input');if(!e.checked)e.click()})()")
        browser.click('.shopping-search .btn')
        browser.wait('window.__bo4Responses.length===1', seconds=480)
        response = browser.js('window.__bo4Responses[0]')
        data = response['data']
        evidence = {'http_status': response['status'], 'readiness': readiness,
            'request_provider': browser.requests[-1].get('provider') if browser.requests else None,
            'request_consent': browser.requests[-1].get('cloud_consent') if browser.requests else None,
            'agent_execution': data.get('agent_execution'), 'decision_source': data.get('decision_source'),
            'provider_warning': data.get('provider_warning'), 'stop_reason': data.get('stop_reason'),
            'tool_calls': data.get('tool_calls'), 'shopping_verdict': data.get('shopping_verdict'),
            'llm_verdict': data.get('llm_verdict'), 'budget': data.get('budget'),
            'redundancy': data.get('redundancy'), 'console_errors': browser.console_errors}
        (BO4_ROOT/'evaluation'/(tag+'_results.json')).write_text(json.dumps(evidence, indent=2), encoding='utf-8')
        browser.screenshot(tag+'.png')
        print(json.dumps(evidence, ensure_ascii=True))
        assert response['status'] == 200
        assert data.get('decision_source') == 'llm_agent', 'Inspect recorded provider warning; no silent success'
        assert data['agent_execution']['groq']['successful_calls'] > 0
        assert data['tool_calls'] and any(t['name']=='bo4_farah_budget' for t in data['tool_calls'])
        assert data['provider_warning'] is None
    finally:
        browser.close()


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--price',default='110');parser.add_argument('--budget',default='180')
    parser.add_argument('--tag',default='bo4_farah_groq_browser')
    args=parser.parse_args()
    if not args.tag.startswith('bo4_farah_') or not args.tag.replace('_','').isalnum():
        parser.error('BO4 filename prefix required')
    main(args.price,args.budget,args.tag)
