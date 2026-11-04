"""Analyze categories in ZooClaw, LookMatch, Fashion-1K, and H&M."""
import io
import sys
from collections import Counter
from datasets import load_dataset

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

print("=== Scanning ZooClaw Categories (first 100 items) ===")
try:
    ds_zoo = load_dataset("srpone/zooclaw-fashion-eval", split="corpus", streaming=True)
    zoo_cats = Counter()
    sample_zoo = []
    for i, item in enumerate(ds_zoo):
        cat = item.get("category", "unknown")
        zoo_cats[cat] += 1
        if len(sample_zoo) < 10:
            sample_zoo.append((item.get("corpus_id"), item.get("title"), cat, item.get("demographic")))
        if i >= 150:
            break
    print("ZooClaw categories distribution (first 150):", zoo_cats)
    print("Sample items:", sample_zoo[:5])
except Exception as e:
    print("ZooClaw scan error:", e)

print("\n=== Scanning LookMatch Categories (first 100 items) ===")
try:
    ds_lm = load_dataset("orianrivlin/fashion-lookmatch-dataset", split="train", streaming=True)
    lm_cats = Counter()
    sample_lm = []
    for i, item in enumerate(ds_lm):
        cat = item.get("category", "unknown")
        lm_cats[cat] += 1
        if len(sample_lm) < 10:
            sample_lm.append((item.get("category"), item.get("style_tags"), item.get("color"), item.get("season")))
        if i >= 150:
            break
    print("LookMatch categories distribution (first 150):", lm_cats)
    print("Sample items:", sample_lm[:5])
except Exception as e:
    print("LookMatch scan error:", e)

print("\n=== Scanning H&M (tomytjandra) texts (first 50 items) ===")
try:
    ds_hm = load_dataset("tomytjandra/h-and-m-fashion-caption", split="train", streaming=True)
    hm_samples = []
    for i, item in enumerate(ds_hm):
        txt = item.get("text", "")
        if i < 20:
            hm_samples.append((i, txt))
        if i >= 50:
            break
    print("Sample HM texts:")
    for idx, txt in hm_samples[:10]:
        print(f"  [{idx}] {txt}")
except Exception as e:
    print("HM scan error:", e)
