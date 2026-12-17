import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.services.bo2_service import _clean_stylist_response

sample_text = """### Evening Dinner Looks
I've put together three evening dinner looks for you! You can explore them in the "AI Stylist Picks" tab.

| Rank | Outfit | Style Match |
|---|---|---|
| 1 | Dinner in the City | 90% |

My favorite is Dinner in the City. The navy blouse and blue trousers create an elegant silhouette.

### Why it works for you:
✓ The colors align with your soft-neutral palette.
✓ The overall look is polished and comfortable for an evening dinner.
✓ It matches your chic, minimal and polished style.

### Styling tip:
Add a delicate necklace or a small clutch to complete the look.

Would you like a more glamorous vibe or another color option?"""

cleaned = _clean_stylist_response(sample_text)
print("CLEANED TEXT:")
print(cleaned)
assert '|' not in cleaned, "Pipes should be stripped"
assert '###' not in cleaned, "### should be stripped"
assert '<br>' not in cleaned, "<br> should be stripped"
assert 'Dinner in the City' in cleaned, "Prose content should be preserved"
assert '✓ The colors align' in cleaned, "Checkmarks should be preserved"
print("\nAll sanitization checks PASSED successfully!")
print("Sanitization PASSED!")
