"""BO1/BO2 exchange contract; external fields never become prompts or paths."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from .schemas import Identifier, ShortText, Style, Occasion


class PartnerGarment(BaseModel):
    model_config = ConfigDict(extra='ignore')
    id: Identifier
    name: ShortText
    category: Literal['top', 'bottom', 'dress', 'shoes', 'layer', 'accessory']
    styles: list[Style] = Field(max_length=8)
    available: bool = Field(strict=True)
    image_url: HttpUrl

    @model_validator(mode='after')
    def no_credentials(self):
        if self.image_url.username or self.image_url.password:
            raise ValueError('Les identifiants ne doivent pas être intégrés aux URLs des photos.')
        return self


class PartnerOutfit(BaseModel):
    model_config = ConfigDict(extra='ignore', allow_inf_nan=False)
    id: Identifier
    name: ShortText
    item_ids: list[Identifier] = Field(min_length=2, max_length=20)
    styles: list[Style] = Field(max_length=8)
    occasions: list[Occasion] = Field(min_length=1, max_length=13)
    temperature_min_c: float = Field(ge=-60, le=60)
    temperature_max_c: float = Field(ge=-60, le=60)
    waterproof: bool = Field(default=False, strict=True)
    windproof: bool = Field(default=False, strict=True)
    formal_appropriate: bool = Field(default=False, strict=True)

    @model_validator(mode='after')
    def temperature_order(self):
        if self.temperature_min_c > self.temperature_max_c:
            raise ValueError('La plage de confort est inversée.')
        return self


class WardrobeExport(BaseModel):
    garments: list[PartnerGarment] = Field(min_length=1, max_length=100)


class OutfitsExport(BaseModel):
    outfits: list[PartnerOutfit] = Field(min_length=1, max_length=200)


def validate_exports(wardrobe, outfits):
    from .engine import _valid_items
    garments = [item.model_dump(mode='json') for item in WardrobeExport.model_validate(wardrobe).garments]
    candidates = [item.model_dump(mode='json') for item in OutfitsExport.model_validate(outfits).outfits]
    by_id = {item['id']: item for item in garments}
    if len(by_id) != len(garments) or len({item['id'] for item in candidates}) != len(candidates):
        raise ValueError('Identifiants BO1/BO2 dupliqués.')
    for outfit in candidates:
        if reason := _valid_items(outfit, by_id):
            raise ValueError(reason)
    return garments, candidates
