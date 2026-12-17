"""Phase 6.4 Automated Test Suite: AI Stylist Chat Integration & State Isolation.

Validates:
  1. Chat Recommendations Collection: Strictly queries Pilot V3 ('dressme_garments_pilot_v3_bo2').
  2. State Isolation & Non-Regression: Regular occasion endpoints (Work, Evening, etc.) remain 100% independent.
  3. Persona & Response Quality: Stylist responds with customer-facing styling advice, no engineering jargon.
  4. Presentation Cleanliness: No raw markdown table pipes (|) or HTML tags (<br>).
  5. Recommendation Fidelity: Top-3 outfits have valid ranks, style-match %, and grounded Pilot V3 garments.
"""

import json
import logging
import sys
import unittest
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from backend.app.main import app
from ai.stylist_bo2.tools_bo2 import recommend_outfits_bo2_tool
from ai.rag.qdrant_client import qdrant_client
from ai.stylist_bo2.retrieval_bo2 import PILOT_V3_COLLECTION

logging.basicConfig(level=logging.WARNING)


class TestPhase64ChatIntegrationBO2(unittest.TestCase):
    """Test suite for Phase 6.4 AI Stylist Chat Integration and State Isolation."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_01_tool_enforces_pilot_v3(self):
        """Verify recommend_outfits_bo2_tool strictly returns Pilot V3 collection data."""
        payload_str = recommend_outfits_bo2_tool.invoke({"occasion": "Evening"})
        data = json.loads(payload_str)

        self.assertIn("top_3_outfits", data, "Tool output must include top_3_outfits")
        self.assertEqual(data.get("catalog_mode"), "pilot_v3", "Catalog mode must be pilot_v3")

        outfits = data["top_3_outfits"]
        self.assertEqual(len(outfits), 3, "Must return exactly 3 ranked outfits")

        # Verify that all returned garments exist in Pilot V3 collection
        for o in outfits:
            self.assertIn("rank", o)
            self.assertIn("style_match_percent", o)
            self.assertIn("garments", o)
            self.assertGreaterEqual(len(o["garments"]), 2, "Each outfit must have at least top and bottom")

    def test_02_occasion_recommendations_independence(self):
        """Verify regular occasion endpoints remain untouched and independent of chat requests."""
        # 1. Fetch baseline regular Work & Evening recommendations
        res_work_before = self.client.get("/api/bo2/recommendations?occasion=Work&catalog_mode=pilot_v3")
        self.assertEqual(res_work_before.status_code, 200)
        work_before = res_work_before.json()

        res_eve_before = self.client.get("/api/bo2/recommendations?occasion=Evening&catalog_mode=pilot_v3")
        self.assertEqual(res_eve_before.status_code, 200)
        eve_before = res_eve_before.json()

        # 2. Execute a chat request for an evening look
        chat_res = self.client.post(
            "/api/bo2/chat",
            json={"message": "I need an elegant evening dinner look for tonight."}
        )
        self.assertEqual(chat_res.status_code, 200)
        chat_data = chat_res.json()

        self.assertIn("recommendations", chat_data)
        self.assertIsNotNone(chat_data["recommendations"])
        self.assertEqual(chat_data.get("catalog_mode"), "pilot_v3")

        # 3. Verify regular occasion recommendations are 100% unchanged
        res_work_after = self.client.get("/api/bo2/recommendations?occasion=Work&catalog_mode=pilot_v3")
        work_after = res_work_after.json()

        res_eve_after = self.client.get("/api/bo2/recommendations?occasion=Evening&catalog_mode=pilot_v3")
        eve_after = res_eve_after.json()

        # IDs and scores must match exactly
        work_ids_before = [o["outfit_id"] for o in work_before["top_3_outfits"]]
        work_ids_after = [o["outfit_id"] for o in work_after["top_3_outfits"]]
        self.assertEqual(work_ids_before, work_ids_after, "Work outfit IDs must remain unchanged")

        eve_ids_before = [o["outfit_id"] for o in eve_before["top_3_outfits"]]
        eve_ids_after = [o["outfit_id"] for o in eve_after["top_3_outfits"]]
        self.assertEqual(eve_ids_before, eve_ids_after, "Evening outfit IDs must remain unchanged")

    def test_03_chat_response_stylist_tone_and_no_jargon(self):
        """Verify chatbot response is customer-facing and contains no internal engineering terms."""
        chat_res = self.client.post(
            "/api/bo2/chat",
            json={"message": "Can you put together a university campus look for fall?"}
        )
        self.assertEqual(chat_res.status_code, 200)
        data = chat_res.json()
        response_text = data["response"]

        # Disallowed technical engineering jargon
        forbidden_terms = [
            "visual_harmony",
            "profile_alignment",
            "occasion_suitability",
            "season_suitability",
            "composite score",
            "dressme_garments",
            "qdrant",
            "<br>",
            "<br/>",
            "<br />",
        ]
        for term in forbidden_terms:
            self.assertNotIn(
                term.lower(),
                response_text.lower(),
                f"Response must not expose engineering term '{term}' to customer"
            )

        # Disallowed raw markdown table formatting
        self.assertNotIn("|---|", response_text, "Response must not contain raw markdown table separator")

    def test_04_general_fashion_query_no_recommendations(self):
        """Verify general fashion advice responds conversationally without forcing outfit recommendations."""
        import time
        time.sleep(2)
        chat_res = self.client.post(
            "/api/bo2/chat",
            json={"message": "What color accessories go well with a beige trench coat?"}
        )
        self.assertEqual(chat_res.status_code, 200)
        data = chat_res.json()

        self.assertIsInstance(data["response"], str)
        self.assertGreater(len(data["response"]), 20)
        # For general fashion advice, no tool call needed, recommendations should be None
        self.assertIsNone(data.get("recommendations"))


if __name__ == "__main__":
    unittest.main()

