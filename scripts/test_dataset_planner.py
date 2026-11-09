"""Exercise BO6 with cached real product photos and explicit fixture constraints."""
from datetime import datetime, timezone
import json
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')


def main():
    import torch
    torch.set_num_threads(4)
    from ai.vision.planner_visual import VisualScorer
    from backend.app.planner.engine import plan
    from backend.app.planner.schemas import PlannerRequest
    manifest = json.loads((ROOT / '.cache/public-datasets/products/manifest.json').read_text())
    categories = dict(shirt='top', tshirt='top', jeans='bottom', trousers='bottom',
                      skirt='bottom', dress='dress', shoe='shoes', bag='accessory')
    garments = []
    for label, category in categories.items():
        sample = next(s for s in manifest['samples'] if s['label'] == label)
        garments.append(dict(id=label, name=sample['title'], category=category,
            available=True, styles=['casual'], image_path=str(ROOT / sample['image_path']),
            source_id=sample['source_id'], source_dataset=manifest['dataset']))
    outfits = []
    for top in ('shirt', 'tshirt'):
        for bottom in ('jeans', 'trousers', 'skirt'):
            for bag in (False, True):
                identifier = f'{top}-{bottom}' + ('-bag' if bag else '')
                outfits.append(dict(id=identifier, name=identifier,
                    item_ids=[top, bottom, 'shoe'] + (['bag'] if bag else []),
                    styles=['casual'], occasions=['university', 'casual', 'dinner'] + (['work'] if top == 'shirt' else []),
                    temperature_min_c=18, temperature_max_c=28, formal_appropriate=False))
    outfits.append(dict(id='dress-shoe', name='dress-shoe', item_ids=['dress', 'shoe'],
        styles=['casual'], occasions=['casual', 'dinner'], temperature_min_c=18,
        temperature_max_c=28, formal_appropriate=False))

    class Fixtures:
        def get_garments(self):
            return garments
        def get_outfits(self):
            return outfits

    fixture = Fixtures()
    events = [dict(id=f'e{i}', title=occasion, date=f'2026-10-{11+i}', city='Tunis',occasion=occasion)
              for i, occasion in enumerate(('university','work','dinner'))]
    contexts = [dict(event_id=e['id'], weather=dict(temperature_c=22, rain_probability=0,
                  wind_kph=10, source='manual_test_fixture')) for e in events]
    scorer = VisualScorer(cache_dir=ROOT / '.cache/dataset-planner')
    scores = scorer.score_outfits(garments, outfits, events)
    results = []
    for mode, maximum, exclude, expected in [('event',3,[],False), ('week',3,[],False),
        ('packing',3,[],False), ('packing',1,[],True), ('event',3,['shoe'],True)]:
        selected_events = events[:1] if mode == 'event' else events
        request = PlannerRequest(mode=mode,events=selected_events,max_pieces=maximum,excluded_item_ids=exclude)
        ids = {event['id'] for event in selected_events}
        selected_contexts = [context for context in contexts if context['event_id'] in ids]
        outcome = plan(request,selected_contexts,scores,wardrobe_provider=fixture,outfit_provider=fixture)
        if expected:
            assert outcome['status'] == 'infeasible', outcome
        else:
            assert len(outcome['assignments']) == len(selected_events), outcome
            if mode == 'packing':
                assert len(outcome['packing_item_ids']) <= maximum
        results.append(dict(mode=mode,max_pieces=maximum,excluded_item_ids=exclude,passed=True,result=outcome))
    report = dict(status='complete',measured_at=datetime.now(timezone.utc).isoformat(),
        dataset=manifest['dataset'], revision=manifest['revision'],garments=garments,
        candidate_outfits=len(outfits),model=scorer.last_evidence['model'],results=results,
        limitation='Dataset supplies real photos, product IDs and categories only. Outfit combinations, occasions and thermal ranges are manual test fixtures, not dataset ground truth. Tests exercise the Python planner and real CLIP, not n8n/LLM or user recommendation quality.')
    path = ROOT / 'artifacts/dataset_planner_test.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(status='complete',passed=len(results),report=str(path))))


if __name__ == '__main__':
    main()
