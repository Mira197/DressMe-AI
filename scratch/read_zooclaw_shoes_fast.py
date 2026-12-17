"""BO2 — Phase 5.2: Read all ZooClaw text columns without image bytes."""
import fsspec
import pyarrow.parquet as pq
from collections import Counter
import pandas as pd

url = "https://huggingface.co/datasets/srpone/zooclaw-fashion-eval/resolve/main/data/corpus-00000-of-00001.parquet"
print(f"Reading columnar text from ZooClaw corpus ({url})...")
with fsspec.open(url, "rb") as f:
    pf = pq.ParquetFile(f)
    table = pf.read(columns=['corpus_id', 'title', 'category', 'brand', 'demographic'])
    df = table.to_pandas()

print(f"Loaded {len(df)} ZooClaw rows in seconds!")
print("\nUnique categories in ZooClaw:")
print(df['category'].value_counts())

print("\nDemographics in ZooClaw:")
print(df['demographic'].value_counts())

# Now search for footwear in ZooClaw!
shoe_kws = ["shoe", "shoes", "boot", "boots", "sneaker", "sneakers", "loafer", "loafers", 
            "heel", "heels", "pump", "pumps", "wedge", "wedges", "sandal", "sandals", 
            "flat", "flats", "mule", "mules", "clog", "clogs", "oxford", "derby", "espadrille", "slide", "slides"]

def is_shoe_row(row):
    cat = str(row['category']).lower().strip()
    title = str(row['title']).lower().strip()
    if cat in ('shoes', 'footwear', 'sneakers', 'boots'):
        return True, 'cat'
    words = [w.strip(',.()[]') for w in title.split()]
    for kw in shoe_kws:
        if kw in words:
            if not any(np in title for np in ('bootcut', 'flat front', 'flat sheet', 'flat clutch', 'flat pack', 'shoe care', 'slide belt')):
                return True, f'kw:{kw}'
    return False, ''

matches = []
for idx, r in df.iterrows():
    is_s, reason = is_shoe_row(r)
    if is_s:
        matches.append((r['corpus_id'], r['title'], r['category'], r['brand'], r['demographic'], reason))

print(f"\n==========================================")
print(f"TOTAL FOOTWEAR FOUND IN ZOOCLAW: {len(matches)}")
print(f"==========================================")

matches_df = pd.DataFrame(matches, columns=['corpus_id', 'title', 'category', 'brand', 'demographic', 'reason'])
print("\nBy Demographic:")
print(matches_df['demographic'].value_counts())

print("\nBy Raw Category:")
print(matches_df['category'].value_counts())

print("\nSample 25 Shoes in ZooClaw:")
for i, r in matches_df.head(25).iterrows():
    print(f"  [{i+1:2d}] cid={r['corpus_id']:5d} | {r['demographic']:10s} | {r['brand']:15s} | {r['title']}")

