import json

with open('notebooks/qwen_visual_audit_bo2.ipynb', encoding='utf-8') as f:
    nb = json.load(f)

for i, cell in enumerate(nb['cells']):
    if cell['cell_type'] == 'code':
        cid = cell.get('id', str(i))
        src = ''.join(cell['source'])
        print(f"=== Cell {i} ({cid}) ===")
        # Check syntax
        try:
            # Strip IPython magics like %%capture, !pip, etc. for syntax check
            clean_lines = [
                l for l in src.splitlines() 
                if not l.strip().startswith('!') and not l.strip().startswith('%')
            ]
            compile('\n'.join(clean_lines), f'cell_{i}', 'exec')
            print("Syntax OK")
        except Exception as e:
            print(f"Syntax Error: {e}")

