"""Independent BO5 service for the existing visual discovery implementation."""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.api.discovery import IMAGE_DIR, router

app = FastAPI(title="DressMe BO5 API")
app.include_router(router, prefix="/api/discovery", tags=["Visual discovery"])
app.mount("/api/discovery/images", StaticFiles(directory=IMAGE_DIR), name="discovery-images")


@app.get("/health")
def health():
    return {"status": "healthy"}
