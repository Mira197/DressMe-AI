"""Observe an already launched BO6 revision; never starts or changes jobs."""
import json
import time
from pathlib import Path

import httpx


def main():
    with httpx.Client(base_url='http://localhost:8000', timeout=20) as client:
        jobs = client.get('/api/planner/jobs').json()['jobs']
        child = next(job for job in jobs if job.get('revision'))
        parent_id = child['revision']['parent_id']
        parent = client.get(f'/api/planner/jobs/{parent_id}').json()
        observed = []
        deadline = time.monotonic() + 600
        while child['status'] in ('queued', 'running') and time.monotonic() < deadline:
            observed.append({'status': child['status'], 'phase': child['phase'], 'progress': child.get('progress')})
            time.sleep(3)
            response = client.get(f'/api/planner/jobs/{child["id"]}')
            response.raise_for_status()
            child = response.json()
        assert child['status'] == 'completed', child.get('error')
        assert child['result']['status'] in ('optimal', 'feasible')
        assert client.get(f'/api/planner/jobs/{parent_id}').json() == parent
        assert child['catalog'] == parent['catalog']
        assert child['revision']['baseline']['result'] == parent['result']
        assert child['revision']['baseline']['request'] == parent['request']
        assert child['result']['variety']['definition'] == 'main_garment_ids_v1'
        assert any(t.get('event') == 'workflow' for t in child['trace'])
        assert any(t.get('event') == 'vision' for t in child['trace'])
        for role in ('context', 'planning'):
            records = [t for t in child['trace'] if t.get('agent') == role]
            assert not any(t['event'] in ('disabled', 'unavailable', 'invalid_response') for t in records), records
            assert any(t.get('action', {}).get('action') == 'finish' for t in records)
        report = {'parent_preserved': True, 'catalog_preserved': True, 'strict_ai_pass': True,
                  'job': child, 'observed_progress': observed}
        Path('artifacts/revision_e2e_11_octobre.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        print(json.dumps({'job_id': child['id'], 'strict_ai_pass': True, 'variety': child['result']['variety']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
