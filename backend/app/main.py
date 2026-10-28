from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from backend.app.database.database import engine
from backend.app.api.color_analysis import analyze_color


app = FastAPI(
    title="DressMe API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8443",
        "http://127.0.0.1:8443",
        "http://192.168.12.100:8443",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_api_route(
    "/color-analysis/analyze",
    analyze_color,
    methods=["POST"],
    tags=["BO3"],
)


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