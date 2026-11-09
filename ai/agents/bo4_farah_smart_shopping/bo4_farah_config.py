"""Independent BO4 settings; importing this module creates no clients or models."""

from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BO4_COLLECTION_NAME = "dressme_bo4_farah_shopping_knowledge"


class BO4FarahSettings(BaseSettings):
    """Read process environment on explicit construction, with optional dotenv."""

    model_config = SettingsConfigDict(
        env_file=None, extra="ignore", case_sensitive=True, frozen=True
    )

    BO4_AGENT_NAME: str = Field(default="bo4_farah_smart_shopping", min_length=1)
    BO4_QDRANT_COLLECTION: Literal["dressme_bo4_farah_shopping_knowledge"] = (
        BO4_COLLECTION_NAME
    )
    QDRANT_URL: AnyHttpUrl | None = None
    QDRANT_API_KEY: SecretStr | None = None
    BO4_CLIP_MODEL_NAME: str = Field(
        default="openai/clip-vit-base-patch32", min_length=1
    )
    # Initial configuration parameter, not an empirically validated cutoff.
    BO4_SIMILARITY_THRESHOLD: float = Field(default=0.85, ge=0, le=1, allow_inf_nan=False)
