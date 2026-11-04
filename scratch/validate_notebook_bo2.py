import json

nb = json.load(open('virtual_tryon_bo2/catvton_colab_bo2.ipynb', encoding='utf-8'))
cells = nb['cells']
print(f"Notebook valid JSON: True")
print(f"Total cells: {len(cells)}")
for i, c in enumerate(cells):
    src_preview = c['source'][0][:70].strip() if c['source'] else "(empty)"
    print(f"  Cell {i+1}: {c['cell_type']:8s} | {src_preview}")
