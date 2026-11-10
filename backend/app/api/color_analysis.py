"""BO3 color analysis API route."""

from io import BytesIO
import re

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from backend.app.services.color_resolver import resolve_colors


router = APIRouter(tags=["BO3"])
_HEX_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


@router.post("/color-analysis/analyze")
async def analyze_color(
    image: UploadFile = File(...),
    style_preference: str | None = Form(default=None),
):
    """Analyze an uploaded image and return its personalized BO3 palette."""
    from ai.agents.color_agent.agent import PersonalColorAnalysisAgent
    try:
        contents = await image.read()
        uploaded_image = Image.open(BytesIO(contents)).convert("RGB")
        result = await run_in_threadpool(
            PersonalColorAnalysisAgent().analyze_image,
            uploaded_image, style_preference=style_preference, image_bytes=contents,
        )
        palette = result.get("palette", {})
        colors = palette.get("recommended_colors", [])
        if colors and isinstance(colors[0], dict):
            resolved_colors = []
            unresolved_names = []
            for color in colors:
                name = str(color.get("name", "")).strip()
                hex_value = str(color.get("hex", "")).strip()
                if (
                    name
                    and color.get("resolved") is not False
                    and _HEX_PATTERN.fullmatch(hex_value)
                ):
                    resolved_colors.append(
                        {"name": name, "hex": hex_value.upper(), "resolved": True}
                    )
                else:
                    unresolved_names.append(name)
            if unresolved_names:
                resolved_colors.extend(await resolve_colors(unresolved_names))
        else:
            resolved_colors = await resolve_colors(colors)
        palette["recommended_colors"] = resolved_colors
        palette["resolved_colors"] = resolved_colors
        result["palette"] = palette
        return result
    except (UnidentifiedImageError, OSError) as error:
        raise HTTPException(status_code=400, detail="Invalid image upload") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
