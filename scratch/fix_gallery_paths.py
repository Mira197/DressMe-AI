import sys
sys.stdout.reconfigure(encoding='utf-8')

with open("scratch/phase2e_gallery.html", "r", encoding="utf-8") as f:
    content = f.read()

original_count = content.count('src="scratch/pilot_images/') + content.count('src="scratch/phase2e_images/')

content = content.replace('src="scratch/pilot_images/', 'src="pilot_images/')
content = content.replace('src="scratch/phase2e_images/', 'src="phase2e_images/')

fixed_count = original_count - content.count('src="scratch/pilot_images/') - content.count('src="scratch/phase2e_images/')

with open("scratch/phase2e_gallery.html", "w", encoding="utf-8") as f:
    f.write(content)

print(f"Fixed {fixed_count} path references in phase2e_gallery.html")
# Verify remaining scratch/ references in src attributes
remaining = [line.strip() for line in content.split('\n') if 'src="scratch/' in line]
if remaining:
    print(f"WARNING: {len(remaining)} remaining 'src=scratch/' references found:")
    for r in remaining[:5]:
        print(f"  {r}")
else:
    print("All image src paths fixed - no 'src=scratch/' references remain")
