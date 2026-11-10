"""
DressMe BO2 — Favorites Persistence Service.
Phase 8: My Saved Looks (2D Outfit Favorites).

Provides lightweight, thread-safe, atomic JSON file persistence for
saving and managing 2D outfit recommendations without database dependencies
or AI re-computations.
"""

import hashlib
import json
import logging
import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from backend.app.api.bo2.schemas_favorites_bo2 import (
    FavoriteCreateRequestBO2,
    FavoriteOutfitBO2,
)

logger = logging.getLogger("favorites_service_bo2")

# Default storage location: backend/data/saved_outfits_bo2.json
_DEFAULT_STORAGE_PATH = (
    Path(__file__).resolve().parent.parent.parent / "data" / "saved_outfits_bo2.json"
)

_file_lock = threading.Lock()


def _compute_outfit_signature(outfit_id: str, garments: list) -> str:
    """Compute a deterministic hash signature for an outfit based on garment composition.
    
    This ensures that even if outfit_id changes across sessions, an identical
    garment composition is recognized as a duplicate.
    """
    normalized_garments = []
    for g in garments:
        name = (g.name if hasattr(g, "name") else g.get("name", "")).strip().lower()
        cat = (g.category if hasattr(g, "category") else g.get("category", "")).strip().lower()
        img = (g.image_url if hasattr(g, "image_url") else g.get("image_url", "")) or ""
        normalized_garments.append(f"{cat}:{name}:{img}")
    normalized_garments.sort()
    raw = "|".join(normalized_garments)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class FavoritesServiceBO2:
    """Thread-safe JSON persistence service for BO2 saved outfits."""

    def __init__(self, storage_path: Optional[Path] = None):
        self.storage_path = storage_path or _DEFAULT_STORAGE_PATH

    def _ensure_storage_exists(self) -> None:
        """Create parent directory and empty JSON file if not present."""
        if not self.storage_path.parent.exists():
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.storage_path.exists():
            self._write_raw([])

    def _read_raw(self) -> List[dict]:
        """Read and parse favorites JSON data safely.
        
        If file is malformed or corrupted, preserves a backup and falls back
        gracefully to an empty list rather than destroying user data or crashing.
        """
        self._ensure_storage_exists()
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    return []
                data = json.loads(content)
                if isinstance(data, list):
                    return data
                logger.warning(
                    f"Expected list in {self.storage_path}, found {type(data)}. Returning empty list."
                )
                return []
        except (json.JSONDecodeError, OSError) as e:
            logger.error(f"Error reading favorites file {self.storage_path}: {e}")
            # Malformed JSON recovery: create backup before resetting
            try:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_path = self.storage_path.with_suffix(f".corrupt_{timestamp}.json")
                shutil.copy2(self.storage_path, backup_path)
                logger.warning(f"Preserved corrupt favorites file to {backup_path}")
            except Exception as backup_err:
                logger.error(f"Failed to create backup of corrupt favorites: {backup_err}")
            return []

    def _write_raw(self, data: List[dict]) -> None:
        """Atomically write data to JSON using a temporary file replacement.
        
        Uses tempfile in the same directory and os.replace to guarantee atomic
        updates on POSIX and Windows filesystems.
        """
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        dir_path = self.storage_path.parent
        
        fd, tmp_path = tempfile.mkstemp(dir=dir_path, prefix="fav_tmp_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.storage_path)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def list_favorites(self) -> List[FavoriteOutfitBO2]:
        """Return all saved outfits ordered by creation date (newest first)."""
        with _file_lock:
            raw_list = self._read_raw()
            items = []
            for item in raw_list:
                try:
                    items.append(FavoriteOutfitBO2(**item))
                except Exception as e:
                    logger.warning(f"Skipping invalid favorites entry: {e}")
            # Newest first
            items.reverse()
            return items

    def save_favorite(self, req: FavoriteCreateRequestBO2) -> FavoriteOutfitBO2:
        """Save an outfit recommendation to favorites.
        
        Deduplication rule:
        If an outfit with the same `outfit_id` or identical garment signature
        already exists, the existing favorite is returned without duplicating.
        """
        with _file_lock:
            raw_list = self._read_raw()
            new_sig = _compute_outfit_signature(req.outfit_id, req.garments)

            # Check for existing duplicate by outfit_id or garment signature
            for item in raw_list:
                existing_outfit_id = item.get("outfit_id")
                existing_garments = item.get("garments", [])
                existing_sig = item.get("signature") or _compute_outfit_signature(
                    existing_outfit_id, existing_garments
                )

                if existing_outfit_id == req.outfit_id or existing_sig == new_sig:
                    logger.info(
                        f"Outfit '{req.title}' ({req.outfit_id}) already in favorites. Returning existing."
                    )
                    return FavoriteOutfitBO2(**item)

            # Generate unique favorite ID
            fav_id = f"fav_{new_sig}"
            now_iso = datetime.now(timezone.utc).isoformat()

            favorite_dict = {
                "id": fav_id,
                "outfit_id": req.outfit_id,
                "title": req.title,
                "occasion": req.occasion,
                "style_match_percent": req.style_match_percent,
                "garments": [g.model_dump() for g in req.garments],
                "scores": req.scores.model_dump() if req.scores else None,
                "explanation": req.explanation,
                "style_chips": req.style_chips,
                "signature": new_sig,
                "created_at": now_iso,
            }

            raw_list.append(favorite_dict)
            self._write_raw(raw_list)
            logger.info(f"Saved favorite '{req.title}' with ID {fav_id}")
            return FavoriteOutfitBO2(**favorite_dict)

    def delete_favorite(self, identifier: str) -> bool:
        """Remove a favorite by either its `id` (fav_...) or `outfit_id`.
        
        Returns True if an item was found and removed, False otherwise.
        """
        with _file_lock:
            raw_list = self._read_raw()
            initial_count = len(raw_list)
            filtered = [
                item
                for item in raw_list
                if item.get("id") != identifier and item.get("outfit_id") != identifier
            ]

            if len(filtered) < initial_count:
                self._write_raw(filtered)
                logger.info(f"Removed favorite matching identifier '{identifier}'")
                return True
            return False

    def is_favorite(self, identifier: str) -> bool:
        """Check if an outfit is saved by either `id` or `outfit_id`."""
        with _file_lock:
            raw_list = self._read_raw()
            return any(
                item.get("id") == identifier or item.get("outfit_id") == identifier
                for item in raw_list
            )


# Default singleton instance
favorites_service_bo2 = FavoritesServiceBO2()
