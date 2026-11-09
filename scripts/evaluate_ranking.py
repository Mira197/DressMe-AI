"""Compare the real CLIP contribution against the nonvisual ranking baseline."""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")


def ranking_metrics(ids: list[str], relevant: list[str]) -> dict:
    wanted = set(relevant)
    hits = [int(identifier in wanted) for identifier in ids[:3]]
    dcg = sum(hit / math.log2(index + 2) for index, hit in enumerate(hits))
    ideal = sum(1 / math.log2(index + 2) for index in range(min(3, len(wanted))))
    return {"recall_at_3": len(set(ids[:3]) & wanted) / len(wanted),
            "ndcg_at_3": dcg / ideal if ideal else 0.0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "ranking_evaluation.json")
    args = parser.parse_args()
    from ai.vision.planner_visual import VisualScorer
    from backend.app.planner.catalog import get_garments, get_outfits
    from backend.app.planner.engine import plan
    from backend.app.planner.schemas import PlannerRequest

    scenarios = json.loads((ROOT / "data" / "evaluation" / "ranking_scenarios.json").read_text(encoding="utf-8"))
    report = {"measured_at": datetime.now(timezone.utc).isoformat(), "status": "running",
              "annotation_status": "project_demo_annotations_human_review_pending",
              "limitations": ["Ten synthetic scenarios; relevance annotations require human review.",
                              "Existing demo illustration labels are not visually verified.",
                              "This ablation measures changes, not proof that CLIP improves recommendations."],
              "baseline_weights": {"occasion": 35 / 85, "weather": 30 / 85, "preferences": 20 / 85},
              "with_clip_weights": {"occasion": .35, "weather": .30, "preferences": .20, "visual": .15},
              "results": []}
    scorer = VisualScorer(cache_dir=ROOT / ".cache" / "dressme")
    try:
        events = [{"id": row["id"], "occasion": row["occasion"], "preferred_styles": row["preferred_styles"]}
                  for row in scenarios]
        started = perf_counter()
        visual = scorer.score_outfits(get_garments(), get_outfits(), events)
        report["clip_elapsed_seconds"] = round(perf_counter() - started, 4)
        report["clip_evidence"] = scorer.last_evidence
        for row in scenarios:
            request = PlannerRequest(mode="event", events=[{"id": row["id"], "title": row["title"],
                "date": "2026-10-15", "city": "Tunis", "occasion": row["occasion"]}],
                preferred_styles=row["preferred_styles"], excluded_item_ids=row.get("excluded_item_ids", []))
            contexts = [{"event_id": row["id"], "weather": {"temperature_c": row["temperature_c"],
                "rain_probability": 0, "wind_kph": 5, "source": "manual_evaluation_fixture"}}]
            result = {"id": row["id"], "title": row["title"], "relevant_outfit_ids": row["relevant_outfit_ids"]}
            for label, scores in (("without_clip", None), ("with_clip", visual)):
                started = perf_counter()
                outcome = plan(request, contexts, scores)
                options = outcome["assignments"][0]["options"] if outcome["assignments"] else []
                ids = [option["outfit_id"] for option in options]
                result[label] = {"status": outcome["status"], "outfit_ids": ids, "options": options,
                    "latency_seconds": round(perf_counter() - started, 4),
                    **ranking_metrics(ids, row["relevant_outfit_ids"])}
            result["top_1_changed"] = result["without_clip"]["outfit_ids"][:1] != result["with_clip"]["outfit_ids"][:1]
            report["results"].append(result)
        report["summary"] = {label: {metric: sum(row[label][metric] for row in report["results"]) / len(scenarios)
            for metric in ("recall_at_3", "ndcg_at_3")} for label in ("without_clip", "with_clip")}
        report["summary"]["top_1_changes"] = sum(row["top_1_changed"] for row in report["results"])
        report["status"] = "complete"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": report["status"], "report": str(args.output), "summary": report.get("summary"),
                      "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
