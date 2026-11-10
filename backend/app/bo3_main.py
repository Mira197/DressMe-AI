"""Independent BO3 service; its vision dependencies conflict with BO6 OR-Tools."""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from backend.app.api.color_analysis import router

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
logging.getLogger("uvicorn.error").info(
    "[BO3][HairCLIP] configured: %s", bool(os.getenv("BO3_HAIRCLIP_API_URL", "").strip())
)
app = FastAPI(title="DressMe BO3 API")
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "healthy"}
