"""Check ZooClaw dataset fields to understand what color information is available."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datasets import load_dataset

ds = load_dataset('srpone/zooclaw-fashion-eval', split='corpus', streaming=True)
for i, item in enumerate(ds):
    if i == 0:
        print('Fields in ZooClaw corpus:', list(item.keys()))
    name = str(item.get('title') or '')
    brand = str(item.get('brand') or '')
    dem = str(item.get('demographic') or '')
    cat = str(item.get('category') or '')
    # Check for any color-like field
    color_field = item.get('color') or item.get('colour') or item.get('color_name') or 'NOT FOUND'
    print(f"[{i}] {name[:60]} | brand={brand[:20]} | cat={cat} | dem={dem} | color_field={color_field}")
    if i >= 9:
        break

