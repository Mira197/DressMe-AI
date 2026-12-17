"""Deep dive into ZooClaw color fallback root cause."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv('.env')
load_dotenv('.env.bo2')

from ai.rag.qdrant_client import qdrant_client

# Load all records
all_records = []
offset = None
while True:
    records, next_offset = qdrant_client.scroll(
        'dressme_garments_pilot_v3_bo2',
        offset=offset,
        limit=200,
        with_payload=True,
        with_vectors=False
    )
    all_records.extend(records)
    if next_offset is None:
        break
    offset = next_offset

zoo_named = [r for r in all_records if r.payload.get('source_dataset') == 'zooclaw']
black_zoo = [r for r in zoo_named if r.payload.get('color') == 'Black']

color_words = ['black', 'white', 'grey', 'gray', 'beige', 'camel', 'ecru', 'cream', 'ivory',
               'taupe', 'nude', 'mauve', 'blush', 'sand', 'tan', 'brown', 'chocolate', 'rust',
               'terracotta', 'khaki', 'olive', 'pink', 'red', 'blue', 'green', 'yellow',
               'orange', 'purple', 'lilac', 'lavender', 'navy', 'sage', 'teal', 'gold',
               'silver', 'coral', 'dark', 'light', 'dark brown', 'multicolor']

has_black_in_name = [r for r in black_zoo if 'black' in (r.payload.get('name') or '').lower()]
has_no_color = [r for r in black_zoo if not any(w in (r.payload.get('name') or '').lower() for w in color_words)]
has_other_color_word = [r for r in black_zoo if any(w in (r.payload.get('name') or '').lower() for w in color_words) and 'black' not in (r.payload.get('name') or '').lower()]

print(f"Total ZooClaw records: {len(zoo_named)}")
print(f"Labeled Black: {len(black_zoo)}")
print(f"  - Title explicitly says 'black': {len(has_black_in_name)}")
print(f"  - Title has no color words at all (pure default): {len(has_no_color)}")
print(f"  - Title has OTHER color word but labeled Black: {len(has_other_color_word)}")

print("\n--- Sample items labeled Black but title mentions other color ---")
for r in has_other_color_word[:20]:
    name = r.payload.get('name', '')
    # find which color words
    found = [w for w in color_words if w in name.lower() and w != 'black']
    print(f"  ID={r.id} | color_in_name={found} | name={name[:70]}")

print("\n--- Sample items labeled Black with no color info in title (defaults) ---")
for r in has_no_color[:10]:
    print(f"  ID={r.id} | name={r.payload.get('name', '')[:70]}")

