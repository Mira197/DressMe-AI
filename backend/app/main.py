from pathlib import Path
from dotenv import load_dotenv

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

# Load BO2 environment variables from .env.bo2 if present.
# override=False guarantees that explicit process environment variables take precedence.
_BO2_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env.bo2"
if _BO2_ENV_PATH.is_file():
    load_dotenv(_BO2_ENV_PATH, override=False)

from backend.app.api.bo2.router import router as bo2_router
from backend.app.api.bo2.vto_router_bo2 import router as vto_router
from backend.app.api.bo2.favorites_router_bo2 import router as favorites_router
from backend.app.database.database import engine


app = FastAPI(
    title="DressMe API",
    version="1.0.0"
)

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(bo2_router)
app.include_router(vto_router)
app.include_router(favorites_router)


@app.get("/")
def root():
    return {"message": "DressMe API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/db-health")
async def db_health():
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT 1"))

        return {
            "database": "connected",
            "result": result.scalar()
        }