import re
import os

for html_file in ['scratch/phase2e_gallery.html', 'scratch/phase2f_vto_gallery.html']:
    print(f"--- Checking {html_file} ---")
    with open(html_file, 'r', encoding='utf-8') as f:
        content = f.read()

    srcs = re.findall(r'src=["\'](.*?)["\']', content)
    unique_srcs = sorted(set(srcs))
    print(f"Total src count: {len(srcs)}, Unique: {len(unique_srcs)}")

    broken = []
    for s in unique_srcs:
        p = os.path.normpath(os.path.join('scratch', s))
        if not os.path.exists(p):
            broken.append((s, p))
            print(f"  [BROKEN] {s} -> looked for {p}")

    print(f"Result for {html_file}: {len(broken)} broken images.\n")
