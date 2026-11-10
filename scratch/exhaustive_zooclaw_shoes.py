"""Exhaustive search for all genuine footwear in ZooClaw."""
import pyarrow.parquet as pq
import re

p = r"D:\hf_cache\zooclaw\data\corpus-00000-of-00001.parquet"
pf = pq.ParquetFile(p)
tbl = pf.read(columns=['corpus_id', 'title', 'category', 'brand', 'demographic'])
df = tbl.to_pandas()

shoe_words = [
    r"\bshoes?\b", r"\bboots?\b", r"\bsneakers?\b", r"\bloafers?\b", r"\bheels?\b",
    r"\bpumps?\b", r"\bwedges?\b", r"\bsandals?\b", r"\bflats?\b", r"\bmules?\b",
    r"\bclogs?\b", r"\boxfords?\b", r"\bderby\b", r"\bespadrilles?\b", r"\bslides?\b",
    r"\bbooties?\b", r"\bballerinas?\b", r"\bslippers?\b", r"\btrainers?\b", r"\bfootwear\b"
]

pattern = re.compile("|".join(shoe_words), re.IGNORECASE)

# Words that indicate it is NOT footwear
non_footwear = [
    "bootcut", "boot-cut", "boot cut", "flat front", "flat-front", "flat sheet",
    "flat clutch", "flat pack", "flat pouch", "shoe care", "slide belt", "slide buckle",
    "hair slide", "curling boot", "ski boot bag", "tar heels", "oxford shirt",
    "oxford short", "oxford slim", "oxford button", "oxford cotton", "ivy caps & flat caps",
    "flat cap", "card holder", "messenger bag", "oxford leggings", "boot socks"
]

all_shoes = []
for idx, r in df.iterrows():
    title = str(r['title'] or "").strip()
    title_l = title.lower()
    
    if pattern.search(title_l) or r['category'] in ('shoes', 'footwear', 'sneakers', 'boots'):
        # Check if false positive
        if any(nf in title_l for nf in non_footwear):
            continue
        all_shoes.append((r['corpus_id'], title, r['brand'], r['category'], r['demographic']))

print(f"Total genuine footwear in ZooClaw: {len(all_shoes)}")
for cid, t, b, c, d in all_shoes:
    print(f"  cid={cid:5d} | brand={b:18s} | cat={c:10s} | demo={d:10s} | {t}")

