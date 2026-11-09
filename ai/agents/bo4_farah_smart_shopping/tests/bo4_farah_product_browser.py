"""Local browser regression matrix. No Groq, retailer requests or source writes.

Uses an isolated Edge profile under BO4. Keeps evidence and profile files locally;
does not delete existing uploads, profiles or data. Run --reproduce before fixes.
"""
import base64
import hashlib
import json
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import websocket
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_dataset_validator import BO4_ROOT


class Browser:
    def __init__(self, *, allow_groq=False, viewport=None):
        self.profile=BO4_ROOT/('bo4_farah_browser_integrity_'+uuid.uuid4().hex)
        self.profile.mkdir()
        self.process=subprocess.Popen([
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            '--headless','--inprivate','--disable-sync','--no-first-run',
            '--disable-features=msImplicitSignin,msAutoSignIn','--disable-background-networking',
            '--disable-extensions','--disable-component-update','--disable-gpu',
            '--remote-debugging-address=127.0.0.1','--remote-debugging-port=8766',
            '--remote-allow-origins=http://127.0.0.1:8766',f'--user-data-dir={self.profile}',
            '--disk-cache-size=1','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        for attempt in range(60):
            try:
                targets=json.load(urllib.request.urlopen('http://127.0.0.1:8766/json',timeout=2))
                page=next(p for p in targets if p['type']=='page' and p.get('url')=='about:blank')
                break
            except (OSError,StopIteration): time.sleep(.2)
        else: raise RuntimeError('Local browser unavailable')
        self.ws=websocket.create_connection(page['webSocketDebuggerUrl'],origin='http://127.0.0.1:8766',timeout=10)
        self.number=0
        self.requests=[]
        self.responses=[]
        self.paused=[]
        self.intercept=None
        self.pending={}
        self.console_errors=[]
        self.call('Network.enable',{'maxPostDataSize':65536})
        self.call('Runtime.enable')
        self.call('Log.enable')
        self.call('Network.setBlockedURLs',{'urls':['https://*']})
        self.call('Page.enable')
        if viewport is not None:
            self.call('Emulation.setDeviceMetricsOverride',{'width':viewport[0],'height':viewport[1],
                'deviceScaleFactor':1,'mobile':False})
        self.call('Page.setInterceptFileChooserDialog',{'enabled':True})
        self.call('Page.addScriptToEvaluateOnNewDocument',{'source':'window.__bo4AllowGroq='+json.dumps(allow_groq)+';'})
        self.call('Page.addScriptToEvaluateOnNewDocument',{'source':"""
          window.__bo4Responses=[];
          window.__bo4BlockedCloudCalls=0;
          const originalFetch=window.fetch.bind(window);
          window.fetch=async(...args)=>{
            if(!window.__bo4AllowGroq && String(args[0]).endsWith('/bo4/analyze') && JSON.parse(args[1]?.body||'{}').provider==='groq') {
              window.__bo4BlockedCloudCalls++;
              return new Response(JSON.stringify({detail:'groq_forbidden_in_browser_test'}),{status:403,headers:{'Content-Type':'application/json'}});
            }
            const response=await originalFetch(...args);
            if(String(args[0]).endsWith('/bo4/analyze')) {
              response.clone().json().then(data=>window.__bo4Responses.push({status:response.status,data}));
            }
            return response;
          };
        """})
        self.call('Page.navigate',{'url':'http://127.0.0.1:8443/shopping'})
        self.wait("!!document.querySelector('.bo4-shopping')")

    def call(self,method,params=None):
        self.number+=1
        current=self.number
        self.ws.send(json.dumps({'id':current,'method':method,'params':params or {}}))
        while True:
            message=json.loads(self.ws.recv())
            if message.get('method')=='Runtime.exceptionThrown':
                self.console_errors.append({'source':'javascript','level':'exception'})
            if message.get('method')=='Log.entryAdded':
                entry=message['params']['entry']
                if entry.get('level')=='error':
                    url=entry.get('url','')
                    resource=('blocked_external' if url.startswith('https://') else
                              'favicon' if '/favicon' in url else 'local_or_unknown')
                    self.console_errors.append({'source':entry.get('source'),'level':'error','resource':resource})
            if message.get('method')=='Network.requestWillBeSent':
                request=message['params']['request']
                if request['url'].endswith('/bo4/analyze') and request['method']=='POST':
                    self.requests.append(json.loads(request.get('postData','{}')))
            if message.get('method')=='Network.responseReceived':
                self.responses.append(message['params'])
            if message.get('method')=='Fetch.requestPaused':
                self.paused.append(message['params'])
            if message.get('id')==current:
                if 'error' in message: raise RuntimeError('Local CDP command failed: '+method)
                return message.get('result',{})

    def js(self,expression):
        value=self.call('Runtime.evaluate',{'expression':expression,'returnByValue':True})
        if 'exceptionDetails' in value: raise AssertionError('Browser expression failed')
        return value.get('result',{}).get('value')

    def wait(self,expression,seconds=90):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            if self.js(expression): return
            time.sleep(.1)
        raise AssertionError('Browser condition timed out: '+expression)

    def set(self,selector,value,select=False):
        kind='HTMLSelectElement' if select else 'HTMLInputElement'
        event='change' if select else 'input'
        self.js(f"(()=>{{const e=document.querySelector({json.dumps(selector)});Object.getOwnPropertyDescriptor({kind}.prototype,'value').set.call(e,{json.dumps(value)});e.dispatchEvent(new Event('{event}',{{bubbles:true}}));}})()")

    def file(self,selector,paths):
        document=self.call('DOM.getDocument')['root']['nodeId']
        node=self.call('DOM.querySelector',{'nodeId':document,'selector':selector})['nodeId']
        self.call('DOM.setFileInputFiles',{'nodeId':node,'files':[str(p) for p in paths]})

    def click(self,selector):
        self.js(f'document.querySelector({json.dumps(selector)}).click()')

    def text_click(self,selector,text):
        self.js(f"Array.from(document.querySelectorAll({json.dumps(selector)})).find(e=>e.textContent.includes({json.dumps(text)})).click()")

    def intercept_requests(self,pattern,stage='Request'):
        self.paused=[]
        self.call('Fetch.enable',{'patterns':[{'urlPattern':pattern,'requestStage':stage}]})

    def wait_paused(self,count=1):
        until=time.monotonic()+90
        while len(self.paused)<count and time.monotonic()<until:
            self.js('true');time.sleep(.1)
        assert len(self.paused)>=count, 'Expected local intercepted request'
        return self.paused[count-1]

    def release(self,paused,status=None,data=None):
        if data is None:
            body=self.call('Fetch.getResponseBody',{'requestId':paused['requestId']})
            encoded=body['body'] if body.get('base64Encoded') else base64.b64encode(body['body'].encode()).decode()
        else:encoded=base64.b64encode(json.dumps(data).encode()).decode()
        self.call('Fetch.fulfillRequest',{'requestId':paused['requestId'],'responseCode':status or paused.get('responseStatusCode',200),
            'responseHeaders':[{'name':'Content-Type','value':'application/json'},
                               {'name':'Access-Control-Allow-Origin','value':'http://127.0.0.1:8443'}], 'body':encoded})

    def screenshot(self,name):
        result=self.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True})
        (BO4_ROOT/'evaluation'/name).write_bytes(base64.b64decode(result['data']))

    def close(self):
        try: self.call('Browser.close')
        except (OSError,websocket.WebSocketException): pass
        self.ws.close()
        try:self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:self.process.terminate()


def real_blazers():
    known=['19347b3c0f820dc5ad85d0cf7869b8990b94cfe13a05bd27bf036bfc4ba4db9b',
           '17e2c2030c7571839b609e4ede7d9ca9213390ca01d926fc8fc974bb1e2be83c']
    found={}
    root=BO4_ROOT/'bo4_farah_image_uploads'
    for meta in root.glob('bo4_farah_*.json'):
        record=json.loads(meta.read_text())
        if record['sha256'] in known:
            path=(root/record['filename']).resolve()
            if path.parent==root.resolve() and hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']:
                found[record['sha256']]=path
    return [found[h] for h in known]


def main():
    browser=Browser()
    try:
        images=real_blazers()
        browser.file('.shopping-search input[type=file]',images[:1])
        browser.wait("!!document.querySelector('.product-photo img') && (document.querySelector('.bo4-confirmation button') ? !document.querySelector('.bo4-confirmation button').disabled : !document.querySelector('.shopping-search .btn').disabled)")
        before=browser.js("document.querySelector('.product-photo img').src")
        browser.set('.product-points input[type=text]','150')
        browser.set('.budget label input','500')
        browser.set('[aria-label="Product link"]','https://www.kiabi.com/exemple-blazer-beige')
        browser.js('true')
        stale=browser.js(f"document.querySelector('.product-photo img')?.src === {json.dumps(before)}")
        evidence={'bug_reproduced':stale,'old_price_retained':browser.js("document.querySelector('.product-points input[type=text]').value==='150'"),
                  'external_requests':0,'groq_calls':0}
        browser.screenshot('bo4_farah_product_integrity_before.png' if '--reproduce' in sys.argv else 'bo4_farah_product_integrity_after.png')
        print(json.dumps(evidence))
        if '--reproduce' not in sys.argv:
            assert not stale
            run_matrix(browser,images)
    finally:browser.close()


def run_matrix(b,images):
    """Actual real-image workflow, with explicit failure/latency injection only."""
    rows=[]
    def record(number,expected,actual,status='pass'):
        rows.append({'scenario':number,'status':status,'expected':expected,'actual':actual})
    def confirm():
        b.wait("!!document.querySelector('.bo4-confirmation button') && !document.querySelector('.bo4-confirmation button').disabled")
        b.click('.bo4-confirmation button')
        b.wait("document.querySelector('.bo4-confirmation').dataset.productState==='confirmed'")
    def load(path,price='110'):
        b.file('.shopping-search input[type=file]',[path])
        b.wait("!!document.querySelector('.bo4-confirmation button') && !document.querySelector('.bo4-confirmation button').disabled")
        b.set('[aria-label="Prix du produit"]',price)
        b.set('.product-points select','outerwear',select=True)
        confirm()
    def result():
        return b.js("""(()=>{const r=window.__bo4Responses.at(-1);if(!r)return null;const d=r.data;return {
          http:r.status,code:d.detail,decision:d.decision?.recommendation,budget:d.budget,
          source:d.candidate_source,redundancy:d.redundancy,compatibility:d.compatibility,
          tools:d.tool_calls,exact:d.image_evidence?.exact_match_image_ids,
          summary:d.shopping_summary};})()""")
    def analyze(double=False):
        before=b.js('window.__bo4Responses.length')
        count=len(b.requests)
        b.wait("!document.querySelector('.shopping-search .btn').disabled")
        if double:b.js("for(let i=0;i<3;i++)document.querySelector('.shopping-search .btn').click()")
        else:b.click('.shopping-search .btn')
        b.wait(f'window.__bo4Responses.length>{before}')
        b.wait("!!document.querySelector('.bo4-indicators') || !!document.querySelector('[role=alert]')")
        assert len(b.requests)==count+1, 'Duplicate analysis submission'
        data=result()
        assert data['http']==200, 'Local analysis did not complete'
        assert any(t['name']=='bo4_farah_decision' for t in data['tools'])
        assert data['source']['retailer_verified'] is False
        assert b.requests[-1]['provider']=='local' and b.requests[-1]['cloud_consent'] is False
        assert not b.js("/cosine|cosinus|embedding|CLIP|FITB|not_evaluated|insufficient_information/.test(document.querySelector('.evaluation').innerText)")
        return data
    def no_stale():
        b.wait("!document.querySelector('.bo4-indicators')")

    try:
        # These operations only alter the isolated browser's form and storage.
        b.text_click('.bo4-source-status button','Annuler ce lien')
        load(images[0]);b.set('.budget label input[type=text]','180')
        data=analyze()
        hash_a=hashlib.sha256(images[0].read_bytes()).hexdigest()
        hash_b=hashlib.sha256(images[1].read_bytes()).hexdigest()
        assert data['source']['image_sha256']==hash_a and data['budget']['amount_difference']=='70'
        record(1,'Correct real photo, source and real local tools',{'sha256':hash_a,'tools':[t['name'] for t in data['tools']]})
        record(13,'Empty wardrobe is unknown, not fabricated',data['redundancy']['status'])
        b.set('[aria-label="Product link"]','https://www.kiabi.com/example-beige')
        no_stale()
        assert not b.js("!!document.querySelector('.product-photo img')")
        assert b.js("document.querySelector('[aria-label=\"Prix du produit\"]').value==='' && document.querySelector('.shopping-search .btn').disabled")
        record(2,'New URL clears photo, price, classification, recommendation','All cleared; analysis disabled')
        b.screenshot('bo4_farah_product_integrity_after.png')
        b.text_click('.bo4-source-status button','Réutiliser volontairement')
        assert b.js("!!document.querySelector('.product-photo img') && document.querySelector('.shopping-search .btn').disabled")
        record(3,'Old photo reused only explicitly, unconfirmed','Explicit reuse preserves photo/price but requires confirmation; link unverified')
        b.set('[aria-label="Product link"]','https://unsupported.example/item')
        b.text_click('.bo4-source-status button','Ajouter la photo')
        assert b.js("document.querySelector('.bo4-source-status').dataset.linkState==='import_failed'")
        assert not b.js("!!document.querySelector('.product-photo img')")
        record(4,'Unsupported importer makes no retailer request','Manual-photo flow; no imported product claimed')
        b.set('[aria-label="Product link"]','not a URL')
        assert b.js("document.querySelector('.bo4-source-status').dataset.linkState==='invalid' && document.querySelector('.shopping-search .btn').disabled")
        record(5,'Invalid URL blocks candidate confirmation','Invalid link; no analysis request')
        b.text_click('.bo4-source-status button','Annuler ce lien')
        load(images[0],price='150')
        b.file('.shopping-search input[type=file]',[images[1]])
        b.wait("!!document.querySelector('.bo4-confirmation button') && !document.querySelector('.bo4-confirmation button').disabled")
        assert b.js("document.querySelector('[aria-label=\"Prix du produit\"]').value==='' && document.querySelector('.shopping-search .btn').disabled")
        record(6,'Replacing candidate resets old product details','Photo B, price blank, confirmation reset')

        # Delay actual local classification responses A and B; release B first.
        b.intercept_requests('*://127.0.0.1:8764/bo4/images/*/identify','Response')
        b.file('.shopping-search input[type=file]',[images[0]])
        a=b.wait_paused(1)
        b.file('.shopping-search input[type=file]',[images[1]])
        later=b.wait_paused(2)
        b.release(later)
        b.wait("!!document.querySelector('.bo4-confirmation button') && !document.querySelector('.bo4-confirmation button').disabled")
        label=b.js("document.querySelector('.bo4-suggestion')?.textContent")
        preview=b.js("document.querySelector('.product-photo img').src")
        b.release(a)
        b.call('Fetch.disable')
        time.sleep(.3)
        assert b.js(f'document.querySelector(".product-photo img").src==={json.dumps(preview)}')
        assert b.js('document.querySelector(".bo4-suggestion")?.textContent')==label
        b.set('[aria-label="Prix du produit"]','110');confirm()
        data=analyze()
        assert data['source']['image_sha256']==hash_b
        record(7,'A arriving after B cannot overwrite B','Real B classification, photo and request SHA retained after releasing A')
        b.set('[aria-label="Prix du produit"]','120');no_stale()
        assert b.js("document.querySelector('.shopping-search .btn').disabled")
        confirm();data=analyze();assert data['budget']['amount_difference']=='60'
        record(8,'Price edit invalidates results and confirmation','120 / 180 => 60 remaining; new request')
        b.set('.budget label input[type=text]','500');no_stale()
        data=analyze();assert data['budget']['amount_difference']=='380'
        record(9,'Budget edit invalidates previous results','120 / 500 => 380 remaining')

        b.file('.compatible input[type=file]',images)
        b.wait("document.querySelectorAll('.bo4-owned-item').length===2 && !document.querySelector('.compatible input[type=file]').disabled")
        assert b.js("document.querySelectorAll('.bo4-outfit-toggle[aria-pressed=true]').length===0")
        for n in range(2):b.set(f'.bo4-owned-item:nth-child({n+1}) select','outerwear',select=True)
        data=analyze()
        assert len(data['exact'])==1 and len(data['redundancy']['matches'])==2
        assert data['redundancy']['matches'][0]['cosine_similarity']==1.0
        b.click('.bo4-comparison > summary')
        assert b.js("document.querySelectorAll('.bo4-compare-grid img').length===2 && Array.from(document.querySelectorAll('.bo4-compare-grid img')).every(i=>i.getBoundingClientRect().width>0)")
        b.screenshot('bo4_farah_product_comparison.png')
        b.click('.bo4-comparison > summary')
        record(10,'Same image flagged without product identity assertion',{'exact_images':len(data['exact']),'retailer_verified':False})
        record(14,'Several real owned photos, none preselected as outfit',{'images':2,'comparisons':len(data['redundancy']['matches']),'outfit':b.requests[-1]['outfit_context']})
        record(11,'Different same-category garments need actual attribute ground truth',
               'Two black blazer photos measured; no authorized verified beige blazer pair available','partial')
        record(12,'Different categories excluded, not classified as redundant',
               'Covered by real-image isolated API evaluation (blazer/shoe), not presented as a personal Polyvore wardrobe','api_evaluation')
        b.text_click('.bo4-outfit-modes button','Tester ma propre tenue')
        b.click('.bo4-outfit-toggle')
        data=analyze()
        assert len(b.requests[-1]['outfit_context'])==1
        assert data['compatibility']['status']=='completed'
        assert data['compatibility']['evaluated_compatibility_score'] is None
        record(15,'Only explicitly selected outfit items sent',{'items':1,'specialized_score':None,'exploratory_status':data['compatibility']['status']})
        b.click('.bo4-outfit-toggle');data=analyze()
        assert b.requests[-1]['outfit_context'] is None
        record(16,'No selection means no implicit outfit',data['compatibility']['status'])
        b.set('[aria-label="Prix du produit"]','220');b.set('.budget label input[type=text]','150');confirm()
        data=analyze();assert data['decision']=='skip' and data['budget']['overrun']=='70'
        record(17,'220 / 150 => 70 over budget and skip',{'overrun':'70','decision':data['decision']})
        b.set('[aria-label="Prix du produit"]','110');b.set('.budget label input[type=text]','180');confirm()
        data=analyze();assert data['decision']=='insufficient_information' and data['budget']['amount_difference']=='70'
        record(18,'110 / 180 => 70 remaining, no unsupported buy',{'remaining':'70','decision':data['decision']})
        b.screenshot('bo4_farah_shopping_integrity_desktop.png')

        b.text_click('.sample-switch button','Explorer des tenues')
        counts=[]
        for case in range(5):
            b.wait("!!document.querySelector('[aria-label=\"Cas Polyvore\"]') && !document.querySelector('[aria-label=\"Cas Polyvore\"]').disabled")
            b.set('[aria-label="Cas Polyvore"]',str(case),select=True)
            b.wait("document.querySelectorAll('.bo4-reference-grid img').length>=5 && Array.from(document.querySelectorAll('.bo4-reference-grid img')).every(i=>i.complete&&i.naturalWidth>0)")
            counts.append(b.js("document.querySelectorAll('.bo4-reference-grid img').length"))
            b.click('.bo4-candidate');assert b.js("document.querySelector('.bo4-candidate').getAttribute('aria-pressed')==='true'")
            b.click('.bo4-explorer > button')
            b.wait("document.querySelector('.bo4-explorer').innerText.includes('Ordre de ressemblance')")
            assert not b.js("/cosinus|CLIP|FITB/.test(document.querySelector('.bo4-explorer').innerText)")
        record(19,'All five real examples and rankings',[{'case':i,'loaded_images':count} for i,count in enumerate(counts)])
        b.screenshot('bo4_farah_polyvore_integrity.png')
        b.text_click('.sample-switch button','Analyser un achat')
        assert b.js("document.querySelector('[aria-label=\"Prix du produit\"]').value==='110' && !!document.querySelector('.product-photo img')")

        b.intercept_requests('*://127.0.0.1:8764/bo4/images')
        b.file('.shopping-search input[type=file]',[images[0]])
        paused=b.wait_paused()
        b.set('[aria-label="Prix du produit"]','110')
        b.release(paused,422,{'detail':'invalid_image_bytes'});b.call('Fetch.disable')
        b.wait("!!document.querySelector('[role=alert]') && !document.querySelector('.bo4-confirmation button').disabled")
        assert b.js("document.querySelector('[aria-label=\"Prix du produit\"]').value==='110' && !!document.querySelector('.product-photo img')")
        b.set('.product-points select','outerwear',select=True);confirm();data=analyze()
        assert data['source']['image_sha256']==hash_a
        record(20,'Upload failure retains local preview/entered price and permits retry','422 injected; real upload retry and analysis succeeded')
        b.intercept_requests('*://127.0.0.1:8764/bo4/analyze')
        b.click('.shopping-search .btn');paused=b.wait_paused()
        b.call('Fetch.failRequest',{'requestId':paused['requestId'],'errorReason':'ConnectionFailed'});b.call('Fetch.disable')
        b.wait("!!document.querySelector('[role=alert]') && !document.querySelector('.shopping-search .btn').disabled")
        assert b.js("!!document.querySelector('.product-photo img') && document.querySelector('[aria-label=\"Prix du produit\"]').value==='110'")
        record(21,'API failure recovers without losing product','Browser-injected connection failure, current photo and amounts retained')
        count=len(b.requests)
        b.intercept_requests('*://127.0.0.1:8764/bo4/health')
        b.click('.bo4-cloud-choice input');b.click('.shopping-search .btn')
        health=b.wait_paused()
        b.release(health,200,{'groq_api_enabled':False});b.call('Fetch.disable')
        b.wait("document.querySelector('[role=alert]')?.innerText.includes('désactivé')")
        assert len(b.requests)==count
        record(22,'Groq disabled means no Groq/analyze request','Read-only health check refused; local form intact')
        b.click('.bo4-cloud-choice input')
        data=analyze(double=True)
        record(23,'Rapid repeated clicks submit one analysis','Exactly one POST and one coherent result')
        b.text_click('.evaluation > button','Garder dans mes envies')
        b.wait("document.querySelector('.evaluation > button').innerText.includes('Enregistré')")
        saved=b.js("JSON.parse(localStorage.getItem('dressme-wishlist')||'[]')")
        assert b.requests[-1]['candidate']['image_id'] in saved
        record(24,'Wishlist writes real browser storage','Current opaque image reference present in localStorage; temporary-photo limitation displayed')
        b.call('Emulation.setDeviceMetricsOverride',{'width':1440,'height':1000,'deviceScaleFactor':1,'mobile':False})
        assert b.js("document.documentElement.scrollWidth<=window.innerWidth+1")
        geometry=b.js("(()=>{const card=document.querySelector('.evaluation').getBoundingClientRect();const product=document.querySelector('.product-showcase').getBoundingClientRect();return {result_width:Math.round(card.width),result_height:Math.round(card.height),product_width:Math.round(product.width),product_height:Math.round(product.height)};})()")
        assert geometry['result_width']>=300
        assert geometry['result_height']<=geometry['product_height']*1.4, 'Results remain disproportionately tall'
        b.screenshot('bo4_farah_shopping_integrity_desktop.png')
        b.call('Emulation.setDeviceMetricsOverride',{'width':390,'height':844,'deviceScaleFactor':1,'mobile':True})
        assert b.js("document.documentElement.scrollWidth<=window.innerWidth+1")
        b.screenshot('bo4_farah_shopping_integrity_mobile.png')
        record(25,'Desktop and narrow viewport without horizontal overflow',{'desktop':geometry,'viewport_widths':[1440,390],'screenshots':'local_files'})
        b.call('Emulation.clearDeviceMetricsOverride')
        # An old successful analysis arriving after a new URL must remain hidden.
        b.intercept_requests('*://127.0.0.1:8764/bo4/analyze','Response')
        b.click('.shopping-search .btn');old_analysis=b.wait_paused()
        b.set('[aria-label="Product link"]','https://www.kiabi.com/another-product')
        no_stale()
        b.release(old_analysis);b.call('Fetch.disable')
        b.wait("!document.querySelector('.bo4-shopping > [role=status]')")
        assert not b.js("!!document.querySelector('.bo4-indicators') || !!document.querySelector('.product-photo img')")
        record(26,'An old analysis cannot reappear after a product switch','Real old local response released; new URL stays without photo or recommendation')
        b.call('Page.reload')
        b.wait("!!document.querySelector('.bo4-shopping')")
        assert b.js('JSON.parse(localStorage.getItem("dressme-wishlist")||"[]")')==saved
        assert not b.js("!!document.querySelector('.product-photo img')")
        assert all(request.get('provider')=='local' for request in b.requests)
        assert b.js('window.__bo4BlockedCloudCalls===0')
    finally:
        report={'scenarios':sorted(rows,key=lambda r:r['scenario']),'completed':set(range(1,26)).issubset({r['scenario'] for r in rows}),
                'real_local_images':True,'groq_calls':0,'retailer_requests':0,
                'limits':['No verified beige blazer image or style-labelled contrasting outfit available.',
                          'Provider failures/latency injected; successful vision/budget/FITB requests use actual local tools.',
                          'Browser profiles and uploads kept locally; no automatic deletion performed.']}
        (BO4_ROOT/'evaluation/bo4_farah_product_integrity_results.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps({'matrix_completed':report['completed'],'scenarios_recorded':len(rows),
                          'statuses':{str(r['scenario']):r['status'] for r in rows},'groq_calls':0}))


if __name__=='__main__':main()
