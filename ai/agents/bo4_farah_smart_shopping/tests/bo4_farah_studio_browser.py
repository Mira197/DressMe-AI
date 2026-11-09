"""Explicit local Studio smoke test using existing uploads; no cloud inference."""
from .bo4_farah_product_browser import Browser, real_blazers


def main():
    browser = Browser()
    try:
        browser.text_click('.sample-switch button', 'Studio')
        images = real_blazers()
        browser.file('.bo4-studio-section:first-of-type input[type=file]', images[:1])
        browser.wait("document.querySelectorAll('.bo4-studio-selection-grid article').length===1", seconds=120)
        browser.file('.bo4-studio-section:nth-of-type(2) input[type=file]', images[1:])
        browser.wait("document.querySelectorAll('.bo4-studio-candidate-selection article').length===1", seconds=120)
        assert browser.js("Array.from(document.querySelectorAll('.bo4-studio-selection-grid img')).every(i=>i.naturalWidth>0)")
        browser.text_click('.sample-switch button', 'Conseiller')
        browser.text_click('.sample-switch button', 'Studio')
        assert browser.js("document.querySelectorAll('.bo4-studio-selection-grid article').length===2")
        browser.screenshot('bo4_farah_studio_selection_desktop.png')
        browser.call('Emulation.setDeviceMetricsOverride', {'width':390, 'height':844, 'deviceScaleFactor':1, 'mobile':False})
        assert browser.js("document.documentElement.scrollWidth<=window.innerWidth")
        assert browser.js("Array.from(document.querySelectorAll('.bo4-studio-grid')).every(e=>e.scrollWidth<=e.clientWidth+1)")
        browser.screenshot('bo4_farah_studio_selection_mobile.png')
        browser.click('.bo4-studio-candidate-selection button')
        browser.wait("!document.querySelector('.bo4-studio-candidate-selection')")
        assert browser.js('window.__bo4BlockedCloudCalls===0')
        print('PASS: real uploads, decoded previews, mode-switch retention, removal, mobile overflow, screenshots; no Groq.')
    finally:
        browser.close()


if __name__ == '__main__':
    main()
