from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from fastapi.staticfiles import StaticFiles
from backend.app.api.discovery import router, IMAGE_DIR


app = FastAPI(
    title="DressMe API",
    version="1.0.0"
)
app.include_router(router, prefix="/api/discovery", tags=["Visual discovery"])
app.mount("/api/discovery/images", StaticFiles(directory=IMAGE_DIR), name="discovery-images")


@app.get("/")
def root():
    return {"message": "DressMe API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/db-health")
async def db_health():
    try:
        from backend.app.database.database import engine
    except Exception:
        raise HTTPException(503, "PostgreSQL is not configured.")
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT 1"))

        return {
            "database": "connected",
            "result": result.scalar()
        }
