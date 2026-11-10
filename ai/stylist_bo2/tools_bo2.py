"""BO2 — LangChain Tool Definitions for the Personalized AI Stylist Agent.

Wraps existing BO2 engine functions as LangChain @tools so the LangGraph agent
can invoke them via tool calling. Tools return structured string output that the
LLM uses to compose recommendations — it never invents garments or scores.

Tools exposed:
  - get_user_profile_bo2       : Retrieve the active user style profile.
  - recommend_outfits_bo2_tool : Generate Top-3 outfit recommendations.
  - search_garments_bo2_tool   : Search wardrobe for specific garments.
"""

import json
import logging
from typing import Optional

from langchain_core.tools import tool

from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from ai.stylist_bo2.recommender_bo2 import (
    OutfitRequestBO2,
    recommend_outfits_bo2,
)
from ai.stylist_bo2.retrieval_bo2 import (
    search_garments_bo2,
    get_active_catalog_mode_bo2,
)

logger = logging.getLogger("tools_bo2")


# ---------------------------------------------------------------------------
# Tool 1 — User Profile
# ---------------------------------------------------------------------------

@tool
def get_user_profile_bo2() -> str:
    """Retrieve the active DressMe user's style profile.

    Returns the user's name, gender, style DNA, preferred and disliked colors,
    preferred occasions, current season, and favorite article types.
    Call this tool first before making recommendations to understand the user's
    style preferences.
    """
    try:
        profile = load_profile_bo2()
        profile_data = {
            "name": profile.name,
            "gender": profile.gender,
            "style_dna": profile.style_dna,
            "preferred_colors": profile.preferred_colors,
            "disliked_colors": profile.disliked_colors,
            "preferred_occasions": profile.preferred_occasions,
            "current_season": profile.current_season,
            "favorite_article_types": profile.favorite_article_types,
            "notes": "Chic, minimal, polished aesthetic with muted neutral staples.",
        }
        return json.dumps(profile_data, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        logger.error(f"get_user_profile_bo2 error: {e}")
        return json.dumps({"error": str(e)}, separators=(",", ":"))


# ---------------------------------------------------------------------------
# Tool 2 — Outfit Recommendations
# ---------------------------------------------------------------------------

@tool
def recommend_outfits_bo2_tool(
    occasion: str,
    query_text: Optional[str] = None,
    season: Optional[str] = None,
    include_outerwear: bool = True,
    include_accessory: bool = True,
    catalog_mode: Optional[str] = None,
) -> str:
    """Generate Top-3 personalized outfit recommendations for a given occasion.

    Uses the BO2 multi-factor scoring engine (CLIP visual harmony, color coordination,
    occasion suitability, user profile alignment, seasonal fit) to rank outfits.
    In Phase 6.4, AI Stylist chat recommendations strictly query the curated Pilot V3
    collection ('dressme_garments_pilot_v3_bo2').

    Args:
        occasion: The styling occasion. One of: "University", "Work", "Casual", "Evening".
        query_text: Optional natural language description to guide retrieval
                    (e.g. "comfortable layered fall look", "minimal office style").
        season: Season override. One of: "Fall", "Winter", "Spring", "Summer".
                Defaults to user profile current_season if not provided.
        include_outerwear: Whether to consider jackets/outerwear in recommendations.
        include_accessory: Whether to include bags/accessories in recommendations.
        catalog_mode: Catalog mode. Strictly enforced to 'pilot_v3' (1,000 garments) for chat recommendations.

    Returns:
        JSON string with Top-3 outfit recommendations including garment details,
        heuristic sub-scores, match percentages, and explanations. All scores are
        heuristic estimates, not validated probabilities.
    """
    try:
        # Phase 6.4: AI Stylist chat recommendations strictly use Pilot V3 (dressme_garments_pilot_v3_bo2)
        active_mode = "pilot_v3"
        profile = load_profile_bo2()
        request = OutfitRequestBO2(
            occasion=occasion,
            query_text=query_text,
            season=season,
            include_outerwear=include_outerwear,
            include_accessory=include_accessory,
            top_k=3,
            catalog_mode=active_mode,
        )
        outfits = recommend_outfits_bo2(request, profile)

        if not outfits:
            return json.dumps({
                "error": "No outfits could be generated. The wardrobe may lack garments for this occasion.",
                "occasion": occasion,
                "catalog_mode": active_mode,
            }, separators=(",", ":"))

        results = []
        for i, outfit in enumerate(outfits, 1):
            sc = outfit.scores
            results.append({
                "rank": i,
                "outfit_id": outfit.outfit_id,
                "title": outfit.title,
                "occasion": outfit.occasion,
                "style_match_percent": sc.match_percentage,
                "scores": {
                    "visual_harmony": round(sc.visual_harmony, 2),
                    "color_harmony": round(sc.color_harmony, 2),
                    "occasion_suitability": round(sc.occasion_suitability, 2),
                    "profile_alignment": round(sc.profile_alignment, 2),
                    "season_suitability": round(sc.season_suitability, 2),
                    "final_score": round(sc.final_score, 2),
                },
                "garments": [
                    {
                        "category": item.category,
                        "article_type": item.article_type,
                        "name": item.name,
                        "color": item.color,
                        "season": item.season,
                        "pattern": item.pattern,
                        "image_url": item.image_url,
                    }
                    for item in outfit.items
                ],
                "explanation": outfit.explanation,
                "style_chips": outfit.chips,
            })

        return json.dumps(
            {"occasion": occasion, "catalog_mode": active_mode, "top_3_outfits": results},
            ensure_ascii=False,
            separators=(",", ":"),
        )

    except Exception as e:
        logger.error(f"recommend_outfits_bo2_tool error: {e}", exc_info=True)
        return json.dumps({"error": str(e), "occasion": occasion}, separators=(",", ":"))


# ---------------------------------------------------------------------------
# Tool 3 — Garment Search
# ---------------------------------------------------------------------------

@tool
def search_garments_bo2_tool(
    query_text: str,
    category: Optional[str] = None,
    limit: int = 5,
    catalog_mode: Optional[str] = None,
) -> str:
    """Search the BO2 wardrobe for specific garments by description.

    Use this tool when the user asks about specific items (e.g., "what blazers
    do you have?", "show me beige tops"). Do NOT use this to build outfits —
    use recommend_outfits_bo2_tool for complete outfit recommendations.

    Args:
        query_text: Natural language description (e.g. "navy blazer", "white shirt").
        category: Optional filter. One of: "tops", "bottoms", "footwear",
                  "outerwear", "accessories".
        limit: Maximum garments to return (default 5, max 10).
        catalog_mode: Optional catalog retrieval mode: 'production', 'pilot_v2', 'pilot_v3', or 'hybrid'.

    Returns:
        JSON string listing matching garments with name, category, color, article type.
    """
    try:
        active_mode = catalog_mode or "pilot_v3"
        limit = min(int(limit), 10)
        hits = search_garments_bo2(
            query_text=query_text,
            category=category,
            limit=limit,
            with_vectors=False,
            catalog_mode=active_mode,
        )
        if not hits:
            return json.dumps({
                "message": f"No garments found for '{query_text}'.",
                "query": query_text,
                "category": category,
                "catalog_mode": active_mode,
            }, separators=(",", ":"))

        garments = [
            {
                "garment_id": h.get("garment_id"),
                "name": h.get("name", "Unknown"),
                "category": h.get("category", "Unknown"),
                "article_type": h.get("article_type", "Unknown"),
                "color": h.get("color", "Unknown"),
                "season": h.get("season", "All season"),
                "usage": h.get("usage", "Casual"),
                "image_url": h.get("image_url"),
                "source_collection": h.get("source_collection"),
            }
            for h in hits
        ]
        return json.dumps(
            {"query": query_text, "catalog_mode": active_mode, "results": garments},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except Exception as e:
        logger.error(f"search_garments_bo2_tool error: {e}", exc_info=True)
        return json.dumps({"error": str(e)}, separators=(",", ":"))



# ---------------------------------------------------------------------------
# Tool registry for the agent
# ---------------------------------------------------------------------------

BO2_TOOLS = [
    get_user_profile_bo2,
    recommend_outfits_bo2_tool,
    search_garments_bo2_tool,
]
