"""Compare recorded end-to-end runs; no model calls or edits to saved plans."""
import argparse
import json
from pathlib import Path

from backend.app.planner.performance import treatment_times
from backend.app.planner.explanations import allowed_explanations


def business_result(job):
    result = job['result']
    # Explanations and retrieved passages may change with prompts; numerical
    # decisions must not. Solver wall-clock statistics are not quality metrics.
    return {key: result.get(key) for key in ('status', 'assignments', 'packing_item_ids', 'constraints', 'variety', 'plan_b')}


def compare(before, after):
    if before.get('status') != 'complete' or after.get('status') != 'complete':
        return dict(status='not_comparable', results=[],
                    reason='Both end-to-end runs must complete before a speed comparison is valid.',
                    before_status=before.get('status'), after_status=after.get('status'),
                    after_error=after.get('error'))
    if {r['mode'] for r in before['results']} != {r['mode'] for r in after['results']}:
        return dict(status='not_comparable', results=[], reason='Both runs must cover the same modes.')
    rows = []
    for old in before['results']:
        new = next(row for row in after['results'] if row['mode'] == old['mode'])
        job = new['job']
        trace = job['trace']
        old_sources = {s['id'] for c in old['job']['result'].get('contexts', []) for s in c['sources']}
        new_sources = {s['id'] for c in job['result'].get('contexts', []) for s in c['sources']}
        explanations = {role: [t['action']['explanation'] for t in trace if t.get('agent') == role and
            t.get('event') == 'decision' and t['action']['action'] == 'finish'] for role in ('context', 'planning')}
        context_text = ' '.join(explanations['context']).casefold()
        manual = all(c['weather']['source'] == 'manual' for c in job['result'].get('contexts', []))
        language_checks = dict(
            manual_weather_labeled=not manual or ('manuell' in context_text and 'prévoit' not in context_text and 'prévision' not in context_text),
            complete_sentences=all(text.strip().endswith(('.', '!', '?', '…')) for texts in explanations.values() for text in texts),
            both_agents_explained=all(explanations.values()))
        context_result = dict(contexts=job['result'].get('contexts', []), needs_input=job.get('needs_input', []))
        language_checks['controlled_summaries_match_facts'] = all(
            text in allowed_explanations(role, job['request'], context_result if role == 'context' else job['result'])
            for role, texts in explanations.items() for text in texts)
        rows.append(dict(mode=old['mode'], before_seconds=old['latency_seconds'], after_seconds=new['latency_seconds'],
            reduction_percent=round(100*(1-new['latency_seconds']/old['latency_seconds']), 2),
            same_request=old['job']['request'] == job['request'],
            same_catalog=old['job']['catalog'] == job['catalog'],
            same_business_result=business_result(old['job']) == business_result(job),
            no_agent_fallback=not any(t.get('event') in ('unavailable', 'disabled') for t in trace),
            invalid_responses=sum(t.get('event') == 'invalid_response' for t in trace),
            sources_before=sorted(old_sources), sources_after=sorted(new_sources),
            treatments_seconds=treatment_times(trace),
            explanations=explanations, language_checks=language_checks,
            llm_attempts=[t for t in trace if t.get('event') == 'llm_attempt']))
    valid = all(r['same_request'] and r['same_catalog'] and r['same_business_result'] and r['no_agent_fallback'] and
                all(r['language_checks'].values()) for r in rows)
    return dict(status='passed' if valid else 'review_required', results=rows,
        limitations=['One observation per mode; not a statistical benchmark.',
                     'Compare warm services: exclude explicit warm-up jobs, and record cold/warm state.',
                     'The saved baseline precedes a Windows reboot; runs were not randomized or repeated in one session.',
                     'Manual weather isolates model cost; network weather latency is not benchmarked.',
                     'Retrieved passages can differ; retrieval Recall@5 was not re-evaluated in this speed experiment.',
                     'v6 explanations are controlled factual choices, not free stylistic descriptions.',
                     'Same business decisions do not prove equal explanation quality; review explanations and retrieved passages.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = compare(json.loads(args.before.read_text(encoding='utf-8')), json.loads(args.after.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True))
    raise SystemExit(0 if report['status'] == 'passed' else 1)
