"""
BO2 Phase 3B Pilot — Step 2: Download / Cache Pilot Images
===========================================================
Downloads or copies images for the 100 selected pilot garments.

Strategy:
- ZooClaw: reuse images from images_zooclaw_bo2/ where corpus_id matches;
  stream corpus for any missing IDs (up to STREAM_LIMIT rows).
- H&M: stream tomytjandra/h-and-m-fashion-caption to get images by article_id.
  Maintains a set of needed IDs and saves on match.

Output: dataset_benchmark_bo2/images_pilot_bo2/pilot_{zoo|hm}_{id}.jpg
"""

import sys, os, io, json, shutil
sys.path.insert(0, 'd:/5emeesprit/PI/DressMe-AI')

from PIL import Image
from datasets import load_dataset

SELECTION_PATH  = 'dataset_benchmark_bo2/pilot_selection_bo2.json'
PILOT_IMG_DIR   = 'dataset_benchmark_bo2/images_pilot_bo2'
ZOOCLAW_SRC_DIR = 'dataset_benchmark_bo2/images_zooclaw_bo2'
HM_SRC_DIR      = 'dataset_benchmark_bo2/images_hm_bo2'

STREAM_LIMIT_ZOO = 10000
STREAM_LIMIT_HM  = 5000


def load_selection():
    with open(SELECTION_PATH, encoding='utf-8') as f:
        return json.load(f)


def copy_existing_zooclaw(zooclaw_items, os_makedirs=True):
    """Reuse already-downloaded zooclaw images from Phase 3A where possible."""
    os.makedirs(PILOT_IMG_DIR, exist_ok=True)
    reused, needed = [], []

    for item in zooclaw_items:
        corpus_id = item['original_id']
        src = os.path.join(ZOOCLAW_SRC_DIR, f'zooclaw_{corpus_id}.jpg')
        dst = os.path.join(PILOT_IMG_DIR, item['local_filename'])

        if os.path.exists(dst):
            reused.append(corpus_id)
        elif os.path.exists(src):
            shutil.copy2(src, dst)
            reused.append(corpus_id)
        else:
            needed.append(corpus_id)

    print(f"ZooClaw: {len(reused)} reused from Phase 3A, {len(needed)} need streaming")
    return set(needed)


def stream_missing_zooclaw(needed_ids):
    """Stream ZooClaw corpus and save images for the needed corpus_ids."""
    if not needed_ids:
        return 0

    print(f"Streaming ZooClaw corpus for {len(needed_ids)} missing images...")
    ds = load_dataset('srpone/zooclaw-fashion-eval', split='corpus', streaming=True)

    remaining = set(needed_ids)
    saved = 0
    scanned = 0

    for item in ds:
        scanned += 1
        if scanned > STREAM_LIMIT_ZOO or not remaining:
            break

        corpus_id = item.get('corpus_id')
        if corpus_id not in remaining:
            continue

        image = item.get('image')
        if image is None:
            continue

        if not isinstance(image, Image.Image):
            try:
                image = Image.open(io.BytesIO(image))
            except Exception:
                continue

        dst = os.path.join(PILOT_IMG_DIR, f'pilot_zoo_{corpus_id}.jpg')
        try:
            image.convert('RGB').save(dst, 'JPEG', quality=90)
            remaining.discard(corpus_id)
            saved += 1
            print(f"  Saved pilot_zoo_{corpus_id}.jpg ({image.size})")
        except Exception as e:
            print(f"  Error saving zooclaw_{corpus_id}: {e}")

    if remaining:
        print(f"  WARNING: {len(remaining)} ZooClaw images not found after scanning {scanned} rows: {list(remaining)[:5]}")

    return saved


def copy_existing_hm(hm_items):
    """Reuse already-downloaded H&M images from Phase 3A where possible."""
    os.makedirs(PILOT_IMG_DIR, exist_ok=True)
    # Build mapping from article_id to Phase 3A filename
    # Phase 3A files are: hm_0.jpg, hm_2.jpg, ... but stored by index, not article_id
    # We need to match by article_id from sample_metadata_bo2.json

    try:
        with open('dataset_benchmark_bo2/sample_metadata_bo2.json', encoding='utf-8') as f:
            meta = json.load(f)
        # H&M items in metadata have 'id' field (the article_id used during sampling)
        hm_meta = [x for x in meta if 'hm' in x.get('dataset','').lower()]
        id_to_file = {}
        for x in hm_meta:
            art_id = str(x.get('id', ''))
            fname = x.get('filename', '')
            if art_id and fname:
                id_to_file[art_id] = fname
    except Exception:
        id_to_file = {}

    reused, needed = [], []
    for item in hm_items:
        art_id = str(item['original_id'])
        dst = os.path.join(PILOT_IMG_DIR, item['local_filename'])
        if os.path.exists(dst):
            reused.append(art_id)
            continue
        # Try matching from Phase 3A
        if art_id in id_to_file:
            src = os.path.join(HM_SRC_DIR, id_to_file[art_id])
            if os.path.exists(src):
                shutil.copy2(src, dst)
                reused.append(art_id)
                continue
        needed.append(item['original_id'])

    print(f"H&M: {len(reused)} reused from Phase 3A, {len(needed)} need streaming")
    return set(needed)


def stream_missing_hm(hm_items, needed_ids):
    """Stream H&M caption dataset to get images for needed article_ids."""
    if not needed_ids:
        return 0

    print(f"Streaming H&M caption dataset for {len(needed_ids)} images...")
    # Build a map from article_id to item for saving
    id_to_item = {item['original_id']: item for item in hm_items}

    ds = load_dataset('tomytjandra/h-and-m-fashion-caption', split='train', streaming=True)

    remaining = set(needed_ids)
    saved = 0
    scanned = 0

    for row in ds:
        scanned += 1
        if scanned > STREAM_LIMIT_HM or not remaining:
            break

        # Try to match by article_id field
        art_id = row.get('article_id') or row.get('id')
        if art_id is None:
            # Try matching by filename pattern in caption
            caption = str(row.get('caption', '') or row.get('text', '') or '')
            continue

        try:
            art_id = int(art_id)
        except Exception:
            continue

        if art_id not in remaining:
            continue

        image = row.get('image') or row.get('img')
        if image is None:
            continue

        if not isinstance(image, Image.Image):
            try:
                image = Image.open(io.BytesIO(image))
            except Exception:
                continue

        item = id_to_item.get(art_id)
        if item is None:
            continue

        dst = os.path.join(PILOT_IMG_DIR, item['local_filename'])
        try:
            image.convert('RGB').save(dst, 'JPEG', quality=90)
            remaining.discard(art_id)
            saved += 1
            if saved % 10 == 0:
                print(f"  Saved {saved} H&M images so far...")
        except Exception as e:
            print(f"  Error saving hm_{art_id}: {e}")

    if remaining:
        print(f"  WARNING: {len(remaining)} H&M images not found after scanning {scanned} rows.")
        print(f"  Missing IDs (first 5): {list(remaining)[:5]}")

    print(f"  Scanned {scanned} H&M caption rows, saved {saved}")
    return saved


def verify_images():
    """Verify all saved images are valid JPEG files."""
    files = [f for f in os.listdir(PILOT_IMG_DIR) if f.endswith('.jpg')]
    valid, invalid = 0, []
    for fname in files:
        path = os.path.join(PILOT_IMG_DIR, fname)
        try:
            with Image.open(path) as img:
                img.verify()
            valid += 1
        except Exception as e:
            invalid.append((fname, str(e)))

    print(f"\nImage verification: {valid} valid, {len(invalid)} invalid")
    for fname, err in invalid[:5]:
        print(f"  INVALID: {fname} — {err}")
    return valid, invalid


def main():
    print("Loading pilot selection...")
    selection = load_selection()

    zooclaw_items = [x for x in selection if x['source_dataset'] == 'zooclaw']
    hm_items      = [x for x in selection if x['source_dataset'] == 'hm']
    print(f"ZooClaw: {len(zooclaw_items)} | H&M: {len(hm_items)}")

    # ZooClaw images
    needed_zoo = copy_existing_zooclaw(zooclaw_items)
    zoo_saved  = stream_missing_zooclaw(needed_zoo)

    # H&M images
    needed_hm = copy_existing_hm(hm_items)
    hm_saved  = stream_missing_hm(hm_items, needed_hm)

    # Final verification
    print(f"\n=== Summary ===")
    print(f"ZooClaw: {len(zooclaw_items) - len(needed_zoo)} reused + {zoo_saved} streamed")
    print(f"H&M: {len(hm_items) - len(needed_hm)} reused + {hm_saved} streamed")

    valid, invalid = verify_images()

    # List what we actually have
    files = sorted(os.listdir(PILOT_IMG_DIR))
    zoo_files = [f for f in files if f.startswith('pilot_zoo_')]
    hm_files  = [f for f in files if f.startswith('pilot_hm_')]
    print(f"\nFiles in {PILOT_IMG_DIR}:")
    print(f"  ZooClaw images: {len(zoo_files)}")
    print(f"  H&M images: {len(hm_files)}")
    print(f"  Total: {len(files)}")


if __name__ == '__main__':
    main()

