"""Inspect before/after prompt sizes using recorded facts, without model inference.

This is NOT a latency or language-quality benchmark. Model replies are explicit
controlled fixtures so only the input construction can be compared offline.
"""
import argparse
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path

from backend.app.planner.agents import AgentAction, BoundedAgent, decision_schema


class CaptureModel:
    def __init__(self, tool, query):
        self.tool, self.query, self.messages = tool, query, []
        self.schemas = []

    async def action(self, messages, **kwargs):
        self.messages.append(deepcopy(messages))
        self.schemas.append(decision_schema(kwargs.get('allowed_action'), kwargs.get('source_ids'), kwargs.get('explanations')))
        return AgentAction(action=self.tool, query=self.query) if len(self.messages) == 1 else AgentAction(
            action='finish', explanation='Réponse contrôlée : aucune inférence exécutée.')


async def inspect(report):
    rows = []
    for record in report['results']:
        job = record['job']
        request, result = job['request'], job['result']
        sources = list({s['id']: s for c in result['contexts'] for s in c['sources']}.values())
        query = next(t['action']['query'] for t in job['trace'] if t.get('agent') == 'context' and
                     t.get('event') == 'decision' and t['action']['action'] == 'collect_context')
        for role in ('context', 'planning'):
            tool_name = 'collect_context' if role == 'context' else {
                'event': 'rank_outfits', 'week': 'schedule_week', 'packing': 'optimize_packing'}[request['mode']]
            tool_result = dict(contexts=result['contexts'], needs_input=[], warnings=[]) if role == 'context' else result
            original = deepcopy(tool_result)
            async def tool(_query):
                return deepcopy(tool_result)
            counts = {}
            for profile in ('before', 'after'):
                model = CaptureModel(tool_name, query if role == 'context' else '')
                await BoundedAgent(role, model, compact=profile == 'after').run(request, tool_name,
                    tool, [], sources=sources if role == 'planning' else [])
                counts[profile] = [sum(len(m['content']) for m in turn) + len(json.dumps(schema,
                    ensure_ascii=False, separators=(',', ':'))) for turn, schema in zip(model.messages, model.schemas)]
            assert tool_result == original, 'Prompt construction modified recorded business results'
            rows.append(dict(mode=request['mode'], agent=role, before_characters=counts['before'],
                after_characters=counts['after'], reduction_percent=round(
                    100*(1-sum(counts['after'])/sum(counts['before'])), 2)))
    return dict(measured_at=datetime.now(timezone.utc).isoformat(),
        methodology='Message-content plus JSON-schema character inspection on recorded facts; controlled model replies; NO LLM inference.',
        status='complete', results=rows,
        limitations=['Characters are not tokenizer token counts.', 'Smaller prompts do not prove lower latency or equal language quality.',
                     'Full end-to-end timing after optimization remains necessary.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = asyncio.run(inspect(json.loads(args.baseline.read_text(encoding='utf-8'))))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True))
