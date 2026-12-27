"""All settings come from environment variables / .env (see .env.example)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./placementpilot.db"
    chroma_path: str = "./chroma_data"
    upload_dir: str = "./uploads"

    # LLM: ollama (default, local) | groq (optional free key) | granite (stub, disabled)
    llm_provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"

    # Optional free keys - app works without all of them
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "in"
    muse_api_key: str = ""
    jooble_api_key: str = ""
    github_token: str = ""
    telegram_bot_token: str = ""
    smtp_user: str = ""
    smtp_app_password: str = ""

    scheduler_enabled: bool = True
    alert_interval_minutes: int = 360
    index_on_start: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
