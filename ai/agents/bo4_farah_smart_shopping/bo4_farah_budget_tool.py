"""Expose existing exact monetary comparison; no inferred budget or exchange."""
from .scoring.bo4_farah_budget import evaluate_budget


def budget_tool(request):
    return evaluate_budget(request.product, request.budget).model_dump(mode='json')
