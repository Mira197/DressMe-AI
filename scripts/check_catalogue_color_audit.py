"""Summarize an actual audit and render a visual diagnostic sample of changes."""
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / 'outputs'
report = json.loads((ROOT / 'data/processed/color-audit/report.json').read_text(encoding='utf-8'))
OUTPUT.mkdir(exist_ok=True)
(OUTPUT / 'catalogue-color-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
changed = [row for row in report['products'] if row['status'] == 'corrected']
summary = {**report['summary'], 'transitions': dict(Counter(f"{row['before']} -> {row['after']}" for row in changed))}
(OUTPUT / 'catalogue-color-audit-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
sample = changed[::max(1, len(changed)//24)][:24]
sheet = Image.new('RGB', (960, 270*((len(sample)+5)//6)), 'white')
draw = ImageDraw.Draw(sheet)
for i, row in enumerate(sample):
    x, y = (i % 6)*160, (i//6)*270
    with Image.open(ROOT / 'data/processed/discovery_images' / f"{row['id']}.jpg") as image:
        image = image.convert('RGB'); image.thumbnail((150, 190))
        # Enlarge low-resolution catalogue images for inspection, preserving aspect ratio.
        image = image.resize((image.width*2, image.height*2)); image.thumbnail((150, 190))
        sheet.paste(image, (x+(160-image.width)//2, y))
    draw.text((x+5,y+195), f"{i+1}: {row['before']} > {row['after']}", fill='black')
    title = row['title']
    for line in range(3):
        draw.text((x+5,y+213+line*14), title[line*23:(line+1)*23], fill='black')
sheet.save(OUTPUT / 'catalogue-color-audit-sample.jpg')
print(json.dumps(summary, ensure_ascii=False, indent=2))
