import json

with open('notebooks/qwen_visual_audit_bo2.ipynb', encoding='utf-8') as f:
    nb = json.load(f)

cell = [c for c in nb['cells'] if c.get('id') == 'helpers'][0]
code = ''.join(cell['source'])
print(code.encode('ascii', errors='replace').decode('ascii'))

