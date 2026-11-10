"""Qdrant service failures must preserve BO3's existing fallback path."""
import httpx
import pytest
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from ai.agents.color_agent import bo3_nodes
from ai.agents.color_agent.tools import bo3_qdrant_tool


@pytest.mark.parametrize("error", [
    ResponseHandlingException(httpx.ConnectError("connection refused")),
    UnexpectedResponse(404, "Not Found", b"collection missing", {}),
])
def test_retrieval_failures_use_existing_fallback(monkeypatch, error):
    def unavailable(*args, **kwargs):
        raise error

    monkeypatch.setattr(bo3_nodes, "search_by_profile", unavailable)
    result = bo3_nodes.retrieve_qdrant_node({"profile": {}, "warnings": [], "tool_trace": []})
    assert result["similar_profiles"] == []
    assert result["retrieved_colors"] == []
    assert result["tool_trace"][-1]["status"] == "fallback"
    assert result["warnings"]

    monkeypatch.setattr(bo3_qdrant_tool, "search_by_profile", unavailable)
    tool_result = bo3_qdrant_tool.retrieve_similar_color_profiles_tool.invoke({"profile": {}})
    assert tool_result["count"] == 0
    assert tool_result["warning"]
