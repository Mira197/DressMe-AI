"""Independent BO6 fixtures; providers can later be backed by BO1 and BO2.

The eight image URLs are the original UI illustrations. Their clothing labels
have not been visually verified: CLIP experiments must report this limitation.
"""

from copy import deepcopy
from typing import Protocol


class WardrobeProvider(Protocol):
    def get_garments(self) -> list[dict]: ...


class OutfitProvider(Protocol):
    def get_outfits(self) -> list[dict]: ...


def _garment(identifier, name, category, image, styles):
    return {
        "id": identifier, "name": name, "category": category,
        "image_url": f"https://images.unsplash.com/{image}?auto=format&fit=crop&w=900&q=84",
        "styles": styles, "available": True, "waterproof": False,
        "image_status": "existing_demo_illustration_not_verified",
        "source": "Garde-robe de démonstration DressMe, frontend/src/data.ts",
    }


_GARMENTS = [
    _garment("blazer", "Blazer beige", "layer", "photo-1590873802674-55bb8f947bc5", ["classic", "minimal"]),
    _garment("shirt", "Chemise blanche", "top", "photo-1627130697816-4d71dbfe6a5b", ["classic", "minimal"]),
    _garment("dress", "Robe midi rose", "dress", "photo-1766238955752-0200601334ed", ["romantic", "casual"]),
    _garment("jeans", "Jean droit", "bottom", "photo-1593030761757-71fae45fa0e7", ["casual", "minimal"]),
    _garment("cardigan", "Cardigan crème boutonné", "top", "photo-1632469188022-b5db09a70fbc", ["casual", "classic"]),
    _garment("sneakers", "Baskets blanches", "shoes", "photo-1511556820780-d912e42b4980", ["casual", "minimal"]),
    _garment("bag", "Sac taupe", "accessory", "photo-1602532360508-595f449c7c55", ["classic", "romantic"]),
    _garment("trousers", "Pantalon noir", "bottom", "photo-1645064076142-00ba2d6a8ab4", ["classic", "minimal"]),
]


def _outfit(identifier, name, items, styles, occasions, temperature, visual_description):
    return {
        "id": identifier, "name": name, "item_ids": items,
        "styles": styles, "occasions": occasions,
        "temperature_min_c": temperature[0], "temperature_max_c": temperature[1],
        "formal_appropriate": False, "waterproof": False, "windproof": False,
        "visual_description": visual_description,
        "source": "Combinaison de démonstration, métadonnées manuellement définies",
    }


_EVERYDAY = ["university", "casual", "outdoor"]
_SMART = ["university", "work", "casual", "dinner"]
_OUTFITS = [
    _outfit("shirt-jeans", "Chemise et jean", ["shirt", "jeans", "sneakers"], ["casual", "minimal"], _EVERYDAY, (17, 29), "white cotton shirt, blue straight jeans and white sneakers, casual minimal outfit"),
    _outfit("shirt-trousers", "Chemise et pantalon", ["shirt", "trousers", "sneakers"], ["classic", "minimal"], _SMART, (17, 28), "white cotton shirt, black tailored trousers and white sneakers, smart casual outfit"),
    _outfit("blazer-jeans", "Blazer et jean", ["blazer", "shirt", "jeans", "sneakers", "bag"], ["classic", "minimal"], _SMART + ["outdoor"], (12, 23), "beige tailored blazer over white shirt, blue jeans, white sneakers and taupe handbag"),
    _outfit("blazer-trousers", "Blazer et pantalon", ["blazer", "shirt", "trousers", "sneakers", "bag"], ["classic", "minimal"], _SMART, (12, 23), "beige tailored blazer, white shirt, black tailored trousers, white sneakers, taupe handbag"),
    _outfit("cardigan-shirt-jeans", "Jean et maille superposée", ["cardigan", "shirt", "jeans", "sneakers"], ["casual", "classic"], _EVERYDAY + ["work"], (10, 21), "cream knit cardigan over white shirt, blue jeans and white sneakers"),
    _outfit("cardigan-shirt-trousers", "Pantalon et maille superposée", ["cardigan", "shirt", "trousers", "sneakers"], ["classic", "minimal"], _SMART + ["outdoor"], (10, 21), "cream knit cardigan over white shirt, black tailored trousers and white sneakers"),
    _outfit("dress-light", "Robe légère", ["dress", "sneakers", "bag"], ["romantic", "casual"], ["casual", "dinner"], (21, 32), "rose midi dress, white sneakers and taupe handbag, relaxed summer outfit"),
    _outfit("dress-blazer", "Robe et blazer", ["dress", "blazer", "sneakers", "bag"], ["romantic", "classic"], ["work", "casual", "dinner"], (16, 26), "rose midi dress under beige tailored blazer, white sneakers and taupe handbag"),
    _outfit("dress-cardigan", "Robe et cardigan", ["dress", "cardigan", "sneakers", "bag"], ["romantic", "casual"], ["casual", "dinner", "university"], (15, 25), "rose midi dress with cream knit cardigan, white sneakers and taupe handbag"),
    _outfit("cardigan-jeans", "Cardigan boutonné et jean", ["cardigan", "jeans", "sneakers"], ["casual", "minimal"], _EVERYDAY, (15, 25), "buttoned cream cardigan worn as a top, blue jeans and white sneakers"),
    _outfit("cardigan-trousers", "Cardigan boutonné et pantalon", ["cardigan", "trousers", "sneakers", "bag"], ["classic", "casual"], _SMART, (15, 25), "buttoned cream cardigan as a top, black trousers, white sneakers and taupe handbag"),
    _outfit("layered-trousers", "Superpositions par temps frais", ["blazer", "cardigan", "shirt", "trousers", "sneakers", "bag"], ["classic", "minimal"], _SMART + ["outdoor"], (7, 17), "beige blazer over cream cardigan and white shirt, black trousers, white sneakers and taupe handbag"),
]


def get_garments() -> list[dict]:
    return deepcopy(_GARMENTS)


def get_outfits() -> list[dict]:
    return deepcopy(_OUTFITS)


class DemoWardrobeProvider:
    def get_garments(self) -> list[dict]:
        return get_garments()


class DemoOutfitProvider:
    def get_outfits(self) -> list[dict]:
        return get_outfits()
