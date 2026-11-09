from copy import deepcopy
from datetime import date, timedelta
from itertools import product

import pytest
from pydantic import ValidationError

from backend.app.planner import engine
from backend.app.planner.catalog import get_garments, get_outfits
from backend.app.planner.engine import plan
from backend.app.planner.schemas import PlannerRequest


def event(identifier="event-1", day=0, **overrides):
    data = {"id": identifier, "title": "Cours", "date": (date(2026, 10, 12) + timedelta(days=day)).isoformat(), "city": "Tunis", "occasion": "university"}
    return data | overrides


def request(mode="event", events=None, **overrides):
    return PlannerRequest.model_validate({"mode": mode, "events": events or [event()]} | overrides)


def contexts(req, **weather):
    return [{"event_id": activity.id, "weather": {"temperature_c": 20.0, "rain_probability": 0.0, "wind_kph": 5.0, "source": "manual"} | weather, "sources": []} for activity in req.events]


class FixtureProvider:
    def __init__(self, garments=None, outfits=None):
        self.garments = garments if garments is not None else get_garments()
        self.outfits = outfits if outfits is not None else get_outfits()

    def get_garments(self):
        return deepcopy(self.garments)

    def get_outfits(self):
        return deepcopy(self.outfits)


def test_catalog_has_complete_unique_outfits_using_only_original_ids():
    garments = {garment["id"]: garment for garment in get_garments()}
    outfits = get_outfits()
    assert set(garments) == {"blazer", "shirt", "dress", "jeans", "cardigan", "sneakers", "bag", "trousers"}
    assert len(outfits) == 12
    assert len({tuple(sorted(outfit["item_ids"])) for outfit in outfits}) == 12
    assert all(engine._valid_items(outfit, garments) is None for outfit in outfits)
    garments["shirt"]["available"] = False
    assert next(garment for garment in get_garments() if garment["id"] == "shirt")["available"]


@pytest.mark.parametrize("payload", [
    {"mode": "event", "events": [event("a"), event("b", 1)]},
    {"mode": "week", "events": [event("a"), event("a", 1)]},
    {"mode": "week", "events": [event("a"), event("b"), event("c")]},
    {"mode": "packing", "events": [event("a"), event("b", 7)]},
    {"mode": "event", "events": [event(city=" ")]},
    {"mode": "event", "events": [event(title="x" * 101)]},
    {"mode": "event", "events": [event()], "unexpected": True},
    {"mode": "event", "events": [event()], "max_pieces": 0},
    {"mode": "event", "events": [event()], "max_pieces": 3.5},
    {"mode": "event", "events": [event(manual_weather={"temperature_c": 20, "rain_probability": 101, "wind_kph": 1})]},
    {"mode": "event", "events": [event(manual_weather={"temperature_c": float("nan"), "rain_probability": 0, "wind_kph": 1})]},
])
def test_requests_reject_ambiguous_or_invalid_input(payload):
    with pytest.raises(ValidationError):
        PlannerRequest.model_validate(payload)


def test_calendar_accepts_two_activities_per_day_for_exactly_seven_days():
    req = request("week", [event(f"day-{day}-{slot}", day) for day in range(7) for slot in range(2)])
    assert len(req.events) == 14


def test_event_returns_sorted_top_three_with_transparent_missing_visual():
    req = request()
    result = plan(req, contexts(req))
    options = result["assignments"][0]["options"]
    assert result["status"] == "optimal"
    assert len(options) == 3
    assert [option["score"] for option in options] == sorted([option["score"] for option in options], reverse=True)
    for option in options:
        scores = option["scores"]
        assert scores["visual"] is None
        assert option["score"] == round((0.35 * scores["occasion"] + 0.3 * scores["weather"] + 0.2 * scores["preferences"]) / 0.85, 2)
        assert any("85 %" in reason for reason in option["reasons"])


def test_real_visual_scores_use_full_weights():
    req = request()
    result = plan(req, contexts(req), {"event-1": {outfit["id"]: 80.0 for outfit in get_outfits()}})
    for option in result["assignments"][0]["options"]:
        scores = option["scores"]
        assert scores["visual"] == 80
        assert option["score"] == round(sum(engine.WEIGHTS[key] * value for key, value in scores.items()), 2)


def test_unknown_exclusions_do_not_silently_disappear():
    req = request(excluded_item_ids=["imaginary-shoes"])
    result = plan(req, contexts(req))
    assert result["status"] == "infeasible"
    assert "imaginary-shoes" in result["constraints"][0]


def test_unavailable_essential_garment_prevents_all_assignments():
    provider = FixtureProvider()
    next(item for item in provider.garments if item["id"] == "sneakers")["available"] = False
    req = request()
    result = plan(req, contexts(req), wardrobe_provider=provider)
    assert result["status"] == "infeasible"
    assert result["assignments"] == []
    assert any("indisponibles" in reason for reason in result["constraints"])


def test_excluded_garments_are_removed_from_every_option():
    req = request("week", [event("a"), event("b", 1)], excluded_item_ids=["shirt"])
    result = plan(req, contexts(req))
    assert result["status"] == "optimal"
    assert all("shirt" not in option["item_ids"] for assignment in result["assignments"] for option in assignment["options"])


@pytest.mark.parametrize("weather", [
    {"temperature_c": 4}, {"temperature_c": 37},
    {"rain_probability": 70}, {"temperature_c": 10, "wind_kph": 50},
])
def test_outdoor_weather_constraints_are_hard(weather):
    req = request(events=[event(outdoor=True)])
    result = plan(req, contexts(req, **weather))
    assert result["status"] == "infeasible"
    assert result["constraints"]


def test_missing_formal_footwear_is_not_hallucinated():
    req = request(events=[event(occasion="formal")])
    result = plan(req, contexts(req))
    assert result["status"] == "infeasible"
    assert any("formelle" in reason for reason in result["constraints"])


def test_invalid_provider_candidate_is_rejected_without_inventing_items():
    outfits = get_outfits()[:1]
    outfits[0]["item_ids"].append("heels")
    provider = FixtureProvider(outfits=outfits)
    req = request()
    result = plan(req, contexts(req), outfit_provider=provider)
    assert result["status"] == "infeasible"
    assert any("heels" in reason for reason in result["constraints"])


def test_partial_calendar_is_not_presented_as_complete():
    req = request("week", [event("a"), event("b", 1, occasion="formal")])
    result = plan(req, contexts(req))
    assert result["status"] == "infeasible"
    assert result["assignments"] == []
    assert any("b :" in reason for reason in result["constraints"])


def test_week_penalises_each_reuse_after_first():
    outfits = get_outfits()[:2]
    outfits[1]["temperature_min_c"] = outfits[0]["temperature_min_c"]
    outfits[1]["temperature_max_c"] = outfits[0]["temperature_max_c"]
    provider = FixtureProvider(outfits=outfits)
    req = request("week", [event("a"), event("b", 1), event("c", 2)])
    result = plan(req, contexts(req), outfit_provider=provider)
    assert len({assignment["selected_outfit_id"] for assignment in result["assignments"]}) == 2
    assert all(len(assignment["options"]) == 2 for assignment in result["assignments"])
    assert result["solver"]["objective_value"] == pytest.approx(3 * result["assignments"][0]["options"][0]["score"] - 15)


def test_packing_has_full_coverage_and_exact_piece_list():
    req = request("packing", [event("a"), event("b", 1, occasion="dinner"), event("c", 2)], max_pieces=5)
    result = plan(req, contexts(req))
    assert result["status"] == "optimal"
    assert len(result["assignments"]) == 3
    selected_items = set()
    for assignment in result["assignments"]:
        selected = next(option for option in assignment["options"] if option["outfit_id"] == assignment["selected_outfit_id"])
        selected_items.update(selected["item_ids"])
        assert all(set(option["item_ids"]) <= set(result["packing_item_ids"]) for option in assignment["options"])
    assert selected_items == set(result["packing_item_ids"])
    assert len(selected_items) <= 5


def test_impossible_piece_limit_is_reported_as_infeasible():
    req = request("packing", max_pieces=2)
    result = plan(req, contexts(req))
    assert result["status"] == "infeasible"
    assert result["solver"]["status"] == "INFEASIBLE"
    assert result["packing_item_ids"] == []


def test_packing_lexicographic_objective_matches_exhaustive_search():
    outfits = get_outfits()[:3]
    provider = FixtureProvider(outfits=outfits)
    req = request("packing", [event("a"), event("b", 1, occasion="work")], preferred_styles=["classic"], max_pieces=5)
    result = plan(req, contexts(req), outfit_provider=provider)
    options = []
    for activity, context in zip(req.events, contexts(req)):
        single = request(events=[activity.model_dump()], preferred_styles=req.preferred_styles)
        options.append(plan(single, [context], outfit_provider=provider)["assignments"][0]["options"])
    all_combinations = [(-len(set(item for option in combination for item in option["item_ids"])), round(sum(option["score"] for option in combination), 2)) for combination in product(*options)]
    expected = max(pair for pair in all_combinations if -pair[0] <= req.max_pieces)
    selected = [next(option for option in assignment["options"] if option["outfit_id"] == assignment["selected_outfit_id"]) for assignment in result["assignments"]]
    actual = (-len(result["packing_item_ids"]), round(sum(option["score"] for option in selected), 2))
    assert actual == expected


def test_weather_is_required_and_contexts_cannot_be_mixed():
    req = request()
    with pytest.raises(ValueError, match="Météo manquante"):
        plan(req, [{"event_id": "event-1", "weather": None}])
    with pytest.raises(ValueError, match="contexte unique"):
        plan(req, contexts(req) * 2)
    with pytest.raises(ValueError, match="hors limites"):
        plan(req, contexts(req, rain_probability=-1))


class TimedOutSolver:
    def Solve(self, model):
        from ortools.sat.python import cp_model
        return cp_model.UNKNOWN

    def StatusName(self, status):
        return "UNKNOWN"

    def WallTime(self):
        return 0.0


def test_unknown_solver_status_is_not_reported_as_infeasible(monkeypatch):
    monkeypatch.setattr(engine, "_solver", lambda seconds: TimedOutSolver())
    req = request("week")
    result = plan(req, contexts(req))
    assert result["status"] == "unknown"
    assert result["solver"]["status"] == "UNKNOWN"
    assert result["assignments"] == []


def test_packing_keeps_feasible_solution_if_tiebreak_solver_times_out(monkeypatch):
    real_solver = engine._solver
    calls = []

    def first_real_then_timeout(seconds):
        calls.append(True)
        return real_solver(seconds) if len(calls) == 1 else TimedOutSolver()

    monkeypatch.setattr(engine, "_solver", first_real_then_timeout)
    req = request("packing")
    result = plan(req, contexts(req))
    assert result["status"] == "feasible"
    assert result["solver"]["piece_optimisation_status"] == "OPTIMAL"
    assert result["solver"]["score_optimisation_status"] == "UNKNOWN"
    assert len(result["assignments"]) == 1
    assert result["packing_item_ids"]
