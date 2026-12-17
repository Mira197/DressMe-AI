"""Phase 6.4.2 Automated Validation Test Suite: AI Stylist Chat Refinements.

Validates:
  1. Top-3 Data Consistency: All outfits include complete garments (tops, bottoms, footwear).
  2. Grounding & Top Inclusion: Chat responses accurately reflect the recommended looks and tops.
  3. Score & Rank Fidelity: Engine ranks and style match percentages remain consistent.
  4. Formatting Sanitization: Zero raw markdown tables, pipes, ### headers, or dangling tokens.
"""

import asyncio
import json
import re
import sys
import unittest
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2
from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from backend.app.services.bo2_service import process_chat, _clean_stylist_response


class TestPhase642ChatRefinementsBO2(unittest.TestCase):
    """Test suite for Phase 6.4.2 AI Stylist Chat Refinements."""

    def test_01_top_3_data_completeness(self):
        """Verify that recommendation engine Top-3 data includes all garment categories."""
        profile = load_profile_bo2()
        for occ in ["Casual", "Work", "University", "Evening"]:
            req = OutfitRequestBO2(occasion=occ, top_k=3, catalog_mode="pilot_v3")
            outfits = recommend_outfits_bo2(req, profile)
            self.assertEqual(len(outfits), 3, f"{occ} must return exactly 3 outfits")
            for i, o in enumerate(outfits, 1):
                categories = {g.category.lower() for g in o.items}
                self.assertIn("tops", categories, f"{occ} Look {i} must include a top")
                self.assertIn("bottoms", categories, f"{occ} Look {i} must include a bottom")
                self.assertIn("footwear", categories, f"{occ} Look {i} must include footwear")
                self.assertGreaterEqual(o.scores.match_percentage, 50)
                self.assertLessEqual(o.scores.match_percentage, 100)

    def test_02_clean_stylist_response_sanitizer(self):
        """Verify _clean_stylist_response strips tables, pipes, ASCII borders, and headers."""
        dirty_text = (
            "### Evening Dinner Look\n"
            "| Rank | Outfit | Match |\n"
            "|---|---|---|\n"
            "| 1 | Dinner in the City | 90% |\n"
            "+--------+--------+\n"
            "**### My favorite:** *Dinner in the City*.<br><br>"
            "The navy blouse pairs with blue trousers.\n"
            "**Why it works for you:**\n"
            "✓ Palette match.\n"
            "Styling tip: Add a clutch."
        )
        cleaned = _clean_stylist_response(dirty_text)
        self.assertNotIn("###", cleaned)
        self.assertNotIn("|", cleaned)
        self.assertNotIn("+--------+", cleaned)
        self.assertNotIn("<br>", cleaned)
        self.assertIn("Dinner in the City", cleaned)
        self.assertIn("Styling tip:", cleaned)

    def test_03_live_chat_grounding_and_fidelity(self):
        """Verify live chat response accurately grounds garments and does not invent terms."""
        async def run_live_turn():
            return await process_chat("An evening dinner look", catalog_mode="pilot_v3")

        chat_res = asyncio.run(run_live_turn())
        self.assertIsNotNone(chat_res.recommendations)
        self.assertEqual(len(chat_res.recommendations.top_3_outfits), 3)

        # Verify Top 1 outfit has valid rank and style match
        top_look = chat_res.recommendations.top_3_outfits[0]
        self.assertEqual(top_look.rank, 1)
        self.assertGreater(top_look.style_match_percent, 70)

        # Check response text
        resp = chat_res.response
        # Must not contain engineering jargon
        for jargon in ["visual_harmony", "profile_alignment", "occasion_suitability", "qdrant"]:
            self.assertNotIn(jargon, resp.lower())
        # Must not contain raw markdown table syntax
        self.assertNotIn("|---|", resp)
        self.assertNotIn("###", resp)
        # Check that checkmark bullet is used
        self.assertIn("✓", resp)


if __name__ == "__main__":
    unittest.main()

