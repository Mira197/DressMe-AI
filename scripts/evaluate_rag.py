"""Measure document-level Recall@5 and latency on 20 annotated demo queries."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")


def evaluate(service, queries: list[dict]) -> dict:
    rows = []
    for query in queries:
        started = perf_counter()
        results = service.search(query["query"], top_k=5)
        retrieved = list(dict.fromkeys(result["id"] for result in results))
        relevant = set(query["relevant_source_ids"])
        rows.append({"id": query["id"], "query": query["query"],
                     "relevant_source_ids": sorted(relevant), "retrieved_source_ids": retrieved,
                     "retrieved_chunks": [{"chunk_id": hit["chunk_id"], "id": hit["id"],
                                            "score": hit["score"]} for hit in results],
                     "recall_at_5": len(set(retrieved) & relevant) / len(relevant),
                     "latency_seconds": round(perf_counter() - started, 4)})
    return {"collection": service.collection, "queries": len(rows),
            "mean_recall_at_5": sum(row["recall_at_5"] for row in rows) / len(rows),
            "mean_latency_seconds": sum(row["latency_seconds"] for row in rows) / len(rows),
            "results": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qdrant-url", default=None)
    parser.add_argument("--reindex", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "rag_evaluation.json")
    args = parser.parse_args()
    from ai.rag.service import RagService

    queries = json.loads((ROOT / "data" / "evaluation" / "rag_queries.json").read_text(encoding="utf-8"))
    report = {"measured_at": datetime.now(timezone.utc).isoformat(), "status": "running",
              "annotation_status": "project_demo_annotations_human_review_pending",
              "metric": "document Recall@5 among the five returned chunks; duplicates do not count twice",
              "strategies": {}}
    try:
        for strategy in ("windows", "paragraphs"):
            service = RagService(qdrant_url=args.qdrant_url, collection=f"dressme_knowledge_{strategy}")
            if args.reindex:
                service.index_corpus(strategy)
            report["strategies"][strategy] = evaluate(service, queries)
        report["status"] = "complete"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(args.output),
                      "summary": {key: value["mean_recall_at_5"] for key, value in report["strategies"].items()},
                      "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
