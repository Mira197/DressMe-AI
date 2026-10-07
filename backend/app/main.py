from fastapi import FastAPI
from sqlalchemy import text

from backend.app.database.database import engine


app = FastAPI(
    title="DressMe API",
    version="1.0.0"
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