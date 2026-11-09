"""Explicit, bounded public HTTPS imports. No cookies, browser execution or proxies.

DNS is checked and the connection pinned to a public address on EVERY redirect.
TLS still validates the original hostname. Imported metadata is source-observed,
not proof of authenticity, availability or a verified retailer price.
"""
import http.client
import ipaddress
import json
import socket
import ssl
import time
import re
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from pydantic import BaseModel, Field, ConfigDict


class LinkInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    url: str = Field(min_length=1, max_length=4096)


class LinkImportError(ValueError):
    pass


def declared_garment_type(title):
    """Only unambiguous explicit garment nouns; no filename or photo guess."""
    terms = {
        'sweater': r'\b(sweater|pull|pullover)\b',
        'cardigan': r'\bcardigan\b', 'hoodie': r'\bhoodie\b',
        't-shirt': r'\b(t-shirt|tee)\b', 'tank top': r'\btank top\b',
        'blouse': r'\bblouse\b', 'jeans': r'\bjeans\b',
        'skirt': r'\b(skirt|jupe)\b', 'leggings': r'\bleggings\b',
        'coat': r'\b(coat|manteau)\b', 'loafers': r'\bloafers\b',
        'scarf': r'\b(scarf|écharpe|foulard)\b',
        'sandals': r'\b(sandals|sandales)\b', 'ankle boots': r'\bankle boots\b',
    }
    found = [kind for kind, pattern in terms.items() if re.search(pattern,title or '',re.I)]
    return found[0] if len(found)==1 else None


def declared_category(title):
    """Map explicit product-name terms, never other garments visible in a photo."""
    words = {
        'tops': r'\b(sweater|pull|pullover|cardigan|shirt|t-shirt|tee|blouse|chemise|top|sweatshirt)\b',
        'bottoms': r'\b(trousers|pants|jeans|shorts|skirt|pantalon|jupe)\b',
        'dresses': r'\b(dress|robe|jumpsuit|combinaison)\b',
        'outerwear': r'\b(blazer|jacket|coat|veste|manteau)\b',
        'footwear': r'\b(shoes|sneakers|trainers|boots|sandals|loafers|heels|chaussures|bottes|sandales)\b',
        'bags': r'\b(handbag|backpack|tote|sac)\b',
        'accessories': r'\b(scarf|écharpe|foulard|hat|belt|sunglasses|jewelry)\b',
    }
    matches = [category for category, pattern in words.items() if re.search(pattern, title or '', re.I)]
    return matches[0] if len(matches) == 1 else None


def declared_attributes(product):
    """Explicit page values only; unknown/ambiguous descriptors stay absent."""
    title=product.get('title') or product.get('name') or ''
    palettes={
        'color': {'ivory':'ivoire','ivoire':'ivoire','black':'noir','noir':'noir','white':'blanc','blanc':'blanc',
                  'beige':'beige','blue':'bleu','bleu':'bleu','brown':'marron','marron':'marron',
                  'grey':'gris','gray':'gris','gris':'gris','red':'rouge','rouge':'rouge','pink':'rose',
                  'rose':'rose','green':'vert','vert':'vert','yellow':'jaune','jaune':'jaune'},
        'pattern': {'striped':'ray\u00e9','checked':'carreaux','checkered':'carreaux','printed':'imprim\u00e9','solid':'uni'},
        'silhouette': {'oversized':'ample','fitted':'ajust\u00e9e','straight-cut':'droite'},
        'length': {'cropped':'courte'},
    }
    values={}
    for axis, terms in palettes.items():
        text=product.get(axis) or title
        if not isinstance(text,str):continue
        matches={value for word,value in terms.items() if re.search(r'(?<!\w)'+re.escape(word)+r'(?!\w)',text,re.I)}
        if len(matches)==1:values[axis]=matches.pop()
    return values


def public_target(url):
    try:
        p = urlsplit(url)
        if (p.scheme != 'https' or not p.hostname or p.username or p.password
                or p.port not in (None, 443) or len(url) > 4096
                or any(c.isspace() or ord(c) < 32 for c in url)):
            raise ValueError()
        host = p.hostname.encode('idna').decode('ascii')
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ips = list(dict.fromkeys(row[4][0] for row in addresses))
        if not ips or any(not ipaddress.ip_address(ip).is_global or
                          (isinstance(ipaddress.ip_address(ip), ipaddress.IPv6Address) and
                           (ipaddress.ip_address(ip).sixtofour or ipaddress.ip_address(ip).teredo)) for ip in ips):
            raise ValueError()
        return host, ips[0], urlunsplit(('', '', p.path or '/', p.query, ''))
    except (ValueError, UnicodeError, OSError):
        raise LinkImportError('link_address_not_allowed') from None


class PublicHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        # Numeric address: no second hostname lookup / DNS rebinding window.
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def fetch_public(url, limit, deadline):
    for _ in range(5):
        if time.monotonic() >= deadline:
            raise LinkImportError('link_timeout')
        host, address, target = public_target(url)
        connection = PublicHTTPS(host, address, min(8, max(.1, deadline-time.monotonic())))
        try:
            connection.request('GET', target, headers={
                'User-Agent': 'DressMe-BO4/1.0 (product preview)',
                'Accept': 'text/html,image/jpeg,image/png,image/webp',
                'Accept-Encoding': 'identity',
            })
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader('Location')
                if not location:
                    raise LinkImportError('link_import_failed')
                url = urljoin(url, location)
                continue
            if response.status in (401, 403, 429):
                raise LinkImportError('link_site_blocked')
            if response.status in (404, 410):
                raise LinkImportError('link_not_found')
            if response.status != 200:
                raise LinkImportError('link_import_failed')
            mime = (response.getheader('Content-Type') or '').split(';')[0].lower().strip()
            if mime not in ('text/html', 'application/xhtml+xml', 'image/jpeg', 'image/png', 'image/webp'):
                raise LinkImportError('link_content_unsupported')
            if mime in ('text/html', 'application/xhtml+xml'):
                limit = min(limit, 2*1024*1024)
            if response.getheader('Content-Encoding', 'identity') not in ('', 'identity'):
                raise LinkImportError('link_content_unsupported')
            length = response.getheader('Content-Length')
            if length and int(length) > limit:
                raise LinkImportError('link_content_too_large')
            data = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise LinkImportError('link_timeout')
                chunk = response.read(min(65536, limit+1-len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > limit:
                    raise LinkImportError('link_content_too_large')
            return bytes(data), mime, url
        except LinkImportError:
            raise
        except ssl.SSLCertVerificationError:
            raise LinkImportError('link_tls_invalid') from None
        except (TimeoutError, socket.timeout):
            raise LinkImportError('link_timeout') from None
        except (OSError, ValueError, http.client.HTTPException):
            raise LinkImportError('link_import_failed') from None
        finally:
            connection.close()
    raise LinkImportError('link_redirect_limit')


class ProductHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.scripts = {}, []
        self.in_json = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta':
            self.meta[(a.get('property') or a.get('name') or '').lower()] = a.get('content', '')
        if tag == 'script' and a.get('type', '').lower() == 'application/ld+json':
            self.in_json, self.parts = True, []

    def handle_data(self, data):
        if self.in_json:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.in_json:
            self.scripts.append(''.join(self.parts))
            self.in_json = False


def product_metadata(html, page_url):
    parser = ProductHTML()
    parser.feed(html)
    products = []
    def visit(value, depth=0):
        if depth > 12:
            return
        if isinstance(value, list):
            for row in value:
                visit(row, depth+1)
        elif isinstance(value, dict):
            types = value.get('@type', [])
            if isinstance(types, (str, list)) and 'Product' in ([types] if isinstance(types, str) else types):
                products.append(value)
            visit(value.get('@graph'), depth+1)
    for script in parser.scripts:
        try:
            visit(json.loads(script))
        except (ValueError, RecursionError):
            pass
    # Multiple distinct product objects are ambiguous (e.g. category pages).
    if len(products) > 1:
        raise LinkImportError('link_product_ambiguous')
    product = products[0] if products else {}
    if not product and parser.meta.get('og:type') not in ('product', 'og:product'):
        raise LinkImportError('link_no_product_image')
    image = product.get('image') or parser.meta.get('og:image') or parser.meta.get('twitter:image')
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get('url') or image.get('contentUrl')
    if not isinstance(image, str) or not image.strip():
        raise LinkImportError('link_no_product_image')
    title = product.get('name') or parser.meta.get('og:title')
    offer = product.get('offers', {})
    if isinstance(offer, list):
        offer = offer[0] if len(offer) == 1 else {}
    if not isinstance(offer, dict):
        offer = {}
    price, currency = offer.get('price'), offer.get('priceCurrency')
    try:
        amount = Decimal(str(price))
        price = format(amount, 'f') if amount.is_finite() and 0 <= amount <= 1_000_000_000 and amount.as_tuple().exponent >= -3 else None
    except (InvalidOperation, ValueError):
        price = None
    return {'image': urljoin(page_url, image),
            'title': title[:200] if isinstance(title, str) else None,
            'price': price, 'currency': currency if isinstance(currency, str) and re.fullmatch('[A-Z]{3}',currency) else None,
            'attributes': declared_attributes({**product,'title':title}),
            'metadata_source': 'product_json_ld' if product else 'page_preview'}


def import_link(url, store):
    # Large merchant HTML can take ~20 s; leave bounded time for its photo too.
    deadline = time.monotonic()+45
    blob, mime, final_url = fetch_public(url, 8*1024*1024, deadline)
    metadata = {'title': None, 'price': None, 'currency': None, 'metadata_source': 'direct_image'}
    if mime in ('text/html', 'application/xhtml+xml'):
        metadata = product_metadata(blob.decode('utf-8', errors='replace'), final_url)
        blob, mime, _ = fetch_public(metadata.pop('image'), 8*1024*1024, deadline)
    if not mime.startswith('image/'):
        raise LinkImportError('link_no_product_image')
    metadata['category'] = declared_category(metadata.get('title'))
    upload = store.save(blob, mime, linked_product=metadata if metadata['metadata_source'] != 'direct_image' else None)
    return {'upload': upload, **metadata, 'source_url': final_url,
            'retailer_verified': False, 'status': 'imported'}
