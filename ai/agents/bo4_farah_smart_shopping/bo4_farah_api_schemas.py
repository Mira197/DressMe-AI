"""HTTP contracts: opaque image references, exact user-entered money, no paths."""
from typing import Annotated, Literal
from pydantic import Field
from .bo4_farah_schemas import BO4Contract, Money, Currency, NonEmptyText, PurchaseAssessment


class ConfirmedAttributes(BO4Contract):
    color: Literal['noir','blanc','ivoire','beige','bleu','marron','gris','rouge','rose','vert','jaune','multicolore'] | None = None
    pattern: Literal['uni','rayé','carreaux','imprimé'] | None = None
    texture: Literal['smooth','grainy','knitted','ribbed','quilted'] | None = None
    silhouette: Literal['ajustée','droite','ample'] | None = None
    length: Literal['courte','moyenne','longue'] | None = None


class UploadedItem(BO4Contract):
    image_id: Annotated[str, Field(pattern=r'^[0-9a-f]{32}$')]
    category: Literal['tops','bottoms','dresses','outerwear','footwear','bags','accessories'] | None = None
    confirmed_attributes: ConfirmedAttributes = Field(default_factory=ConfirmedAttributes)
    category_source: Literal['unknown','suggested','user_confirmed'] = 'unknown'


class AnalyzeInput(BO4Contract):
    candidate: UploadedItem
    wardrobe: Annotated[list[UploadedItem], Field(max_length=50)] | None = None
    outfit_context: Annotated[list[UploadedItem], Field(max_length=12)] | None = None
    price: Money | None = None
    budget: Money | None = None
    currency: Currency = 'TND'
    budget_currency: Currency | None = None
    intent: Annotated[str, Field(max_length=1000)] | None = None
    intended_occasion: Literal['everyday','work','formal','weekend','other','casual','sport','experimental_streetwear'] | None = None
    product_link: Annotated[str, Field(max_length=1000)] | None = None
    product_confirmation: bool = False
    product_title: Annotated[str, Field(max_length=200)] | None = None
    provider: Literal['local','groq'] = 'local'
    cloud_consent: bool = False
    purchase_assessment: PurchaseAssessment | None = None


class CompareInput(BO4Contract):
    a: AnalyzeInput
    b: AnalyzeInput
    priority: Literal['budget','novelty','outfits','replacement'] = 'budget'


class TypeAwareStudioInput(BO4Contract):
    context: Annotated[list[UploadedItem], Field(min_length=1, max_length=12)]
    candidates: Annotated[list[UploadedItem], Field(min_length=4, max_length=4)]
