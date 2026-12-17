"""Inspect contents of hm_images_50k_optimized.zip remotely without downloading."""
import zipfile
import fsspec

url = "https://huggingface.co/datasets/stephenhoang/hm-fashion-images-demo/resolve/main/hm_images_50k_optimized.zip"
print(f"Inspecting zip central directory remotely: {url}...")
try:
    with fsspec.open(url, "rb") as f:
        zf = zipfile.ZipFile(f)
        names = zf.namelist()
        print(f"Total files in zip: {len(names)}")
        print("Sample 10 files:", names[:10])
except Exception as e:
    print("Remote zip inspection error:", e)

