"""Selectable catalogs, immutable job snapshots and bounded local image access."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from backend.app.planner.catalog import get_garments, get_outfits

ROOT = Path(__file__).resolve().parents[3]
PRODUCT_FILE = ROOT / 'data/catalogs/products.json'
CACHE = ROOT / '.cache/public-datasets/products'
PARTNER_FILE = ROOT / 'data/catalogs/partners.json'
PARTNER_CACHE = ROOT / '.cache/partner-catalog'


class CatalogUnavailable(ValueError):
    pass


def partner_asset_path(garment_id, expected_hash=None):
    try:
        data = json.loads(PARTNER_FILE.read_text(encoding='utf-8'))
        garment = next((item for item in data['garments'] if item['id'] == garment_id), None)
        if not garment:
            raise ValueError('Unknown garment')
        digest = garment['image_sha256']
        import re
        if not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise ValueError('Invalid digest')
        path = (PARTNER_CACHE / (digest + '.img')).resolve()
        if not path.is_relative_to(PARTNER_CACHE.resolve()) or not path.is_file():
            raise ValueError('Missing image')
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest or (expected_hash and digest != expected_hash):
            raise ValueError('Changed image')
        return path
    except (OSError, ValueError, KeyError) as error:
        raise CatalogUnavailable('Photo BO1 absente ou modifiée : synchronisez les exports BO1/BO2.') from error


def asset_path(garment_id, expected_hash=None):
    data = json.loads(PRODUCT_FILE.read_text(encoding='utf-8'))
    garment = next((g for g in data['garments'] if g['id'] == garment_id), None)
    if garment is None:
        raise CatalogUnavailable('Photo inconnue.')
    # Filename is derived from the curated local catalog, never from a URL/path input.
    identifier = str(garment['source_id'])
    if not identifier.isdecimal():
        raise CatalogUnavailable('Identifiant de photo invalide.')
    generated = garment.get('image_origin') == 'generated_illustration'
    directory = ROOT / 'data/assets/traditional' if generated else CACHE
    path = (directory / f'{identifier}{".png" if generated else ".jpg"}').resolve()
    if not path.is_relative_to(directory.resolve()) or not path.is_file():
        raise CatalogUnavailable('Photos produits absentes. Préparez le dataset avant de choisir cette garde-robe.')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != garment['image_sha256'] or (expected_hash and digest != expected_hash):
        raise CatalogUnavailable('La photo a changé depuis sa préparation. Vérifiez le dataset.')
    return path


def get_catalog(catalog_id='demo'):
    if catalog_id == 'demo':
        return dict(id='demo', name='Démonstration originale', demo=True,
            description='Photos d’illustration à vérifier.', garments=get_garments(), outfits=get_outfits())
    if catalog_id == 'partners':
        try:
            data = json.loads(PARTNER_FILE.read_text(encoding='utf-8'))
            for garment in data['garments']:
                partner_asset_path(garment['id'])
            return data
        except (OSError, ValueError, KeyError) as error:
            raise CatalogUnavailable('Connexion BO1/BO2 non préparée : importez les deux exports avant utilisation.') from error
    if catalog_id != 'products':
        raise CatalogUnavailable('Garde-robe inconnue.')
    data = json.loads(PRODUCT_FILE.read_text(encoding='utf-8'))
    for garment in data['garments']:
        asset_path(garment['id'])
    return data


def catalog_choices():
    choices = []
    for identifier in ('demo','products') + (('partners',) if PARTNER_FILE.is_file() else ()):
        try:
            data = get_catalog(identifier)
            choices.append(dict(id=identifier,name=data['name'],available=True,reason=None))
        except CatalogUnavailable as error:
            choices.append(dict(id=identifier,name='Garde-robe BO1 / tenues BO2' if identifier == 'partners' else 'Photos de produits annotées',available=False,reason=str(error)))
    return choices


class SnapshotProvider:
    def __init__(self, snapshot):
        self.snapshot = deepcopy(snapshot)

    def get_garments(self):
        garments = deepcopy(self.snapshot['garments'])
        for garment in garments:
            if self.snapshot['id'] in ('products', 'partners'):
                resolver = partner_asset_path if self.snapshot['id'] == 'partners' else asset_path
                path = resolver(garment['id'], garment['image_sha256'])
                if hashlib.sha256(path.read_bytes()).hexdigest() != garment['image_sha256']:
                    raise CatalogUnavailable('Photo du plan différente de la photo en cache.')
                garment['image_path'] = str(path)
        return garments

    def get_outfits(self):
        return deepcopy(self.snapshot['outfits'])
