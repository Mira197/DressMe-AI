"""Parse and validate the LLM structured verdict; Python enforces only hard safety constraints."""
import json
import re
from typing import Literal

VALID_VERDICTS = {"BUY", "SKIP", "REVIEW"}

# Hard safety overrides that Python must enforce regardless of LLM output.
HARD_OVERRIDE_SKIP = frozenset(["budget_overrun", "exact_duplicate"])


def extract_json_block(text: str) -> dict | None:
    """Extract the first JSON object from text, handling markdown fences."""
    if not text or not text.strip():
        return None
    # Strip markdown fences
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    # Try direct parse first
    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        pass
    # Try to find first {...} block
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except (json.JSONDecodeError, ValueError):
            pass
    return None


def validate_llm_verdict(raw: dict) -> dict | None:
    """Validate structure. Returns cleaned dict or None if malformed."""
    if not isinstance(raw, dict):
        return None
    verdict = raw.get("verdict")
    if verdict not in VALID_VERDICTS:
        return None
    reasoning = raw.get("reasoning_summary", "")
    if not isinstance(reasoning, str) or not reasoning.strip():
        return None
    return {
        "verdict": verdict,
        "reasoning_summary": reasoning.strip()[:2000],
        "supporting_evidence": _safe_list(raw.get("supporting_evidence"), max_items=10),
        "concerns": _safe_list(raw.get("concerns"), max_items=10),
        "uncertainties": _safe_list(raw.get("uncertainties"), max_items=10),
        "model_and_tool_provenance": _safe_list(raw.get("model_and_tool_provenance"), max_items=10),
    }


def _safe_list(value, *, max_items: int = 10) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item)[:500] for item in value if isinstance(item, str) and item.strip()][:max_items]


def apply_hard_overrides(
    llm_verdict: dict,
    *,
    budget_exceeded: bool,
    exact_duplicate: bool,
) -> tuple[dict, list[str]]:
    """
    Apply hard Python safety overrides on top of the LLM verdict.
    Returns (possibly updated verdict dict, list of overrides applied).

    Only two hard overrides exist:
    - budget_exceeded → always SKIP, regardless of LLM output
    - exact_duplicate → always SKIP, regardless of LLM output

    All other reasoning belongs to the LLM.
    """
    overrides: list[str] = []
    updated = dict(llm_verdict)

    if budget_exceeded:
        overrides.append("budget_overrun_override: budget exceeded → SKIP enforced by Python")
        updated["verdict"] = "SKIP"
        updated["concerns"] = list(updated.get("concerns", [])) + [
            "Le prix dépasse le budget disponible (règle de sécurité obligatoire)."
        ]

    if exact_duplicate:
        overrides.append("exact_duplicate_override: exact byte-for-byte photo match → SKIP enforced by Python")
        updated["verdict"] = "SKIP"
        updated["concerns"] = list(updated.get("concerns", [])) + [
            "Photo identique détectée dans la garde-robe (doublon exact, règle de sécurité obligatoire)."
        ]

    return updated, overrides


def verdict_to_recommendation(verdict: str) -> str:
    """Map LLM verdict token to the internal recommendation value."""
    mapping = {"BUY": "buy", "SKIP": "skip", "REVIEW": "insufficient_information"}
    return mapping.get(verdict, "insufficient_information")

