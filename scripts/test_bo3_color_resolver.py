"""Validate BO3 color-name resolution and fallback metadata."""

from __future__ import annotations

import asyncio
import re

from backend.app.services.color_resolver import resolve_colors

NAMES = [
    "bright orange",
    "bright red",
    "gold",
    "warm white",
    "yellow",
    "apricot",
    "champagne",
    "sand",
    "soft orange",
    "warm cream",
    "jade green",
    "dusty rose",
    "soft mauve",
]
HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
FALLBACK_HEX = "#D8D0C5"


async def main() -> None:
    results = await resolve_colors(NAMES)
    assert len(results) == len(NAMES)
    assert all(HEX_PATTERN.fullmatch(color["hex"]) for color in results)
    assert all(isinstance(color["resolved"], bool) for color in results)
    assert all(
        color["resolved"] or color["hex"] == FALLBACK_HEX for color in results
    )

    local = sum(color["resolved"] for color in results if color["name"] in {
        "gold",
        "yellow",
        "apricot",
        "champagne",
        "sand",
        "soft orange",
        "warm cream",
    })
    llm = sum(
        color["resolved"]
        for color in results
        if color["name"]
        not in {"gold", "yellow", "apricot", "champagne", "sand", "soft orange", "warm cream"}
    )
    fallback = sum(not color["resolved"] for color in results)

    print("=== BO3 COLOR RESOLVER ===")
    for color in results:
        print(f"{color['name']:<16} {color['hex']} resolved={color['resolved']}")
    print("resolved locally:", local)
    print("resolved by LLM:", llm)
    print("fallback:", fallback)


if __name__ == "__main__":
    asyncio.run(main())
