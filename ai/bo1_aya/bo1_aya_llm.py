"""Lazy Groq chat-model factory; no network or secret at import time."""

from __future__ import annotations

import os
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Any

from ai.bo1_aya.bo1_aya_config import BO1Settings


class BO1LLMError(RuntimeError):
    """The configured BO1 LLM cannot be constructed or reached."""


PREFERRED_GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")


def classify_groq_failure(error: Exception) -> tuple[str, str]:
    """Return a safe user-facing category without exposing provider error details."""
    try:
        from groq import (
            APIConnectionError, APITimeoutError, AuthenticationError, BadRequestError,
            NotFoundError, PermissionDeniedError, RateLimitError,
        )
    except ImportError:
        return "LLM_ERROR", "Le service Groq a échoué. Aucun outil ne sera relancé automatiquement."
    if isinstance(error, RateLimitError):
        message = "Limite temporaire Groq atteinte. Réessayez plus tard ; les outils déjà exécutés ne seront pas relancés automatiquement."
        response = getattr(error, "response", None)
        retry_after = response.headers.get("Retry-After") if response is not None else None
        if retry_after:
            if retry_after.isdecimal() and len(retry_after) <= 10:
                message += f" Retry-After : {retry_after} secondes."
            else:
                try:
                    when = parsedate_to_datetime(retry_after)
                    if when.tzinfo is not None:
                        message += f" Retry-After : {when.astimezone(timezone.utc).isoformat()} UTC."
                except (TypeError, ValueError, OverflowError):
                    pass
        return "LLM_RATE_LIMIT", message
    if isinstance(error, (APIConnectionError, APITimeoutError)):
        return "LLM_NETWORK", "Connexion à Groq impossible ou délai d'attente dépassé. Aucun outil n'est relancé automatiquement."
    if isinstance(error, (AuthenticationError, PermissionDeniedError)):
        return "LLM_AUTHENTICATION", "Authentification ou accès Groq refusé. Vérifiez la clé et les droits du compte."
    if isinstance(error, NotFoundError):
        return "LLM_MODEL_UNAVAILABLE", "Le modèle Groq configuré est indisponible pour ce compte. Aucun autre modèle n'a été utilisé."
    if isinstance(error, BadRequestError):
        body = getattr(error, "body", None)
        detail = body.get("error", body) if isinstance(body, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
        if code in {"model_not_found", "model_decommissioned", "model_not_available"}:
            return "LLM_MODEL_UNAVAILABLE", "Le modèle Groq configuré est indisponible pour ce compte. Aucun autre modèle n'a été utilisé."
        if code in {"context_length_exceeded", "token_limit_exceeded", "max_tokens_exceeded"}:
            return "LLM_TOKEN_LIMIT", "La limite de contexte ou de tokens Groq a été atteinte. Reformulez une demande plus courte ; aucun outil n'est relancé automatiquement."
    return "LLM_ERROR", "Le service Groq a échoué. Aucun outil ne sera relancé automatiquement."


def select_groq_model(available_models: set[str], requested_model: str | None = None) -> str:
    """Select only an account-available model; never replace an explicit choice."""
    if requested_model is not None:
        if requested_model not in available_models:
            suggestions = [model for model in PREFERRED_GROQ_MODELS if model in available_models]
            raise BO1LLMError(
                f"Requested Groq model {requested_model!r} is unavailable for this account. "
                f"Available suggested model(s): {', '.join(suggestions) or 'none'}. "
                "Set BO1_GROQ_MODEL explicitly after checking account access."
            )
        return requested_model
    for model in PREFERRED_GROQ_MODELS:
        if model in available_models:
            return model
    raise BO1LLMError("Neither preferred tool-calling Groq model is available for this account")


def build_groq_llm(settings: BO1Settings | None = None, *, available_models: set[str] | None = None) -> Any:
    """Check account model access, then construct ChatGroq without fallback for explicit choices."""
    config = settings if settings is not None else BO1Settings()
    key = os.environ.get("BO1_GROQ_API_KEY") or os.environ.get("GROQ_API_KEY")
    if not key or not key.strip():
        raise BO1LLMError("Clé Groq absente : configurez GROQ_API_KEY ou BO1_GROQ_API_KEY avant d'utiliser Aya Chat.")
    try:
        from langchain_groq import ChatGroq
        from groq import Groq
    except ImportError as error:
        raise BO1LLMError("langchain-groq and groq are required for the BO1 agent") from error
    if available_models is None:
        try:
            available_models = {item.id for item in Groq(api_key=key).models.list().data}
        except Exception as error:
            raise BO1LLMError(f"Cannot list Groq models for this account ({type(error).__name__})") from None
    model = select_groq_model(available_models, config.groq_model)
    try:
        return ChatGroq(
            model=model,
            api_key=key,
            temperature=config.llm_temperature,
            timeout=config.llm_timeout,
            max_retries=0,
        )
    except Exception as error:
        raise BO1LLMError(f"Cannot construct configured Groq model {model!r}: {type(error).__name__}") from None
