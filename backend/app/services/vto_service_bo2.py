"""
DressMe BO2 — Virtual Try-On Service (Leffa VTO Backend)
=========================================================

Provides isolated, modular, and secure Virtual Try-On inference using
the Leffa model on Hugging Face (franciszzj/Leffa) via Gradio Client.

Features:
- Single upper-body try-on (viton_hd backbone)
- Single lower-body try-on (dress_code backbone)
- Sequential full-outfit try-on (upper_body -> lower_body)
- Safe Hugging Face token handling (environment only, never exposed)
- Explicit Mock Mode for ZeroGPU quota-free testing & simulation
- Image safety: format verification, 10MB limit, decompression bomb guard,
  aspect-ratio padding to 768x1024
- SSRF-safe garment image fetching with private IP blocking
- Guaranteed temporary file cleanup using context managers
- Partial success handling: preserves Stage 1 result if Stage 2 fails
"""

import asyncio
import base64
import io
import ipaddress
import logging
import os
import re
import socket
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from PIL import Image
from dotenv import load_dotenv

logger = logging.getLogger("vto_service_bo2")

# --------------------------------------------------------------------------
# Environment Configuration (.env.bo2)
# --------------------------------------------------------------------------

BO2_ENV_FILE = Path(__file__).resolve().parents[3] / ".env.bo2"


def load_vto_env_bo2() -> None:
    """
    Safely loads BO2 environment variables from .env.bo2 if present.
    Uses override=False so that explicit process environment variables
    (e.g. from PowerShell or CI/CD) always take precedence.
    """
    if BO2_ENV_FILE.is_file():
        try:
            load_dotenv(BO2_ENV_FILE, override=False)
        except Exception as e:
            logger.warning(f"Could not load .env.bo2: {e}")


# Automatically load on module initialization
load_vto_env_bo2()

# --------------------------------------------------------------------------
# Configuration & Constants
# --------------------------------------------------------------------------

LEFFA_SPACE_ID = "franciszzj/Leffa"
LEFFA_ENDPOINT = "/leffa_predict_vt"

# Standard target dimensions for Leffa / VITON-HD / DressCode
TARGET_WIDTH = 768
TARGET_HEIGHT = 1024
TARGET_SIZE = (TARGET_WIDTH, TARGET_HEIGHT)

# Safety thresholds
MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_PIXELS = 25_000_000            # Decompression bomb guard
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

# Default Leffa Inference Hyperparameters (must strictly be int/float)
LEFFA_STEP = 30                 # int
LEFFA_SCALE = 2.5               # float
LEFFA_SEED = 42                 # int
LEFFA_REF_ACCELERATION = False  # bool
LEFFA_REPAINT = False           # bool

# Garment category normalization mappings
UPPER_BODY_CATEGORIES = {
    "upper_body", "top", "tops", "t-shirt", "tshirt", "t_shirt",
    "shirt", "blouse", "sweater", "hoodie", "sweatshirt",
    "jacket", "coat", "cardigan", "blazer", "vest", "tank",
    "polo", "crop top", "pullover"
}

LOWER_BODY_CATEGORIES = {
    "lower_body", "bottom", "bottoms", "pants", "trousers",
    "jeans", "shorts", "skirt", "leggings", "joggers",
    "chinos", "culottes", "sweatpants", "cargo pants"
}

# --------------------------------------------------------------------------
# Custom Exceptions
# --------------------------------------------------------------------------

class VTOError(Exception):
    """Base exception for all Virtual Try-On operations."""
    def __init__(self, message: str, status_code: int = 500, details: Optional[Dict[str, Any]] = None):
        sanitized = sanitize_message(message)
        super().__init__(sanitized)
        self.message = sanitized
        self.status_code = status_code
        self.details = details or {}


class VTOValidationError(VTOError):
    """Client input validation error (400 or 422)."""
    def __init__(self, message: str, status_code: int = 400, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, status_code=status_code, details=details)


class VTOPayloadTooLargeError(VTOError):
    """Uploaded image exceeds size threshold (413)."""
    def __init__(self, message: str = "Image file exceeds maximum allowed size of 10 MB."):
        super().__init__(message, status_code=413)


class VTOAuthenticationError(VTOError):
    """Hugging Face authentication missing or invalid (503)."""
    def __init__(self, message: str = "Hugging Face authentication token (HF_TOKEN) is not configured."):
        super().__init__(message, status_code=503)


class VTOQuotaExceededError(VTOError):
    """ZeroGPU quota exhausted upstream (503)."""
    def __init__(self, message: str = "Hugging Face ZeroGPU quota exceeded. Please try again later."):
        super().__init__(message, status_code=503)


class VTOUpstreamError(VTOError):
    """Upstream Space failure or connection error (502)."""
    def __init__(self, message: str = "Upstream Virtual Try-On Space encountered an error.", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, status_code=502, details=details)


# --------------------------------------------------------------------------
# Security & Secret Sanitization
# --------------------------------------------------------------------------

def get_hf_token() -> Optional[str]:
    """Safely fetch Hugging Face token from process environment."""
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
    if not token:
        try:
            import huggingface_hub
            token = huggingface_hub.get_token()
        except Exception:
            token = None
    return token.strip() if token else None


def is_production_environment() -> bool:
    """Check if the backend is running in production."""
    env = os.environ.get("ENVIRONMENT", "").strip().lower()
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    return env == "production" or app_env == "production"


def is_mock_mode_enabled() -> bool:
    """
    Check if Mock Inference Mode is enabled.
    In development / testing, mock mode is active by default for safety.
    In production, mock mode is inactive unless explicitly configured via DRESSME_VTO_MOCK_MODE.
    """
    val = os.environ.get("DRESSME_VTO_MOCK_MODE", "").strip().lower()
    if val in ("true", "1", "yes", "on"):
        return True
    if val in ("false", "0", "no", "off"):
        return False
    # Safe default: enabled in development/test, disabled in production
    return not is_production_environment()


def sanitize_message(text: str, token: Optional[str] = None) -> str:
    """Remove any instance of secret tokens from log or error messages."""
    if not text:
        return ""
    sanitized = str(text)
    active_token = token or get_hf_token()
    if active_token:
        sanitized = sanitized.replace(active_token, "[REDACTED_TOKEN]")
    # Redact common Hugging Face token formats (hf_... with alphanumeric and underscores)
    sanitized = re.sub(r"hf_[A-Za-z0-9_]{8,}", "[REDACTED_HF_TOKEN]", sanitized)
    return sanitized


# --------------------------------------------------------------------------
# SSRF-Safe Garment Image Downloader
# --------------------------------------------------------------------------

def is_private_ip(ip_str: str) -> bool:
    """Check if an IP address belongs to private/loopback/link-local ranges."""
    try:
        ip = ipaddress.ip_address(ip_str)
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
        )
    except ValueError:
        return False


def validate_url_for_ssrf(url: str, allow_local_testing: bool = False) -> None:
    """Validate that the URL does not target internal services or private IPs."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise VTOValidationError(f"Invalid URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted.")

    hostname = parsed.hostname
    if not hostname:
        raise VTOValidationError("Garment image URL is missing a valid hostname.")

    # Allow local test server if specifically permitted during test execution
    if allow_local_testing and hostname in ("testserver", "localhost", "127.0.0.1"):
        return

    # Check for direct private IP in hostname
    if is_private_ip(hostname):
        raise VTOValidationError("Access to private/local network address is forbidden.")

    # Resolve hostname to check for DNS rebinding / private IP targets
    try:
        resolved_ips = socket.getaddrinfo(hostname, None)
        for entry in resolved_ips:
            ip_str = entry[4][0]
            if is_private_ip(ip_str):
                raise VTOValidationError("Target URL resolves to a forbidden private network address.")
    except socket.gaierror:
        # If hostname cannot be resolved in normal run, reject
        if not allow_local_testing:
            raise VTOValidationError(f"Could not resolve host '{hostname}'.")


# --------------------------------------------------------------------------
# Image Validation & Padding Helpers
# --------------------------------------------------------------------------

def validate_and_pad_image(
    image_bytes: bytes,
    source_name: str = "Image",
    target_size: Tuple[int, int] = TARGET_SIZE,
    bg_color: Tuple[int, int, int] = (255, 255, 255)
) -> Image.Image:
    """
    Validates uploaded or downloaded image bytes and prepares it for Leffa:
    - Enforces 10 MB payload limit
    - Validates image magic bytes & supported format (JPEG, PNG, WebP)
    - Enforces decompression bomb guard
    - Converts to RGB
    - Centers on a white canvas padded to target_size (768x1024) preserving aspect ratio
    """
    if not image_bytes:
        raise VTOValidationError(f"{source_name} file is empty.", status_code=422)

    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise VTOPayloadTooLargeError(
            f"{source_name} exceeds maximum allowed size of 10 MB (received {len(image_bytes) // 1024} KB)."
        )

    try:
        bio = io.BytesIO(image_bytes)
        img = Image.open(bio)
        img_format = img.format
        if not img_format or img_format.upper() not in ALLOWED_IMAGE_FORMATS:
            raise VTOValidationError(
                f"Unsupported image format '{img_format}'. Only JPEG, PNG, and WebP are allowed.",
                status_code=422
            )
        img.load()
    except Image.DecompressionBombError:
        raise VTOValidationError(
            f"{source_name} exceeds maximum safe pixel dimensions (decompression bomb protection).",
            status_code=422
        )
    except VTOValidationError:
        raise
    except Exception as e:
        raise VTOValidationError(
            f"Corrupted or invalid image data for {source_name}: {type(e).__name__}: {str(e)}",
            status_code=422
        )

    # Convert to RGB
    if img.mode != "RGB":
        img = img.convert("RGB")

    target_w, target_h = target_size
    src_w, src_h = img.size

    # Calculate proportional scale
    scale = min(target_w / src_w, target_h / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))

    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Pad onto target canvas
    canvas = Image.new("RGB", target_size, bg_color)
    paste_x = (target_w - new_w) // 2
    paste_y = (target_h - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y))

    return canvas


async def load_garment_image(
    garment: Dict[str, Any],
    allow_local_testing: bool = False
) -> Image.Image:
    """
    Loads garment image either from a remote URL (with SSRF protection)
    or from a local file path (if staging/testing).
    """
    image_url = garment.get("image_url")
    local_path = garment.get("path") or garment.get("local_path")

    if not image_url and not local_path:
        raise VTOValidationError("Garment is missing required 'image_url' or 'path'.", status_code=400)

    # Case 1: Local file path
    if local_path:
        path = Path(local_path)
        if not path.is_file():
            raise VTOValidationError(f"Garment image file not found at path: {local_path}", status_code=400)
        image_bytes = path.read_bytes()
        return validate_and_pad_image(image_bytes, source_name=f"Garment #{garment.get('garment_id', 'unknown')}")

    # Case 2: Remote URL
    validate_url_for_ssrf(image_url, allow_local_testing=allow_local_testing)

    import httpx
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as http_client:
            resp = await http_client.get(image_url)
            if resp.status_code != 200:
                raise VTOValidationError(
                    f"Failed to download garment image from URL (HTTP {resp.status_code}).",
                    status_code=400
                )
            image_bytes = resp.content
    except VTOValidationError:
        raise
    except httpx.RequestError as e:
        raise VTOValidationError(
            f"Network error downloading garment image: {type(e).__name__}: {str(e)}",
            status_code=400
        )

    return validate_and_pad_image(image_bytes, source_name=f"Garment #{garment.get('garment_id', 'unknown')}")


# --------------------------------------------------------------------------
# Category & Mode Normalization
# --------------------------------------------------------------------------

def normalize_garment_category(category_raw: str) -> str:
    """Maps a user-supplied category name to Leffa 'upper_body' or 'lower_body'."""
    cat = (category_raw or "").strip().lower()
    if cat in UPPER_BODY_CATEGORIES:
        return "upper_body"
    if cat in LOWER_BODY_CATEGORIES:
        return "lower_body"
    raise VTOValidationError(
        f"Unsupported garment category '{category_raw}'. Leffa VTO currently supports upper-body and lower-body garments.",
        status_code=400
    )


def validate_mode_and_garments(
    mode: str,
    garments: List[Dict[str, Any]]
) -> Tuple[str, List[Dict[str, Any]]]:
    """
    Validates that garments match the requested try-on mode.
    Returns normalized mode and structured garments list.
    """
    normalized_mode = (mode or "").strip().lower()
    if normalized_mode not in ("upper_body", "lower_body", "full_outfit"):
        raise VTOValidationError(
            f"Invalid mode '{mode}'. Supported modes are: upper_body, lower_body, full_outfit.",
            status_code=400
        )

    if not isinstance(garments, list) or len(garments) == 0:
        raise VTOValidationError("Garments must be a non-empty list of garment items.", status_code=400)

    # Normalize categories for each garment
    for idx, g in enumerate(garments):
        if not isinstance(g, dict):
            raise VTOValidationError(f"Garment item at index {idx} must be a dictionary/object.", status_code=400)
        cat = g.get("category")
        if not cat:
            raise VTOValidationError(f"Garment at index {idx} is missing 'category'.", status_code=400)
        g["normalized_category"] = normalize_garment_category(cat)

    if normalized_mode == "upper_body":
        if len(garments) != 1:
            raise VTOValidationError("Mode 'upper_body' requires exactly 1 garment.", status_code=400)
        if garments[0]["normalized_category"] != "upper_body":
            raise VTOValidationError(
                f"Garment category '{garments[0].get('category')}' is not an upper-body item.",
                status_code=400
            )

    elif normalized_mode == "lower_body":
        if len(garments) != 1:
            raise VTOValidationError("Mode 'lower_body' requires exactly 1 garment.", status_code=400)
        if garments[0]["normalized_category"] != "lower_body":
            raise VTOValidationError(
                f"Garment category '{garments[0].get('category')}' is not a lower-body item.",
                status_code=400
            )

    elif normalized_mode == "full_outfit":
        if len(garments) != 2:
            raise VTOValidationError(
                f"Mode 'full_outfit' requires exactly 2 garments (1 top, 1 bottom), but received {len(garments)}.",
                status_code=400
            )
        categories = {g["normalized_category"] for g in garments}
        if categories != {"upper_body", "lower_body"}:
            raise VTOValidationError(
                "Mode 'full_outfit' requires exactly one upper-body garment and one lower-body garment.",
                status_code=400
            )

    return normalized_mode, garments


# --------------------------------------------------------------------------
# Mock Inference Generator (Quota-Safe)
# --------------------------------------------------------------------------

def image_to_base64_data_url(img: Image.Image, format: str = "PNG") -> str:
    """Converts a PIL Image to a Base64 data URL string."""
    buf = io.BytesIO()
    img.save(buf, format=format)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/{format.lower()};base64,{encoded}"


def create_mock_vto_image(
    person_img: Image.Image,
    garment_img: Image.Image,
    mode: str,
    stage_label: str = "Mock VTO"
) -> Image.Image:
    """
    Creates a synthetic preview image combining person and garment cues
    with a clear mock watermark for non-billable test environments.
    """
    from PIL import ImageDraw

    # Base on person image
    result = person_img.copy()
    draw = ImageDraw.Draw(result)

    # Blend a subtle garment thumbnail in bottom-right corner
    thumb_w, thumb_h = 160, 213
    thumb = garment_img.copy().resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
    result.paste(thumb, (TARGET_WIDTH - thumb_w - 20, TARGET_HEIGHT - thumb_h - 20))

    # Draw mock badge overlay
    badge_rect = [20, 20, 420, 80]
    draw.rectangle(badge_rect, fill=(20, 24, 33))
    draw.text(
        (35, 30),
        f"DressMe VTO (MOCK MODE)\nMode: {mode} | Stage: {stage_label}",
        fill=(0, 230, 153)
    )
    return result


# --------------------------------------------------------------------------
# Remote Leffa Inference (ZeroGPU)
# --------------------------------------------------------------------------

def _run_leffa_single_stage_sync(
    person_image_path: Path,
    garment_image_path: Path,
    vt_model_type: str,
    vt_garment_type: str,
    token: str
) -> Tuple[Path, Optional[Path], Optional[Path]]:
    """
    Synchronous Gradio client call to franciszzj/Leffa.
    Must be executed via asyncio.to_thread to keep FastAPI event loop non-blocking.
    """
    from gradio_client import Client, handle_file

    try:
        client = Client(LEFFA_SPACE_ID, token=token)
    except Exception as e:
        sanitized = sanitize_message(str(e), token)
        logger.error(f"Failed to connect to Hugging Face Space {LEFFA_SPACE_ID}: {sanitized}")
        raise VTOUpstreamError(f"Failed to connect to Leffa Space: {sanitized}")

    try:
        result = client.predict(
            src_image_path=handle_file(str(person_image_path)),
            ref_image_path=handle_file(str(garment_image_path)),
            ref_acceleration=bool(LEFFA_REF_ACCELERATION),
            step=int(LEFFA_STEP),
            scale=float(LEFFA_SCALE),
            seed=int(LEFFA_SEED),
            vt_model_type=str(vt_model_type),
            vt_garment_type=str(vt_garment_type),
            vt_repaint=bool(LEFFA_REPAINT),
            api_name=LEFFA_ENDPOINT,
        )
    except Exception as e:
        err_msg = str(e)
        sanitized = sanitize_message(err_msg, token)

        # Detect ZeroGPU quota exhaustion patterns
        if "quota" in err_msg.lower() or "duration" in err_msg.lower() or "429" in err_msg or "GPU duration" in err_msg:
            logger.warning(f"Leffa ZeroGPU quota exhausted: {sanitized}")
            raise VTOQuotaExceededError(f"Hugging Face ZeroGPU quota exhausted: {sanitized}")

        logger.error(f"Leffa inference failed upstream: {sanitized}")
        raise VTOUpstreamError(f"Leffa inference failed upstream: {sanitized}")

    # Leffa returns tuple of (generated_image_path, mask_path, densepose_path)
    if not result or len(result) == 0 or not result[0]:
        raise VTOUpstreamError("Leffa returned an empty result payload.")

    gen_path = Path(result[0])
    mask_path = Path(result[1]) if len(result) > 1 and result[1] else None
    dense_path = Path(result[2]) if len(result) > 2 and result[2] else None

    if not gen_path.exists():
        raise VTOUpstreamError("Leffa generated image path does not exist on disk.")

    return gen_path, mask_path, dense_path


# --------------------------------------------------------------------------
# Main Try-On Orchestrator
# --------------------------------------------------------------------------

class VTOService:
    """Service layer managing Virtual Try-On inference workflows."""

    def __init__(self):
        self.space_id = LEFFA_SPACE_ID
        self.endpoint = LEFFA_ENDPOINT

    def get_health_status(self) -> Dict[str, Any]:
        """
        Returns VTO service readiness, mock status, and token availability.
        Zero ZeroGPU quota consumed. Never leaks secret credentials.
        """
        token = get_hf_token()
        mock_mode = is_mock_mode_enabled()

        return {
            "status": "ready",
            "service": "leffa_vto_bo2",
            "space_id": self.space_id,
            "mock_mode": mock_mode,
            "hf_token_configured": bool(token),
            "supported_modes": ["upper_body", "lower_body", "full_outfit"],
            "target_resolution": f"{TARGET_WIDTH}x{TARGET_HEIGHT}",
        }

    async def process_tryon(
        self,
        photo_bytes: bytes,
        mode: str,
        garments: List[Dict[str, Any]],
        mock_mode_override: Optional[bool] = None,
        allow_local_testing: bool = False
    ) -> Dict[str, Any]:
        """
        Executes end-to-end Virtual Try-On:
        1. Validates inputs & parameters
        2. Normalizes & pads person photo and garment image(s)
        3. Executes single or sequential try-on (Mock or Leffa ZeroGPU)
        4. Handles partial success if Stage 2 fails in full-outfit mode
        5. Cleans up all temporary assets automatically
        """
        t_start = time.monotonic()

        # Step 1: Validate mode & garments structure
        norm_mode, validated_garments = validate_mode_and_garments(mode, garments)

        # Step 2: Determine mock vs real mode (in production, client override is ignored)
        if is_production_environment():
            is_mock = is_mock_mode_enabled()
        else:
            is_mock = is_mock_mode_enabled() if mock_mode_override is None else bool(mock_mode_override)

        # Step 3: Check authentication if running real inference
        token = None
        if not is_mock:
            token = get_hf_token()
            if not token:
                raise VTOAuthenticationError(
                    "Hugging Face token (HF_TOKEN) is not configured in environment. "
                    "Cannot execute remote ZeroGPU inference in real mode. Set DRESSME_VTO_MOCK_MODE=true for testing."
                )

        # Step 4: Validate person image
        person_pil = validate_and_pad_image(photo_bytes, source_name="User photo")

        # Step 5: Isolated temporary workspace for image files
        with tempfile.TemporaryDirectory(prefix="dressme_vto_") as tmpdir_str:
            tmp_dir = Path(tmpdir_str)
            person_path = tmp_dir / "person_input.png"
            person_pil.save(person_path, format="PNG")

            # Load and pad garment images
            loaded_garments = []
            for idx, g in enumerate(validated_garments):
                g_pil = await load_garment_image(g, allow_local_testing=allow_local_testing)
                g_path = tmp_dir / f"garment_{idx}_{g['normalized_category']}.png"
                g_pil.save(g_path, format="PNG")
                loaded_garments.append({
                    "meta": g,
                    "pil": g_pil,
                    "path": g_path,
                    "category": g["normalized_category"]
                })

            stages_meta = []

            # -------------------------------------------------------------
            # Execution Branch: MOCK MODE
            # -------------------------------------------------------------
            if is_mock:
                await asyncio.sleep(0.05)  # Simulate non-blocking async handoff
                if norm_mode == "upper_body":
                    g_info = loaded_garments[0]
                    mock_res = create_mock_vto_image(person_pil, g_info["pil"], norm_mode, "Upper Body")
                    duration = round(time.monotonic() - t_start, 2)
                    stages_meta.append({
                        "stage": 1,
                        "garment_id": g_info["meta"].get("garment_id"),
                        "model_type": "viton_hd",
                        "garment_type": "upper_body",
                        "duration_seconds": duration,
                    })
                    return {
                        "status": "SUCCESS",
                        "mode": norm_mode,
                        "is_mock": True,
                        "result_image": image_to_base64_data_url(mock_res),
                        "duration_seconds": duration,
                        "stages": stages_meta,
                        "partial_result": None,
                    }

                elif norm_mode == "lower_body":
                    g_info = loaded_garments[0]
                    mock_res = create_mock_vto_image(person_pil, g_info["pil"], norm_mode, "Lower Body")
                    duration = round(time.monotonic() - t_start, 2)
                    stages_meta.append({
                        "stage": 1,
                        "garment_id": g_info["meta"].get("garment_id"),
                        "model_type": "dress_code",
                        "garment_type": "lower_body",
                        "duration_seconds": duration,
                    })
                    return {
                        "status": "SUCCESS",
                        "mode": norm_mode,
                        "is_mock": True,
                        "result_image": image_to_base64_data_url(mock_res),
                        "duration_seconds": duration,
                        "stages": stages_meta,
                        "partial_result": None,
                    }

                else:  # full_outfit mock
                    top_g = next(g for g in loaded_garments if g["category"] == "upper_body")
                    bot_g = next(g for g in loaded_garments if g["category"] == "lower_body")

                    # Stage 1 Mock
                    stage1_mock = create_mock_vto_image(person_pil, top_g["pil"], "full_outfit", "Stage 1 Top")
                    stages_meta.append({
                        "stage": 1,
                        "garment_id": top_g["meta"].get("garment_id"),
                        "model_type": "viton_hd",
                        "garment_type": "upper_body",
                        "duration_seconds": 0.05,
                    })

                    # Stage 2 Mock
                    final_mock = create_mock_vto_image(stage1_mock, bot_g["pil"], "full_outfit", "Stage 2 Bottom")
                    stages_meta.append({
                        "stage": 2,
                        "garment_id": bot_g["meta"].get("garment_id"),
                        "model_type": "dress_code",
                        "garment_type": "lower_body",
                        "duration_seconds": 0.05,
                    })

                    total_duration = round(time.monotonic() - t_start, 2)
                    return {
                        "status": "SUCCESS",
                        "mode": norm_mode,
                        "is_mock": True,
                        "result_image": image_to_base64_data_url(final_mock),
                        "duration_seconds": total_duration,
                        "stages": stages_meta,
                        "partial_result": None,
                    }

            # -------------------------------------------------------------
            # Execution Branch: REAL LEFFA ZERO-GPU INFERENCE
            # -------------------------------------------------------------
            if norm_mode == "upper_body":
                g_info = loaded_garments[0]
                t_st = time.monotonic()
                gen_path, _, _ = await asyncio.to_thread(
                    _run_leffa_single_stage_sync,
                    person_path,
                    g_info["path"],
                    "viton_hd",
                    "upper_body",
                    token
                )
                dur = round(time.monotonic() - t_st, 2)
                stages_meta.append({
                    "stage": 1,
                    "garment_id": g_info["meta"].get("garment_id"),
                    "model_type": "viton_hd",
                    "garment_type": "upper_body",
                    "duration_seconds": dur,
                })
                result_pil = Image.open(gen_path)
                return {
                    "status": "SUCCESS",
                    "mode": norm_mode,
                    "is_mock": False,
                    "result_image": image_to_base64_data_url(result_pil),
                    "duration_seconds": round(time.monotonic() - t_start, 2),
                    "stages": stages_meta,
                    "partial_result": None,
                }

            elif norm_mode == "lower_body":
                g_info = loaded_garments[0]
                t_st = time.monotonic()
                gen_path, _, _ = await asyncio.to_thread(
                    _run_leffa_single_stage_sync,
                    person_path,
                    g_info["path"],
                    "dress_code",
                    "lower_body",
                    token
                )
                dur = round(time.monotonic() - t_st, 2)
                stages_meta.append({
                    "stage": 1,
                    "garment_id": g_info["meta"].get("garment_id"),
                    "model_type": "dress_code",
                    "garment_type": "lower_body",
                    "duration_seconds": dur,
                })
                result_pil = Image.open(gen_path)
                return {
                    "status": "SUCCESS",
                    "mode": norm_mode,
                    "is_mock": False,
                    "result_image": image_to_base64_data_url(result_pil),
                    "duration_seconds": round(time.monotonic() - t_start, 2),
                    "stages": stages_meta,
                    "partial_result": None,
                }

            else:  # Sequential full_outfit
                top_g = next(g for g in loaded_garments if g["category"] == "upper_body")
                bot_g = next(g for g in loaded_garments if g["category"] == "lower_body")

                # Stage 1: Upper-body try-on
                t_st1 = time.monotonic()
                stage1_gen_path, _, _ = await asyncio.to_thread(
                    _run_leffa_single_stage_sync,
                    person_path,
                    top_g["path"],
                    "viton_hd",
                    "upper_body",
                    token
                )
                dur1 = round(time.monotonic() - t_st1, 2)
                stages_meta.append({
                    "stage": 1,
                    "garment_id": top_g["meta"].get("garment_id"),
                    "model_type": "viton_hd",
                    "garment_type": "upper_body",
                    "duration_seconds": dur1,
                })

                stage1_pil = Image.open(stage1_gen_path)
                stage1_base64 = image_to_base64_data_url(stage1_pil)

                # Stage 2: Lower-body try-on using Stage 1 result
                t_st2 = time.monotonic()
                try:
                    stage2_gen_path, _, _ = await asyncio.to_thread(
                        _run_leffa_single_stage_sync,
                        stage1_gen_path,
                        bot_g["path"],
                        "dress_code",
                        "lower_body",
                        token
                    )
                    dur2 = round(time.monotonic() - t_st2, 2)
                    stages_meta.append({
                        "stage": 2,
                        "garment_id": bot_g["meta"].get("garment_id"),
                        "model_type": "dress_code",
                        "garment_type": "lower_body",
                        "duration_seconds": dur2,
                    })
                    final_pil = Image.open(stage2_gen_path)
                    return {
                        "status": "SUCCESS",
                        "mode": norm_mode,
                        "is_mock": False,
                        "result_image": image_to_base64_data_url(final_pil),
                        "duration_seconds": round(time.monotonic() - t_start, 2),
                        "stages": stages_meta,
                        "partial_result": None,
                    }
                except (VTOError, Exception) as stage2_err:
                    # Partial success preservation
                    dur2 = round(time.monotonic() - t_st2, 2)
                    err_msg = sanitize_message(str(stage2_err), token)
                    logger.warning(f"Stage 2 (lower body) failed during full outfit try-on: {err_msg}")
                    stages_meta.append({
                        "stage": 2,
                        "garment_id": bot_g["meta"].get("garment_id"),
                        "model_type": "dress_code",
                        "garment_type": "lower_body",
                        "duration_seconds": dur2,
                        "error": err_msg,
                    })
                    return {
                        "status": "PARTIAL_SUCCESS",
                        "mode": norm_mode,
                        "is_mock": False,
                        "result_image": stage1_base64,  # Fallback to stage 1 top result
                        "duration_seconds": round(time.monotonic() - t_start, 2),
                        "stages": stages_meta,
                        "partial_result": {
                            "stage": 1,
                            "label": "upper_body_completed",
                            "image": stage1_base64,
                        },
                        "error": f"Stage 2 (lower-body) failed: {err_msg}. Upper-body try-on preserved.",
                    }


# Global singleton instance
vto_service_bo2 = VTOService()
