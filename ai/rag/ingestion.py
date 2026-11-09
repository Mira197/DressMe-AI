"""Token-aware corpus chunking with traceable, stable document identities."""

import json
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

DEFAULT_CORPUS = Path(__file__).resolve().parents[2] / "data" / "knowledge" / "planner_cards.json"
CORPUS_ID = "dressme-bo6-v1"


def load_cards(path: Path | str = DEFAULT_CORPUS) -> list[dict]:
    cards = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for card in cards:
        for key in ("id", "title", "text", "source", "categories"):
            if not card.get(key):
                raise ValueError(f"Missing {key} in knowledge card")
        if card["id"] in seen:
            raise ValueError(f"Duplicate knowledge card: {card['id']}")
        seen.add(card["id"])
    return cards


def _windows(tokens: list[int], size: int, overlap: int):
    for start in range(0, len(tokens), size - overlap):
        yield tokens[start:start + size]
        if start + size >= len(tokens):
            break


def chunk_cards(cards: list[dict], tokenizer, strategy: str = "windows", size: int = 250,
                overlap: int = 40) -> list[dict]:
    if strategy not in {"windows", "paragraphs"}:
        raise ValueError("Unknown chunk strategy")
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("Expected 0 <= overlap < positive size")
    chunks = []
    for card in cards:
        text = f"{card['title']}\n\n{card['text']}"
        if strategy == "windows":
            parts = [text]
        else:
            parts = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
            if len(parts) > 1:
                parts = [parts[0] + "\n\n" + parts[1], *parts[2:]]
        index = 0
        for part in parts:
            tokens = tokenizer.encode(part, add_special_tokens=False)
            for window in _windows(tokens, size, overlap if strategy == "windows" else 0):
                decoded = tokenizer.decode(window, skip_special_tokens=True).strip()
                if not decoded:
                    continue
                key = f"{CORPUS_ID}/{strategy}/{card['id']}/{index}"
                chunks.append({
                    "id": str(uuid5(NAMESPACE_URL, key)),
                    "source_id": card["id"], "title": card["title"], "text": decoded,
                    "source": card["source"], "categories": card["categories"],
                    "review_status": card.get("review_status", "human_review_pending"),
                    "strategy": strategy, "chunk_index": index,
                    "token_count": len(window), "corpus_id": CORPUS_ID,
                })
                index += 1
    return chunks
