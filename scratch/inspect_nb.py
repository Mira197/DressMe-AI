import json

with open('notebooks/qwen_visual_audit_bo2.ipynb', encoding='utf-8') as f:
    nb = json.load(f)

for i, c in enumerate(nb['cells']):
    first = c['source'][0].strip() if c['source'] else ''
    cid = c.get('id', str(i))
    print(f"{i:2d} | [{c['cell_type']:8s}] | {cid:18s} | {first[:60]}")

