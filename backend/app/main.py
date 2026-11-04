from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from backend.app.api.bo2.router import router as bo2_router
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