"""BO2 — Personalized Outfit Recommendation & Compatibility Engine.

Generates complete, cohesive outfits (top + bottom + footwear + optional outerwear/accessories)
from the BO2 Qdrant collection, evaluates multi-factor compatibility, and ranks the
Top-3 recommendations with transparent, explainable scores.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
from pydantic import BaseModel, Field

from ai.stylist_bo2.profile_bo2 import UserProfileBO2, load_profile_bo2, LIFESTYLE_OCCASION_WEIGHTS
from ai.stylist_bo2.metadata_validator_bo2 import is_children_garment_bo2, CANONICAL_COLORS
from ai.stylist_bo2.retrieval_bo2 import (
    search_garments_bo2,
    encode_text_bo2,
    get_active_catalog_mode_bo2,
)

logger = logging.getLogger("recommender_bo2")

# Documented heuristic scoring weights (sum = 1.0)
# Phase 6.1.1: OCCASION increased 0.25→0.30, VISUAL decreased 0.25→0.20 (boost evening/work relevance)
#              SEASON increased 0.10→0.15, COLOR decreased 0.20→0.15 (better seasonal differentiation)
WEIGHT_VISUAL = 0.20      # CLIP visual feature harmony (pairwise cosine similarity)
WEIGHT_COLOR = 0.15       # Color palette coordination & neutral anchoring
WEIGHT_OCCASION = 0.30    # Occasion and formality appropriateness
WEIGHT_PROFILE = 0.20     # User Style DNA, preferred colors & favorite items
WEIGHT_SEASON = 0.15      # Seasonal weather suitability

NEUTRAL_COLORS: Set[str] = {
    "black", "white", "beige", "grey", "gray", "navy blue", "blue",
    "cream", "brown", "tan", "stone", "khaki", "taupe", "charcoal", "olive"
}

OCCASION_RULES = {
    "university": {
        "preferred_articles": {
            "shirts", "tshirts", "t-shirt", "t-shirts", "tops", "jeans", "trousers", "casual shoes",
            "sports shoes", "blazers", "jackets", "sweaters", "backpacks", "handbags", "flats", "boots",
            "cardigan", "hoodie", "sweater"
        },
        "avoid_articles": {"flip flops", "swimwear", "formal shoes", "ski pants", "ski", "bibs", "bib"},
        "formality": "smart_casual",
    },
    "work": {
        "preferred_articles": {
            "shirts", "blazers", "trousers", "jackets", "formal shoes",
            "heels", "flats", "handbags", "belts", "watches", "coats", "blouse", "suit",
            "sweater", "sweaters", "cardigan"
        },
        "avoid_articles": {
            "flip flops", "shorts", "track pants", "tshirts", "t-shirt", "t-shirts", "tank top", "crop top",
            "leggings", "jeggings", "casual shoes", "sports shoes", "swimwear", "hoodie", "hood", "sweatshirt", "sweatpants",
            "joggers", "jogger", "ski pants", "ski", "bibs", "bib", "overalls", "dungarees", "bikini",
            "tunic", "halter", "tube"
        },
        "formality": "business_casual",
    },
    "casual": {
        "preferred_articles": {
            "tshirts", "t-shirt", "shirts", "tops", "jeans", "shorts", "track pants",
            "casual shoes", "sports shoes", "jackets", "sweaters", "backpacks", "leggings", "flats", "sandals", "hoodie"
        },
        "avoid_articles": {"swimwear", "formal shoes", "ski pants", "ski", "bibs", "bib"},
        "formality": "relaxed",
    },
    "evening": {
        "preferred_articles": {
            "blazers", "shirts", "blouses", "trousers", "skirts", "heels", "wedge",
            "formal shoes", "handbags", "clutches", "jackets", "jewellery", "coats", "dresses",
            # Additional articles that are evening-appropriate (strap tops, wide-leg/flared trousers)
            "tops", "strap top", "flared pants", "wide-leg pants", "wide leg trousers",
            "maxi skirt", "wrap dress", "midi dress", "bodycon", "evening top", "sweater", "sweaters",
            # Pumps and open-toe heels are classic evening footwear
            "pumps", "pump", "open pump", "open toe", "stiletto", "mule", "kitten heel",
        },
        "avoid_articles": {
            "track pants", "sports shoes", "flip flops", "shorts", "tshirts", "t-shirt", "t-shirts",
            "tank top", "crop top", "sweatshirt", "hoodie", "hood", "sweatpants", "joggers", "jogger",
            "leggings", "jeggings", "swimwear", "sneakers", "backpack",
            "ski pants", "ski", "bibs", "bib", "overalls", "dungarees", "bikini",
            "tunic", "polo", "casual shoes", "boat shoes", "slide", "slides"
        },
        "formality": "elevated",
    },
}

def _is_article_avoided(article: str, name_l: str, avoid: Set[str]) -> bool:
    """Check if an article or garment name matches avoided occasion patterns.

    Uses word boundaries for short tokens (<= 4 chars) to prevent false positives
    like 'ski' accidentally matching 'skirt' or 'bib' matching brand names.
    """
    for a in avoid:
        if a in article:
            return True
        if len(a) <= 4:
            if bool(re.search(r'\b' + re.escape(a) + r'\b', name_l)):
                return True
        else:
            if a in name_l:
                return True
    return False

# ---------------------------------------------------------------------------
# Color Normalization Helpers (Phase 6.1 — bidirectional alias matching)
# ---------------------------------------------------------------------------

# Canonical spelling and format normalization (synonym aliases only, NOT equating distinct shades)
_EXPLICIT_SPELLING_ALIASES: Dict[str, Set[str]] = {
    "gray": {"grey", "gray"},
    "grey": {"grey", "gray"},
    "navy": {"navy", "navy blue"},
    "navy blue": {"navy", "navy blue"},
    "charcoal": {"charcoal", "charcoal grey", "charcoal gray", "dark grey", "dark gray"},
    "charcoal grey": {"charcoal", "charcoal grey", "charcoal gray", "dark grey", "dark gray"},
    "dark grey": {"charcoal", "charcoal grey", "charcoal gray", "dark grey", "dark gray"},
    "dark gray": {"charcoal", "charcoal grey", "charcoal gray", "dark grey", "dark gray"},
    "olive": {"olive", "olive green"},
    "olive green": {"olive", "olive green"},
    "dark green": {"dark green", "forest green"},
    "forest green": {"dark green", "forest green"},
    "burgundy": {"burgundy", "wine", "maroon"},
    "wine": {"burgundy", "wine", "maroon"},
    "maroon": {"burgundy", "wine", "maroon"},
    "rust": {"rust", "terracotta"},
    "terracotta": {"rust", "terracotta"},
    "cream": {"cream", "ivory", "ecru"},
    "ivory": {"cream", "ivory", "ecru"},
    "ecru": {"cream", "ivory", "ecru"},
    "multi": {"multi", "multicolor", "multicolour", "multicolored"},
    "multicolor": {"multi", "multicolor", "multicolour", "multicolored"},
    "taupe": {"taupe"},
    "pink": {"pink", "blush"},
    "blush": {"pink", "blush"},
    "mauve": {"mauve"},
    "coral": {"coral"},
}


def _expand_color_aliases(color: str) -> Set[str]:
    """Expand a color name to include verified spelling variants and synonyms.

    Avoids blindly equating distinct fashion shades (e.g., Camel vs. Beige, Blush vs. Pink,
    Taupe vs. Brown). Each distinct shade retains its identity, while true spelling
    variants ('gray'/'grey', 'navy'/'navy blue', 'cream'/'ivory') are harmonized.
    """
    c = color.strip().lower()
    if c in _EXPLICIT_SPELLING_ALIASES:
        return set(_EXPLICIT_SPELLING_ALIASES[c])
    return {c}


# ---------------------------------------------------------------------------
# Pattern Normalization Helpers (Phase 6.2 — Catalog V3 Taxonomy Alignment)
# ---------------------------------------------------------------------------

CANONICAL_PATTERNS: Dict[str, str] = {
    "solid": "Solid",
    "plain": "Solid",
    "graphic": "Graphic",
    "textured": "Textured",
    "grained": "Textured",
    "shirred": "Textured",
    "quilted": "Textured",
    "striped": "Striped",
    "stripe": "Striped",
    "stripes": "Striped",
    "floral": "Floral",
    "floral lace": "Floral",
    "plaid": "Plaid",
    "check": "Plaid",
    "checked": "Plaid",
    "check-print": "Plaid",
    "checkerboard": "Plaid",
    "houndstooth": "Plaid",
    "animal print": "Animal Print",
    "animal": "Animal Print",
    "animal_print": "Animal Print",
    "leopard print": "Animal Print",
}


def normalize_pattern_bo2(raw_pattern: Optional[str]) -> str:
    """Normalize a garment pattern string to canonical catalog taxonomy.
    Defaults to 'Solid' if empty or unknown.
    """
    if not raw_pattern or not raw_pattern.strip():
        return "Solid"
    key = raw_pattern.strip().lower()
    return CANONICAL_PATTERNS.get(key, raw_pattern.strip().title())


# ---------------------------------------------------------------------------
# Style DNA Archetype → Article Type Mapping (Phase 6.1)
# ---------------------------------------------------------------------------

# Style DNA archetype → article types that reflect the aesthetic
ARCHETYPE_ARTICLE_MAP: Dict[str, Set[str]] = {
    "minimal": {"trousers", "shirts", "blazers", "flats", "loafers", "blouses"},
    "minimalist": {"trousers", "shirts", "blazers", "flats", "loafers", "blouses"},
    "casual chic": {"jeans", "blouses", "shirts", "boots", "flats", "skirts"},
    "elegant": {"blazers", "trousers", "blouses", "heels", "dresses", "skirts", "formal shoes"},
    "streetwear": {"sneakers", "hoodies", "jeans", "jackets", "caps", "shorts"},
    "sporty": {"leggings", "sports shoes", "tracksuits", "shorts", "joggers"},
    "sporty/athleisure": {"leggings", "sports shoes", "tracksuits", "shorts", "joggers"},
    "classic": {"blazers", "shirts", "trousers", "formal shoes", "belts", "watches"},
    "bohemian": {"skirts", "boots", "bags", "blouses", "maxi"},
    "relaxed": {"jeans", "hoodies", "sneakers", "casual shoes", "sweaters"},
}


class GarmentItemBO2(BaseModel):
    """Normalized garment representation within a recommended outfit."""
    garment_id: int
    name: str
    category: str
    color: str
    article_type: str
    usage: str
    season: str
    gender: str
    retrieval_score: float = 1.0
    vector: Optional[List[float]] = None
    image_url: Optional[str] = None  # Cloudinary HTTPS URL set during ingestion
    source_collection: Optional[str] = None
    secondary_colors: List[str] = Field(default_factory=list)
    pattern: Optional[str] = None

    def summary(self) -> str:
        return f"[{self.garment_id}] {self.name} ({self.category.capitalize()}, {self.color})"



class OutfitScoresBO2(BaseModel):
    """Detailed explainable compatibility sub-scores."""
    visual_harmony: float = Field(description="Normalized CLIP pairwise embedding similarity")
    color_harmony: float = Field(description="Color wheel coordination and neutral palette balance")
    occasion_suitability: float = Field(description="Formality and article appropriateness for the occasion")
    profile_alignment: float = Field(description="User Style DNA, preferred colors bonus, disliked colors penalty")
    season_suitability: float = Field(description="Relevance to requested season or all-season versatility")
    final_score: float = Field(description="Composite weighted score in range [0.0, 1.0]")
    match_percentage: int = Field(description="Style match percentage (0-100%) for UI display")


class OutfitRecommendationBO2(BaseModel):
    """A fully composed and scored outfit recommendation."""
    outfit_id: str
    title: str
    occasion: str
    items: List[GarmentItemBO2]
    scores: OutfitScoresBO2
    explanation: str
    chips: List[str] = Field(default_factory=list)

    def garment_ids(self) -> Set[int]:
        return {item.garment_id for item in self.items}


class OutfitRequestBO2(BaseModel):
    """Stylist outfit generation request parameters."""
    occasion: str = "University"
    query_text: Optional[str] = None
    gender: Optional[str] = None
    season: Optional[str] = None
    include_outerwear: bool = True
    include_accessory: bool = True
    top_k: int = 3
    catalog_mode: Optional[str] = Field(
        default=None,
        description="Catalog retrieval mode: 'production', 'pilot_v2', or 'hybrid'"
    )


# ---------------------------------------------------------------------------
# Heuristic Compatibility Scoring Functions
# ---------------------------------------------------------------------------

def calculate_visual_harmony_bo2(items: List[GarmentItemBO2]) -> float:
    """Calculate visual harmony using pairwise cosine similarity of CLIP embeddings.

    NOTE: Cross-category CLIP similarities in fashion datasets typically range 0.25–0.60.
    We scale this observed range into [0.30, 1.0] to preserve relative variance between
    outfits. This is a calibrated heuristic, not a validated similarity probability.
    """
    vectors = [np.array(item.vector) for item in items if item.vector is not None]
    if len(vectors) < 2:
        return 0.60  # Neutral default if visual embeddings absent

    similarities = []
    for i in range(len(vectors)):
        for j in range(i + 1, len(vectors)):
            v1, v2 = vectors[i], vectors[j]
            norm1, norm2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if norm1 > 0 and norm2 > 0:
                sim = float(np.dot(v1, v2) / (norm1 * norm2))
                similarities.append(sim)

    if not similarities:
        return 0.60

    avg_sim = float(np.mean(similarities))
    # Observed fashion cross-category range: ~0.25 (dissimilar) to ~0.60 (very similar)
    # Mapping: 0.25 -> 0.30, 0.60 -> 1.0, clipped to [0.30, 1.0]
    normalized = (avg_sim - 0.25) / 0.35
    return float(np.clip(normalized, 0.30, 1.0))


def calculate_color_harmony_bo2(items: List[GarmentItemBO2], profile: UserProfileBO2) -> float:
    """Calculate color harmony based on fashion coordination rules and user palette.

    Phase 6.1: Uses alias-expanded color matching and inspects both primary and secondary
    colors. Avoids equating distinct fashion shades such as Camel vs. Beige. Disliked colors
    serve as strong exclusions via significant penalties.
    """
    colors = [item.color.strip().lower() for item in items if item.color and item.color.lower() != "unknown"]
    if not colors:
        return 0.70

    neutral_count = sum(1 for c in colors if c in NEUTRAL_COLORS or any(nc in c for nc in NEUTRAL_COLORS))
    accent_count = len(colors) - neutral_count
    unique_colors = set(colors)

    # Base harmony
    if accent_count == 0:
        base_score = 0.95  # Elegant full-neutral palette (Minimal / quiet luxury)
    elif accent_count == 1:
        base_score = 0.90  # Classic 1 pop of color anchored by neutrals
    elif accent_count == 2 and len(unique_colors) <= 3:
        base_score = 0.78  # Two accents with neutral balance
    else:
        base_score = 0.55  # Saturated or potentially clashing colors

    # Penalty for disliked colors — checks primary and secondary colors
    disliked_expanded: Set[str] = set()
    for dc in profile.disliked_colors:
        disliked_expanded |= _expand_color_aliases(dc)

    disliked_hits = 0
    for item in items:
        item_colors = [item.color.strip().lower()]
        if hasattr(item, "secondary_colors") and item.secondary_colors:
            item_colors.extend(sc.strip().lower() for sc in item.secondary_colors)

        item_has_disliked = False
        for c in item_colors:
            if not c or c == "unknown":
                continue
            if c in disliked_expanded:
                item_has_disliked = True
                break
            if any(alias in c for alias in disliked_expanded if len(alias) >= 4):
                item_has_disliked = True
                break

        if item_has_disliked:
            disliked_hits += 1

    if disliked_hits > 0:
        base_score -= (0.35 * disliked_hits)

    return float(np.clip(base_score, 0.10, 1.0))


def calculate_occasion_suitability_bo2(items: List[GarmentItemBO2], occasion: str) -> float:
    """Calculate occasion suitability based on article types and formality requirements.

    Phase 6.1.1: Adds usage-field bonus/penalty for Evening/Work occasions.
    If a garment's `usage` is 'Formal' or 'Party' and occasion is Evening → +0.08 bonus.
    If a garment's `usage` is 'Casual' and occasion is Evening/Work → -0.05 penalty.
    """
    occ_key = occasion.strip().lower()
    rules = OCCASION_RULES.get(occ_key, OCCASION_RULES["casual"])

    preferred = rules["preferred_articles"]
    avoid = rules["avoid_articles"]

    scores = []
    has_critical_violation = False

    for item in items:
        article = item.article_type.strip().lower()
        name_l = item.name.strip().lower()
        usage_l = (item.usage or "").strip().lower()

        is_avoided = _is_article_avoided(article, name_l, avoid)
        is_preferred = (
            article in preferred or any(p in article for p in preferred) or
            any(p in name_l for p in preferred)
        )

        if is_avoided:
            item_score = 0.10
            if occ_key in {"evening", "work"}:
                has_critical_violation = True
        elif is_preferred:
            item_score = 0.95
        else:
            # Neutral / acceptable piece
            item_score = 0.65

        # Phase 6.1.1: usage-based bonus/penalty for formal occasions
        if occ_key == "evening":
            if usage_l in ("formal", "party", "ethnic"):
                item_score = min(item_score + 0.08, 1.0)
            elif usage_l == "casual" and not is_preferred:
                item_score = max(item_score - 0.05, 0.10)
        elif occ_key == "work":
            if usage_l in ("formal",):
                item_score = min(item_score + 0.05, 1.0)
            elif usage_l in ("sports", "activewear") and not is_preferred:
                item_score = max(item_score - 0.05, 0.10)

        scores.append(item_score)

    base = float(np.mean(scores)) if scores else 0.70
    if has_critical_violation and occ_key in {"evening", "work"}:
        base = min(base, 0.35)  # Hard cap: inappropriate pieces cannot achieve elevated/work scores

    return round(float(np.clip(base, 0.10, 1.0)), 4)


def calculate_profile_alignment_bo2(
    items: List[GarmentItemBO2],
    profile: UserProfileBO2,
    occasion: Optional[str] = None,
) -> float:
    """Evaluate how well the outfit reflects the user's Style DNA and preferences.

    Phase 4: Applies a small lifestyle-to-occasion relevance boost when the active
    occasion matches the lifestyle's primary occasions. This is the ONLY scoring
    effect from the lifestyle field; body_shape, height_cm, preferred_fit and
    hair_color remain purely informational (no garment-level metadata to match against).

    Phase 6.1: Uses alias-expanded color matching inspecting primary and secondary colors
    without equating distinct shades (Camel vs. Beige). Adds Style DNA archetype alignment
    bonus (+0.06 max) when outfit items reflect the user's aesthetic archetypes.

    Lower floor (0.30 vs 0.50) ensures meaningful differentiation between outfits that
    fully match preferences and those that only partially match.
    """
    fav_articles = {fa.strip().lower() for fa in profile.favorite_article_types}

    # Phase 6.1: Alias-expanded preferred/disliked color sets for bidirectional matching
    preferred_expanded: Set[str] = set()
    for pc in profile.preferred_colors:
        preferred_expanded |= _expand_color_aliases(pc)
    disliked_expanded: Set[str] = set()
    for dc in profile.disliked_colors:
        disliked_expanded |= _expand_color_aliases(dc)

    color_matches = 0
    color_penalties = 0
    article_matches = 0

    for item in items:
        color = item.color.strip().lower()
        article = item.article_type.strip().lower()

        item_colors = [color]
        if hasattr(item, "secondary_colors") and item.secondary_colors:
            item_colors.extend(sc.strip().lower() for sc in item.secondary_colors)

        # Match preferred
        is_pref = any(
            c in preferred_expanded or any(alias in c for alias in preferred_expanded if len(alias) >= 4)
            for c in item_colors if c and c != "unknown"
        )
        # Match disliked
        is_disl = any(
            c in disliked_expanded or any(alias in c for alias in disliked_expanded if len(alias) >= 4)
            for c in item_colors if c and c != "unknown"
        )

        if is_pref:
            color_matches += 1
        elif is_disl:
            color_penalties += 1

        if any(fa in article for fa in fav_articles):
            article_matches += 1

    total_items = max(len(items), 1)
    color_ratio = color_matches / total_items
    color_penalty_ratio = color_penalties / total_items
    article_ratio = article_matches / total_items

    # Floor lowered to 0.30 for better score spread; penalties reduce score meaningfully
    score = 0.30 + (0.40 * color_ratio) + (0.20 * article_ratio) - (0.35 * color_penalty_ratio)

    # Phase 4: Lifestyle-to-occasion boost (only when supported occasion is active)
    if occasion and profile.lifestyle:
        lifestyle_cfg = LIFESTYLE_OCCASION_WEIGHTS.get(profile.lifestyle, {})
        occ_cap = occasion.strip().capitalize()
        primary = lifestyle_cfg.get("primary_occasions", [])
        secondary = lifestyle_cfg.get("secondary_occasions", [])
        boost = lifestyle_cfg.get("boost_factor", 0.0)
        if occ_cap in primary:
            score += boost
        elif occ_cap in secondary:
            score += boost * 0.5

    # Phase 6.1: Style DNA archetype bonus — reward when items reflect user's aesthetic
    archetype_bonus = 0.0
    if profile.style_dna:
        archetype_matches = 0
        for item in items:
            article_lower = item.article_type.strip().lower()
            name_lower = item.name.strip().lower()
            for archetype in profile.style_dna:
                archetype_key = archetype.strip().lower()
                archetype_articles = ARCHETYPE_ARTICLE_MAP.get(archetype_key, set())
                if any(aa in article_lower or aa in name_lower for aa in archetype_articles):
                    archetype_matches += 1
                    break  # count each item once regardless of how many archetypes match
        archetype_ratio = archetype_matches / max(len(items), 1)
        archetype_bonus = 0.06 * archetype_ratio

    score += archetype_bonus

    # Phase 6.1.1: Small incentive for outfits that include an accessory
    # (encourages the recommender to prefer accessory-inclusive outfits at equal scoring)
    has_accessory = any(it.category == "accessories" for it in items)
    if has_accessory:
        score += 0.02

    # Phase 6.2: Style DNA Pattern Preferences
    pat_pref = (getattr(profile, "pattern_preference", None) or "No preference").strip()
    pref_patterns = [p.strip().lower() for p in (getattr(profile, "preferred_patterns", None) or [])]

    if pat_pref == "I prefer no patterns":
        # Strongly prioritize solid/plain garments and avoid patterned garments
        # Textured garments (knits, waffle, ribbing) are monochromatic physical textures, not prints
        for item in items:
            canon_pat = normalize_pattern_bo2(getattr(item, "pattern", None))
            if canon_pat in ("Graphic", "Striped", "Floral", "Plaid", "Animal Print"):
                score -= 0.15  # strong print avoidance penalty
            elif canon_pat == "Solid":
                score += 0.02  # subtle boost for verified clean solid piece
    elif pat_pref == "I like patterns":
        # Moderate positive preference boost when patterns are liked
        pattern_count = 0
        preferred_pattern_matches = 0
        for item in items:
            canon_pat = normalize_pattern_bo2(getattr(item, "pattern", None))
            if canon_pat in ("Graphic", "Striped", "Floral", "Plaid", "Animal Print", "Textured"):
                pattern_count += 1
                if pref_patterns:
                    if any(pp in canon_pat.lower() or canon_pat.lower() in pp for pp in pref_patterns):
                        preferred_pattern_matches += 1
                else:
                    preferred_pattern_matches += 1

        if preferred_pattern_matches > 0:
            score += min(0.06 * preferred_pattern_matches, 0.08)

        # Preserve styling balance: penalize clashing multiple bold prints in one outfit
        if pattern_count >= 2:
            score -= 0.05

    return float(np.clip(score, 0.10, 1.0))


def calculate_season_suitability_bo2(items: List[GarmentItemBO2], requested_season: str) -> float:
    """Evaluate seasonal suitability across items with fabric and garment type awareness.

    Phase 6.1.1: Adds a small boost (+0.03) for items explicitly tagged with the
    requested season (not just 'All season'), to differentiate seasonal-specific pieces
    from generic all-season garments and improve Summer vs. Winter outfit distinction.
    """
    req = requested_season.strip().lower()
    scores = []
    for item in items:
        item_season = item.season.strip().lower()
        name_l = item.name.strip().lower()
        art_l = item.article_type.strip().lower()

        # All-season garments are eligible in every season
        is_all_season = item_season in {"all season", "all", "any"}

        # Season matching logic
        if is_all_season or req in item_season:
            base = 1.0
        elif (req in {"fall", "winter"} and ("winter" in item_season or "fall" in item_season)):
            base = 0.95
        elif (req in {"summer", "spring"} and ("summer" in item_season or "spring" in item_season)):
            base = 0.95
        else:
            base = 0.65

        # Garment-type seasonal adjustments (preserves all-season versatility while favoring seasonal coherence)
        if req == "summer":
            # Heavy winter outerwear / heavy knitwear is unsuited for summer heat
            if any(w in name_l or w in art_l for w in ("wool coat", "down jacket", "puffer", "heavy knit", "insulated", "ski pants", "thermal")):
                base = min(base, 0.40)
            elif any(w in name_l or w in art_l for w in ("linen", "shorts", "skirt", "sandals", "t-shirt", "tee", "tank")):
                base = min(base + 0.05, 1.0)
        elif req in {"winter", "fall"}:
            # Swimwear, summer shorts, beach flip flops are unsuited for cold weather
            if any(w in name_l or w in art_l for w in ("flip flop", "bikini", "swimwear", "boardshorts")):
                base = min(base, 0.35)
            elif any(w in name_l or w in art_l for w in ("sweater", "knit", "cardigan", "boot", "boots", "coat", "jacket", "blazer")):
                base = min(base + 0.05, 1.0)
        elif req == "spring":
            # Heavy down coats/ski wear unsuited for spring; lightweight transitional layers favored
            if any(w in name_l or w in art_l for w in ("down jacket", "puffer", "heavy knit", "insulated", "ski pants", "thermal")):
                base = min(base, 0.45)
            elif any(w in name_l or w in art_l for w in ("trench", "cardigan", "blazer", "jacket", "sneakers", "loafers", "flats", "sandals")):
                base = min(base + 0.05, 1.0)

        # Phase 6.1.1: Explicit season match bonus — differentiates season-specific from all-season
        # E.g., a "Fall/Winter" tagged item gets +0.03 over a generic "All season" item in Fall
        if not is_all_season and (req in item_season or
                (req in {"fall", "winter"} and ("fall" in item_season or "winter" in item_season)) or
                (req in {"spring", "summer"} and ("spring" in item_season or "summer" in item_season))):
            base = min(base + 0.03, 1.0)

        scores.append(base)

    return float(np.mean(scores)) if scores else 0.80


def generate_explanation_bo2(
    items: List[GarmentItemBO2],
    scores: OutfitScoresBO2,
    occasion: str,
    profile: UserProfileBO2
) -> Tuple[str, List[str]]:
    """Synthesize transparent, explainable styling rationales and UI chips."""
    dominant_colors = [item.color for item in items if item.color and item.color.lower() != "unknown"]
    top_piece = next((it.name for it in items if it.category == "tops"), "top")
    bottom_piece = next((it.name for it in items if it.category == "bottoms"), "bottom")
    shoes_piece = next((it.name for it in items if it.category == "footwear"), None)
    outer_piece = next((it.name for it in items if it.category == "outerwear"), None)

    chips = []
    if scores.color_harmony >= 0.85:
        chips.append("Your signature neutral palette")
    if scores.visual_harmony >= 0.75:
        chips.append("High visual silhouette coherence")
    chips.append(f"Ideal for {occasion.capitalize()}")
    if scores.profile_alignment >= 0.80:
        chips.append(f"Matches your {profile.style_dna[0]} DNA")
    if shoes_piece is None:
        chips.append("Pair with classic staple footwear")

    narrative_parts = []
    if outer_piece and shoes_piece:
        narrative_parts.append(f"Combines the {outer_piece} layered over the {top_piece} with {bottom_piece} and {shoes_piece}.")
    elif outer_piece:
        narrative_parts.append(f"Combines the {outer_piece} layered over the {top_piece} with {bottom_piece}.")
    elif shoes_piece:
        narrative_parts.append(f"Pairs the {top_piece} effortlessly with {bottom_piece} and {shoes_piece}.")
    else:
        narrative_parts.append(f"Pairs the {top_piece} effortlessly with {bottom_piece}; anchor with your favorite staple footwear.")

    if scores.color_harmony >= 0.85:
        color_str = ", ".join(dominant_colors[:3])
        narrative_parts.append(f"The {color_str} color balance adheres strictly to your soft neutral preferences with zero clashing tones.")

    # Phase 6.2: Pattern styling rationale and chip
    pat_pref = (getattr(profile, "pattern_preference", None) or "No preference").strip()
    if pat_pref == "I prefer no patterns":
        chips.insert(0, "Clean solid look")
        narrative_parts.append("Styled with clean, solid pieces honoring your preference for no prints.")
    elif pat_pref == "I like patterns":
        patterned_item = next((it for it in items if normalize_pattern_bo2(it.pattern) not in ("Solid", "Unknown")), None)
        if patterned_item:
            p_name = normalize_pattern_bo2(patterned_item.pattern)
            chips.insert(0, f"{p_name} accent")
            narrative_parts.append(f"Tastefully accents the look with a {p_name.lower()} piece paired with balanced solid staples.")

    narrative_parts.append(
        f"Delivers a {scores.match_percentage}% style match, balanced for comfort and polished style."
    )

    explanation = " ".join(narrative_parts)
    return explanation, chips[:3]


# ---------------------------------------------------------------------------
# Occasion Pre-Ranking Helper (Phase 6.1)
# ---------------------------------------------------------------------------

def _rank_by_occasion_bo2(items: List[GarmentItemBO2], occasion: str) -> List[GarmentItemBO2]:
    """Pre-sort candidate garments by occasion relevance before combination scoring.

    Preferred items appear first (score=2), neutral items next (score=1), and
    actively-avoided items last (score=0). No items are excluded — the full
    candidate list is preserved for scoring; only ordering is changed to bias
    the combinatorial search toward the best occasion-fit candidates.
    """
    occ_key = occasion.strip().lower()
    rules = OCCASION_RULES.get(occ_key, OCCASION_RULES["casual"])
    preferred = rules["preferred_articles"]
    avoid = rules["avoid_articles"]

    def _occ_score(item: GarmentItemBO2) -> int:
        a = item.article_type.strip().lower()
        n = item.name.strip().lower()
        if _is_article_avoided(a, n, avoid):
            return 0
        if any(p in a or p in n for p in preferred):
            return 2
        return 1

    return sorted(items, key=_occ_score, reverse=True)


# ---------------------------------------------------------------------------
# Phase 6.1.1 — Disliked Color Hard Exclusion Helper
# ---------------------------------------------------------------------------

def _has_disliked_color(item: GarmentItemBO2, disliked_expanded: Set[str]) -> bool:
    """Check if a garment's primary or secondary colors match any disliked color.

    Uses word-boundary regex for short tokens (same pattern as _is_article_avoided).
    Skips items with empty/unknown color — conservative approach (don't exclude unknowns).
    Returns True if a confirmed disliked color is found, False otherwise.
    """
    if not disliked_expanded:
        return False

    item_colors: List[str] = []
    primary = (item.color or "").strip().lower()
    if primary and primary not in ("", "unknown", "none"):
        item_colors.append(primary)
    if hasattr(item, "secondary_colors") and item.secondary_colors:
        for sc in item.secondary_colors:
            sc_l = sc.strip().lower()
            if sc_l and sc_l not in ("", "unknown", "none"):
                item_colors.append(sc_l)

    for c in item_colors:
        # Direct match
        if c in disliked_expanded:
            return True
        # Substring match for multi-word tokens (len >= 4), e.g. "navy blue" in "navy blue stripe"
        for alias in disliked_expanded:
            if len(alias) >= 4 and alias in c:
                return True
            if len(alias) <= 3:
                # Word-boundary match for very short tokens
                if bool(re.search(r'\b' + re.escape(alias) + r'\b', c)):
                    return True

    return False


# ---------------------------------------------------------------------------
# Candidate Generation and Ranking Engine
# ---------------------------------------------------------------------------

def retrieve_category_candidates_bo2(
    category: str,
    query_text: Optional[str],
    gender: str,
    season: str,
    limit: int = 8,
    catalog_mode: Optional[str] = None
) -> List[GarmentItemBO2]:
    """Retrieve top candidate garments for a specific wardrobe category.
    
    Supports multi-collection retrieval through the specified catalog_mode
    ('production', 'pilot_v2', 'pilot_v3', 'hybrid') or the active execution context.

    Phase 6.1: Enforces strict gender safety across ALL categories and fallbacks.
    Men never receive Women-tagged items or women-specific footwear (heels/pumps/wedges).
    Children's items are completely excluded using multi-field metadata inspection.
    """
    effective_gender = gender if gender and gender != "Unisex" else None

    # 1. Primary retrieval: query_text + category + gender + season
    raw_hits = search_garments_bo2(
        query_text=query_text,
        category=category,
        gender=effective_gender,
        season=season if season and season != "All season" else None,
        limit=limit,
        with_vectors=True,
        catalog_mode=catalog_mode
    )

    # 2. Relax season (drop season filter, but strictly KEEP gender and query)
    if not raw_hits and season and season != "All season":
        raw_hits = search_garments_bo2(
            query_text=query_text,
            category=category,
            gender=effective_gender,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    # 3. Relax text query (category + gender scroll in case query was too narrow)
    if not raw_hits:
        raw_hits = search_garments_bo2(
            category=category,
            gender=effective_gender,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    # 4. Fallback for Unisex profiles only: query category directly
    if not raw_hits and not effective_gender:
        raw_hits = search_garments_bo2(
            category=category,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    items = []
    for hit in raw_hits:
        name_val = hit.get("name", "")
        brand_val = hit.get("brand", "")
        demo_val = hit.get("demographic") or hit.get("gender")

        # Exclude children garments from adult styling
        if hit.get("age_group") == "Children" or hit.get("is_clearly_children_garment"):
            continue
        if str(hit.get("gender", "")).strip().title() in ("Boys", "Girls", "Kids", "Baby"):
            continue
        is_child, _ = is_children_garment_bo2(name_val, brand_val, demographic=demo_val)
        if is_child:
            continue

        # Enforce gender safety and footwear compatibility
        g_val = hit.get("gender", "Unisex")
        cat_val = hit.get("category", category)
        article_val = hit.get("article_type", "").lower()
        name_l = name_val.lower()

        if effective_gender == "Men":
            if g_val == "Women":
                continue
            if cat_val == "footwear":
                # Exclude heels, pumps, wedges, ballerinas, sandalettes for Men
                if any(w in name_l or w in article_val for w in ("heel", "heels", "pump", "pumps", "wedge", "ballerina", "mary jane", "sandalette")):
                    continue
        elif effective_gender == "Women":
            if g_val == "Men":
                continue

        sec_colors = [c.strip().lower() for c in (hit.get("colors") or []) if c]

        items.append(
            GarmentItemBO2(
                garment_id=hit["garment_id"],
                name=hit.get("name", f"Garment {hit['garment_id']}"),
                category=cat_val,
                color=hit.get("color", "Unknown"),
                article_type=hit.get("article_type", ""),
                usage=hit.get("usage", "Casual"),
                season=hit.get("season", "All season"),
                gender=g_val,
                retrieval_score=hit.get("score", 1.0),
                vector=hit.get("vector"),
                image_url=hit.get("image_url"),  # Cloudinary URL from Qdrant payload
                source_collection=hit.get("source_collection"),
                secondary_colors=sec_colors,
                pattern=hit.get("pattern"),
            )
        )
    return items


def score_outfit_combination_bo2(
    items: List[GarmentItemBO2],
    occasion: str,
    season: str,
    profile: UserProfileBO2
) -> OutfitScoresBO2:
    """Compute the multi-factor weighted compatibility score for an outfit candidate."""
    s_visual = calculate_visual_harmony_bo2(items)
    s_color = calculate_color_harmony_bo2(items, profile)
    s_occasion = calculate_occasion_suitability_bo2(items, occasion)
    s_profile = calculate_profile_alignment_bo2(items, profile, occasion=occasion)
    s_season = calculate_season_suitability_bo2(items, season)

    final_score = (
        WEIGHT_VISUAL * s_visual +
        WEIGHT_COLOR * s_color +
        WEIGHT_OCCASION * s_occasion +
        WEIGHT_PROFILE * s_profile +
        WEIGHT_SEASON * s_season
    )
    final_score = float(np.clip(final_score, 0.0, 1.0))
    match_percentage = int(round(final_score * 100))

    return OutfitScoresBO2(
        visual_harmony=round(s_visual, 4),
        color_harmony=round(s_color, 4),
        occasion_suitability=round(s_occasion, 4),
        profile_alignment=round(s_profile, 4),
        season_suitability=round(s_season, 4),
        final_score=round(final_score, 4),
        match_percentage=match_percentage
    )


def recommend_outfits_bo2(
    request: OutfitRequestBO2,
    profile: Optional[UserProfileBO2] = None
) -> List[OutfitRecommendationBO2]:
    """Main BO2 Outfit Recommendation entrypoint.

    Generates top + bottom + footwear combinations, optionally layered with
    outerwear and accessories, computes scores, and returns Top-3 diverse recommendations.

    Phase 6.1 enhancements:
    - Season-aware and archetype-aware query text.
    - Occasion pre-ranking biases combinations toward occasion-fit candidates.
    - Footwear suitability filtering per occasion and gender safety.
    - Outfit-level diversity-aware reranking (MMR-inspired) prevents repeated shoes,
      tops, and silhouettes across Top-3 when comparably good alternatives exist.

    Phase 6.1.1 enhancements:
    - Disliked colors are HARD EXCLUSIONS — garments with disliked colors (primary or
      secondary) are removed from candidate pools before combination generation.
    - Final validation step: any outfit that still contains a disliked-color garment
      (via fallback paths) is logged as a warning and silently dropped.
    - Outerwear forced for Fall/Winter seasons regardless of occasion.
    - Accessory retrieval limit increased (3→6), occasion-specific query, more options tested.
    - Occasion floor filter: Evening/Work outfits with occasion score < 0.50 are discarded.
    """
    if profile is None:
        profile = load_profile_bo2()

    occ = request.occasion.strip().capitalize()
    gender = request.gender or profile.gender
    season = request.season or profile.current_season

    # Phase 6.1.1: Tailor query text to occasion so casual terms don't dilute elevated occasions
    archetypes = [a.lower() for a in profile.style_dna[:2]] if profile.style_dna else ["minimal"]
    if request.query_text:
        query_text = request.query_text
    elif occ.lower() == "evening":
        style_terms = [a for a in archetypes if "casual" not in a and "relaxed" not in a and "sport" not in a]
        style_str = " ".join(style_terms) if style_terms else "chic elegant"
        query_text = f"{season.lower()} elegant evening {style_str} dinner party outfit"
    elif occ.lower() == "work":
        style_terms = [a for a in archetypes if "street" not in a and "relaxed" not in a and "sport" not in a]
        style_str = " ".join(style_terms) if style_terms else "tailored"
        query_text = f"{season.lower()} professional work office {style_str} tailored outfit"
    elif occ.lower() == "university":
        query_text = f"{season.lower()} university campus smart casual {' '.join(archetypes)} outfit"
    else:
        query_text = f"{season.lower()} everyday casual stylish {' '.join(archetypes)} outfit"

    cat_mode = request.catalog_mode or get_active_catalog_mode_bo2()
    logger.info(
        f"Generating outfit recommendations for: Occasion='{occ}', Gender='{gender}', "
        f"Season='{season}', Mode='{cat_mode}'"
    )

    # Phase 6.1.1: Calculate expanded disliked colors first so retrieval limits can adapt
    disliked_expanded: Set[str] = set()
    for dc in (profile.disliked_colors or []):
        disliked_expanded |= _expand_color_aliases(dc)

    # 1. Retrieve candidates per category using the configured catalog mode
    _child_buffer = 2 if cat_mode == "pilot_v3" else 1
    _base_limit = 6 * _child_buffer

    # When user has active disliked colors or pattern preferences, retrieve a larger initial pool
    pat_pref = (getattr(profile, "pattern_preference", None) or "No preference").strip()
    if disliked_expanded:
        _top_limit = max(24, _base_limit * 3)
        _bottom_limit = max(24, _base_limit * 3)
        _shoe_limit = max(16, 8 * 2)
    elif pat_pref == "I like patterns":
        _top_limit = max(18, _base_limit * 2)
        _bottom_limit = max(18, _base_limit * 2)
        _shoe_limit = 8
    else:
        _top_limit = _base_limit
        _bottom_limit = _base_limit
        _shoe_limit = 6

    tops = retrieve_category_candidates_bo2("tops", query_text, gender, season, limit=_top_limit, catalog_mode=cat_mode)
    bottoms = retrieve_category_candidates_bo2("bottoms", query_text, gender, season, limit=_bottom_limit, catalog_mode=cat_mode)
    shoes = retrieve_category_candidates_bo2("footwear", query_text, gender, season, limit=_shoe_limit, catalog_mode=cat_mode)
    if not shoes and cat_mode in ("pilot_v2", "pilot_v3"):
        logger.info(f"Applying pilot footwear fallback for mode '{cat_mode}'")
        shoes = retrieve_category_candidates_bo2("footwear", None, gender, "All season", limit=_shoe_limit, catalog_mode=cat_mode)

    # --- Phase 6.1.1: Hard exclusion of disliked-color garments ---
    if disliked_expanded:
        pre_counts = (len(tops), len(bottoms), len(shoes))
        tops = [t for t in tops if not _has_disliked_color(t, disliked_expanded)]
        bottoms = [b for b in bottoms if not _has_disliked_color(b, disliked_expanded)]
        shoes = [s for s in shoes if not _has_disliked_color(s, disliked_expanded)]
        post_counts = (len(tops), len(bottoms), len(shoes))
        if pre_counts != post_counts:
            logger.info(
                f"Disliked-color hard exclusion removed garments: "
                f"tops {pre_counts[0]}→{post_counts[0]}, "
                f"bottoms {pre_counts[1]}→{post_counts[1]}, "
                f"shoes {pre_counts[2]}→{post_counts[2]}"
            )

        # Dynamic fallback: if filtering left fewer than 3 items, query with wider limit
        # to ensure user preferences are respected without returning empty recommendations
        if len(tops) < 3:
            logger.info(f"Low tops count ({len(tops)}) after disliked exclusion; expanding query pool")
            extra_tops = retrieve_category_candidates_bo2("tops", query_text, gender, None, limit=40, catalog_mode=cat_mode)
            extra_tops = [t for t in extra_tops if not _has_disliked_color(t, disliked_expanded)]
            existing_tids = {t.garment_id for t in tops}
            for et in extra_tops:
                if et.garment_id not in existing_tids:
                    tops.append(et)
                    existing_tids.add(et.garment_id)

        if len(bottoms) < 3:
            logger.info(f"Low bottoms count ({len(bottoms)}) after disliked exclusion; expanding query pool")
            extra_bottoms = retrieve_category_candidates_bo2("bottoms", query_text, gender, None, limit=40, catalog_mode=cat_mode)
            extra_bottoms = [b for b in extra_bottoms if not _has_disliked_color(b, disliked_expanded)]
            existing_bids = {b.garment_id for b in bottoms}
            for eb in extra_bottoms:
                if eb.garment_id not in existing_bids:
                    bottoms.append(eb)
                    existing_bids.add(eb.garment_id)

        if len(shoes) < 2 and cat_mode in ("pilot_v2", "pilot_v3"):
            logger.info(f"Low shoes count ({len(shoes)}) after disliked exclusion; expanding query pool")
            extra_shoes = retrieve_category_candidates_bo2("footwear", None, gender, None, limit=40, catalog_mode=cat_mode)
            extra_shoes = [s for s in extra_shoes if not _has_disliked_color(s, disliked_expanded)]
            existing_sids = {s.garment_id for s in shoes}
            for es in extra_shoes:
                if es.garment_id not in existing_sids:
                    shoes.append(es)
                    existing_sids.add(es.garment_id)
    # --- End hard exclusion ---

    if not tops or not bottoms:
        logger.warning(
            f"No valid garments after disliked-color exclusion (mode={cat_mode}): tops={len(tops)}, bottoms={len(bottoms)}"
        )
        return []

    # Filter suitable footwear by occasion and gender appropriateness
    suitable_shoes: List[GarmentItemBO2] = []
    for s in shoes:
        s_name = s.name.lower()
        if occ.lower() == "evening":
            if any(w in s_name for w in ("boat shoe", "sneaker", "casual", "trainer", "flip flop")):
                continue
        elif occ.lower() == "work":
            if any(w in s_name for w in ("boat shoe", "flip flop", "trainer", "sneaker", "sock sneaker")):
                continue
        if gender == "Men":
            if any(w in s_name for w in ("heel", "heels", "pump", "pumps", "wedge", "ballerina", "mary jane", "sandalette")):
                continue
        suitable_shoes.append(s)

    # Pre-rank candidates by occasion fit
    tops = _rank_by_occasion_bo2(tops, occ)
    bottoms = _rank_by_occasion_bo2(bottoms, occ)
    if suitable_shoes:
        suitable_shoes = _rank_by_occasion_bo2(suitable_shoes, occ)

    # Footwear slot options: test up to 4 suitable shoes
    shoe_options: List[Optional[GarmentItemBO2]] = []
    if suitable_shoes:
        shoe_options.extend(suitable_shoes[:4])
    elif cat_mode in ("pilot_v2", "pilot_v3"):
        shoe_options.append(None)
    else:
        shoe_options.extend(shoes[:2] if shoes else [None])

    # --- Phase 6.1.1: Context-aware outerwear selection ---
    # In Fall/Winter, make outerwear candidates available so layering can naturally occur,
    # without forcing every outfit to have outerwear (None is always tested as option 0).
    is_cold_season = season.lower() in ("fall", "winter", "fall/winter")
    outerwear_list: List[Optional[GarmentItemBO2]] = [None]
    if request.include_outerwear and (occ in {"University", "Work", "Evening"} or is_cold_season):
        outer_limit = 8 if disliked_expanded else 4
        outers = retrieve_category_candidates_bo2("outerwear", query_text, gender, season, limit=outer_limit, catalog_mode=cat_mode)
        if disliked_expanded:
            outers = [o for o in outers if not _has_disliked_color(o, disliked_expanded)]
        if not outers and is_cold_season:
            # Fallback: relax season filter for outerwear
            outers_fallback = retrieve_category_candidates_bo2("outerwear", query_text, gender, "All season", limit=outer_limit, catalog_mode=cat_mode)
            if disliked_expanded:
                outers_fallback = [o for o in outers_fallback if not _has_disliked_color(o, disliked_expanded)]
            outers = outers_fallback
        if outers:
            outerwear_list.extend(outers)

    # Phase 6.1.1: Use occasion-specific query for accessories, increase limit 3→6
    occ_accessory_query = f"{occ.lower()} {season.lower()} accessory handbag jewellery"
    accessory_list: List[Optional[GarmentItemBO2]] = [None]
    if request.include_accessory:
        acc_limit = 10 if disliked_expanded else 6
        accs = retrieve_category_candidates_bo2("accessories", occ_accessory_query, gender, season, limit=acc_limit, catalog_mode=cat_mode)
        if not accs:
            accs = retrieve_category_candidates_bo2("accessories", query_text, gender, None, limit=acc_limit, catalog_mode=cat_mode)
        if disliked_expanded:
            accs = [a for a in accs if not _has_disliked_color(a, disliked_expanded)]
        if accs:
            accessory_list.extend(accs)

    # 2. Formulate candidate combinations and evaluate
    candidates = []
    comb_id = 0

    for top in tops:
        for bottom in bottoms:
            for shoe in shoe_options:
                for outer in outerwear_list[:2]:  # Test up to 2 outerwear options (None + 1 real)
                    for acc in accessory_list[:3]:  # Phase 6.1.1: increased from 2 → 3
                        items = [top, bottom]
                        if shoe is not None:
                            items.append(shoe)
                        if outer is not None:
                            items.append(outer)
                        if acc is not None:
                            items.append(acc)

                        scores = score_outfit_combination_bo2(items, occ, season, profile)
                        candidates.append((scores.final_score, comb_id, items, scores))
                        comb_id += 1

    # 3. Sort by final score descending
    candidates.sort(key=lambda x: x[0], reverse=True)

    # Phase 6.1.1: Occasion floor filter — discard Evening/Work outfits with very low occasion score
    _OCCASION_FLOOR: Dict[str, float] = {"evening": 0.50, "work": 0.45}
    _occ_floor = _OCCASION_FLOOR.get(occ.lower(), 0.0)
    if _occ_floor > 0.0:
        filtered = [(s, c, it, sc) for s, c, it, sc in candidates if sc.occasion_suitability >= _occ_floor]
        if len(filtered) >= request.top_k:
            candidates = filtered
        else:
            # Not enough above floor — keep all, log warning
            logger.info(
                f"Occasion floor {_occ_floor} for '{occ}' would leave only {len(filtered)} candidates; "
                f"keeping full candidate pool to ensure top_k={request.top_k}"
            )

    # 4. Diversity-aware selection (MMR-inspired reranking)
    # Balances high compatibility scores with outfit-level diversity:
    # penalizes candidate combinations that repeat garments, footwear, or base silhouettes
    # already chosen in prior selected outfits, while preserving visual harmony and score.
    selected_outfits: List[OutfitRecommendationBO2] = []
    selected_garment_sets: List[Set[int]] = []
    selected_top_ids: Set[int] = set()
    selected_bottom_ids: Set[int] = set()
    selected_shoe_ids: Set[int] = set()
    selected_outer_ids: Set[int] = set()
    selected_acc_ids: Set[int] = set()
    selected_silhouettes: Set[Tuple[int, int]] = set()

    titles = {
        "University": ["Campus Polished Edit", "Casual Lecture Tailoring", "Effortless Library Layers"],
        "Work": ["Executive Minimalist", "Modern Monday Tailored", "Quiet Luxury Office"],
        "Casual": ["Weekend Ease", "Minimal Street Silhouette", "Everyday Chic"],
        "Evening": ["Dinner in the City", "Twilight Elegance", "Midnight Monochrome"],
    }
    occ_titles = titles.get(occ, ["Stylist Curated Look", "Personalized Style Edit", "Everyday Harmony"])

    remaining_candidates = list(candidates)

    while len(selected_outfits) < request.top_k and remaining_candidates:
        if not selected_outfits:
            best_idx = 0
        else:
            best_rerank_score = -999.0
            best_idx = -1
            search_pool = remaining_candidates[:min(400, len(remaining_candidates))]

            for idx, (score_val, c_id, items, scores) in enumerate(search_pool):
                top_id = next((it.garment_id for it in items if it.category == "tops"), None)
                bottom_id = next((it.garment_id for it in items if it.category == "bottoms"), None)
                shoe_id = next((it.garment_id for it in items if it.category == "footwear"), None)
                outer_id = next((it.garment_id for it in items if it.category == "outerwear"), None)
                acc_id = next((it.garment_id for it in items if it.category == "accessories"), None)
                silhouette = (top_id, bottom_id)
                current_ids = {it.garment_id for it in items}

                # Near-duplicate check: if 2+ garments overlap with any selected outfit, skip in pass 1
                near_dup = False
                for s_set in selected_garment_sets:
                    if len(current_ids.intersection(s_set)) >= max(len(current_ids) - 1, 2):
                        near_dup = True
                        break

                if near_dup and len(remaining_candidates) > 10:
                    continue

                # Calibrated diversity penalties (Phase 6.1.1: preserve diversity without over-penalizing quality)
                diversity_penalty = 0.0
                if shoe_id is not None and shoe_id in selected_shoe_ids:
                    diversity_penalty += 0.06
                if top_id is not None and top_id in selected_top_ids:
                    diversity_penalty += 0.05
                if bottom_id is not None and bottom_id in selected_bottom_ids:
                    diversity_penalty += 0.04
                if outer_id is not None and outer_id in selected_outer_ids:
                    diversity_penalty += 0.02
                if acc_id is not None and acc_id in selected_acc_ids:
                    diversity_penalty += 0.02
                if silhouette in selected_silhouettes:
                    diversity_penalty += 0.06

                rerank_score = score_val - diversity_penalty
                if rerank_score > best_rerank_score:
                    best_rerank_score = rerank_score
                    best_idx = idx

            if best_idx == -1:
                best_idx = 0

        score_val, c_id, items, scores = remaining_candidates.pop(best_idx)
        top_id = next((it.garment_id for it in items if it.category == "tops"), None)
        bottom_id = next((it.garment_id for it in items if it.category == "bottoms"), None)
        shoe_id = next((it.garment_id for it in items if it.category == "footwear"), None)
        outer_id = next((it.garment_id for it in items if it.category == "outerwear"), None)
        acc_id = next((it.garment_id for it in items if it.category == "accessories"), None)
        silhouette = (top_id, bottom_id)
        current_ids = {it.garment_id for it in items}

        selected_garment_sets.append(current_ids)
        if top_id is not None:
            selected_top_ids.add(top_id)
        if bottom_id is not None:
            selected_bottom_ids.add(bottom_id)
        if shoe_id is not None:
            selected_shoe_ids.add(shoe_id)
        if outer_id is not None:
            selected_outer_ids.add(outer_id)
        if acc_id is not None:
            selected_acc_ids.add(acc_id)
        if top_id is not None and bottom_id is not None:
            selected_silhouettes.add(silhouette)

        rank_idx = len(selected_outfits)
        title = occ_titles[rank_idx % len(occ_titles)]
        explanation, chips = generate_explanation_bo2(items, scores, occ, profile)

        selected_outfits.append(
            OutfitRecommendationBO2(
                outfit_id=f"bo2_outfit_{occ.lower()}_{rank_idx + 1}",
                title=title,
                occasion=occ,
                items=items,
                scores=scores,
                explanation=explanation,
                chips=chips
            )
        )

    # Pass 2: Fallback if strict diversity didn't fill top_k
    if len(selected_outfits) < request.top_k:
        selected_ids = [{it.garment_id for it in o.items} for o in selected_outfits]
        for score_val, c_id, items, scores in candidates:
            current_ids = {it.garment_id for it in items}
            if current_ids in selected_ids:
                continue

            # Phase 6.1.1: Final safety check — never include disliked-color items via fallback
            if disliked_expanded and any(_has_disliked_color(it, disliked_expanded) for it in items):
                violating = [it.name for it in items if _has_disliked_color(it, disliked_expanded)]
                logger.warning(f"Pass 2 fallback: skipping outfit with disliked-color garments: {violating}")
                continue

            rank_idx = len(selected_outfits)
            title = occ_titles[rank_idx % len(occ_titles)]
            explanation, chips = generate_explanation_bo2(items, scores, occ, profile)

            selected_outfits.append(
                OutfitRecommendationBO2(
                    outfit_id=f"bo2_outfit_{occ.lower()}_{rank_idx + 1}",
                    title=title,
                    occasion=occ,
                    items=items,
                    scores=scores,
                    explanation=explanation,
                    chips=chips
                )
            )
            selected_ids.append(current_ids)
            if len(selected_outfits) >= request.top_k:
                break

    # Phase 6.1.1: Final validation — log any disliked-color violations that slipped through
    # (should not happen after hard exclusion, but guards against future code changes)
    if disliked_expanded:
        clean_outfits = []
        for outfit in selected_outfits:
            violators = [it.name for it in outfit.items if _has_disliked_color(it, disliked_expanded)]
            if violators:
                logger.warning(
                    f"DISLIKED COLOR VIOLATION in final outfit '{outfit.outfit_id}': "
                    f"{violators} — dropping this outfit"
                )
            else:
                clean_outfits.append(outfit)
        selected_outfits = clean_outfits

    logger.info(f"Recommended {len(selected_outfits)} outfits with match scores: {[o.scores.match_percentage for o in selected_outfits]}%")
    return selected_outfits
