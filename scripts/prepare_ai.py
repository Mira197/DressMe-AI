"""Download/load models, index both corpora, and compute real demo image vectors."""

import argparse
import json
from pathlib import Path
import sys
from datetime import datetime, timezone
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rag-only", action="store_true")
    group.add_argument("--clip-only", action="store_true")
    group.add_argument("--models-only", action="store_true", help="Précharger les modèles sans les services Docker")
    parser.add_argument("--qdrant-url", default=None)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "ai_preparation.json")
    args = parser.parse_args()
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "status": "running"}
    started = perf_counter()
    try:
        if args.models_only:
            from ai.rag.embeddings import E5Embedder
            from ai.vision.clip_model import get_clip_model, get_clip_processor
            vectors = E5Embedder().encode(["Préparer une tenue pour un voyage"], kind="query")
            get_clip_model()
            get_clip_processor()
            report["models"] = {"e5_dimensions": len(vectors[0]), "clip_loaded": True}
        if not args.clip_only and not args.models_only:
            from ai.rag.service import RagService

            rag = RagService(qdrant_url=args.qdrant_url)
            report["rag"] = [rag.index_corpus(strategy) for strategy in ("windows", "paragraphs")]
        if not args.rag_only and not args.models_only:
            from ai.vision.planner_visual import VisualScorer
            from backend.app.planner.catalog import get_garments, get_outfits

            scorer = VisualScorer(cache_dir=ROOT / ".cache" / "dressme")
            events = [{"id": occasion, "occasion": occasion} for occasion in
                      ("university", "work", "casual", "dinner", "formal", "outdoor")]
            scores = scorer.score_outfits(get_garments(), get_outfits(), events)
            report["clip"] = {"evidence": scorer.last_evidence, "scores": scores}
        report["status"] = "complete"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["cause_type"] = type(exc.__cause__ or exc).__name__
    report["elapsed_seconds"] = round(perf_counter() - started, 3)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
