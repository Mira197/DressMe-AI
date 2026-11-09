"""Curated BO6 demo candidates. Cultural suitability remains user-editable metadata."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
EVENTS=['eid','ramadan','wedding','henna','formal']
GENERATED=[
    ('990001','tn-jebba-ivory','Jebba ivoire brodée — illustration IA','top'),
    ('990003','tn-jebba-teal','Jebba féminine bleu canard — illustration IA','dress'),
    ('990004','tn-balgha-tan','Balgha couleur cuir — illustration IA','shoes'),
    ('990005','tn-chechia-red','Chéchia rouge — illustration IA','accessory'),
]
EXTRA=[('59051','Sandales noires et dorées','shoes',['elegant','classic']),
       ('2886','Ballerines marron','shoes',['classic','casual']),
       ('54118','Sandales grises','shoes',['casual','minimal']),
       ('12155','Legging beige','bottom',['casual','minimal']),
       ('20091','Pull gris','top',['classic','casual']),
       ('10052','Short de sport noir','bottom',['sporty','casual'])]


def enrich_catalog(data):
    manifest_path=ROOT/'.cache/public-datasets/products/cultural-shortlist.json'
    if not manifest_path.is_file():
        raise ValueError('Préparez les vêtements complémentaires : python -m scripts.prepare_cultural_assets')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    samples={s['source_id']:s for s in manifest['samples']}
    for source_id,name,category,styles in EXTRA:
        sample=samples[source_id]; identifier='hf-'+source_id
        data['garments'].append(dict(id=identifier,name=name,category=category,styles=styles,available=True,
            image_url=f'/api/planner/catalog/images/{identifier}?sha256={sample["image_sha256"]}',
            image_sha256=sample['image_sha256'],source_id=source_id,source_dataset=manifest['dataset'],
            source_revision=sample['revision'],original_title=sample['title'],original_metadata=sample['metadata'],
            image_status='dataset_annotation_human_review_pending',source='Photo Fashion Product Images ; usages annotés pour la démo.'))
    for source_id,identifier,name,category in GENERATED:
        path=ROOT/'data/assets/traditional'/f'{source_id}.png'
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        data['garments'].append(dict(id=identifier,name=name,category=category,available=True,
            styles=['traditional','elegant','classic'],image_origin='generated_illustration',image_status='ai_generated_demo_illustration',
            image_sha256=digest,source_id=source_id,source_revision='tunisian-illustrations-v1',
            image_url=f'/api/planner/catalog/images/{identifier}?sha256={digest}',
            source='Illustration créée avec imagegen pour DressMe. Inspiration tunisienne, pas une photo de produit réel ni une certification patrimoniale.'))
    for outfit in data['outfits']:
        if set(outfit['occasions']) & {'work','dinner'}:
            outfit['occasions']=list(dict.fromkeys(outfit['occasions']+['eid','ramadan']))
    def add(identifier,name,items,styles,occasions,low=18,high=28,formal=False):
        data['outfits'].append(dict(id=identifier,name=name,item_ids=items,styles=styles,occasions=occasions,
            temperature_min_c=low,temperature_max_c=high,formal_appropriate=formal,waterproof=False,windproof=False,
            source='Fixture BO6 : exemple indicatif, choix culturel personnel et confort à valider ; aucune norme religieuse imposée.'))
    for cap in (False,True):
        for bottom in ('hf-27908','hf-48099'):
            add('tn-jebba-'+bottom+('-cap' if cap else ''),'Jebba, pantalon et balgha'+(' avec chéchia' if cap else ''),
                ['tn-jebba-ivory',bottom,'tn-balgha-tan']+(['tn-chechia-red'] if cap else []),
                ['traditional','classic','elegant'],EVENTS,18,29,True)
        add('tn-teal'+('-bag' if cap else ''),'Jebba féminine et balgha'+(' avec sac beige' if cap else ''),
            ['tn-jebba-teal','tn-balgha-tan']+(['hf-25193'] if cap else []),
            ['traditional','romantic','elegant'],EVENTS+['dinner'],18,28,True)
    for dress in ('hf-41570','hf-57059','hf-39716'):
        add('ceremony-'+dress,'Robe de cérémonie et sandales dorées',
            [dress,'hf-59051','hf-25193'],['romantic','elegant','classic'],
            ['wedding','henna','formal','graduation','eid','dinner'],20,29,True)
    for top,bottom in [('hf-44669','hf-26372'),('hf-19726','hf-48099')]:
        add('graduation-'+top,'Chemise, pantalon et ballerines',
            [top,bottom,'hf-2886','hf-14805'],['classic','minimal','elegant'],
            ['graduation','work','eid','ramadan','dinner'],18,27)
    for shoe in ('hf-22706','hf-9396'):
        add('sport-'+shoe,'T-shirt noir, short et baskets',
            ['hf-2288','hf-10052',shoe],['sporty','casual'],['sport','casual'],18,31)
    for dress in ('hf-41570','hf-38845'):
        add('seaside-'+dress,'Robe légère et sandales',
            [dress,'hf-54118','hf-25193'],['casual','romantic'],['beach','casual'],22,33)
    for bottom in ('hf-40352','hf-27908','hf-12155'):
        add('sweater-'+bottom,'Pull gris et '+next(g['name'].lower() for g in data['garments'] if g['id']==bottom),
            ['hf-20091',bottom,'hf-9396'],['casual','classic','minimal'],
            ['university','casual','work','ramadan'],12,23)
    data['description']=f'{len(data["garments"])} pièces : photos produits et 4 illustrations IA tunisiennes signalées. Usages et confort indicatifs ; tailles inconnues.'
    return data
