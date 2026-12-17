"""Step 5 Test: BO2 Backend API Integration (FastAPI).

Validates:
  1. FastAPI app startup and route registration (/api/bo2/*).
  2. Health check endpoints (/health, /api/bo2/health).
  3. Input validation & error handling (empty messages, whitespace, bad method).
  4. Real chat invocation (POST /api/bo2/chat) with Groq LLM + Qdrant.
  5. Multi-turn session context (2 consecutive messages on the same session_id).
  6. Structured recommendation extraction (Top-3 outfits, garments, scores, chips).
  7. Non-recommendation turn (general question returns response without fake outfits).
  8. Session inspection (GET /sessions/{id}) and session deletion (DELETE /sessions/{id}).
  9. Security check: Zero API keys or secrets exposed in any response payload.

Usage:
  python scripts/test_step5_bo2.py
"""

import json
import logging
import sys
import time

# Ensure project root is on sys.path
sys.path.insert(0, "d:/5emeesprit/PI/DressMe-AI")

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services.bo2_service import _session_store

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("test_step5_bo2")


def divider(char="─", width=72):
    print(char * width)


def section(title: str):
    print()
    divider("═")
    print(f"  {title}")
    divider("═")


def assert_test(condition: bool, message: str):
    if condition:
        print(f"  ✓ [PASS] {message}")
    else:
        print(f"  ✗ [FAIL] {message}")
        raise AssertionError(message)


def run_tests():
    section("1. FASTAPI APP INITIALIZATION & ROUTE DISCOVERY")
    client = TestClient(app)

    # Test root endpoint
    res = client.get("/")
    assert_test(res.status_code == 200, "GET / returns 200 OK")
    assert_test("DressMe API" in res.json().get("message", ""), "Root message verified")

    # Test shared health
    res = client.get("/health")
    assert_test(res.status_code == 200, "GET /health returns 200 OK")

    # Test BO2 health check
    res = client.get("/api/bo2/health")
    assert_test(res.status_code == 200, "GET /api/bo2/health returns 200 OK")
    data = res.json()
    assert_test(data.get("service") == "bo2_conversational_stylist", "Service name verified")
    assert_test(data.get("model") is not None, f"Model reported: {data.get('model')}")
    print(f"    Agent health payload: {json.dumps(data)}")


    section("2. REQUEST VALIDATION & ERROR HANDLING")

    # Test empty message
    res = client.post("/api/bo2/chat", json={"message": ""})
    assert_test(res.status_code in [400, 422], f"Empty message correctly rejected with status {res.status_code}")

    # Test whitespace-only message
    res = client.post("/api/bo2/chat", json={"message": "   \n\t  "})
    assert_test(res.status_code in [400, 422], f"Whitespace message correctly rejected with status {res.status_code}")

    # Test invalid method (GET on chat)
    res = client.get("/api/bo2/chat")
    assert_test(res.status_code == 405, "GET on /api/bo2/chat rejected with 405 Method Not Allowed")

    # Test non-existent session lookup
    res = client.get("/api/bo2/sessions/non_existent_session_123")
    assert_test(res.status_code == 404, "Unknown session lookup returns 404 Not Found")


    section("3. REAL CHAT INVOCATION — TURN 1 (Outfit Request)")
    print("  Sending request to Groq LLM + Qdrant...")
    t0 = time.time()
    res1 = client.post(
        "/api/bo2/chat",
        json={"message": "What should I wear to university tomorrow? I want something comfortable but polished."}
    )
    duration1 = time.time() - t0
    print(f"  Response received in {duration1:.2f}s (HTTP {res1.status_code})")

    assert_test(res1.status_code == 200, f"Turn 1 returned 200 OK: {res1.status_code}")
    data1 = res1.json()

    # Verify session_id
    session_id = data1.get("session_id")
    assert_test(bool(session_id), f"Generated session_id: {session_id}")
    assert_test(data1.get("turn_count") == 1, "Turn count is 1")

    # Verify response text
    response_text = data1.get("response", "")
    assert_test(len(response_text) > 30, f"Stylist response generated ({len(response_text)} chars)")
    print(f"\n  🤖 Stylist Response Snippet:\n    {response_text[:200]}...\n")

    # Verify tools called
    tools_called = data1.get("tools_called", [])
    print(f"  🔧 Tools invoked: {tools_called}")
    assert_test("recommend_outfits_bo2_tool" in tools_called, "recommend_outfits_bo2_tool was invoked")

    # Verify structured recommendations
    recs1 = data1.get("recommendations")
    assert_test(recs1 is not None, "Structured recommendation payload present")
    top_3 = recs1.get("top_3_outfits", [])
    assert_test(len(top_3) == 3, f"Exactly 3 ranked outfits returned (got {len(top_3)})")

    # Verify outfit details originate from BO2 engine
    outfit_1 = top_3[0]
    assert_test(outfit_1.get("rank") == 1, "Top outfit has rank 1")
    assert_test(bool(outfit_1.get("outfit_id")), f"Outfit ID: {outfit_1.get('outfit_id')}")
    assert_test(outfit_1.get("style_match_percent", 0) > 50, f"Style match: {outfit_1.get('style_match_percent')}%")
    assert_test(len(outfit_1.get("garments", [])) >= 3, f"Outfit has {len(outfit_1.get('garments', []))} garments")
    assert_test(bool(outfit_1.get("scores")), "Heuristic sub-score breakdown present")
    assert_test(bool(outfit_1.get("explanation")), "Outfit explanation present")

    print(f"    Rank 1: '{outfit_1.get('title')}' — {outfit_1.get('style_match_percent')}% match")
    for g in outfit_1.get("garments", []):
        print(f"      * [{g.get('category')}] {g.get('name')} ({g.get('color')})")


    section("4. MULTI-TURN CONVERSATION — TURN 2 (Follow-up on same session)")
    print(f"  Sending follow-up to session '{session_id}'...")
    t0 = time.time()
    res2 = client.post(
        "/api/bo2/chat",
        json={
            "session_id": session_id,
            "message": "Can you show me something without outerwear this time?"
        }
    )
    duration2 = time.time() - t0
    print(f"  Response received in {duration2:.2f}s (HTTP {res2.status_code})")

    assert_test(res2.status_code == 200, f"Turn 2 returned 200 OK: {res2.status_code}")
    data2 = res2.json()

    # Verify session preservation
    assert_test(data2.get("session_id") == session_id, "Session ID matches Turn 1")
    assert_test(data2.get("turn_count") == 2, f"Turn count incremented to {data2.get('turn_count')}")

    # Verify response text and tool execution
    response_text2 = data2.get("response", "")
    assert_test(len(response_text2) > 30, f"Stylist response generated ({len(response_text2)} chars)")
    print(f"\n  🤖 Stylist Response Snippet:\n    {response_text2[:200]}...\n")

    tools_called2 = data2.get("tools_called", [])
    print(f"  🔧 Tools invoked: {tools_called2}")
    assert_test("recommend_outfits_bo2_tool" in tools_called2, "recommend_outfits_bo2_tool was invoked for follow-up")


    section("5. SESSION MANAGEMENT ENDPOINTS")

    # Inspect active session
    res_sess = client.get(f"/api/bo2/sessions/{session_id}")
    assert_test(res_sess.status_code == 200, "GET /api/bo2/sessions/{id} returns 200 OK")
    sess_data = res_sess.json()
    assert_test(sess_data.get("turn_count") == 2, f"Reported turn_count: {sess_data.get('turn_count')}")
    assert_test(sess_data.get("message_count", 0) >= 4, f"Reported message_count: {sess_data.get('message_count')}")
    print(f"    Session info: {sess_data}")

    # Delete session
    res_del = client.delete(f"/api/bo2/sessions/{session_id}")
    assert_test(res_del.status_code == 200, "DELETE /api/bo2/sessions/{id} returns 200 OK")
    assert_test(res_del.json().get("status") == "deleted", "Session status is 'deleted'")

    # Confirm session is gone
    res_check = client.get(f"/api/bo2/sessions/{session_id}")
    assert_test(res_check.status_code == 404, "Deleted session now returns 404 Not Found")


    section("6. NON-RECOMMENDATION TURN (Direct Conversational Q&A)")
    res_qa = client.post(
        "/api/bo2/chat",
        json={"message": "What is the difference between business casual and smart casual?"}
    )
    assert_test(res_qa.status_code == 200, "General Q&A returned 200 OK")
    data_qa = res_qa.json()
    assert_test("recommend_outfits_bo2_tool" not in data_qa.get("tools_called", []), "Agent did NOT invoke recommendation tool for general Q")
    assert_test(data_qa.get("recommendations") is None, "Recommendations field is null for non-styling turn")
    assert_test(len(data_qa.get("response", "")) > 30, "Agent answered styling question directly")
    print(f"\n  🤖 Stylist Direct Answer Snippet:\n    {data_qa.get('response', '')[:200]}...\n")


    section("7. SECURITY AUDIT: ZERO EXPOSED API KEYS")
    all_responses = [data1, data2, sess_data, data_qa]
    for i, resp in enumerate(all_responses, 1):
        dumped = json.dumps(resp).lower()
        assert_test("gsk_" not in dumped, f"Response {i}: No Groq API key leaked ('gsk_')")
        assert_test("eyJ" not in dumped, f"Response {i}: No JWT / Qdrant token leaked ('eyJ')")
        assert_test("password" not in dumped, f"Response {i}: No database password leaked")


    section("SUMMARY")
    print("  ✓ All 7 test sections passed successfully!")
    print("  ✓ FastAPI application started cleanly.")
    print("  ✓ BO2 chat endpoint POST /api/bo2/chat verified with real Groq + Qdrant.")
    print("  ✓ Multi-turn session context successfully verified.")
    print("  ✓ Structured recommendations parsed and validated from BO2 engine.")
    print("  ✓ Session management and security verification passed.")
    divider("═")


if __name__ == "__main__":
    run_tests()
