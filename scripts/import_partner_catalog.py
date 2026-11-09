"""Import BO1 inventory and BO2 outfits from JSON files or explicit API URLs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

from backend.app.planner.partners import validate_exports
from backend.app.planner.catalogs import ROOT
from ai.vision.planner_visual import MAX_IMAGE_BYTES, _validate_image

MAX_EXPORT_BYTES = 2 * 1024 * 1024


def download(client, url, max_bytes, token=''):
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or parsed.username or parsed.password:
        raise ValueError('URL HTTP(S) sans identifiants requise.')
    data = bytearray()
    with client.stream('GET', url, headers={'Authorization': f'Bearer {token}'} if token else {}) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError('Les redirections ne sont pas suivies.')
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > max_bytes:
                raise ValueError('Réponse trop volumineuse.')
    return bytes(data)


def read_export(client, source, token):
    if urlsplit(source).scheme in ('http', 'https'):
        content = download(client, source, MAX_EXPORT_BYTES, token)
    else:
        path = Path(source)
        if path.stat().st_size > MAX_EXPORT_BYTES:
            raise ValueError('Export trop volumineux.')
        content = path.read_bytes()
    return json.loads(content.decode('utf-8-sig'))


def import_catalog(wardrobe, outfits, *, photo_hosts, cache, output, client):
    garments, candidates = validate_exports(wardrobe, outfits)
    cache, output = Path(cache), Path(output)
    for item in garments:
        url = item['image_url']
        parsed = urlsplit(url)
        if parsed.hostname not in set(photo_hosts):
            raise ValueError('Domaine photo absent de la liste explicitement autorisée.')
        content = download(client, url, MAX_IMAGE_BYTES)  # Never forward API tokens to photo servers.
        digest = hashlib.sha256(content).hexdigest()
        cache.mkdir(parents=True, exist_ok=True)
        path = cache / (digest + '.img')
        temporary = cache / (digest + '.tmp')
        try:
            temporary.write_bytes(content)
            _validate_image(temporary)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        item['image_sha256'] = digest
        item['image_url'] = f'/api/planner/catalog/partners/images/{item["id"]}?sha256={digest}'
        item['source'] = 'Garde-robe BO1 importée ; métadonnées et disponibilité fournies par BO1'
    for item in candidates:
        item['source'] = 'Tenue candidate importée depuis BO2 ; annotations à vérifier avec BO2'
    catalog = dict(id='partners', name='Garde-robe BO1 / tenues BO2', demo=False,
        description='Import BO1/BO2. Disponibilités et annotations correspondent à la dernière synchronisation manuelle.',
        garments=garments, outfits=candidates)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(output)  # Publish only after all contracts and photos validate.
    return catalog


def main():
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wardrobe', default=os.getenv('BO1_WARDROBE_SOURCE'))
    parser.add_argument('--outfits', default=os.getenv('BO2_OUTFITS_SOURCE'))
    parser.add_argument('--photo-host', action='append', required=True, help='Exact trusted hostname; repeat for multiple domains')
    args = parser.parse_args()
    if not args.wardrobe or not args.outfits:
        parser.error('Fournir les deux exports JSON ou URLs BO1/BO2.')
    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            catalog = import_catalog(read_export(client, args.wardrobe, os.getenv('BO1_API_TOKEN', '')),
                read_export(client, args.outfits, os.getenv('BO2_API_TOKEN', '')), photo_hosts=args.photo_host,
                cache=ROOT / '.cache/partner-catalog', output=ROOT / 'data/catalogs/partners.json', client=client)
        print(f'Import terminé : {len(catalog["garments"])} vêtements, {len(catalog["outfits"])} tenues. Aucun modèle entraîné par cet import.')
        return 0
    except (ValueError, OSError, httpx.HTTPError):
        print('Import refusé : vérifier contrats, fichiers, domaines photo et accès aux services. Le catalogue précédent est conservé ; aucun secret ni réponse brute n’est affiché.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
