"""Public-link security and extraction tests. Network transport is simulated."""
import io
import socket
import time
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from ai.agents.bo4_farah_smart_shopping import bo4_farah_link_import as links
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api import create_app


@pytest.mark.parametrize('url', ['http://example.com/a', 'https://user:password@example.com/',
    'https://example.com:8443/a', 'file:///a', 'https://example.com/\r\nX:a'])
def test_reject_url(url):
    with pytest.raises(links.LinkImportError):
        links.public_target(url)


@pytest.mark.parametrize('ip',['127.0.0.1','10.1.1.1','169.254.169.254','::1','::ffff:127.0.0.1','2002:7f00:1::'])
def test_reject_private_dns(monkeypatch,ip):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *a,**k:[(2,1,6,'',(ip,443))])
    with pytest.raises(links.LinkImportError):
        links.public_target('https://example.com/a')


def test_all_dns_answers_checked(monkeypatch):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *a,**k:[(2,1,6,'',(ip,443)) for ip in ['8.8.8.8','127.0.0.1']])
    with pytest.raises(links.LinkImportError):
        links.public_target('https://example.com')


def test_jsonld_and_relative_image():
    result=links.product_metadata('<script type="application/ld+json">{"@graph":[{"@type":"Product","name":"A jacket","image":["/j.jpg"],"offers":{"price":"110.000","priceCurrency":"TND"}}]}</script>','https://example.com/p')
    assert result['image']=='https://example.com/j.jpg'
    assert result['price']=='110.000' and result['currency']=='TND'


@pytest.mark.parametrize('title,category', [('Cashmere Sweater','tops'),('Tailored Trousers','bottoms'),('Sweater and Trousers Set',None),('Summer Collection',None)])
def test_explicit_title_category(title,category):
    assert links.declared_category(title)==category


def test_explicit_attributes_not_guesses():
    assert links.declared_attributes({'title':'Cashmere Sweater in Ivory'})=={'color':'ivoire'}
    assert links.declared_attributes({'name':'Oversized shirt','color':'Blue','pattern':'Striped'})=={'color':'bleu','pattern':'ray\u00e9','silhouette':'ample'}
    assert links.declared_attributes({'title':'Black and white sweater'})=={}
    assert links.declared_attributes({'title':'Cashmere sweater'})=={}


@pytest.mark.parametrize('html', ['<meta property="og:image" content="/logo.jpg">',
    '<script type="application/ld+json">[{"@type":"Product"},{"@type":"Product"}]</script>'])
def test_not_a_single_product(html):
    with pytest.raises(links.LinkImportError):
        links.product_metadata(html,'https://example.com')


def test_redirect_is_revalidated(monkeypatch):
    monkeypatch.setattr(socket,'getaddrinfo',lambda host,*a,**k:[(2,1,6,'',('127.0.0.1' if host=='localhost' else '8.8.8.8',443))])
    class Connection:
        def __init__(self,*a): pass
        def request(self,*a,**k):pass
        def getresponse(self):return self
        status=302
        def getheader(self,key):return 'https://localhost/private'
        def close(self):pass
    monkeypatch.setattr(links,'PublicHTTPS',Connection)
    with pytest.raises(links.LinkImportError,match='link_address_not_allowed'):
        links.fetch_public('https://example.com',1024,time.monotonic()+5)


def test_api_import_uses_real_image_decoder(monkeypatch):
    raw=io.BytesIO();Image.new('RGB',(10,10),'black').save(raw,format='PNG')
    monkeypatch.setattr(links,'fetch_public',lambda url,*a:(raw.getvalue(),'image/png',url))
    class Store:
        def save(self,blob,mime,**kwargs):
            with Image.open(io.BytesIO(blob)) as image:assert image.size==(10,10)
            return {'image_id':'test','image_url':'/bo4/images/test','media_type':mime}
    with TestClient(create_app(store=Store())) as client:
        result=client.post('/bo4/product-link',json={'url':'https://example.com/image.png'})
        assert result.status_code==200
        assert result.json()['metadata_source']=='direct_image'
        assert result.json()['price'] is None and not result.json()['retailer_verified']
        assert client.post('/bo4/product-link',json={'url':'x','owner_id':'other'}).status_code==422
