"""A standalone printable view of saved choices; no LLM or recalculation."""
from html import escape
from urllib.parse import urlsplit


def printable(job):
    e = lambda value: escape(str(value), quote=True)
    result, request = job['result'], job['request']
    status = {'optimal': 'Solution optimale', 'feasible': 'Solution réalisable'}.get(result['status'], result['status'])
    clothes = {item['id']: item for item in job['catalog']['garments']}
    contexts = {item['event_id']: item for item in result.get('contexts', [])}
    assignments = {item['event_id']: item for item in result['assignments']}
    def piece(identifier):
        garment = clothes.get(identifier, {'name': identifier})
        url = garment.get('image_url', '')
        parsed = urlsplit(url)
        safe = (parsed.scheme in ('http', 'https') and not parsed.username and not parsed.password) or (url.startswith('/api/planner/catalog/') and not parsed.netloc)
        photo = f'<img src="{e(url)}" alt="{e(garment["name"])}">' if safe else ''
        return f'<span class="piece">{photo}<span>{e(garment["name"])}</span></span>'
    rows = []
    for event in sorted(request['events'], key=lambda item: item['date']):
        assignment = assignments[event['id']]
        selected = next(item for item in assignment['options'] if item['outfit_id'] == assignment['selected_outfit_id'])
        context = contexts.get(event['id'], {})
        weather = context.get('weather', {})
        weather_text = f'{weather["temperature_c"]} °C · pluie {weather["rain_probability"]} % · vent {weather["wind_kph"]} km/h' if weather else 'Météo non enregistrée'
        origin = 'Météo saisie manuellement' if weather.get('source') == 'manual' else weather.get('source', '')
        sources = ', '.join(dict.fromkeys(source['id'] for source in context.get('sources', [])))
        rows.append(f'<article><h2>{e(event["date"])} — {e(event["title"])}</h2><p>{e(event["city"])} · {e(weather_text)} · {e(origin)}</p><h3>{e(selected["name"])}</h3><div class="pieces">{"".join(piece(item) for item in selected["item_ids"])}</div><p>Score indicatif : {e(selected["score"])} / 100</p><small>Conseils retrouvés : {e(sources or "aucun")}</small></article>')
    packing = ''
    if request['mode'] == 'packing':
        checked = set(job.get('packed_item_ids', []))
        packing = '<section><h2>Liste de valise</h2><p>Chaussures et accessoires inclus · lavage non modélisé.</p><ul>' + ''.join(f'<li>{"☑" if item in checked else "☐"} {e(clothes.get(item, {}).get("name", item))}</li>' for item in result['packing_item_ids']) + '</ul></section>'
    plan_b = ''
    if result.get('plan_b'):
        detail = result['plan_b']
        baseline = detail['baseline']
        plan_b = f'<section><h2>Valise Plan B</h2><p>Deux simulations météo manuelles, pas des prévisions. Couverture : {e(detail["covered_pairs"])} / {e(detail["total_pairs"])} couples activité/scénario. Plages de confort annotées requises ; aucune garantie sur la météo réelle.</p><p>Valise minimale pour le scénario principal : {e(len(baseline["packing_item_ids"])) if baseline["assignments"] else "non calculée"} pièces. Cette comparaison n’est pas la liste à emporter.</p></section>'
        for scenario in detail['scenarios'][1:]:
            for assignment in scenario['assignments']:
                event = next(event for event in request['events'] if event['id'] == assignment['event_id'])
                selected = next(o for o in assignment['options'] if o['outfit_id'] == assignment['selected_outfit_id'])
                weather = scenario['weather_by_event'][event['id']]
                plan_b += f'<article><h2>{e(scenario["label"])} — {e(event["date"])} — {e(event["title"])}</h2><p>Simulation manuelle : {e(weather["temperature_c"])} °C · pluie {e(weather["rain_probability"])} % · vent {e(weather["wind_kph"])} km/h</p><h3>{e(selected["name"])}</h3><div class="pieces">{"".join(piece(item) for item in selected["item_ids"])}</div></article>'
    warnings = ''.join(f'<li>{e(warning)}</li>' for warning in result.get('warnings', []))
    return f'''<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DressMe — mon planning</title>
<style>body{{font:15px system-ui;color:#39272c;max-width:960px;margin:30px auto;padding:0 24px}}h1,h2,h3{{color:#713347}}h2{{font-size:19px}}article,section{{border:1px solid #ddcbd0;padding:18px;margin:18px 0;border-radius:10px;break-inside:avoid}}.pieces{{display:flex;flex-wrap:wrap;gap:18px}}.piece{{display:grid;gap:6px;max-width:130px}}img{{width:100px;height:115px;object-fit:contain}}small,footer{{color:#65545b}}@page{{size:A4;margin:16mm}}@media print{{body{{padding:0;margin:0;font-size:11pt}}.print-help{{display:none}}a{{color:inherit}}}}</style>
<p class="print-help">Utilisez Ctrl+P pour imprimer ou choisir « Enregistrer au format PDF » dans votre navigateur. Cette fiche reprend les choix sauvegardés.</p><h1>{e(job.get("display_name") or "DressMe — mon planning")}</h1><p>Plan : {e(job['id'])} · état : {e(status)}</p><p>Garde-robe : {e(job['catalog']['name'])}. {'Catalogue d’exemple.' if job['catalog'].get('demo', True) else ''}</p>{packing}{''.join(rows)}{plan_b}<ul>{warnings}</ul><footer>Scores et températures de confort indicatifs.</footer></html>'''
