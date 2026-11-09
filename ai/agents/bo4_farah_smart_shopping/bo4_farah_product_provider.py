"""Future authorized merchant catalogue boundary, independent of Polyvore."""
from typing import Protocol
from pydantic import AnyHttpUrl, AwareDatetime, model_validator
from .bo4_farah_schemas import BO4Contract, NonEmptyText, Money, Currency


class MerchantProduct(BO4Contract):
    merchant_source: NonEmptyText
    product_id: NonEmptyText
    official_url: AnyHttpUrl | None = None
    image_reference: NonEmptyText | None = None
    price: Money | None = None
    currency: Currency | None = None
    verified_at: AwareDatetime | None = None
    available: bool | None = None

    @model_validator(mode='after')
    def verified_observations(self):
        if self.price is not None and (self.currency is None or self.verified_at is None or self.official_url is None):
            raise ValueError('Merchant price requires currency, verification date and official source URL')
        if self.available is not None and (self.verified_at is None or self.official_url is None):
            raise ValueError('Availability requires dated source verification')
        return self


class ProductProvider(Protocol):
    """Read-only public interface; no scraper or merchant connection implemented."""
    def get_product(self, product_id: str) -> MerchantProduct | None: ...
