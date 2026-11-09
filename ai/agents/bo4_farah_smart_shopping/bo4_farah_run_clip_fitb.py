"""Run from repository root with python -B -m ...bo4_farah_run_clip_fitb.

Strict offline loading through the BO4 API bridge and unchanged shared model. No downloads.
"""
import os
import json


def main():
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    from .data.bo4_farah_dataset_validator import BO4_ROOT
    from .scoring.bo4_farah_clip_fitb_baseline import rank_sample
    output = BO4_ROOT / 'bo4_farah_clip_fitb_results.json'
    if output.exists():
        raise SystemExit('Results already exist; no overwrite')
    try:
        from .vision.bo4_farah_clip_adapter import OfflineClipEncoder, MODEL_NAME
        encoder = OfflineClipEncoder().load()
        model = encoder.model
    except (OSError, ImportError, RuntimeError) as error:
        raise SystemExit('CLIP unavailable offline: '+type(error).__name__) from None
    index = BO4_ROOT / 'data/bo4_farah_polyvore_compatibility_sample/bo4_farah_compatibility_sample_index.json'
    import time
    started = time.perf_counter()
    result = rank_sample(index, encoder)
    result['inference_seconds_observed'] = time.perf_counter()-started
    import torch
    import transformers
    result.update(model_name=MODEL_NAME, model_revision=getattr(model.config, '_commit_hash', None),
                  device=str(encoder.device), torch_version=torch.__version__, transformers_version=transformers.__version__,
                  model_snapshot_revision=encoder.snapshot.name if encoder.snapshot else None,
                  feature_adapter='projected_pooler_output_or_tensor_then_L2')
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    for q in result['questions']:
        print(q['question_id']+': '+', '.join(f"{r['rank']}. {r['letter']}={r['cosine_similarity']:.6f}" for r in q['ranking'])
              +f" | source {q['source_answer']}: rank {q['source_answer_rank']}")
    print('Distinct images encoded:', result['encoded_distinct_images'])
    print('Exploratory similarity only; no generalizable compatibility metric.')


if __name__ == '__main__':
    main()
