"""Real local UI acceptance; existing images/models, no Groq or external imports."""
import json
import base64
from .bo4_farah_product_browser import Browser, real_blazers
from ..data.bo4_farah_dataset_validator import BO4_ROOT


def main():
    rows = json.loads((BO4_ROOT/'evaluation/bo4_farah_photo_categories.json').read_text())
    paths = [BO4_ROOT/'bo4_farah_image_uploads'/r['filename'] for r in rows
             if r['sha256'].startswith(('b4665679', '2ce95cd3', '7cb99220'))]
    b, report = Browser(viewport=(1440, 1000)), {}
    def dialog_screenshot(name):
        b.wait("document.querySelector('dialog').getAnimations({subtree:true}).every(a=>a.playState==='finished'||a.playState==='idle')", 10)
        shot = b.call('Page.captureScreenshot', {'format':'png','captureBeyondViewport':False})
        (BO4_ROOT/'evaluation'/name).write_bytes(base64.b64decode(shot['data']))
    try:
        b.file('.shopping-search input[type=file]', real_blazers()[:1])
        b.wait("!document.querySelector('.shopping-search .btn').disabled", 150)
        b.file('.bo4-wardrobe-drawer input[type=file]', paths+real_blazers()[1:])
        b.wait("document.querySelectorAll('.bo4-owned-item').length===4&&!document.querySelector('.bo4-wardrobe-drawer input[type=file]').disabled", 180)
        b.set('[aria-label="Item price"]', '100')
        b.set('[aria-label="Available budget"]', '210')
        b.js("(()=>{const e=document.querySelector('.bo4-agent-toggle-label input');if(e.checked)e.click()})()")
        b.click('.shopping-search .btn')
        b.wait('window.__bo4Responses.length>0', 180)
        report['details'] = b.js("({http:window.__bo4Responses[0].status,badge:document.querySelector('.bo4-comparison-verdict').innerText,tables:document.querySelectorAll('.bo4-purchase-insights table').length,wardrobeCollapsed:!document.querySelector('.bo4-wardrobe-drawer').open,criteria:[...document.querySelectorAll('.bo4-value .bo4-style-label')].map(e=>e.textContent)})")
        assert report['details']['http'] == 200 and report['details']['tables'] == 0
        assert report['details']['wardrobeCollapsed']
        b.js("document.querySelector('.bo4-insight-navigation').scrollIntoView()")
        b.screenshot('bo4_farah_fluid_comparison.png')
        b.click('.bo4-insight-navigation button:nth-child(2)')
        b.click('.bo4-look-card .btn-outline')
        b.wait("!!document.querySelector('dialog[open]')", 10)
        dialog_screenshot('bo4_farah_fluid_outfit_dialog.png')
        report['dialog'] = b.js("({images:document.querySelectorAll('dialog img').length,focusInside:!!document.activeElement.closest('dialog')})")
        assert b.js("document.documentElement.style.overflow==='hidden'")
        b.click('.bo4-look-dialog .btn-primary')
        b.wait("['ranked','evaluated'].includes(document.querySelector('dialog .bo4-look-evaluation')?.dataset.outfitEvaluation)", 180)
        report['trainedEvaluation'] = b.js("document.querySelector('dialog .bo4-look-evaluation').dataset.outfitEvaluation")
        b.click('.bo4-dialog-close')
        b.wait("!document.querySelector('dialog')", 10)
        report['focusRestored'] = b.js("document.activeElement.textContent.includes('Explore this look')")
        assert report['focusRestored']
        assert b.js("document.documentElement.style.overflow!=='hidden'")
        b.click('.bo4-look-card .btn-outline')
        b.wait("!!document.querySelector('dialog[open]')", 10)
        for kind in ('rawKeyDown', 'keyUp'):
            b.call('Input.dispatchKeyEvent', {'type':kind, 'key':'Escape', 'code':'Escape',
                                            'windowsVirtualKeyCode':27, 'nativeVirtualKeyCode':27})
        b.wait("!document.querySelector('dialog')", 10)
        report['escapeClose'] = True
        b.click('.bo4-insight-navigation button:nth-child(3)')
        report['shortlistPhotoHeight'] = b.js("document.querySelector('.bo4-shortlist-photo').getBoundingClientRect().height")
        assert report['shortlistPhotoHeight'] <= 150
        b.file('[aria-label="Second piece photo"]', real_blazers()[1:])
        b.wait("!!document.querySelector('.bo4-shortlist-preview article:nth-child(2) img')", 150)
        b.set('[aria-label="Second piece price"]', '80')
        shot = b.call('Page.captureScreenshot', {'format':'png','captureBeyondViewport':False})
        (BO4_ROOT/'evaluation/bo4_farah_compact_shortlist_desktop.png').write_bytes(base64.b64decode(shot['data']))
        b.click('.bo4-insight-navigation button:nth-child(1)')
        b.click('.bo4-insight-navigation button:nth-child(3)')
        report['comparisonPreserved'] = b.js("document.querySelector('[aria-label=\"Second piece price\"]').value==='80'")
        b.click('.bo4-shortlist-actions .btn')
        b.wait("!!document.querySelector('.bo4-alternative-results')||!!document.querySelector('.bo4-shortlist-actions [role=alert]')",180)
        report['comparisonOutcome'] = b.js("document.querySelector('.bo4-alternative-results>h3')?.textContent||document.querySelector('.bo4-shortlist-actions [role=alert]')?.textContent")
        b.call('Emulation.setDeviceMetricsOverride', {'width':390,'height':844,'deviceScaleFactor':1,'mobile':False})
        report['mobileOverflow'] = b.js('document.documentElement.scrollWidth>innerWidth')
        shot = b.call('Page.captureScreenshot', {'format':'png','captureBeyondViewport':False})
        (BO4_ROOT/'evaluation/bo4_farah_compact_shortlist_mobile.png').write_bytes(base64.b64decode(shot['data']))
        b.click('.bo4-insight-navigation button:nth-child(2)')
        b.click('.bo4-look-card .btn-outline')
        b.wait("!!document.querySelector('dialog[open]')", 10)
        report['mobileDialogFits'] = b.js("document.querySelector('dialog').getBoundingClientRect().width<innerWidth")
        dialog_screenshot('bo4_farah_fluid_mobile_dialog.png')
        report['groqCalls'] = b.js('window.__bo4BlockedCloudCalls')
        assert report['comparisonPreserved'] and not report['mobileOverflow'] and report['mobileDialogFits']
        report['passed'] = True
        print(json.dumps(report), flush=True)
    finally:
        (BO4_ROOT/'evaluation/bo4_farah_fluid_ui_acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        b.close()


if __name__ == '__main__':
    main()
