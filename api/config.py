"""Backend environment configuration for PrepWise."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and api/.env."""

    model_config = SettingsConfigDict(
        env_file=str(API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PrepWise API"
    app_env: str = "development"
    database_path: str = str(API_DIR / "prepwise.db")
    storage_dir: str = str(API_DIR / "storage_data")
    cors_origins: str = "http://localhost:3000"

    # Provider selections
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""

    llm_cache: str = "fallback"  # off | fallback | prefer (see providers/llm_cache.py)

    stt_provider: str = "mock"
    tts_provider: str = "browser"
    code_runner_provider: str = "local"
    judge0_api_url: str = "https://judge0-ce.p.rapidapi.com"
    judge0_api_key: str = ""

    demo_user_email: str = "alex.chen@prepwise.dev"
    demo_user_name: str = "Alex Chen"

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
