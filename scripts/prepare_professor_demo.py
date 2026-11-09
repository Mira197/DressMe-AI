"""Prepare four dated, persisted BO6 demonstrations with strict real-AI checks.

Run once before presenting, not during a short demonstration. Existing reports
are preserved: this script writes only to its requested output directory.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import time

import httpx


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', type=date.fromisoformat, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--timeout', type=float, default=1500)
    parser.add_argument('--varied', action='store_true', help='Four distinctly named examples using the expanded product catalog')
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = dict(started_at=datetime.now(timezone.utc).isoformat(), presentation_date=args.date.isoformat(),
                  status='running', results=[])
    report_path = args.output_dir / 'verification.json'
    save(report_path, report)
    try:
        with httpx.Client(base_url='http://localhost:8000', timeout=30) as client:
            health = client.get('/health')
            health.raise_for_status()
            report['environment'] = health.json()
            assert report['environment']['executor'] == 'n8n'
            assert report['environment']['ai_enabled'] is True
            db = client.get('/db-health')
            db.raise_for_status()
            report['database'] = db.json()
            modes = ('presentation', 'dinner', 'week', 'plan_b') if args.varied else ('event', 'week', 'packing', 'plan_b')
            for mode in modes:
                count = 1 if mode in ('event', 'presentation', 'dinner') else 3
                events = [dict(id=f'activity-{i+1}', title=f'Suivi 14 octobre — {("Cours", "Travail", "Dîner")[i]}',
                               date=(args.date + timedelta(days=i)).isoformat(), city='Tunis',
                               occasion=('university', 'work', 'dinner')[i], outdoor=False,
                               manual_weather=dict(temperature_c=22, rain_probability=10, wind_kph=10))
                          for i in range(count)]
                payload = dict(mode='packing' if mode == 'plan_b' else mode,
                               catalog_id='demo' if mode == 'plan_b' else 'products', events=events,
                               preferred_styles=['casual', 'minimal'], excluded_item_ids=[],
                               max_pieces=6 if mode == 'plan_b' else 5)
                if args.varied:
                    payload['catalog_id'] = 'products'
                    names = dict(presentation='Présentation du projet — Paris', dinner='Dîner d’anniversaire — Tunis',
                                 week='Semaine active — campus et bureau', plan_b='Week-end à Lyon — valise Plan B')
                    events[0]['title'] = names[mode]
                    if mode == 'presentation':
                        payload['mode'] = 'event'
                        events[0].update(city='Paris', occasion='work',
                            manual_weather=dict(temperature_c=20,rain_probability=10,wind_kph=10))
                        payload['preferred_styles'] = ['classic','minimal']
                        payload['excluded_item_ids'] = ['hf-10499']
                    elif mode == 'dinner':
                        payload['mode'] = 'event'
                        events[0].update(occasion='dinner', date=(args.date+timedelta(days=1)).isoformat(),
                            manual_weather=dict(temperature_c=25,rain_probability=0,wind_kph=8))
                        payload['preferred_styles'] = ['romantic']
                    elif mode == 'week':
                        payload['preferred_styles'] = ['casual','classic','minimal']
                        for i,event in enumerate(events):
                            event['manual_weather']['temperature_c'] = (19,22,25)[i]
                        events[1]['title']='Journée au bureau'
                        events[2].update(title='Sortie entre amis',occasion='casual')
                    else:
                        for i,event in enumerate(events):
                            event.update(city='Lyon',date=(args.date+timedelta(days=i+3)).isoformat(),occasion=('casual','casual','dinner')[i])
                        events[1]['title']='Déjeuner en ville'
                        events[2]['title']='Dîner du voyage'
                if mode == 'plan_b':
                    payload['packing_scenarios'] = [dict(id=scenario_id, label=label,
                        weather_by_event={e['id']: weather for e in events})
                        for scenario_id, label, weather in (
                            ('cold', 'Temps plus froid — simulation', dict(temperature_c=14 if args.varied else 8, rain_probability=0, wind_kph=20)),
                            ('rain', 'Temps pluvieux — simulation', dict(temperature_c=20, rain_probability=80, wind_kph=25)))]
                save(args.output_dir / f'{mode}-request.json', payload)
                started = time.perf_counter()
                response = client.post('/api/planner/jobs', json=payload)
                response.raise_for_status()
                job_id = response.json()['id']
                record = dict(mode=mode, job_id=job_id, status='running')
                report['results'].append(record)
                save(report_path, report)
                print(json.dumps(dict(mode=mode, job_id=job_id, status='launched')), flush=True)
                previous = None
                while time.perf_counter() - started < args.timeout:
                    response = client.get(f'/api/planner/jobs/{job_id}')
                    response.raise_for_status()
                    job = response.json()
                    state = (job['status'], job.get('phase'))
                    if state != previous:
                        print(json.dumps(dict(mode=mode, status=state[0], phase=state[1])), flush=True)
                        previous = state
                    if job['status'] not in ('queued', 'running'):
                        break
                    time.sleep(3)
                else:
                    raise RuntimeError(f'Timeout: {job_id}')
                save(args.output_dir / f'{mode}-job.json', job)
                record['latency_seconds'] = round(time.perf_counter() - started, 3)
                assert job['status'] == 'completed', job.get('error') or job.get('needs_input')
                result = job['result']
                assert result['status'] in ('optimal', 'feasible'), result['constraints']
                assert len(result['assignments']) == count
                assert job['catalog']['id'] == payload['catalog_id']
                assert any(t.get('execution_id') for t in job['trace']), 'No n8n execution'
                assert not any(t.get('event') in ('unavailable', 'disabled', 'invalid_response') for t in job['trace']), 'IA fallback or invalid decision'
                for role in ('context', 'planning'):
                    assert any(t.get('agent') == role and t.get('event') == 'decision' and
                               t.get('action', {}).get('action') == 'finish' for t in job['trace'])
                assert all(c.get('sources') for c in result['contexts']), 'Missing RAG'
                assert all(o['scores']['visual'] is not None for a in result['assignments'] for o in a['options']), 'Missing CLIP'
                if mode in ('packing', 'plan_b'):
                    bag = set(result['packing_item_ids'])
                    assert len(bag) <= payload['max_pieces']
                    record['pieces'] = len(bag)
                if mode == 'plan_b':
                    detail = result['plan_b']
                    assert detail['covered_pairs'] == detail['total_pairs'] == count * 3
                    union = set()
                    for scenario in detail['scenarios']:
                        assert len(scenario['assignments']) == count
                        for assignment in scenario['assignments']:
                            selected = next(o for o in assignment['options'] if o['outfit_id'] == assignment['selected_outfit_id'])
                            union.update(selected['item_ids'])
                            assert all(set(o['item_ids']) <= bag for o in assignment['options'])
                    assert union == bag
                    record['covered_pairs'] = detail['covered_pairs']
                    record['baseline_pieces'] = len(detail['baseline']['packing_item_ids'])
                    record['baseline_covered_pairs'] = detail['baseline']['covered_pairs']
                printed = client.get(f'/api/planner/jobs/{job_id}/print')
                printed.raise_for_status()
                (args.output_dir / f'{mode}-print.html').write_text(printed.text, encoding='utf-8')
                exported = client.get(f'/api/planner/jobs/{job_id}/export')
                exported.raise_for_status()
                save(args.output_dir / f'{mode}-export.json', exported.json())
                reloaded = client.get(f'/api/planner/jobs/{job_id}')
                reloaded.raise_for_status()
                assert reloaded.json()['result'] == result
                record.update(status='passed', strict_ai_pass=True, solver_status=result['status'],
                              persistence_read_verified=True, print_and_export_verified=True)
                save(report_path, report)
                print(json.dumps(record), flush=True)
        report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error=f'{type(error).__name__}: {error}')
        save(report_path, report)
        raise
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    save(report_path, report)
    print(json.dumps(dict(status='passed', report=str(report_path))), flush=True)


if __name__ == '__main__':
    main()
