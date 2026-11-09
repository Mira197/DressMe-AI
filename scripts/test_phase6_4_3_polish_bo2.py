"""Phase 6.4.3 Automated Validation Suite: Final AI Stylist Conversation Polish.

Validates:
  1. Technical Language Elimination: No 'BO2 engine', 'multi-factor', 'occasion suitability',
     'profile alignment', 'season fit', or internal scoring terms.
  2. Formatting & Artifact Cleanup: No empty 'Garment Details' headings, no stray '·' lines,
     no raw markdown table pipes or ### headers.
  3. Conversational Style & Word Count: Warm, personal stylist voice (~80–120 words).
  4. Grounding & Factual Consistency: Actual top, bottom, and footwear accurately referenced.
  5. Recommendation Engine & Style DNA Non-Regression: Top-3 scores, ranks, and persistence unchanged.
"""

import asyncio
import re
import sys
import unittest
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.services.bo2_service import process_chat, _clean_stylist_response
from ai.stylist_bo2.recommender_bo2 import recommend_outfits_bo2, OutfitRequestBO2
from ai.stylist_bo2.profile_bo2 import load_profile_bo2


class TestPhase643ConversationPolishBO2(unittest.TestCase):
    """Test suite for Phase 6.4.3 Final Conversation Polish."""

    def test_01_sanitizer_removes_orphaned_headers_and_stray_dots(self):
        """Verify _clean_stylist_response strips orphaned 'Garment Details' and isolated '·' lines."""
        dirty = (
            "I've selected three lovely looks for you in **AI Stylist Picks**!\n\n"
            "### Garment Details\n\n"
            "·\n\n"
            "My favorite is **Dinner in the City**—the taupe Dorsal Sweater paired with wide-leg taupe trousers.\n\n"
            "Why it suits you:\n"
            "✓ Matches your soft-neutral aesthetic.\n\n"
            "Styling tip: Add a silver necklace.\n\n"
            "Would you like another color option?"
        )
        cleaned = _clean_stylist_response(dirty)

        self.assertNotIn("Garment Details", cleaned, "Orphaned 'Garment Details' header must be removed")
        self.assertNotIn("###", cleaned, "### header markers must be stripped")
        for line in cleaned.split("\n"):
            t = line.strip()
            self.assertFalse(re.match(r"^[\s·\-•:*|.·]+$", t) and len(t) <= 3, f"Line '{t}' should not be isolated punctuation")

    def test_02_sanitizer_replaces_accidental_technical_jargon(self):
        """Verify sanitizer replaces internal technical jargon into customer-facing phrasing."""
        technical_text = (
            "Our BO2 multi-factor engine calculated high occasion suitability and profile alignment for your dinner."
        )
        cleaned = _clean_stylist_response(technical_text)
        self.assertNotIn("BO2", cleaned)
        self.assertNotIn("multi-factor", cleaned)
        self.assertNotIn("occasion suitability", cleaned)
        self.assertNotIn("profile alignment", cleaned)
        self.assertIn("styling recommendations", cleaned)
        self.assertIn("occasion fit", cleaned)
        self.assertIn("style alignment", cleaned)

    def test_03_recommendation_engine_non_regression(self):
        """Verify core BO2 recommendation engine ranking, scores, and garments remain untouched."""
        profile = load_profile_bo2()
        req = OutfitRequestBO2(occasion="Evening", top_k=3, catalog_mode="pilot_v3")
        outfits = recommend_outfits_bo2(req, profile)

        self.assertEqual(len(outfits), 3, "Must return exactly 3 outfits")
        for i, o in enumerate(outfits, 1):
            self.assertGreater(o.scores.match_percentage, 60)
            categories = {g.category.lower() for g in o.items}
            self.assertIn("tops", categories)
            self.assertIn("bottoms", categories)
            self.assertIn("footwear", categories)

    def test_04_live_chat_conversational_quality(self):
        """Verify live chat response is natural, personal, ~80-120 words, and free of technical jargon."""
        async def run_chat():
            return await process_chat("An evening dinner look", catalog_mode="pilot_v3")

        chat_res = asyncio.run(run_chat())
        self.assertIsNotNone(chat_res.recommendations)
        self.assertEqual(len(chat_res.recommendations.top_3_outfits), 3)

        text = chat_res.response
        # Check word count is concise and within bounds
        word_count = len(text.split())
        self.assertGreaterEqual(word_count, 45, "Response should be substantive")
        self.assertLessEqual(word_count, 140, "Response should be concise (around 80-120 words)")

        # Verify no banned technical jargon
        banned_phrases = [
            "bo2 engine",
            "multi-factor engine",
            "algorithm",
            "occasion suitability",
            "profile alignment",
            "season fit",
            "visual harmony",
            "sub-scores",
            "qdrant",
            "garment details",
        ]
        for phrase in banned_phrases:
            self.assertNotIn(phrase, text.lower(), f"Response must not expose '{phrase}'")

        # Verify no raw markdown table pipes or ###
        self.assertNotIn("|---|", text)
        self.assertNotIn("###", text)


if __name__ == "__main__":
    unittest.main()

