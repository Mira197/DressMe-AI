"""BO2 — Deduplication Engine & Perceptual Hashing for Fashion Catalog V3.

Provides three-level duplicate detection:
  Level 1: Same source_dataset + original_id (Deterministic Identity)
  Level 2: Exact image content hash (SHA-256 / MD5)
  Level 3: Near-duplicates using perceptual hashing (dHash/pHash) and/or CLIP cosine similarity

Guarantees ingestion idempotency: running twice with identical inputs adds 0 duplicates.
"""

import hashlib
import io
import logging
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
from PIL import Image

try:
    import imagehash
    HAS_IMAGEHASH = True
except ImportError:
    HAS_IMAGEHASH = False

logger = logging.getLogger("deduplication_bo2")

# Perceptual hash Hamming distance threshold (default <= 4 out of 64 bits = near identical)
PHASH_HAMMING_THRESHOLD = 4
DHASH_HAMMING_THRESHOLD = 4
CLIP_SIMILARITY_THRESHOLD = 0.985


def compute_stable_id_bo2(source_dataset: str, original_id: Any) -> int:
    """Generate a deterministic, 64-bit safe positive integer ID for Qdrant.

    For known sources:
      - 'hm': 100_000_000 + int(original_id) (if already 9-digit int, preserved)
      - 'zooclaw': 900_000_000 + int(original_id)
      - 'myntra_ashraq': 800_000_000 + int(original_id) (or original int if prod)
    For arbitrary new sources:
      - Deterministic 60-bit integer derived from SHA-256 of '{source}:{original_id}'.
    """
    src = str(source_dataset or "").strip().lower()
    orig_str = str(original_id or "").strip()

    # If already a valid int from existing collections:
    if src == "hm":
        try:
            val = int(orig_str)
            if val >= 100_000_000:
                return val
            return 100_000_000 + val
        except ValueError:
            pass

    if src == "zooclaw":
        try:
            val = int(orig_str)
            if val >= 900_000_000:
                return val
            return 900_000_000 + val
        except ValueError:
            pass

    if src in ("myntra_ashraq", "ashraq", "myntra"):
        try:
            val = int(orig_str)
            # If from prod collection (e.g. 1607, 2288) or v2 (800000000 + id)
            return val
        except ValueError:
            pass

    # Generic deterministic fallback: 60-bit integer from SHA-256
    hash_bytes = hashlib.sha256(f"{src}:{orig_str}".encode("utf-8")).hexdigest()
    return int(hash_bytes[:15], 16)


def compute_image_sha256_bo2(image: Image.Image) -> str:
    """Compute SHA-256 hash of normalized image bytes (RGB JPEG quality 95)."""
    buf = io.BytesIO()
    rgb = image.convert("RGB")
    rgb.save(buf, format="JPEG", quality=95)
    return hashlib.sha256(buf.getvalue()).hexdigest()


def compute_image_phash_bo2(image: Image.Image) -> str:
    """Compute 64-bit DCT perceptual hash (pHash) as a 16-character hex string."""
    if HAS_IMAGEHASH:
        rgb = image.convert("RGB")
        return str(imagehash.phash(rgb))
    
    # Fallback DCT implementation if imagehash missing
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    pixels = np.array(gray, dtype=np.float32)
    dct = np.fft.fft2(pixels).real[:8, :8]
    med = np.median(dct[1:, 1:])
    diff = dct[:8, :8] > med
    return "".join(f"{b:02x}" for b in np.packbits(diff.flatten()))


def compute_image_dhash_bo2(image: Image.Image, hash_size: int = 8) -> str:
    """Compute difference hash (dHash) as a hex string."""
    if HAS_IMAGEHASH:
        rgb = image.convert("RGB")
        return str(imagehash.dhash(rgb))

    gray = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    pixels = np.array(gray, dtype=np.int32)
    diff = pixels[:, 1:] > pixels[:, :-1]
    return "".join(f"{b:02x}" for b in np.packbits(diff.flatten()))


def hamming_distance_bo2(hash1: str, hash2: str) -> int:
    """Compute Hamming distance between two hex hash strings."""
    try:
        val1 = int(hash1, 16)
        val2 = int(hash2, 16)
        return bin(val1 ^ val2).count("1")
    except Exception:
        return 999


def cosine_similarity_bo2(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two normalized L2 embeddings."""
    v1 = np.asarray(vec1, dtype=np.float32)
    v2 = np.asarray(vec2, dtype=np.float32)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return float(np.dot(v1, v2) / (norm1 * norm2))


class DeduplicationIndexBO2:
    """In-memory multi-level deduplication registry for catalog ingestion."""

    def __init__(
        self,
        phash_threshold: int = PHASH_HAMMING_THRESHOLD,
        dhash_threshold: int = DHASH_HAMMING_THRESHOLD,
        clip_threshold: float = CLIP_SIMILARITY_THRESHOLD,
    ):
        self.phash_threshold = phash_threshold
        self.dhash_threshold = dhash_threshold
        self.clip_threshold = clip_threshold

        # Level 1: (source_dataset, str(original_id)) -> garment_id
        self.source_id_map: Dict[Tuple[str, str], int] = {}
        # Garment ID set
        self.seen_garment_ids: Set[int] = set()
        # Level 2: sha256 -> garment_id
        self.content_hash_map: Dict[str, int] = {}
        # Level 3: list of (garment_id, phash, dhash, vector)
        self.visual_index: List[Dict[str, Any]] = []

    def load_from_existing_points(self, points: List[Any]) -> None:
        """Seed the deduplication index from existing Qdrant points."""
        loaded = 0
        for pt in points:
            gid = pt.id
            payload = pt.payload or {}
            src = payload.get("source_dataset", "unknown")
            orig_id = payload.get("original_id", gid)
            content_hash = payload.get("content_hash", "")
            phash = payload.get("phash", "")
            dhash = payload.get("dhash", "")
            vec = pt.vector if hasattr(pt, "vector") else None

            self.register(
                garment_id=gid,
                source_dataset=src,
                original_id=orig_id,
                content_hash=content_hash,
                phash=phash,
                dhash=dhash,
                vector=vec,
            )
            loaded += 1
        logger.info(f"Loaded {loaded} existing points into DeduplicationIndexBO2.")

    def check_duplicate(
        self,
        source_dataset: str,
        original_id: Any,
        content_hash: Optional[str] = None,
        phash: Optional[str] = None,
        dhash: Optional[str] = None,
        vector: Optional[List[float]] = None,
    ) -> Tuple[bool, str, Optional[int]]:
        """Check if an item is a duplicate across any of the 3 detection levels.

        Returns:
            (is_duplicate, reason, matched_garment_id)
        """
        src_key = (str(source_dataset).strip().lower(), str(original_id).strip())

        # Level 1: Same source + original ID
        if src_key in self.source_id_map:
            matched_id = self.source_id_map[src_key]
            return True, f"level1_identity_match (source={src_key[0]}, orig={src_key[1]})", matched_id

        # Level 2: Exact content hash match (SHA-256)
        if content_hash and content_hash in self.content_hash_map:
            matched_id = self.content_hash_map[content_hash]
            return True, f"level2_exact_content_hash_match (sha256={content_hash[:12]}...)", matched_id

        # Level 3: Perceptual near-duplicate & CLIP similarity
        if phash or dhash or vector:
            for item in self.visual_index:
                # Perceptual hash distance check
                p_dist = (
                    hamming_distance_bo2(phash, item["phash"])
                    if (phash and item.get("phash"))
                    else 999
                )
                d_dist = (
                    hamming_distance_bo2(dhash, item["dhash"])
                    if (dhash and item.get("dhash"))
                    else 999
                )

                if p_dist <= self.phash_threshold and d_dist <= self.dhash_threshold:
                    matched_id = item["garment_id"]
                    return (
                        True,
                        f"level3_perceptual_hash_match (phash_dist={p_dist}, dhash_dist={d_dist})",
                        matched_id,
                    )

                # High CLIP vector similarity check (visual twin)
                if vector and item.get("vector") is not None:
                    sim = cosine_similarity_bo2(vector, item["vector"])
                    if sim >= self.clip_threshold:
                        matched_id = item["garment_id"]
                        return (
                            True,
                            f"level3_clip_near_duplicate (cosine_sim={sim:.4f} >= {self.clip_threshold})",
                            matched_id,
                        )

        return False, "unique", None

    def register(
        self,
        garment_id: int,
        source_dataset: str,
        original_id: Any,
        content_hash: Optional[str] = None,
        phash: Optional[str] = None,
        dhash: Optional[str] = None,
        vector: Optional[List[float]] = None,
    ) -> None:
        """Register a newly ingested or verified garment in the index."""
        src_key = (str(source_dataset).strip().lower(), str(original_id).strip())
        self.source_id_map[src_key] = garment_id
        self.seen_garment_ids.add(garment_id)

        if content_hash:
            self.content_hash_map[content_hash] = garment_id

        self.visual_index.append({
            "garment_id": garment_id,
            "phash": phash,
            "dhash": dhash,
            "vector": vector,
        })

