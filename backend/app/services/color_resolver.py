"""Resolve BO3 palette names to validated HEX colors."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from PIL import ImageColor
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_FALLBACK_HEX = "#D8D0C5"
_HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
_WHITESPACE = re.compile(r"\s+")
_CACHE: dict[str, dict[str, Any]] = {}
_KNOWN_COLOR_HEX = {
    "camel": "#C19A6B",
    "mustard": "#D4A017",
    "rust": "#B7410E",
    "terracotta": "#E2725B",
    "olive": "#808000",
    "cream": "#FFF4D6",
    "warm cream": "#F4E6C1",
    "apricot": "#F6B28B",
    "soft orange": "#EFA36B",
    "champagne": "#F7E7CE",
    "sand": "#CBB994",
    "peach": "#F6B6A6",
    "warm beige": "#D8B08C",
    "golden yellow": "#E6B84A",
    "coral": "#E77B68",
    "deep olive": "#59633A",
    "forest green": "#315B45",
    "warm brown": "#8A5A3B",
    "copper": "#B87333",
    "brick red": "#9E4035",
    "periwinkle": "#8E9FD4",
    "rose": "#C98291",
    "light aqua": "#9ADBD5",
    "soft lilac": "#C8B6D9",
    "baby blue": "#A8C7E8",
    "sage": "#A8B895",
}


class ResolvedColor(BaseModel):
    name: str
    hex: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")


class ResolvedColorBatch(BaseModel):
    colors: list[ResolvedColor] = Field(default_factory=list)


def _normalize_name(name: str) -> str:
    return _WHITESPACE.sub(" ", str(name).strip().lower())


def _css_hex(name: str) -> str | None:
    try:
        rgb = ImageColor.getrgb(name)
    except (TypeError, ValueError):
        return None
    return "#{:02X}{:02X}{:02X}".format(*rgb[:3])


def _resolved(name: str, hex_value: str) -> dict[str, Any]:
    return {"name": name, "hex": hex_value.upper(), "resolved": True}


def _fallback(name: str) -> dict[str, Any]:
    logger.warning("[BO3 ColorResolver] fallback: %s -> %s", name, _FALLBACK_HEX)
    return {"name": name, "hex": _FALLBACK_HEX, "resolved": False}


def _resolve_local(name: str) -> dict[str, Any] | None:
    css_hex = _css_hex(name)
    if css_hex:
        logger.info("[BO3 ColorResolver] CSS: %s -> %s", name, css_hex)
        return _resolved(name, css_hex)
    known_hex = _KNOWN_COLOR_HEX.get(name)
    if known_hex:
        logger.info("[BO3 ColorResolver] CSS: %s -> %s", name, known_hex)
        return _resolved(name, known_hex)
    return None


async def _resolve_with_llm(names: list[str]) -> dict[str, str]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or not names:
        return {}

    try:
        from langchain_groq import ChatGroq

        model_name = os.getenv("BO3_LLM_MODEL", "llama-3.1-8b-instant")
        llm = ChatGroq(
            model=model_name,
            temperature=0,
            api_key=api_key,
        ).with_structured_output(ResolvedColorBatch)
        result = llm.invoke(
            [
                (
                    "system",
                    (
                        "Resolve fashion color names to their most recognizable "
                        "display HEX values. Return only the requested names, "
                        "with valid #RRGGBB values. Do not omit names."
                    ),
                ),
                ("human", json.dumps({"colors": names}, ensure_ascii=True)),
            ]
        )
        if isinstance(result, dict):
            result = ResolvedColorBatch.model_validate(result)
        requested = set(names)
        resolved: dict[str, str] = {}
        for color in result.colors:
            name = _normalize_name(color.name)
            if name in requested and _HEX_PATTERN.fullmatch(color.hex):
                resolved[name] = color.hex.upper()
                logger.info("[BO3 ColorResolver] LLM: %s -> %s", name, resolved[name])
        return resolved
    except (
        ImportError,
        OSError,
        RuntimeError,
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        logger.warning("[BO3 ColorResolver] LLM unavailable: %s", error)
        return {}


async def resolve_color(name: str) -> dict[str, Any]:
    """Resolve one name using the shared cache and local strategies."""
    normalized = _normalize_name(name)
    if not normalized:
        return _fallback(normalized)
    cached = _CACHE.get(normalized)
    if cached is not None:
        logger.info("[BO3 ColorResolver] cache hit: %s", normalized)
        return dict(cached)
    local = _resolve_local(normalized)
    if local is not None:
        _CACHE[normalized] = local
        return dict(local)
    llm_colors = await _resolve_with_llm([normalized])
    result = (
        _resolved(normalized, llm_colors[normalized])
        if normalized in llm_colors
        else _fallback(normalized)
    )
    _CACHE[normalized] = result
    return dict(result)


def resolve_color_sync(name: str) -> dict[str, Any]:
    """Resolve only local names for the synchronous graph fallback."""
    normalized = _normalize_name(name)
    local = _resolve_local(normalized)
    if local is not None:
        return local
    return _fallback(normalized)


async def resolve_colors(names: list[str]) -> list[dict[str, Any]]:
    """Resolve a palette with at most one LLM request for all unknown names."""
    ordered_names: list[str] = []
    seen: set[str] = set()
    results: dict[str, dict[str, Any]] = {}
    unknown: list[str] = []

    for name in names:
        normalized = _normalize_name(name)
        if normalized in seen:
            continue
        seen.add(normalized)
        ordered_names.append(normalized)
        if not normalized:
            results[normalized] = _fallback(normalized)
            continue
        cached = _CACHE.get(normalized)
        if cached is not None:
            logger.info("[BO3 ColorResolver] cache hit: %s", normalized)
            results[normalized] = dict(cached)
            continue
        local = _resolve_local(normalized)
        if local is not None:
            results[normalized] = local
            _CACHE[normalized] = local
        else:
            unknown.append(normalized)

    llm_colors = await _resolve_with_llm(unknown)
    for normalized in unknown:
        result = (
            _resolved(normalized, llm_colors[normalized])
            if normalized in llm_colors
            else _fallback(normalized)
        )
        results[normalized] = result
        _CACHE[normalized] = result

    return [results[name] for name in ordered_names]
