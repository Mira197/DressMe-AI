"""Audit color, colors, and pattern metadata from dressme_garments_pilot_v3_bo2 in Qdrant.
"""
import json
from collections import Counter
from ai.rag.qdrant_client import qdrant_client

COLLECTION_NAME = "dressme_garments_pilot_v3_bo2"

def audit():
    print(f"Connecting to Qdrant collection: {COLLECTION_NAME}...")
    count_res = qdrant_client.count(collection_name=COLLECTION_NAME)
    print(f"Total points in collection: {count_res.count}")

    # Scroll all points
    all_points = []
    next_page_offset = None
    while True:
        records, next_page_offset = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            limit=250,
            offset=next_page_offset,
            with_payload=True,
            with_vectors=False
        )
        all_points.extend(records)
        if next_page_offset is None or len(records) == 0:
            break

    print(f"Scrolled {len(all_points)} points successfully.\n")

    # Analyze patterns
    pattern_counter = Counter()
    missing_pattern = 0

    # Analyze primary color
    color_counter = Counter()
    missing_color = 0

    # Analyze colors list
    colors_counter = Counter()
    empty_colors = 0

    # Combined colors (all colors appearing either in color or colors)
    all_colors_counter = Counter()

    # Detailed mappings
    garment_samples = {}

    for pt in all_points:
        p = pt.payload or {}
        
        # Pattern
        pat = p.get("pattern")
        if pat is None:
            missing_pattern += 1
            pattern_counter["<MISSING/NONE>"] += 1
        elif isinstance(pat, str):
            pattern_counter[pat.strip()] += 1
        else:
            pattern_counter[str(pat)] += 1

        # Primary color
        c = p.get("color")
        if c is None or (isinstance(c, str) and not c.strip()):
            missing_color += 1
            color_counter["<MISSING/NONE>"] += 1
        elif isinstance(c, str):
            color_counter[c.strip()] += 1
            all_colors_counter[c.strip().lower()] += 1
        else:
            color_counter[str(c)] += 1
            all_colors_counter[str(c).lower()] += 1

        # Colors array
        cs = p.get("colors")
        if not cs:
            empty_colors += 1
        else:
            if isinstance(cs, list):
                for item in cs:
                    if isinstance(item, str) and item.strip():
                        colors_counter[item.strip()] += 1
                        all_colors_counter[item.strip().lower()] += 1
            elif isinstance(cs, str):
                colors_counter[cs.strip()] += 1
                all_colors_counter[cs.strip().lower()] += 1

    print("=" * 60)
    print("1. PATTERN METADATA IN PILOT V3 (Total points: %d)" % len(all_points))
    print("=" * 60)
    for pat, count in pattern_counter.most_common():
        pct = (count / len(all_points)) * 100
        print(f"  {pat:<25} : {count:>4} ({pct:>5.1f}%)")
    print(f"  Missing pattern field: {missing_pattern}")

    print("\n" + "=" * 60)
    print("2. PRIMARY COLOR METADATA IN PILOT V3")
    print("=" * 60)
    for c, count in color_counter.most_common():
        pct = (count / len(all_points)) * 100
        print(f"  {c:<25} : {count:>4} ({pct:>5.1f}%)")
    print(f"  Missing primary color field: {missing_color}")

    print("\n" + "=" * 60)
    print("3. 'COLORS' ARRAY METADATA IN PILOT V3")
    print("=" * 60)
    for c, count in colors_counter.most_common():
        pct = (count / len(all_points)) * 100
        print(f"  {c:<25} : {count:>4} ({pct:>5.1f}%)")
    print(f"  Empty/missing colors array: {empty_colors}")

    print("\n" + "=" * 60)
    print("4. COMBINED DISTINCT COLORS (lower-cased across color & colors)")
    print("=" * 60)
    for c, count in all_colors_counter.most_common():
        pct = (count / len(all_points)) * 100
        print(f"  {c:<25} : {count:>4} garments ({pct:>5.1f}%)")

    # Let's inspect specific colors requested by user:
    # Taupe, Pink, Coral, Mauve, Rust, Blush, Magenta
    target_colors = ["taupe", "pink", "coral", "mauve", "rust", "blush", "magenta", "orange", "beige", "camel"]
    print("\n" + "=" * 60)
    print("5. TARGET COLORS INVESTIGATION (USER PROMPT SPECIFIED)")
    print("=" * 60)
    for target in target_colors:
        matching = []
        for pt in all_points:
            p = pt.payload or {}
            c = str(p.get("color") or "").lower()
            cs = [str(x).lower() for x in (p.get("colors") or [])]
            name = p.get("name") or p.get("product_title") or ""
            gid = p.get("garment_id")
            if target in c or any(target in x for x in cs):
                matching.append((gid, name, p.get("color"), p.get("colors")))
        print(f"Target '{target}': found in {len(matching)} garments")
        for sample in matching[:5]:
            print(f"    - ID: {sample[0]}, Name: {sample[1]}, color: {sample[2]}, colors: {sample[3]}")

    # Let's inspect patterns in detail (garments with each pattern)
    print("\n" + "=" * 60)
    print("6. PATTERN SAMPLES")
    print("=" * 60)
    for pat in pattern_counter.keys():
        samples = []
        for pt in all_points:
            p = pt.payload or {}
            if p.get("pattern") == pat:
                samples.append((p.get("garment_id"), p.get("name"), p.get("article_type"), p.get("color")))
        print(f"Pattern '{pat}' ({len(samples)} items):")
        for s in samples[:3]:
            print(f"    - ID: {s[0]}, Name: {s[1]}, article: {s[2]}, color: {s[3]}")

if __name__ == "__main__":
    audit()

