"""Build a curated product capsule from the previously downloaded sample."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTED = [('10499','Haut jaune','top',['casual']),
    ('40352','Jean bleu marine','bottom',['casual','minimal']),
    ('27908','Pantalon noir','bottom',['classic','minimal']),
    ('43520','Jupe bleu marine','bottom',['classic']),
    ('41570','Robe rose','dress',['romantic']),
    ('38845','Robe bleue imprimée','dress',['casual']),
    ('14805','Sac noir','accessory',['classic','minimal']),
    ('22706','Baskets blanc et rose','shoes',['casual','minimal'])]

ADDITIONAL = [
    ('44669','Chemise blanche','top',['classic','minimal']),
    ('19726','Chemise noire','top',['classic','minimal']),
    ('21157','Chemise à rayures vertes','top',['classic','casual']),
    ('25523','Chemise rose','top',['romantic','casual']),
    ('38630','Polo violet','top',['casual','minimal']),
    ('2288','T-shirt noir','top',['casual','minimal']),
    ('9145','Jean bleu très foncé','bottom',['casual','minimal']),
    ('27935','Jean lavande','bottom',['romantic','casual']),
    ('26372','Pantalon gris à carreaux','bottom',['classic','minimal']),
    ('48099','Pantalon beige','bottom',['classic','casual']),
    ('57059','Robe rouge','dress',['romantic','classic']),
    ('39716','Robe bleu foncé','dress',['classic','minimal']),
    ('25193','Sac beige','accessory',['classic','romantic']),
    ('51941','Sac violet','accessory',['romantic','casual']),
    ('9396','Baskets noir et rose','shoes',['casual','minimal']),
    ('25025','Veste violette','layer',['casual','minimal']),
]


def main():
    manifest = json.loads((ROOT/'.cache/public-datasets/products/manifest.json').read_text(encoding='utf-8'))
    by_id = {s['source_id']:{**s,'revision':manifest['revision']} for s in manifest['samples']}
    shortlist = json.loads((ROOT/'.cache/public-datasets/products/expanded-shortlist.json').read_text(encoding='utf-8'))
    by_id.update({s['source_id']:{**s,'revision':shortlist['revision']} for s in shortlist['samples']})
    garments=[]
    for identifier,name,category,styles in SELECTED + ADDITIONAL:
        sample=by_id[identifier]
        garment_id='hf-'+identifier
        garments.append(dict(id=garment_id,name=name,category=category,styles=styles,available=True,
            image_url=f'/api/planner/catalog/images/{garment_id}?sha256={sample["image_sha256"]}',image_sha256=sample['image_sha256'],
            source_id=identifier,source_dataset=manifest['dataset'],source_revision=sample['revision'],
            original_title=sample['title'],original_metadata=sample['metadata'],
            image_status='dataset_annotation_human_review_pending',
            source='Fashion Product Images Small / Hugging Face ashraq ; catégories du dataset, styles à relire.'))
    outfits=[]
    for bottom in garments[:len(SELECTED)]:
        if bottom['category']!='bottom':
            continue
        for bag in (False,True):
            items=['hf-10499',bottom['id'],'hf-22706']+(['hf-14805'] if bag else [])
            outfits.append(dict(id='product-'+bottom['source_id']+('-bag' if bag else ''),
                name='Haut jaune et '+bottom['name'].lower()+(' avec sac' if bag else ''),item_ids=items,
                styles=['casual']+(['minimal'] if bottom['source_id']!='43520' else ['classic']),
                occasions=['university','work','casual','dinner'],temperature_min_c=18,temperature_max_c=28,
                formal_appropriate=False,waterproof=False,windproof=False,
                source='Combinaison et contraintes définies manuellement pour le prototype ; relecture du groupe requise.'))
    for dress in garments[:len(SELECTED)]:
        if dress['category']=='dress':
            for bag in (False,True):
                outfits.append(dict(id='product-'+dress['source_id']+('-bag' if bag else ''),
                    name=dress['name']+(' avec sac' if bag else ''),
                    item_ids=[dress['id'],'hf-22706']+(['hf-14805'] if bag else []),
                    styles=dress['styles'],occasions=['casual','dinner'],temperature_min_c=20,temperature_max_c=30,
                    formal_appropriate=False,waterproof=False,windproof=False,
                    source='Combinaison et contraintes définies manuellement pour le prototype ; relecture du groupe requise.'))
    # Explicitly curated BO6 fixtures, not a BO2 compatibility model.
    specs = [
        ('44669','27908','22706',None), ('44669','40352','22706','25193'),
        ('44669','26372','9396','14805'), ('44669','48099','22706','25193'),
        ('19726','26372','9396','14805'), ('19726','40352','22706',None),
        ('19726','48099','22706','25193'), ('21157','40352','22706',None),
        ('21157','48099','9396','25193'), ('21157','43520','22706','14805'),
        ('25523','27935','22706','51941'), ('25523','40352','22706',None),
        ('25523','43520','9396','51941'), ('38630','9145','9396',None),
        ('38630','48099','22706','14805'), ('2288','40352','9396',None),
        ('2288','26372','22706','14805'), ('2288','27935','22706','51941'),
    ]
    by_garment = {g['source_id']:g for g in garments}
    for top_id,bottom_id,shoe_id,bag_id in specs:
        top,bottom=by_garment[top_id],by_garment[bottom_id]
        items=['hf-'+top_id,'hf-'+bottom_id,'hf-'+shoe_id]+(['hf-'+bag_id] if bag_id else [])
        outfits.append(dict(id='capsule-'+top_id+'-'+bottom_id, name=top['name']+' et '+bottom['name'].lower(),
            item_ids=items,styles=list(dict.fromkeys(top['styles']+bottom['styles'])),
            occasions=['university','work','casual','dinner'],temperature_min_c=18,temperature_max_c=28,
            formal_appropriate=False,waterproof=False,windproof=False,
            source='Fixture BO6 relue visuellement ; associations et confort indicatifs à valider par le groupe.'))
    for dress_id,shoe_id,bag_id in [('57059','22706','51941'),('57059','9396',None),
                                    ('39716','22706','25193'),('39716','9396','14805')]:
        dress=by_garment[dress_id]
        outfits.append(dict(id='capsule-dress-'+dress_id+'-'+shoe_id,name=dress['name']+(' avec sac' if bag_id else ''),
            item_ids=['hf-'+dress_id,'hf-'+shoe_id]+(['hf-'+bag_id] if bag_id else []),
            styles=dress['styles'],occasions=['work','casual','dinner'],temperature_min_c=20,temperature_max_c=30,
            formal_appropriate=False,waterproof=False,windproof=False,
            source='Fixture BO6 ; confort et occasions définis manuellement.'))
    for top_id,bottom_id,shoe_id in [('44669','27908','22706'),('19726','26372','9396'),('2288','9145','9396')]:
        outfits.append(dict(id='capsule-layer-'+top_id+'-'+bottom_id,
            name='Veste violette, '+by_garment[top_id]['name'].lower()+' et '+by_garment[bottom_id]['name'].lower(),
            item_ids=['hf-25025','hf-'+top_id,'hf-'+bottom_id,'hf-'+shoe_id],
            styles=['classic','casual','minimal'],occasions=['university','work','casual','dinner'],
            temperature_min_c=12,temperature_max_c=23,formal_appropriate=False,waterproof=False,windproof=False,
            source='Fixture BO6 : plage thermique hypothétique, aucune protection pluie ou vent certifiée.'))
    data=dict(id='products',name='Photos de produits annotées',demo=True,
        description='24 vêtements en photos produits, sans collage. Certains sont portés sur mannequin. Occasions et confort indicatifs ; tailles inconnues.',
        source_url='https://huggingface.co/datasets/'+manifest['dataset'],
        license_status='Non précisée dans la carte HF ; vérifier avant redistribution.',garments=garments,outfits=outfits)
    from scripts.extend_cultural_catalog import enrich_catalog
    data=enrich_catalog(data)
    path=ROOT/'data/catalogs/products.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(garments=len(garments),outfits=len(outfits),path=str(path))))


if __name__=='__main__':
    main()
