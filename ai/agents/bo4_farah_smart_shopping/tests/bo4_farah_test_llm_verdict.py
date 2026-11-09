"""Tests for bo4_farah_llm_verdict: parser, validator and hard override logic."""
import pytest
from ai.agents.bo4_farah_smart_shopping.bo4_farah_llm_verdict import (
    extract_json_block,
    validate_llm_verdict,
    apply_hard_overrides,
    verdict_to_recommendation,
)


class TestExtractJsonBlock:
    def test_plain_json(self):
        text = '{"verdict": "BUY", "reasoning_summary": "Great item.", "supporting_evidence": [], "concerns": [], "uncertainties": [], "model_and_tool_provenance": []}'
        result = extract_json_block(text)
        assert result is not None
        assert result["verdict"] == "BUY"

    def test_markdown_fenced_json(self):
        text = '```json\n{"verdict": "SKIP", "reasoning_summary": "Too expensive.", "supporting_evidence": [], "concerns": [], "uncertainties": [], "model_and_tool_provenance": []}\n```'
        result = extract_json_block(text)
        assert result is not None
        assert result["verdict"] == "SKIP"

    def test_json_embedded_in_text(self):
        text = 'Here is my analysis:\n{"verdict": "REVIEW", "reasoning_summary": "Not enough info.", "supporting_evidence": [], "concerns": [], "uncertainties": [], "model_and_tool_provenance": []}\nEnd.'
        result = extract_json_block(text)
        assert result is not None
        assert result["verdict"] == "REVIEW"

    def test_empty_text_returns_none(self):
        assert extract_json_block("") is None
        assert extract_json_block("  ") is None

    def test_non_json_returns_none(self):
        assert extract_json_block("Je recommande d'acheter cet article.") is None

    def test_invalid_json_returns_none(self):
        assert extract_json_block("{verdict: BUY}") is None


class TestValidateLlmVerdict:
    def _valid(self, verdict="BUY"):
        return {
            "verdict": verdict,
            "reasoning_summary": "Budget respecté, tenues disponibles.",
            "supporting_evidence": ["Budget ok"],
            "concerns": [],
            "uncertainties": [],
            "model_and_tool_provenance": ["bo4_farah_budget: affordable"],
        }

    def test_valid_buy(self):
        result = validate_llm_verdict(self._valid("BUY"))
        assert result is not None
        assert result["verdict"] == "BUY"

    def test_valid_skip(self):
        result = validate_llm_verdict(self._valid("SKIP"))
        assert result is not None
        assert result["verdict"] == "SKIP"

    def test_valid_review(self):
        result = validate_llm_verdict(self._valid("REVIEW"))
        assert result is not None
        assert result["verdict"] == "REVIEW"

    def test_invalid_verdict_token_rejected(self):
        raw = self._valid()
        raw["verdict"] = "PURCHASE"
        assert validate_llm_verdict(raw) is None

    def test_missing_verdict_rejected(self):
        raw = self._valid()
        del raw["verdict"]
        assert validate_llm_verdict(raw) is None

    def test_empty_reasoning_rejected(self):
        raw = self._valid()
        raw["reasoning_summary"] = "   "
        assert validate_llm_verdict(raw) is None

    def test_missing_reasoning_rejected(self):
        raw = self._valid()
        del raw["reasoning_summary"]
        assert validate_llm_verdict(raw) is None

    def test_non_dict_rejected(self):
        assert validate_llm_verdict(["BUY"]) is None  # type: ignore
        assert validate_llm_verdict("BUY") is None  # type: ignore

    def test_evidence_list_capped(self):
        raw = self._valid("BUY")
        raw["supporting_evidence"] = [f"item {i}" for i in range(20)]
        result = validate_llm_verdict(raw)
        assert result is not None
        assert len(result["supporting_evidence"]) <= 10

    def test_non_string_evidence_items_filtered(self):
        raw = self._valid("BUY")
        raw["supporting_evidence"] = ["valid", 42, None, "also valid"]
        result = validate_llm_verdict(raw)
        assert result is not None
        assert result["supporting_evidence"] == ["valid", "also valid"]


class TestApplyHardOverrides:
    def _verdict(self, v="BUY"):
        return {
            "verdict": v,
            "reasoning_summary": "Test.",
            "supporting_evidence": [],
            "concerns": [],
            "uncertainties": [],
            "model_and_tool_provenance": [],
        }

    def test_no_overrides(self):
        v, overrides = apply_hard_overrides(self._verdict("BUY"), budget_exceeded=False, exact_duplicate=False)
        assert v["verdict"] == "BUY"
        assert overrides == []

    def test_budget_exceeded_forces_skip(self):
        v, overrides = apply_hard_overrides(self._verdict("BUY"), budget_exceeded=True, exact_duplicate=False)
        assert v["verdict"] == "SKIP"
        assert any("budget_overrun" in o for o in overrides)

    def test_exact_duplicate_forces_skip(self):
        v, overrides = apply_hard_overrides(self._verdict("BUY"), budget_exceeded=False, exact_duplicate=True)
        assert v["verdict"] == "SKIP"
        assert any("exact_duplicate" in o for o in overrides)

    def test_both_overrides_applied(self):
        v, overrides = apply_hard_overrides(self._verdict("BUY"), budget_exceeded=True, exact_duplicate=True)
        assert v["verdict"] == "SKIP"
        assert len(overrides) >= 2

    def test_llm_skip_with_budget_exceeded_stays_skip(self):
        v, overrides = apply_hard_overrides(self._verdict("SKIP"), budget_exceeded=True, exact_duplicate=False)
        assert v["verdict"] == "SKIP"
        # Override still recorded, but result unchanged
        assert any("budget_overrun" in o for o in overrides)

    def test_budget_override_appends_to_concerns(self):
        v, _ = apply_hard_overrides(self._verdict("REVIEW"), budget_exceeded=True, exact_duplicate=False)
        assert any("budget" in c.lower() for c in v["concerns"])

    def test_original_dict_not_mutated(self):
        original = self._verdict("BUY")
        original_copy = dict(original)
        apply_hard_overrides(original, budget_exceeded=True, exact_duplicate=False)
        # concerns list should not be mutated in place
        assert original["concerns"] == original_copy["concerns"]


class TestVerdictToRecommendation:
    def test_buy(self):
        assert verdict_to_recommendation("BUY") == "buy"

    def test_skip(self):
        assert verdict_to_recommendation("SKIP") == "skip"

    def test_review(self):
        assert verdict_to_recommendation("REVIEW") == "insufficient_information"

    def test_unknown_falls_back(self):
        assert verdict_to_recommendation("UNKNOWN") == "insufficient_information"
