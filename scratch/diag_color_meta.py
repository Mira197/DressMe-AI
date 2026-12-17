"""Diagnostic: check color metadata for problem garments and outerwear availability."""
import sys
sys.path.insert(0, ".")
from ai.stylist_bo2.retrieval_bo2 import search_garments_bo2

# Check problem garments by text search
def check(label, query, cat=None):
    hits = search_garments_bo2(query_text=query, category=cat, limit=5, catalog_mode="pilot_v3", with_vectors=False)
    print(f"\n=== {label} ===")
    for h in hits:
        print(f"  ID={h['garment_id']} name={h.get('name')} color={h.get('color')} colors={h.get('colors')} usage={h.get('usage')} season={h.get('season')}")

check("Carmen Sweater", "Carmen Sweater")
check("Tapered Trousers Beige", "Tapered Fit Cotton Trousers")
check("H&M Maui Semiboot", "Maui Semiboot")

# Check outerwear for Fall
print("\n=== OUTERWEAR Fall/Winter ===")
outers = search_garments_bo2(query_text="fall evening outfit", category="outerwear", gender="Women", season="Fall", limit=10, catalog_mode="pilot_v3", with_vectors=False)
print(f"Found {len(outers)} outerwear items for Fall Women")
for h in outers:
    print(f"  ID={h['garment_id']} name={h.get('name')} color={h.get('color')} season={h.get('season')} usage={h.get('usage')}")

# Check accessories
print("\n=== ACCESSORIES ===")
accs = search_garments_bo2(query_text="evening accessory", category="accessories", gender="Women", limit=10, catalog_mode="pilot_v3", with_vectors=False)
print(f"Found {len(accs)} accessories")
for h in accs:
    print(f"  ID={h['garment_id']} name={h.get('name')} article_type={h.get('article_type')} color={h.get('color')} season={h.get('season')}")

# Check garment ID for Tapered Trousers Beige
print("\n=== Specific Garment Lookup ===")
# From evaluation results, Tapered-Fit Cotton Trousers ID in archetype eval
trousers = search_garments_bo2(query_text="Tapered Cotton Trousers", category="bottoms", gender="Women", limit=10, catalog_mode="pilot_v3", with_vectors=False)
for h in trousers:
    print(f"  ID={h['garment_id']} name={h.get('name')} color={h.get('color')} colors={h.get('colors')}")
