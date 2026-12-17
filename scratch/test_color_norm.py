# Test normalize_predicted_color
import re

CANONICAL_PALETTE = {
    'black': 'Black', 'charcoal': 'Charcoal Grey', 'dark grey': 'Charcoal Grey', 'dark gray': 'Charcoal Grey',
    'grey': 'Grey', 'gray': 'Grey', 'light grey': 'Grey', 'silver': 'Silver',
    'white': 'White', 'off-white': 'Cream', 'ivory': 'Cream', 'cream': 'Cream', 'ecru': 'Cream',
    'beige': 'Beige', 'camel': 'Beige', 'sand': 'Sand', 'tan': 'Tan', 'nude': 'Nude', 'taupe': 'Taupe',
    'brown': 'Brown', 'dark brown': 'Brown', 'chocolate': 'Brown', 'khaki': 'Khaki',
    'olive': 'Olive Green', 'olive green': 'Olive Green', 'sage': 'Olive Green', 'sage green': 'Olive Green',
    'green': 'Green', 'dark green': 'Forest Green', 'forest green': 'Forest Green', 'teal': 'Teal',
    'navy': 'Navy Blue', 'navy blue': 'Navy Blue', 'dark blue': 'Navy Blue',
    'blue': 'Blue', 'light blue': 'Light Blue', 'sky blue': 'Light Blue', 'denim blue': 'Blue',
    'red': 'Red', 'burgundy': 'Burgundy', 'maroon': 'Maroon', 'wine': 'Burgundy',
    'rust': 'Rust', 'terracotta': 'Rust', 'orange': 'Orange',
    'pink': 'Pink', 'blush': 'Pink', 'rose': 'Pink', 'dusty rose': 'Pink', 'coral': 'Coral',
    'purple': 'Purple', 'mauve': 'Mauve', 'lilac': 'Purple', 'lavender': 'Purple',
    'yellow': 'Yellow', 'mustard': 'Yellow', 'gold': 'Gold', 'multi': 'Multi', 'multicolor': 'Multi',
}

def normalize_predicted_color(raw_color: str):
    if not raw_color or not str(raw_color).strip():
        return 'Multi', 'Multi'
    clean = str(raw_color).strip().lower()
    specific = clean.title()
    if clean in CANONICAL_PALETTE:
        return CANONICAL_PALETTE[clean], specific
    for kw, canon in CANONICAL_PALETTE.items():
        if re.search(r'\b' + re.escape(kw) + r'\b', clean):
            return canon, specific
    return 'Multi', specific

test_colors = ["desert taupe", "sage green", "dusty rose", "dark brown", "terracotta", "camel", "off-white", "navy blue", "pure black"]
print("Testing color normalization:")
for tc in test_colors:
    canon, spec = normalize_predicted_color(tc)
    print(f"  '{tc}' -> Canonical: '{canon}', Specific: '{spec}'")

