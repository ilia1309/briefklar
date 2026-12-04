"""App configuration. The only place that reads environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "BriefKlar"

# Output languages: code -> display name. Adding a language = adding one line.
SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "de-simple": "Einfaches Deutsch",
    "ka": "ქართული",
    "ru": "Русский",
    "uk": "Українська",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ollama_host: str = "http://localhost:11434"
    model_name: str = "qwen2.5vl:7b"
    fast_model_name: str = "qwen2.5vl:3b"
    max_upload_mb: int = 10
    max_pages: int = 5
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
