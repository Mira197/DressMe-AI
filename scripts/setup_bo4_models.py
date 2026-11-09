"""Download the BO4 base CLIP model into the runtime cache.

The model is intentionally not stored in Git. Run this once before starting
the BO4 API when trained compatibility is enabled.
"""

from pathlib import Path

from huggingface_hub import snapshot_download


ROOT = Path(__file__).resolve().parents[1]
BO4_ROOT = ROOT / "ai" / "agents" / "bo4_farah_smart_shopping"
CACHE_ROOT = BO4_ROOT / "bo4_farah_hf_cache"


def main() -> None:
    snapshot_download(
        repo_id="openai/clip-vit-base-patch32",
        cache_dir=str(CACHE_ROOT / "bo4_farah_hub"),
        local_dir=None,
        local_dir_use_symlinks=False,
    )
    print(f"BO4 CLIP model ready in {CACHE_ROOT}")


if __name__ == "__main__":
    main()
