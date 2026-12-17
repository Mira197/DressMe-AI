import re

def clean_chat_text(text: str) -> str:
    if not text:
        return ""
    # Normalize <br> tags and strip HTML tags
    cleaned = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"</?[a-z][a-z0-9]*[^<>]*>", "", cleaned, flags=re.IGNORECASE)

    # Filter out table lines and pipes
    lines = cleaned.split("\n")
    filtered_lines = []
    for line in lines:
        t = line.strip()
        # Skip table separator rows like |---|---| or +---+---+
        if re.match(r"^\|?[-:\s|+]+\|?$", t) and ("-" in t or "+" in t):
            continue
        # Skip full table rows (starts and ends with pipe, or multiple pipes)
        if t.startswith("|") and t.endswith("|"):
            continue
        if t.count("|") >= 2:
            continue
        # Skip ASCII table lines like +--------+--------+
        if t.startswith("+") and t.endswith("+"):
            continue
        # Clean header markers: convert ### Header or **### Header** to plain text
        t = re.sub(r"^\*{0,2}#{1,6}\s*", "", t)
        t = re.sub(r"#{1,6}\*{0,2}$", "", t)
        t = re.sub(r"#{1,6}", "", t)
        # Strip any unclosed/dangling ** at the edges
        filtered_lines.append(t.replace("|", "·"))

    return "\n".join(filtered_lines).strip()

sample = """### Evening Dinner Look
I've selected three evening looks for you in **AI Stylist Picks**!

| Rank | Outfit | Match |
|---|---|---|
| 1 | Dinner in the City | 90% |

**My favorite:** *Dinner in the City*. The navy blouse and blue trousers create a sleek silhouette.

**Why it works for you:**
✓ Soft-neutral palette matches your style.
✓ Chic and minimal aesthetic.

**Styling tip:** Slip on a silver pendant.

Would you like a different accent color?"""

cleaned = clean_chat_text(sample)
print("CLEANED OUTPUT:")
print(cleaned)
assert "###" not in cleaned
assert "|" not in cleaned
assert "Dinner in the City" in cleaned
print("\nPython clean_chat_text test PASSED!")

