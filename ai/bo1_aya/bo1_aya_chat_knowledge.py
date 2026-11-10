"""Owner-checked tool results projected into complete, paginated customer cards."""
from ai.bo1_aya.bo1_aya_seasons import season_label
from datetime import datetime, timezone
import re

LABELS = {'category':'Category','color':'Color','style':'Style','season':'Season','pattern':'Pattern',
          'sleeve_length':'Sleeves','closure':'Closure'}

def chat_wardrobe_page(data):
    cards=[]
    for index,item in enumerate(data['items']):
        meta=item['metadata'];origins=meta.get('attribute_provenance',{})
        fields=[]
        for key,label in LABELS.items():
            raw=meta.get(key)
            value=season_label(raw) if key=='season' else str(raw).replace('_',' ').title() if raw is not None else 'Unknown'
            status='unknown' if raw is None else 'not_applicable' if raw=='not_applicable' else origins.get(key,'unrecorded')
            fields.append({'label':label,'value':value,'status':status})
        collection=item.get('collection')
        fields.append({'label':'Collection','value':(' / '.join(filter(None,[collection.get('universe'),collection.get('corner')]))) if collection else
                       'No confirmed collection' if item.get('collection_status')=='unassigned' else 'Unavailable',
                       'status':item.get('collection_status','unavailable')})
        if collection:
            fields.append({'label':'Collection confirmed','value':collection.get('confirmed_at') or 'Unknown','status':'confirmed'})
        for key in item.get('unavailable_attributes',[]):
            fields.append({'label':key.title(),'value':'Not stored','status':'unavailable'})
        for key in ('created_at',):
            fields.append({'label':'Added','value':str(meta.get(key) or 'Unknown'),'status':'recorded'})
        fields.extend([{'label':'Updated','value':str(item.get('updated_at') or 'Unknown'),'status':'recorded'},
                       {'label':'Search availability','value':str(item.get('indexing_status','Unknown')),'status':'recorded'}])
        # UUIDs, user IDs, request IDs, local image paths and vector errors never enter prose/cards.
        name=' '.join(str(meta[k]).replace('_',' ').title() for k in ('color','category') if meta.get(k))
        cards.append({'name':name,'number':data['offset']+index+1,'fields':fields})
    for card in cards:
        card['name']=re.sub(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b','[reference hidden]',card['name'],flags=re.I)
        for field in card['fields']:
            field['value']=re.sub(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b','[reference hidden]',field['value'],flags=re.I)
    return {'items':cards,'offset':data['offset'],'limit':data['limit'],'total':data.get('total'),
            'next_offset':data.get('next_offset'),'filters':data.get('filters',{}), 'read_at':datetime.now(timezone.utc).isoformat()}
