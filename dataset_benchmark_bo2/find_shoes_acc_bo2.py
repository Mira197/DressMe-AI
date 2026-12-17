"""
Find where footwear and accessories appear in tomytjandra/h-and-m-fashion-caption.
"""
from datasets import load_dataset

ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)

shoe_kw = ['shoes', 'boots', 'sneakers', 'sandals', 'pumps', 'loafers', 'flats', 'heels']
acc_kw  = ['bag', 'handbag', 'belt', 'scarf', 'hat', 'sunglasses', 'wallet']

found_shoes = []
found_acc = []

for i, item in enumerate(ds):
    txt = str(item.get('text', '')).lower()
    if any(k in txt for k in shoe_kw):
        found_shoes.append((i, txt[:60]))
        if len(found_shoes) >= 10 and len(found_acc) >= 10:
            break
    if any(k in txt for k in acc_kw):
        found_acc.append((i, txt[:60]))
        if len(found_shoes) >= 10 and len(found_acc) >= 10:
            break
    if i > 5000:
        break

print(f"Scanned {i} rows:")
print(f"Shoes found: {len(found_shoes)}")
for idx, t in found_shoes[:5]:
    print(f"  [{idx}] {t}")
print(f"Accessories found: {len(found_acc)}")
for idx, t in found_acc[:5]:
    print(f"  [{idx}] {t}")

