"""Verify an already launched Plan B job with real services, without mutations."""
import json
import time
from datetime import datetime
from pathlib import Path

import httpx


def main():
    with httpx.Client(base_url='http://localhost:8000', timeout=20) as client:
        response = client.get('/api/planner/jobs')
        response.raise_for_status()
        job = next((j for j in response.json()['jobs'] if j['request'].get('packing_scenarios')), None)
        if job is None:
            raise SystemExit('Lancez une Valise Plan B dans React avant ce contrôle.')
        samples, deadline = [], time.monotonic() + 600
        while job['status'] in ('queued', 'running') and time.monotonic() < deadline:
            samples.append(dict(status=job['status'], phase=job['phase'], progress=job.get('progress')))
            time.sleep(3)
            response = client.get(f'/api/planner/jobs/{job["id"]}')
            response.raise_for_status()
            job = response.json()
        assert job['status'] == 'completed', job.get('error')
        result = job['result']
        assert result['status'] in ('optimal', 'feasible'), result['constraints']
        detail = result['plan_b']
        assert len(detail['scenarios']) == 3
        assert detail['covered_pairs'] == detail['total_pairs'] == len(job['request']['events']) * 3
        union = set()
        for scenario in detail['scenarios']:
            assert len(scenario['assignments']) == len(job['request']['events'])
            for assignment in scenario['assignments']:
                selected = next(o for o in assignment['options'] if o['outfit_id'] == assignment['selected_outfit_id'])
                union.update(selected['item_ids'])
                assert all(set(o['item_ids']) <= set(result['packing_item_ids']) for o in assignment['options'])
        assert union == set(result['packing_item_ids'])
        assert len(union) <= job['request']['max_pieces']
        assert any(t.get('event') == 'workflow' for t in job['trace'])
        assert any(t.get('event') == 'vision' for t in job['trace'])
        assert any(t.get('event') == 'robust_packing' for t in job['trace'])
        assert any(c.get('sources') for c in result['contexts'])
        for role, version in [('context', 'v2'), ('planning', 'v3')]:
            records = [t for t in job['trace'] if t.get('agent') == role]
            assert not any(t['event'] in ('disabled', 'unavailable', 'invalid_response') for t in records), records
            assert any(t.get('action', {}).get('action') == 'finish' and t.get('prompt_version') == version for t in records)
        duration = round((datetime.fromisoformat(job['updated_at']) - datetime.fromisoformat(job['created_at'])).total_seconds(), 3)
        report = dict(strict_ai_pass=True, shared_bag_verified=True, duration_seconds=duration, job=job, observed_progress=samples)
        Path('artifacts/plan_b_e2e_11_octobre.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(dict(job_id=job['id'], strict_ai_pass=True, bag_size=len(union),
                             baseline_size=len(detail['baseline']['packing_item_ids']), duration_seconds=duration)))


if __name__ == '__main__':
    main()
