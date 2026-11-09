"""Offline multicategory campaign using the existing notebook inference cells.

No training, production selector change or checkpoint copy. Drive read-only;
all outputs and logs remain in a new BO1 outputs directory.
"""
import argparse
import json
from pathlib import Path
import uuid

ITEMS=[
    ('shoe','03_Capture_d_cran_2026-10-28_122321','profile, NOT frontal'),
    ('perfume','07_Capture_d_cran_2026-10-28_122042','front'),
    ('glasses','01_Capture_d_cran_2026-10-28_122424','front'),
    ('necklace','08_Capture_d_cran_2026-10-28_122021','front; chain cropped at source border'),
]


def review_only(result):
    """Keep the notebook artifact traceable without endorsing its legacy choice."""
    if 'legacy_notebook_artifact' in result:
        return result
    result['legacy_notebook_artifact']={'engine':result.pop('selected_engine',None),
        'output':result.pop('selected',None)}
    result['selected_engine']=None
    result['selected']=None
    result['selection_status']='pending_experimental_review'
    return result


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('--drive',type=Path,default=Path(r'G:\Mon Drive'))
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    out=root/'outputs'/('bo1_aya_multicategory_'+uuid.uuid4().hex[:12]);out.mkdir()
    print('CAMPAIGN',out,flush=True)
    notebook=json.loads((root/'notebooks/BO1_AYA_Hybrid_V1.ipynb').read_text(encoding='utf-8'))
    ns={'__name__':'bo1_aya_multicategory_notebook'}
    for index in [2,4,8,9,11]:
        source=''.join(notebook['cells'][index]['source'])
        if index==4:source=source.replace("DRIVE = Path(r'G:\\Mon Drive')",'DRIVE = Path('+repr(str(args.drive))+')')
        print('Preparing existing cell',index+1,flush=True)
        exec(compile(source,f'Hybrid_cell_{index+1}','exec'),ns)
    sources=[];records={}
    for category,folder,view in ITEMS:
        image=args.drive/'bo1_aya_v10a_comparison'/folder/'original.png'
        if not image.is_file():
            records[category]={'status':'missing_source','outputs':{}}
            continue
        sources.append({'category':category,'path':str(image),'sha256':ns['sha256'](image),
            'view':view,'provenance':'existing BO1 archived user photo; no external acquisition'})
        (out/'bo1_aya_sources.json').write_text(json.dumps(sources,indent=2),encoding='utf-8')
        ns['IMAGE_SOURCE']='archived_user_product_photo'
        try:
            records[category]=review_only(ns['reconstruct_product_3d'](image,category=category,output_dir=out/category))
            records[category]['input_view']=view
            records[category]['production_selection_used']=False
            records[category]['notebook_selected_is_legacy_artifact_only']=True
            (out/category/'report.json').write_text(json.dumps(records[category],indent=2,default=str),encoding='utf-8')
        except Exception as exc:
            report=out/category/'report.json'
            records[category]=json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {'outputs':{}}
            records[category].update(status='failed',error=type(exc).__name__+': '+str(exc))
        (out/'bo1_aya_batch_results.json').write_text(json.dumps(records,indent=2,default=str),encoding='utf-8')
    print('CAMPAIGN_COMPLETE',out,flush=True)


if __name__=='__main__':run()
