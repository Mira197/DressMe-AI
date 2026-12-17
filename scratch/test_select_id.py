import datasets, time

t0 = time.time()
ds = datasets.load_dataset('benitomartin/fashion-product-images-small-900x1200', split='train', streaming=True)
ds_id = ds.select_columns(['id'])

TARGET_IDS = {7193, 44581, 57139, 2629, 50784, 3391, 14869, 2049, 21173, 20232, 19342, 2288, 39727}
found = {}
count = 0

print("Scanning with select_columns(['id'])...")
for row in ds_id:
    count += 1
    gid = row['id']
    if gid in TARGET_IDS:
        found[gid] = count
        print(f"[{count}] Found {gid} ({len(found)}/{len(TARGET_IDS)}) in {time.time()-t0:.1f}s")
        if len(found) == len(TARGET_IDS):
            break
    if count % 2000 == 0:
        print(f"[{count} rows] found {len(found)} in {time.time()-t0:.1f}s")
    if count >= 10000:
        break

print(f"Done in {time.time()-t0:.1f}s: {found}")
