"""Validated, side-effect-free configuration for the BO1 Smart Wardrobe."""

from __future__ import annotations

from typing import ClassVar
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BO1_AGENT_NAME = "smart_wardrobe_agent"
BO1_COLLECTION_NAME = "dressme_bo1_wardrobe_clip_v1"
BO1_CLIP_MODEL = "openai/clip-vit-base-patch32"
BO1_EMBEDDING_DIMENSION = 512
BO1_DISTANCE_METRIC = "Cosine"
BO1_LOCAL_PATH = Path(__file__).resolve().parent / ".cache" / "bo1_aya_qdrant_data"


class BO1Settings(BaseSettings):
    """Configuration only; constructing it never contacts Qdrant or CLIP."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    agent_name: str = Field(default=BO1_AGENT_NAME, frozen=True)
    collection_name: str = Field(default=BO1_COLLECTION_NAME, frozen=True)
    clip_model: str = Field(default=BO1_CLIP_MODEL, frozen=True)
    embedding_dimension: int = Field(default=BO1_EMBEDDING_DIMENSION, frozen=True, ge=1)
    distance_metric: str = Field(default=BO1_DISTANCE_METRIC, frozen=True)
    qdrant_mode: str = Field(default="local", validation_alias="BO1_QDRANT_MODE")
    qdrant_local_path: Path = Field(default=BO1_LOCAL_PATH, validation_alias="BO1_QDRANT_LOCAL_PATH")
    qdrant_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BO1_QDRANT_URL", "QDRANT_URL"),
        repr=False,
    )
    qdrant_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("BO1_QDRANT_API_KEY", "QDRANT_API_KEY"),
        repr=False,
    )
    groq_model: str | None = Field(default=None, validation_alias="BO1_GROQ_MODEL", min_length=1)
    groq_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("BO1_GROQ_API_KEY", "GROQ_API_KEY"), repr=False,
    )
    max_agent_steps: int = Field(default=8, validation_alias="BO1_MAX_AGENT_STEPS", ge=1, le=30)
    llm_timeout: float = Field(default=30.0, validation_alias="BO1_LLM_TIMEOUT", ge=1, le=120)
    llm_temperature: float = Field(default=0.0, validation_alias="BO1_LLM_TEMPERATURE", ge=0, le=1)

    _fixed_values: ClassVar[dict[str, object]] = {
        "agent_name": BO1_AGENT_NAME,
        "collection_name": BO1_COLLECTION_NAME,
        "clip_model": BO1_CLIP_MODEL,
        "embedding_dimension": BO1_EMBEDDING_DIMENSION,
        "distance_metric": BO1_DISTANCE_METRIC,
    }

    @field_validator("qdrant_url", mode="before")
    @classmethod
    def blank_qdrant_url_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("qdrant_mode")
    @classmethod
    def valid_qdrant_mode(cls, value: str) -> str:
        if value not in {"local", "server"}:
            raise ValueError("qdrant_mode must be local or server")
        return value

    @field_validator("qdrant_local_path")
    @classmethod
    def local_path_is_bo1_owned(cls, value: Path) -> Path:
        resolved = value.resolve()
        root = Path(__file__).resolve().parent
        if resolved.name != "bo1_aya_qdrant_data" or not resolved.is_relative_to(root):
            raise ValueError("Qdrant Local path must be a BO1 bo1_aya_qdrant_data directory")
        return resolved

    @field_validator("agent_name", "collection_name", "clip_model", "embedding_dimension", "distance_metric")
    @classmethod
    def fixed_bo1_values_are_not_overridable(cls, value: object, info: object) -> object:
        field_name = getattr(info, "field_name")
        expected = cls._fixed_values[field_name]
        if value != expected:
            raise ValueError(f"{field_name} is fixed for BO1 and must be {expected!r}")
        return value


def get_bo1_settings() -> BO1Settings:
    """Load BO1 settings on demand, without network or collection side effects."""
    return BO1Settings()
