"""BO2 — Metadata Quality, Validation & Normalization for Fashion Catalog V3.

Enforces strict metadata schema:
  Required:
    garment_id, name, category, subcategory, article_type, color, gender,
    season, usage, image_url, source_dataset, original_id, brand, metadata_confidence
  Extended:
    colors, seasons, occasions, style_tags, metadata_provenance,
    image_quality_status, content_hash, phash, dhash, ingestion_version,
    updated_at, source_collection

Validates clothing categorization, gender neutrality/correctness, realistic
seasonal suitability, color standardization, and brand integrity.
"""

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger("metadata_validator_bo2")

# Canonical categories required by DressMe-AI recommendation system
VALID_CATEGORIES: Set[str] = {
    "tops",
    "bottoms",
    "outerwear",
    "footwear",
    "accessories",
}

# Standard adult genders (strictly exclude Boys/Girls)
VALID_GENDERS: Set[str] = {"Women", "Men", "Unisex"}

# Standard canonical color palette
ALLOWED_DATASETS: Set[str] = {"hm", "zooclaw"}

CANONICAL_COLORS = {
    "black": "Black",
    "white": "White",
    "navy": "Navy Blue",
    "navy blue": "Navy Blue",
    "blue": "Blue",
    "light blue": "Light Blue",
    "grey": "Grey",
    "gray": "Grey",
    "dark grey": "Charcoal Grey",
    "charcoal": "Charcoal Grey",
    "charcoal grey": "Charcoal Grey",
    "beige": "Beige",
    "camel": "Beige",
    "cream": "Cream",
    "ivory": "Cream",
    "ecru": "Cream",
    "taupe": "Taupe",
    "sand": "Sand",
    "tan": "Tan",
    "nude": "Nude",
    "mauve": "Mauve",
    "brown": "Brown",
    "dark brown": "Brown",
    "chocolate": "Brown",
    "khaki": "Khaki",
    "olive": "Olive Green",
    "olive green": "Olive Green",
    "sage": "Olive Green",
    "green": "Green",
    "dark green": "Forest Green",
    "forest green": "Forest Green",
    "teal": "Teal",
    "red": "Red",
    "burgundy": "Burgundy",
    "maroon": "Maroon",
    "wine": "Burgundy",
    "rust": "Rust",
    "terracotta": "Rust",
    "pink": "Pink",
    "blush": "Pink",
    "coral": "Coral",
    "yellow": "Yellow",
    "orange": "Orange",
    "purple": "Purple",
    "lilac": "Purple",
    "lavender": "Purple",
    "gold": "Gold",
    "silver": "Silver",
    "multi": "Multi",
    "multicolor": "Multi",
}

# Children keywords and brands for age-group validation
CHILD_KEYWORDS = [
    r"\bkids?\b", r"\bchildren\b", r"\bbaby\b", r"\bgirls?\b", r"\bboys?\b",
    r"\btoddler\b", r"\byrs\b", r"\byears?\b", r"\bjunior\b", r"\bteen\b",
    r"\bpre-school\b", r"\blittle kid\b", r"\bbig kid\b", r"\binfant\b",
    r"\b12-24m\b", r"\b2t-4t\b", r"\bsize \d+ - \d+ years\b", r"\byouth\b"
]

CHILD_BRANDS = {
    "molo", "mini rodini", "janie and jack", "patachou", "kissy kissy",
    "deux par deux", "appaman", "iscream"
}


def is_children_garment_bo2(
    name: str,
    brand: Optional[str] = None,
    demographic: Optional[str] = None,
) -> Tuple[bool, List[str]]:
    """Detect whether a garment is intended for babies, children, or teens."""
    reasons = []
    name_l = (name or "").lower()
    for pat in CHILD_KEYWORDS:
        if re.search(pat, name_l):
            reasons.append(f"keyword_match:{pat}")

    b_l = (brand or "").lower().strip()
    if b_l in CHILD_BRANDS:
        reasons.append(f"child_brand:{b_l}")

    d_l = (demographic or "").lower().strip()
    if any(k in d_l for k in ("kids", "baby", "teen", "boy", "girl")):
        reasons.append(f"child_demographic:{d_l}")

    return (len(reasons) > 0, reasons)

# Standard seasonal mappings
CANONICAL_SEASONS = {
    "all season": "All season",
    "all-season": "All season",
    "fall": "Fall",
    "autumn": "Fall",
    "winter": "Winter",
    "spring": "Spring",
    "summer": "Summer",
    "fall/winter": "Fall/Winter",
    "fall-winter": "Fall/Winter",
    "autumn/winter": "Fall/Winter",
    "spring/summer": "Spring/Summer",
    "spring-summer": "Spring/Summer",
}

# Standard occasions and usage
CANONICAL_USAGES = {
    "casual": "Casual",
    "work": "Work",
    "university": "University",
    "formal": "Formal",
    "party": "Party",
    "evening": "Evening",
    "sports": "Sports",
    "ethnic": "Ethnic",
    "travel": "Travel",
    "smart casual": "Work",
}

# Known fashion brands mapping for reliable brand extraction
KNOWN_BRANDS = [
    "Puma", "Nike", "Adidas", "Reebok", "Vans", "Converse", "Clarks", "Asics",
    "Levi's", "Levis", "Lee", "Wrangler", "Pepe Jeans", "Spykar", "Flying Machine",
    "Arrow", "Park Avenue", "Raymond", "Louis Philippe", "Van Heusen", "Peter England",
    "United Colors of Benetton", "Benetton", "Jack & Jones", "Tommy Hilfiger",
    "Calvin Klein", "Fossil", "Casio", "Titan", "Fastrack", "Timex", "Skagen",
    "Baggit", "Lavie", "Caprese", "Hidesign", "Wildcraft", "American Tourister",
    "Catwalk", "Carlton London", "Bata", "Metro", "Mochi", "Red Tape", "Woodland",
    "Fabindia", "Biba", "W", "Aurelia", "Global Desi", "AND", "Forever 21", "Mango",
    "H&M", "Zara", "Isabel Marant", "Gucci", "Prada", "Saint Laurent", "Balenciaga",
    "Golden Goose", "Stella McCartney", "Ralph Lauren", "Marni", "Acne Studios",
]


def normalize_color_bo2(raw_color: Optional[str]) -> Tuple[str, List[str]]:
    """Normalize color string into primary canonical color and full color list."""
    if not raw_color or not str(raw_color).strip():
        return "Multi", ["Multi"]

    clean = str(raw_color).strip().lower()
    # Check direct canonical match
    if clean in CANONICAL_COLORS:
        canon = CANONICAL_COLORS[clean]
        return canon, [canon]

    # Check multi or compound colors
    colors_found = []
    for k, v in CANONICAL_COLORS.items():
        if re.search(r'\b' + re.escape(k) + r'\b', clean):
            if v not in colors_found:
                colors_found.append(v)

    if colors_found:
        return colors_found[0], colors_found

    # Fallback to title-cased raw color
    title_color = str(raw_color).strip().title()
    return title_color, [title_color]


def normalize_season_bo2(raw_season: Optional[str]) -> Tuple[str, List[str]]:
    """Normalize season into canonical primary and multi-season list."""
    if not raw_season or not str(raw_season).strip():
        return "All season", ["Fall", "Winter", "Spring", "Summer"]

    clean = str(raw_season).strip().lower()
    if clean in CANONICAL_SEASONS:
        primary = CANONICAL_SEASONS[clean]
    elif "fall" in clean or "autumn" in clean:
        primary = "Fall/Winter" if "winter" in clean else "Fall"
    elif "winter" in clean:
        primary = "Winter"
    elif "summer" in clean:
        primary = "Spring/Summer" if "spring" in clean else "Summer"
    elif "spring" in clean:
        primary = "Spring"
    else:
        primary = "All season"

    # Multi-season array
    if primary == "Fall/Winter":
        seasons = ["Fall", "Winter"]
    elif primary == "Spring/Summer":
        seasons = ["Spring", "Summer"]
    elif primary == "All season":
        seasons = ["Fall", "Winter", "Spring", "Summer"]
    else:
        seasons = [primary]

    return primary, seasons


def infer_occasions_and_styles_bo2(
    category: str,
    article_type: str,
    usage: str,
    name: str,
) -> Tuple[List[str], List[str]]:
    """Infer realistic occasions and style tags from garment attributes.
    
    Prevents casual staples (joggers, hoodies, t-shirts, track pants) from
    being classified as Work, Formal, or Elegant.
    """
    occasions = set()
    styles = set()
    name_l = (name or "").lower()
    type_l = (article_type or "").lower()
    usage_l = (usage or "").lower()
    text = f"{name_l} {type_l} {usage_l}"

    # 1. Strict casual staple detection (word boundaries, regex safe)
    casual_patterns = [
        r"\b(jogger|joggers|sweatpants|track pants|track-pants|fleece pants)\b",
        r"\b(hoodie|hoodies|sweatshirt|sweatshirts)\b",
        r"\b(t-shirt|t-shirts|tshirt|tshirts|tee|tees|tank top|tank tops|crop top)\b",
        r"\b(shorts|bermudas|boardshorts|swim shorts|swimwear|bikini)\b",
        r"\b(flip flops|slides|slippers|sandals)\b",
        r"\b(backpack|fanny pack|tote bag)\b",
    ]
    is_casual_staple = any(re.search(pat, text) for pat in casual_patterns)

    # 2. Sports indicators
    is_sporty = any(
        re.search(r"\b" + re.escape(w) + r"\b", text)
        for w in ("sports", "sport", "running", "active", "trainer", "gym", "swim", "fitness")
    )

    # 3. Formality / Tailored indicators (casual staples explicitly excluded)
    tailored_patterns = [
        r"\b(suit|suits|blazer|blazers|tuxedo)\b",
        r"\b(formal|tailored|oxford|derby|loafers|trench|overcoat)\b",
        r"\b(dress shirt|dress pants|dress trousers)\b",
    ]
    # 'tie' must not match 'tie-dye'
    has_tie = bool(re.search(r"\btie\b", text)) and "tie-dye" not in text
    # Standalone 'trousers' is tailored only if not a jogger/sweatpant and not casual/sporty
    is_tailored_trousers = bool(re.search(r"\btrousers\b", text)) and not is_casual_staple and not is_sporty

    is_tailored = (not is_casual_staple) and (
        any(re.search(pat, text) for pat in tailored_patterns)
        or has_tie
        or is_tailored_trousers
    )

    # 4. Evening indicators
    evening_patterns = [
        r"\b(clutch|evening|cocktail|silk|satin|velvet|heels|wedge|gown|dressy)\b"
    ]
    is_evening = (not is_casual_staple) and any(re.search(pat, text) for pat in evening_patterns)

    if is_tailored:
        occasions.add("Work")
        occasions.add("Formal")
        styles.add("Classic")
        styles.add("Elegant")

    if is_evening:
        occasions.add("Evening")
        occasions.add("Party")
        styles.add("Chic")
        styles.add("Elegant")

    if any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in ("sweater", "cardigan", "shirt", "blouse", "polo", "jeans", "denim", "jacket")) and not is_casual_staple:
        occasions.add("University")
        occasions.add("Casual")
        styles.add("Minimal")

    if is_sporty:
        occasions.add("Sports")
        styles.add("Sporty")

    # Casual default & staple handling
    if not occasions or is_casual_staple:
        occasions.add("Casual")
        if not is_tailored and not is_evening and not is_sporty:
            occasions.add("University")
        styles.add("Casual")
        styles.add("Streetwear")

    if not styles:
        styles.add("Minimal")

    # Strict exclusion: Casual staples can NEVER have Formal, Evening, or Work occasions,
    # nor Classic or Elegant style tags
    if is_casual_staple:
        occasions.discard("Formal")
        occasions.discard("Evening")
        occasions.discard("Work")
        styles.discard("Classic")
        styles.discard("Elegant")

    return sorted(list(occasions)), sorted(list(styles))


def extract_brand_bo2(name: str, current_brand: Optional[str] = None) -> Tuple[str, str]:
    """Extract verified brand from garment name or current metadata.

    Returns:
        (brand_name, confidence)
    """
    if current_brand and current_brand.strip() and current_brand.strip().lower() not in ("unknown", "generic", "null"):
        return current_brand.strip(), "high"

    name_lower = name.lower()
    for brand in KNOWN_BRANDS:
        pattern = r'\b' + re.escape(brand.lower()) + r'\b'
        if re.search(pattern, name_lower):
            return brand, "verified"

    return "", "inferred"


def validate_and_normalize_record_bo2(record: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], List[str]]:
    """Validate and enrich a raw garment record according to V3 specifications.

    Returns:
        (is_valid, normalized_record, error_list)
    """
    errors: List[str] = []
    norm: Dict[str, Any] = dict(record)

    # 1. Garment ID
    gid = norm.get("garment_id")
    if gid is None:
        errors.append("Missing required field: garment_id")
    else:
        try:
            norm["garment_id"] = int(gid)
        except (ValueError, TypeError):
            errors.append(f"garment_id must be an integer, got: {gid}")

    # 2. Name
    name = str(norm.get("name") or "").strip()
    if not name or len(name) < 2:
        errors.append("Invalid or empty garment name")
    norm["name"] = name

    # 3. Category
    cat = str(norm.get("category") or "").strip().lower()
    if cat not in VALID_CATEGORIES:
        errors.append(f"Invalid category '{cat}'. Expected one of: {VALID_CATEGORIES}")
    norm["category"] = cat

    # 4. Gender & Age Group (Adults only)
    is_child, child_reasons = is_children_garment_bo2(
        norm["name"], norm.get("brand"), norm.get("demographic")
    )
    if is_child:
        norm["age_group"] = "Children"
        errors.append(f"Child garment rejected from adult catalog: {child_reasons}")
    else:
        norm["age_group"] = "Adult"

    gender_raw = str(norm.get("gender") or "").strip().title()
    if gender_raw in ("Boys", "Girls", "Kids", "Baby"):
        errors.append(f"Child garment rejected from adult catalog: gender={gender_raw}")
    elif gender_raw in ("Men", "Male"):
        norm["gender"] = "Men"
    elif gender_raw in ("Women", "Female", "Ladies"):
        norm["gender"] = "Women"
    elif gender_raw in ("Unisex", "Adult"):
        norm["gender"] = "Unisex"
    else:
        norm["gender"] = "Unisex"

    # 5. Article Type & Subcategory
    atype = str(norm.get("article_type") or norm.get("articleType") or "").strip().lower()
    if not atype:
        atype = cat
    norm["article_type"] = atype

    subcat = str(norm.get("subcategory") or norm.get("subCategory") or "").strip()
    if not subcat:
        subcat = cat.title()
    norm["subcategory"] = subcat

    # 6. Color Normalization
    raw_color = norm.get("color") or norm.get("baseColour")
    primary_color, colors_list = normalize_color_bo2(raw_color)
    norm["color"] = primary_color
    norm["colors"] = colors_list

    # 7. Season Normalization
    raw_season = norm.get("season")
    primary_season, seasons_list = normalize_season_bo2(raw_season)
    norm["season"] = primary_season
    norm["seasons"] = seasons_list

    # 8. Usage / Occasion Normalization
    raw_usage = str(norm.get("usage") or "Casual").strip().title()
    norm["usage"] = CANONICAL_USAGES.get(raw_usage.lower(), raw_usage)
    occasions, styles = infer_occasions_and_styles_bo2(
        norm["category"], norm["article_type"], norm["usage"], norm["name"]
    )
    norm["occasions"] = occasions
    norm["style_tags"] = styles

    # 9. Brand & Confidence
    brand, brand_conf = extract_brand_bo2(norm["name"], norm.get("brand"))
    norm["brand"] = brand
    current_conf = norm.get("metadata_confidence")
    if current_conf in ("high", "verified"):
        norm["metadata_confidence"] = current_conf
    else:
        norm["metadata_confidence"] = brand_conf if brand else "inferred"

    # 10. Image URL
    url = str(norm.get("image_url") or "").strip()
    if not url.startswith("https://"):
        errors.append(f"Invalid image_url (must start with https://): {url}")
    norm["image_url"] = url

    # 11. Source dataset & original ID
    src = str(norm.get("source_dataset") or "").strip().lower()
    if not src:
        errors.append("Missing required field: source_dataset")
    elif src not in ALLOWED_DATASETS:
        errors.append(f"Disallowed dataset '{src}'. Pilot V3 permits only: {ALLOWED_DATASETS}")
    norm["source_dataset"] = src
    norm["original_id"] = norm.get("original_id", norm.get("garment_id"))

    # 12. Extended system metadata
    norm["metadata_provenance"] = norm.get("metadata_provenance", "normalized")
    norm["image_quality_status"] = norm.get("image_quality_status", "valid_packshot")
    norm["ingestion_version"] = "pilot_v3"
    norm["updated_at"] = datetime.now(timezone.utc).isoformat()
    norm["source_collection"] = "dressme_garments_pilot_v3_bo2"

    is_valid = (len(errors) == 0)
    return is_valid, norm, errors

