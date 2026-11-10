"""Isolated BO2 service; existing BO6 backend and collections remain unchanged."""
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI

root = Path(__file__).resolve().parents[2]
load_dotenv(root / '.env.bo2', override=False)
load_dotenv(root / '.env', override=False)

from backend.app.api.bo2.router import router as stylist_router
from backend.app.api.bo2.favorites_router_bo2 import router as favorites_router
from backend.app.api.bo2.vto_router_bo2 import router as vto_router

app = FastAPI(title='DressMe BO2 API')
app.include_router(stylist_router)
app.include_router(favorites_router)
app.include_router(vto_router)
