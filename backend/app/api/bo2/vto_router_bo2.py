"""
DressMe BO2 — Virtual Try-On API Router
========================================

FastAPI endpoints for Leffa Virtual Try-On:
- GET  /api/bo2/vto/health  — Readiness, mock status, ZeroGPU token check
- POST /api/bo2/vto/try-on  — Execute single or multi-stage virtual try-on
"""

import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from backend.app.services.vto_service_bo2 import (
    MAX_IMAGE_SIZE_BYTES,
    VTOAuthenticationError,
    VTOError,
    VTOPayloadTooLargeError,
    VTOQuotaExceededError,
    VTOUpstreamError,
    VTOValidationError,
    sanitize_message,
    vto_service_bo2,
)

logger = logging.getLogger("vto_router_bo2")

router = APIRouter(
    prefix="/api/bo2/vto",
    tags=["BO2 Virtual Try-On"],
)


# --------------------------------------------------------------------------
# Response Schemas
# --------------------------------------------------------------------------

class VTOHealthResponse(BaseModel):
    status: str = Field(..., description="Service status ('ready')")
    service: str = Field(..., description="Service identifier ('leffa_vto_bo2')")
    space_id: str = Field(..., description="Hugging Face Space ID")
    mock_mode: bool = Field(..., description="Whether Mock Mode is enabled")
    hf_token_configured: bool = Field(..., description="Whether HF_TOKEN is present in process environment")
    supported_modes: List[str] = Field(..., description="Supported try-on modes")
    target_resolution: str = Field(..., description="Standardized target resolution (e.g. '768x1024')")


class VTOStageMetadata(BaseModel):
    stage: int
    garment_id: Optional[Any] = None
    model_type: str
    garment_type: str
    duration_seconds: float
    error: Optional[str] = None


class VTOTryOnResponse(BaseModel):
    status: str = Field(..., description="'SUCCESS' or 'PARTIAL_SUCCESS'")
    mode: str = Field(..., description="'upper_body', 'lower_body', or 'full_outfit'")
    is_mock: bool = Field(..., description="True if output was generated via mock mode")
    result_image: str = Field(..., description="Base64 PNG data URL of try-on result")
    duration_seconds: float = Field(..., description="Total execution time in seconds")
    stages: List[VTOStageMetadata] = Field(default_factory=list)
    partial_result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------

@router.get(
    "/health",
    response_model=VTOHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Virtual Try-On Service Health Check",
    description=(
        "Returns readiness status, active inference mode (Mock vs ZeroGPU), "
        "and token configuration flag. Never consumes ZeroGPU quota."
    )
)
def get_health() -> Dict[str, Any]:
    """Check service health and configuration."""
    return vto_service_bo2.get_health_status()


@router.post(
    "/try-on",
    response_model=VTOTryOnResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Virtual Try-On",
    description=(
        "Applies one or two garments onto a person photo using Leffa. "
        "Accepts multipart form-data containing photo, mode, and garments JSON. "
        "Inference mode (mock vs real ZeroGPU) is controlled exclusively by the backend "
        "environment variable DRESSME_VTO_MOCK_MODE — clients cannot override it."
    )
)
async def try_on(
    photo: UploadFile = File(..., description="User person photo (JPEG/PNG/WebP, <= 10MB)"),
    mode: str = Form(..., description="'upper_body', 'lower_body', or 'full_outfit'"),
    garments: str = Form(..., description="JSON array of garments with category and image_url/path"),
    allow_local_testing: Optional[bool] = Form(False, description="Internal flag for local unit tests only"),
) -> Dict[str, Any]:
    """Execute single or sequential virtual try-on.

    Inference mode is determined solely by the DRESSME_VTO_MOCK_MODE backend environment
    variable. Clients have no ability to influence whether real ZeroGPU inference runs.
    """
    # 1. Parse garments JSON
    if not garments or not garments.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Garments field is required and must not be empty."
        )

    try:
        parsed_garments = json.loads(garments)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid garments JSON payload: {str(e)}"
        )

    if not isinstance(parsed_garments, list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Garments must be a JSON array of garment objects."
        )

    # 2. Read photo bytes with size check
    try:
        photo_bytes = await photo.read()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read photo upload: {str(e)}"
        )

    if not photo_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded photo is empty (0 bytes)."
        )

    if len(photo_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Uploaded photo exceeds maximum allowed size of 10 MB (received {len(photo_bytes) // 1024} KB)."
        )

    # 3. Execute VTO service (mock_mode_override=None — always backend-controlled)
    try:
        result = await vto_service_bo2.process_tryon(
            photo_bytes=photo_bytes,
            mode=mode,
            garments=parsed_garments,
            mock_mode_override=None,          # Backend env-var controls mode; clients cannot override
            allow_local_testing=bool(allow_local_testing)
        )
        return result

    except VTOPayloadTooLargeError as e:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=sanitize_message(e.message))

    except VTOValidationError as e:
        raise HTTPException(status_code=e.status_code, detail=sanitize_message(e.message))

    except VTOAuthenticationError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=sanitize_message(e.message))

    except VTOQuotaExceededError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=sanitize_message(e.message))

    except VTOUpstreamError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=sanitize_message(e.message))

    except HTTPException:
        raise

    except Exception as e:
        sanitized_err = sanitize_message(str(e))
        logger.error(f"Unexpected error in try_on endpoint: {type(e).__name__}: {sanitized_err}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal Virtual Try-On error: {type(e).__name__}: {sanitized_err}"
        )
