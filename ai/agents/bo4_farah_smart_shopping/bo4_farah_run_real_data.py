"""Executable real Polyvore walkthrough using the existing agent, offline by default.

The offline driver scripts tool selection only: real files/tools, no autonomous LLM
or simulated ML. --provider groq explicitly activates cloud and requires consent.
"""
import argparse
import json
import os
from pathlib import Path


def diagnose_shared_clip(image_path: str) -> dict:
    """Try the unchanged shared encoder, existing cache only, never download."""
    from .data.bo4_farah_dataset_validator import BO4_ROOT
    cache = BO4_ROOT/'bo4_farah_hf_cache'
    if not cache.is_dir():
        return {'status': 'unavailable', 'reason': 'bo4_model_cache_absent'}
    os.environ['HF_HOME'] = str(cache)
    os.environ['HF_HUB_CACHE'] = str(cache/'bo4_farah_hub')
    os.environ['HF_XET_CACHE'] = str(cache/'bo4_farah_xet')
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    from .bo4_farah_redundancy_tool import shared_clip_encoder
    try:
        vector = shared_clip_encoder(image_path)
        return {'status': 'available', 'dimension': len(vector)}
    except Exception as error:
        return {'status': 'unavailable', 'error_type': type(error).__name__,
                'reason': 'shared_encoder_tensor_API_incompatible' if isinstance(error, AttributeError)
                          and "'BaseModelOutputWithPooling' object has no attribute 'norm'" in str(error)
                          else 'shared_encoder_failed_offline'}


class LocalToolDriver:
    """Technical local driver, not a real LLM. Does not fabricate tool results."""
    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        from langchain_core.messages import AIMessage
        if len(messages) == 2:
            names = ['bo4_farah_wardrobe','bo4_farah_budget','bo4_farah_redundancy','bo4_farah_compatibility']
            return AIMessage(content='', tool_calls=[{'name': name, 'args': {}, 'id': f'local-reference-{i}'}
                                                     for i, name in enumerate(names)])
        if not any(getattr(message, 'name', None) == 'bo4_farah_decision' or
                   any(call.get('name') == 'bo4_farah_decision'
                       for call in getattr(message, 'tool_calls', [])) for message in messages):
            return AIMessage(content='', tool_calls=[{'name': 'bo4_farah_decision', 'args': {},
                                                      'id': 'local-policy-decision'}])
        return AIMessage(content='Local technical walkthrough completed; no LLM inference.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', type=int, default=0, choices=range(5))
    parser.add_argument('--candidate', choices=list('ABCD'), default='A')
    parser.add_argument('--price-tnd', help='Explicit scenario price, NOT a Polyvore merchant price')
    parser.add_argument('--budget-tnd', help='Explicit scenario budget, not inferred')
    parser.add_argument('--provider', choices=['offline','groq'], default='offline')
    parser.add_argument('--diagnose-clip', action='store_true', help='Existing shared model offline diagnostic only')
    parser.add_argument('--encoder', choices=['none','clip'], default='none', help='Explicit real offline CLIP adapter injection')
    args = parser.parse_args()
    os.environ['LANGSMITH_TRACING'] = 'false'
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    from .data.bo4_farah_real_data_adapter import prepare_real_demo
    from .data.bo4_farah_dataset_validator import BO4_ROOT
    from .bo4_farah_agent import BO4FarahAgent
    demo = prepare_real_demo(case_number=args.case, candidate_option=args.candidate,
                             price=args.price_tnd, budget=args.budget_tnd)
    diagnosis = {'status': 'unavailable', 'reason': 'no_compatible_encoder_configured'}
    if args.diagnose_clip:
        diagnosis = diagnose_shared_clip(demo.request.product.image_path)
    encoder = None
    if diagnosis['status'] == 'available':
        from .bo4_farah_redundancy_tool import shared_clip_encoder
        encoder = shared_clip_encoder
    if args.encoder == 'clip':
        from .vision.bo4_farah_clip_adapter import OfflineClipEncoder
        encoder = OfflineClipEncoder()
        try:
            vector = encoder(demo.request.product.image_path)
            import math
            diagnosis = {'status': 'available', 'dimension': len(vector), 'L2_norm': math.hypot(*vector),
                         'device': str(encoder.device), 'adapter': 'bo4_farah_clip_adapter'}
        except Exception as error:
            diagnosis = {'status': 'unavailable', 'error_type': type(error).__name__, 'reason': 'bo4_clip_adapter_failed'}
            encoder = None
    if args.provider == 'groq':
        from .bo4_farah_groq_client import create_groq_model, load_groq_settings
        model = create_groq_model(load_groq_settings())
    else:
        model = LocalToolDriver()
    result = BO4FarahAgent(model=model, reference_context=demo.reference_context, encoder=encoder).run(demo.request)
    def local_item(item):
        return {'item_id': item.product_id, 'category': item.category, 'color': item.color, 'style': item.style,
                'image': Path(item.image_path).relative_to(BO4_ROOT).as_posix()}
    summary = {'mode': 'real_polyvore_local_tools_no_autonomous_LLM' if args.provider == 'offline' else 'real_polyvore_groq',
               'question': demo.reference_context.question_id, 'candidate_option': demo.candidate_option,
               'candidate': local_item(demo.request.product),
               'visible_reference_items': [local_item(m.item) for m in demo.reference_context.visible_items],
               'context_role': demo.reference_context.role, 'personal_wardrobe': None,
               'split': demo.reference_context.split, 'source_revision': demo.reference_context.provenance['source_revision'],
               'sample_index_sha256': demo.reference_context.provenance['sample_index_sha256'],
               'verified_case_images': demo.verified_case_image_count, 'used_distinct_images': demo.used_image_count,
               'monetary_provenance': demo.monetary_provenance,
               'price': None if demo.request.product.price is None else str(demo.request.product.price),
               'clip_diagnostic': diagnosis,
               'tools': [{'name': t['tool_name'], 'status': t['status'],
                          'score': t['result'].get('score'), 'reason': t['result'].get('reason'),
                          'reference_outfit_available': t['result'].get('reference_outfit_available'),
                          'comparison_scope': t['result'].get('comparison_scope'),
                          'matches': t['result'].get('measurement', t['result']).get('matches', []),
                          'error': t['error']} for t in result['tool_results']],
               'decision': result['decision']['recommendation'], 'explanation': result['explanation'],
               'errors': result['errors'], 'source_answer': 'retained_offline_not_disclosed'}
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
