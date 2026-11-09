"""One real-AI demonstration; dates are expressly fictitious, not a holiday calendar."""
import json
from datetime import date,timedelta
from pathlib import Path
import time

import httpx


def main():
    output=Path('artifacts/exemple-tunisien'); output.mkdir(parents=True,exist_ok=True)
    start=date(2026,10,15)
    definitions=[('Aïd en famille — date fictive','Tunis','eid'),
                 ('Soirée de henna — exemple','Sousse','henna'),
                 ('Mariage : tenue invitée — exemple','Sfax','wedding')]
    request=dict(mode='week',catalog_id='products',preferred_styles=['traditional','elegant'],
        excluded_item_ids=[],max_pieces=8,
        events=[dict(id=f'tn-{i}',title=title,date=(start+timedelta(days=i)).isoformat(),city=city,occasion=occasion,
                     outdoor=False,manual_weather=dict(temperature_c=22,rain_probability=0,wind_kph=8))
                for i,(title,city,occasion) in enumerate(definitions)])
    report=dict(status='running',dates_are_fictitious=True,generated_illustrations=True)
    def save():
        (output/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    with httpx.Client(base_url='http://localhost:8000',timeout=30) as client:
        health=client.get('/health'); health.raise_for_status()
        assert health.json()['ai_enabled'] and health.json()['executor']=='n8n'
        launched=time.perf_counter()
        response=client.post('/api/planner/jobs',json=request); response.raise_for_status()
        identifier=response.json()['id']; report['job_id']=identifier; save()
        response=client.put(f'/api/planner/jobs/{identifier}/name',json={'name':'Fêtes tunisiennes — exemples à dates fictives'})
        response.raise_for_status()
        print(json.dumps(dict(job_id=identifier,status='launched')),flush=True)
        previous=None
        try:
            while time.perf_counter()-launched<1200:
                response=client.get(f'/api/planner/jobs/{identifier}'); response.raise_for_status(); job=response.json()
                state=(job['status'],job.get('phase'))
                if state!=previous:
                    print(json.dumps(dict(status=state[0],phase=state[1])),flush=True); previous=state
                if job['status'] not in ('queued','running'):
                    break
                time.sleep(3)
            else:
                raise RuntimeError('Délai dépassé')
            report['job']=job
            assert job['status']=='completed',job.get('error')
            assert job['result']['status'] in ('optimal','feasible')
            assert len(job['result']['assignments'])==3
            assert all(c.get('sources') for c in job['result']['contexts'])
            assert any(t.get('execution_id') for t in job['trace'])
            assert not any(t.get('event') in ('unavailable','disabled','invalid_response') for t in job['trace'])
            assert all(o['scores']['visual'] is not None for a in job['result']['assignments'] for o in a['options'])
            for role in ('context','planning'):
                assert any(t.get('agent')==role and t.get('action',{}).get('action')=='finish' for t in job['trace'])
            assert any(item.startswith('tn-') for a in job['result']['assignments'] for o in a['options'] for item in o['item_ids'])
            printed=client.get(f'/api/planner/jobs/{identifier}/print'); printed.raise_for_status()
            assert 'illustration IA' in printed.text
            (output/'fiche.html').write_text(printed.text,encoding='utf-8')
            assert client.get(f'/api/planner/jobs/{identifier}').json()['result']==job['result']
            report.update(status='passed',strict_ai_pass=True,latency_seconds=round(time.perf_counter()-launched,3))
            save(); print(json.dumps(dict(status='passed',job_id=identifier,latency_seconds=report['latency_seconds'])),flush=True)
        except Exception as error:
            report.update(status='failed',error=f'{type(error).__name__}: {error}'); save(); raise


if __name__=='__main__':
    main()
