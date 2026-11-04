"""BO2 — Personalized Outfit Recommendation & Compatibility Engine.

Generates complete, cohesive outfits (top + bottom + footwear + optional outerwear/accessories)
from the BO2 Qdrant collection, evaluates multi-factor compatibility, and ranks the
Top-3 recommendations with transparent, explainable scores.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple
import numpy as np
from pydantic import BaseModel, Field

from ai.stylist_bo2.profile_bo2 import UserProfileBO2, load_profile_bo2, LIFESTYLE_OCCASION_WEIGHTS
from ai.stylist_bo2.metadata_validator_bo2 import is_children_garment_bo2
from ai.stylist_bo2.retrieval_bo2 import (
    search_garments_bo2,
    encode_text_bo2,
    get_active_catalog_mode_bo2,
)

logger = logging.getLogger("recommender_bo2")

# Documented heuristic scoring weights (sum = 1.0)
WEIGHT_VISUAL = 0.25      # CLIP visual feature harmony (pairwise cosine similarity)
WEIGHT_COLOR = 0.20       # Color palette coordination & neutral anchoring
WEIGHT_OCCASION = 0.25    # Occasion and formality appropriateness
WEIGHT_PROFILE = 0.20     # User Style DNA, preferred colors & favorite items
WEIGHT_SEASON = 0.10      # Seasonal weather suitability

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
        "avoid_articles": {"flip flops", "swimwear", "formal shoes"},
        "formality": "smart_casual",
    },
    "work": {
        "preferred_articles": {
            "shirts", "blazers", "trousers", "jackets", "formal shoes",
            "heels", "flats", "handbags", "belts", "watches", "coats", "blouse", "suit"
        },
        "avoid_articles": {
            "flip flops", "shorts", "track pants", "tshirts", "t-shirt", "t-shirts", "tank top", "crop top",
            "leggings", "jeggings", "casual shoes", "sports shoes", "swimwear", "hoodie", "sweatshirt", "sweatpants"
        },
        "formality": "business_casual",
    },
    "casual": {
        "preferred_articles": {
            "tshirts", "t-shirt", "shirts", "tops", "jeans", "shorts", "track pants",
            "casual shoes", "sports shoes", "jackets", "sweaters", "backpacks", "leggings", "flats", "sandals", "hoodie"
        },
        "avoid_articles": {"swimwear", "formal shoes"},
        "formality": "relaxed",
    },
    "evening": {
        "preferred_articles": {
            "blazers", "shirts", "blouses", "trousers", "skirts", "heels", "wedge",
            "formal shoes", "handbags", "clutches", "jackets", "jewellery", "coats", "dresses",
            # Additional articles that are evening-appropriate (strap tops, wide-leg/flared trousers)
            "tops", "strap top", "flared pants", "wide-leg pants", "wide leg trousers",
            "maxi skirt", "wrap dress", "midi dress", "bodycon", "evening top",
        },
        "avoid_articles": {
            "track pants", "sports shoes", "flip flops", "shorts", "tshirts", "t-shirt", "t-shirts",
            "tank top", "crop top", "sweatshirt", "hoodie", "sweatpants", "joggers", "jogger",
            "leggings", "jeggings", "swimwear", "sneakers", "backpack"
        },
        "formality": "elevated",
    },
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
    """Calculate color harmony based on fashion coordination rules and user palette."""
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

    # Penalty for disliked colors
    disliked_set = {dc.strip().lower() for dc in profile.disliked_colors}
    disliked_hits = sum(1 for c in colors if any(dc in c for dc in disliked_set))
    if disliked_hits > 0:
        base_score -= (0.25 * disliked_hits)

    return float(np.clip(base_score, 0.10, 1.0))


def calculate_occasion_suitability_bo2(items: List[GarmentItemBO2], occasion: str) -> float:
    """Calculate occasion suitability based on article types and formality requirements."""
    occ_key = occasion.strip().lower()
    rules = OCCASION_RULES.get(occ_key, OCCASION_RULES["casual"])

    preferred = rules["preferred_articles"]
    avoid = rules["avoid_articles"]

    scores = []
    has_critical_violation = False

    for item in items:
        article = item.article_type.strip().lower()
        name_l = item.name.strip().lower()

        # Check if item name or article type matches avoided articles
        is_avoided = (
            article in avoid or any(a in article for a in avoid) or
            any(a in name_l for a in avoid)
        )
        # Check if item matches preferred articles
        is_preferred = (
            article in preferred or any(p in article for p in preferred) or
            any(p in name_l for p in preferred)
        )

        if is_avoided:
            scores.append(0.10)
            if occ_key in {"evening", "work"}:
                has_critical_violation = True
        elif is_preferred:
            scores.append(0.95)
        else:
            # Neutral / acceptable piece
            scores.append(0.65)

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

    Lower floor (0.30 vs 0.50) ensures meaningful differentiation between outfits that
    fully match preferences and those that only partially match.
    """
    preferred_colors = {c.strip().lower() for c in profile.preferred_colors}
    disliked_colors = {dc.strip().lower() for dc in profile.disliked_colors}
    fav_articles = {fa.strip().lower() for fa in profile.favorite_article_types}

    color_matches = 0
    color_penalties = 0
    article_matches = 0

    for item in items:
        color = item.color.strip().lower()
        article = item.article_type.strip().lower()

        if any(pc in color for pc in preferred_colors):
            color_matches += 1
        elif any(dc in color for dc in disliked_colors):
            color_penalties += 1

        if any(fa in article for fa in fav_articles):
            article_matches += 1

    total_items = max(len(items), 1)
    color_ratio = color_matches / total_items
    color_penalty_ratio = color_penalties / total_items
    article_ratio = article_matches / total_items

    # Floor lowered to 0.30 for better score spread; penalties reduce score meaningfully
    score = 0.30 + (0.40 * color_ratio) + (0.20 * article_ratio) - (0.30 * color_penalty_ratio)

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

    return float(np.clip(score, 0.10, 1.0))


def calculate_season_suitability_bo2(items: List[GarmentItemBO2], requested_season: str) -> float:
    """Evaluate seasonal suitability across items."""
    req = requested_season.strip().lower()
    scores = []
    for item in items:
        item_season = item.season.strip().lower()
        if item_season in {"all season", "all", "any"} or req in item_season:
            scores.append(1.0)
        elif (req in {"fall", "winter"} and "winter" in item_season) or (req in {"summer", "spring"} and "summer" in item_season):
            scores.append(0.90)
        else:
            scores.append(0.65)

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

    narrative_parts.append(
        f"Delivers a {scores.match_percentage}% style match, balanced for comfort and polished style."
    )

    explanation = " ".join(narrative_parts)
    return explanation, chips[:3]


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
    ('production', 'pilot_v2', 'hybrid') or the active execution context.
    """
    raw_hits = search_garments_bo2(
        query_text=query_text,
        category=category,
        gender=gender if gender != "Unisex" else None,
        season=season if season != "All season" else None,
        limit=limit,
        with_vectors=True,
        catalog_mode=catalog_mode
    )

    # Fallback to general gender/unisex if empty
    if not raw_hits and gender != "Unisex":
        raw_hits = search_garments_bo2(
            query_text=query_text,
            category=category,
            season=season if season != "All season" else None,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    # Secondary fallback without season if still empty
    if not raw_hits:
        raw_hits = search_garments_bo2(
            query_text=query_text,
            category=category,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    # Tertiary fallback for scarce categories (e.g. footwear in pilot datasets): query category directly
    if not raw_hits:
        raw_hits = search_garments_bo2(
            category=category,
            limit=limit,
            with_vectors=True,
            catalog_mode=catalog_mode
        )

    items = []
    for hit in raw_hits:
        # Age group filter: reject children items from adult styling recommendations
        name_val = hit.get("name", "")
        brand_val = hit.get("brand", "")
        if hit.get("age_group") == "Children":
            continue
        is_child, _ = is_children_garment_bo2(name_val, brand_val)
        if is_child:
            continue

        items.append(
            GarmentItemBO2(
                garment_id=hit["garment_id"],
                name=hit.get("name", f"Garment {hit['garment_id']}"),
                category=hit.get("category", category),
                color=hit.get("color", "Unknown"),
                article_type=hit.get("article_type", ""),
                usage=hit.get("usage", "Casual"),
                season=hit.get("season", "All season"),
                gender=hit.get("gender", "Unisex"),
                retrieval_score=hit.get("score", 1.0),
                vector=hit.get("vector"),
                image_url=hit.get("image_url"),  # Cloudinary URL from Qdrant payload
                source_collection=hit.get("source_collection"),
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
    """
    if profile is None:
        profile = load_profile_bo2()

    occ = request.occasion.strip().capitalize()
    gender = request.gender or profile.gender
    season = request.season or profile.current_season
    query_text = request.query_text or f"{occ.lower()} {profile.style_dna[0].lower()} outfit"

    cat_mode = request.catalog_mode or get_active_catalog_mode_bo2()
    logger.info(
        f"Generating outfit recommendations for: Occasion='{occ}', Gender='{gender}', "
        f"Season='{season}', Mode='{cat_mode}'"
    )

    # 1. Retrieve candidates per category using the configured catalog mode
    tops = retrieve_category_candidates_bo2("tops", query_text, gender, season, limit=6, catalog_mode=cat_mode)
    bottoms = retrieve_category_candidates_bo2("bottoms", query_text, gender, season, limit=6, catalog_mode=cat_mode)
    shoes = retrieve_category_candidates_bo2("footwear", query_text, gender, season, limit=5, catalog_mode=cat_mode)
    if not shoes and cat_mode in ("pilot_v2", "pilot_v3"):
        logger.info(f"Applying pilot footwear fallback for mode '{cat_mode}'")
        shoes = retrieve_category_candidates_bo2("footwear", "", "Unisex", "All season", limit=5, catalog_mode=cat_mode)

    if not tops or not bottoms:
        logger.warning(
            f"Incomplete base wardrobe slots (mode={cat_mode}): tops={len(tops)}, bottoms={len(bottoms)}"
        )
        return []

    # Suitable footwear selection: filter shoes by occasion appropriateness
    suitable_shoes: List[GarmentItemBO2] = []
    for s in shoes:
        s_name = s.name.lower()
        if occ.lower() == "evening":
            # For evening, casual boat shoes or sneakers are inappropriate
            if any(w in s_name for w in ("boat shoe", "sneaker", "casual", "trainer", "flip flop")):
                continue
        elif occ.lower() == "work":
            if any(w in s_name for w in ("boat shoe", "flip flop", "trainer")):
                continue
        suitable_shoes.append(s)

    # Footwear slot options:
    # If suitable shoes exist, test them. If not (or in pilot modes where footwear is scarce),
    # allow complete outfits with tops + bottoms + outerwear/accessories rather than forcing
    # inappropriate footwear into every look.
    shoe_options: List[Optional[GarmentItemBO2]] = []
    if suitable_shoes:
        shoe_options.extend(suitable_shoes[:2])
    elif cat_mode in ("pilot_v2", "pilot_v3"):
        shoe_options.append(None)
    else:
        shoe_options.extend(shoes[:2] if shoes else [None])

    # Optional outerwear / accessories based on occasion
    outerwear_list: List[Optional[GarmentItemBO2]] = [None]
    if request.include_outerwear and occ in {"University", "Work", "Evening"}:
        outers = retrieve_category_candidates_bo2("outerwear", query_text, gender, season, limit=4, catalog_mode=cat_mode)
        if outers:
            outerwear_list.extend(outers)

    accessory_list: List[Optional[GarmentItemBO2]] = [None]
    if request.include_accessory:
        accs = retrieve_category_candidates_bo2("accessories", query_text, gender, season, limit=3, catalog_mode=cat_mode)
        if accs:
            accessory_list.extend(accs)

    # 2. Formulate candidate combinations and evaluate
    candidates = []
    comb_id = 0

    for top in tops:
        for bottom in bottoms:
            for shoe in shoe_options:
                for outer in outerwear_list[:2]:  # Test top outer options
                    for acc in accessory_list[:2]:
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

    # 4. Select diverse Top-K outfits with multi-level silhouette diversity
    selected_outfits: List[OutfitRecommendationBO2] = []
    seen_garment_sets: List[Set[int]] = []
    seen_silhouettes: Set[Tuple[int, int]] = set()

    titles = {
        "University": ["Campus Polished Edit", "Casual Lecture Tailoring", "Effortless Library Layers"],
        "Work": ["Executive Minimalist", "Modern Monday Tailored", "Quiet Luxury Office"],
        "Casual": ["Weekend Ease", "Minimal Street Silhouette", "Everyday Chic"],
        "Evening": ["Dinner in the City", "Twilight Elegance", "Midnight Monochrome"],
    }
    occ_titles = titles.get(occ, ["Stylist Curated Look", "Personalized Style Edit", "Everyday Harmony"])

    # Pass 1: High-diversity selection (distinct top+bottom silhouettes and minimal overlap)
    for score_val, c_id, items, scores in candidates:
        current_ids = {it.garment_id for it in items}
        top_id = next((it.garment_id for it in items if it.category == "tops"), None)
        bottom_id = next((it.garment_id for it in items if it.category == "bottoms"), None)
        silhouette = (top_id, bottom_id)

        # Skip if near duplicate
        is_too_similar = False
        for seen in seen_garment_sets:
            overlap = len(current_ids.intersection(seen))
            if overlap >= (len(current_ids) - 1):
                is_too_similar = True
                break

        # Also prefer distinct base silhouettes if sufficient candidates exist
        if silhouette in seen_silhouettes and len(candidates) > (len(selected_outfits) + 1) * 5:
            is_too_similar = True

        if is_too_similar and len(candidates) > 10:
            continue

        seen_garment_sets.append(current_ids)
        if top_id is not None and bottom_id is not None:
            seen_silhouettes.add(silhouette)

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

        if len(selected_outfits) >= request.top_k:
            break

    # Pass 2: Fallback if strict diversity didn't fill top_k
    if len(selected_outfits) < request.top_k:
        selected_ids = [{it.garment_id for it in o.items} for o in selected_outfits]
        for score_val, c_id, items, scores in candidates:
            current_ids = {it.garment_id for it in items}
            if current_ids in selected_ids:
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

    logger.info(f"Recommended {len(selected_outfits)} outfits with match scores: {[o.scores.match_percentage for o in selected_outfits]}%")
    return selected_outfits
