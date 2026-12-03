from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "voice-agent"
    app_version: str = "0.1.0"
    env: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "voice_agent"

    stt_api_key: str = ""
    llm_api_key: str = ""
    tts_api_key: str = ""

    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    tts_provider: Literal["auto", "openai", "deepgram"] = "auto"

    def missing_voice_keys(self) -> list[str]:
        """Return names of missing or placeholder API keys required for live voice turns."""
        required = {
            "STT_API_KEY": self.stt_api_key,
            "LLM_API_KEY": self.llm_api_key,
            "TTS_API_KEY": self.tts_api_key,
        }
        return [
            name
            for name, val in required.items()
            if not val or val.startswith("your_") or val.startswith("replace_with_")
        ]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
