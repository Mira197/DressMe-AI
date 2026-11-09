"""Exercise the running API; preserve real results and workflow evidence."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def run(args):
    report = dict(measured_at=datetime.now(timezone.utc).isoformat(), status='running', results=[])
    try:
        with httpx.Client(base_url=args.api_url, timeout=20) as client:
            response = client.get('/health')
            response.raise_for_status()
            report['environment'] = response.json()
            if args.require_ai:
                assert report['environment']['executor'] == 'n8n'
                assert report['environment']['ai_enabled'] is True
            for mode, count in (('event', 1), ('week', 3), ('packing', 3)):
                if mode not in args.modes:
                    continue
                request = dict(mode=mode, catalog_id=args.catalog_id, preferred_styles=['casual', 'minimal'], excluded_item_ids=[], max_pieces=5,
                    events=[dict(id=f'{mode}-{i}', title=f'Test BO6 {mode} {i+1}',
                        date=(date.today() + timedelta(days=i+1)).isoformat(), city='Tunis',
                        occasion=('university', 'work', 'dinner')[i % 3], outdoor=False,
                        manual_weather=dict(temperature_c=22, rain_probability=10, wind_kph=10)) for i in range(count)])
                if args.baseline:
                    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
                    request = next(row['job']['request'] for row in baseline['results'] if row['mode'] == mode)
                started = time.perf_counter()
                response = client.post('/api/planner/jobs', json=request)
                response.raise_for_status()
                job_id = response.json()['id']
                while time.perf_counter() - started < args.timeout:
                    response = client.get('/api/planner/jobs/' + job_id)
                    response.raise_for_status()
                    job = response.json()
                    if job['status'] not in ('queued', 'running'):
                        break
                    time.sleep(2)
                else:
                    raise RuntimeError(f'Délai dépassé pour le job {job_id}.')
                assert job['status'] == 'completed', job.get('error') or job.get('needs_input')
                assert job['catalog']['id'] == args.catalog_id, 'Catalogue du résultat incorrect.'
                assert job['result']['status'] in ('optimal', 'feasible'), job['result']['constraints']
                assert len(job['result']['assignments']) == count
                if args.require_ai:
                    assert any(t.get('execution_id') for t in job['trace']), 'Trace n8n manquante.'
                    assert not any(t.get('event') in ('unavailable', 'disabled') for t in job['trace']), 'Agent en mode secours.'
                    assert all(any(t.get('agent') == role and t.get('event') == 'decision'
                                   and t.get('action', {}).get('action') == 'finish' for t in job['trace'])
                               for role in ('context', 'planning')), 'Agent sans décision finale valide.'
                    assert all(c.get('sources') for c in job['result']['contexts']), 'Passages RAG absents.'
                    assert all(o['scores']['visual'] is not None for a in job['result']['assignments']
                               for o in a['options']), 'Score CLIP absent.'
                if mode == 'packing':
                    assert len(job['result']['packing_item_ids']) <= 5
                evidence = dict(mode=mode, latency_seconds=round(time.perf_counter()-started, 3), job=job)
                report['results'].append(evidence)
                print(json.dumps(dict(mode=mode, job_id=job_id, status=job['status'], latency_seconds=evidence['latency_seconds'])), flush=True)
                if mode == 'event':
                    assignment = job['result']['assignments'][0]
                    alternate = assignment['options'][-1]['outfit_id']
                    response = client.put('/api/planner/jobs/' + job_id + '/selection', json={'event_id': assignment['event_id'], 'outfit_id': alternate})
                    response.raise_for_status()
                    saved = client.get('/api/planner/jobs/' + job_id).json()
                    assert saved['result']['assignments'][0]['selected_outfit_id'] == alternate
                    evidence['selection_persisted'] = True
        report['status'] = 'complete'
    except (httpx.HTTPError, AssertionError, RuntimeError, KeyError) as error:
        report.update(status='failed', error=str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(status=report['status'], report=str(args.output), error=report.get('error')), ensure_ascii=False))
    return 0 if report['status'] == 'complete' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-url', default='http://127.0.0.1:8000')
    parser.add_argument('--timeout', type=float, default=1500)
    parser.add_argument('--require-ai', action='store_true', help='Exiger n8n, RAG, CLIP et les agents sans secours')
    parser.add_argument('--catalog-id', choices=('demo','products'), default='demo')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/e2e_report.json')
    parser.add_argument('--baseline', type=Path, help='Rejouer exactement les demandes de ce rapport avant/après')
    parser.add_argument('--modes', nargs='+', choices=('event', 'week', 'packing'), default=['event', 'week', 'packing'])
    raise SystemExit(run(parser.parse_args()))
