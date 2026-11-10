from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    DATABASE_URL: str = 'postgresql+asyncpg://dressme:dressme@127.0.0.1:15432/dressme'
    QDRANT_URL: str = 'http://127.0.0.1:6333'
    QDRANT_API_KEY: str = ''
    OLLAMA_URL: str = 'http://127.0.0.1:11434'
    OLLAMA_MODEL: str = 'qwen2.5:3b'
    N8N_WEBHOOK_URL: str = 'http://127.0.0.1:5678/webhook/dressme-planner'
    INTERNAL_API_TOKEN: str = ''
    PLANNER_EXECUTOR: str = 'n8n'
    AI_ENABLED: bool = True
    PLANNER_COMPACT_PROMPTS: bool = True
    OLLAMA_TIMEOUT_SECONDS: float = 180
    JOB_TIMEOUT_SECONDS: int = 1500
    BO3_HAIRCLIP_API_URL: str = ""


settings = Settings()
