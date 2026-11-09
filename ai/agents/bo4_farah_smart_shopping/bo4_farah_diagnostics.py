"""Opt-in aggregate terminal diagnostics. Never log requests or provider errors."""
import json
import logging
import math
import os


def log_analysis(result, assessment):
    if os.environ.get('BO4_FARAH_DEBUG') != '1':
        return
    # Closed projections: never serialize arbitrary observations or user text.
    payload = {'event':'bo4_analysis','tool_count':len(result.get('tool_results', [])),
               'idea_count':assessment['idea_count'],'exact_image_count':len(assessment['exact_image_ids']),
               'comparable_count':assessment['comparable_count']}
    decision = result.get('decision', {}).get('recommendation')
    if decision in ('buy', 'skip', 'consider', 'insufficient_information'):
        payload['decision'] = decision
    cosines = []
    for observation in result.get('tool_results', []):
        measured = observation.get('result', {})
        for match in measured.get('matches', []) if isinstance(measured, dict) else []:
            value = match.get('cosine_similarity')
            if type(value) in (int, float) and math.isfinite(value) and -1 <= value <= 1:
                cosines.append(value)
    payload['measured_cosines'] = cosines[:12]
    logging.getLogger('uvicorn.error').info('BO4 %s', json.dumps(payload, sort_keys=True))
