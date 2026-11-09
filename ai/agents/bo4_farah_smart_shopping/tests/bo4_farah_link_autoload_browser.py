"""Explicit browser QA: real public photo imports; no Groq or invented outputs."""
from .bo4_farah_product_browser import Browser


def main():
    b=Browser(viewport=(1440,1000))
    try:
        b.js("""window.__linkCalls=[];const linkFetch=window.fetch.bind(window);
        window.fetch=async(...args)=>{if(String(args[0]).endsWith('/bo4/product-link')){
          const url=JSON.parse(args[1].body).url;window.__linkCalls.push(url);
          const result=await linkFetch(...args);
          if(url.endsWith('w=301'))await new Promise(resolve=>setTimeout(resolve,6000));
          return result;
        }return linkFetch(...args)};""")
        first='https://images.unsplash.com/photo-1594633312681-425c7b97ccd1?w=300'
        b.set('[aria-label="Product link"]',first)
        b.wait("!!document.querySelector('.product-photo img')",60)
        b.wait("!document.querySelector('.bo4-source-status').innerText.includes('Finding')",240)
        assert b.js("window.__linkCalls.length") == 1
        assert not b.js("document.querySelector('.bo4-import-link')!==null")
        assert 'Import a product' not in b.js("document.querySelector('.bo4-shopping').innerText")
        b.screenshot('bo4_farah_link_auto_import.png')
        # Delayed response A must not replace a newer pasted link B.
        b.set('[aria-label="Product link"]',first.replace('w=300','w=301'))
        assert b.js("!document.querySelector('.product-photo img')")
        b.wait("window.__linkCalls.length===2",10)
        b.set('[aria-label="Product link"]','https://www.zara.com/')
        b.wait("!!document.querySelector('[role=alert]')",60)
        b.wait("window.__linkCalls.length===3",10)
        # Wait past the simulated delivery delay, with actual public HTTP response.
        b.js("window.__lateDone=false;setTimeout(()=>window.__lateDone=true,7000)")
        b.wait("window.__lateDone",12)
        assert b.js("!document.querySelector('.product-photo img')")
        assert b.js("document.querySelector('[aria-label=\"Product link\"]').value==='https://www.zara.com/'")
        assert b.js("window.__linkCalls.length===3")
        assert b.js("window.__bo4BlockedCloudCalls===0")
        print('PASS: automatic real-image import without click; one request; replacement clears photo; late response ignored; blocked shop error; no Groq.')
    finally:
        b.close()


if __name__=='__main__':
    main()
