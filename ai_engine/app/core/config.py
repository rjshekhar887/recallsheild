from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ai_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    ocr_provider: str = "tesseract"
    processing_limit: int = 20
    regulatory_source_config: str = "data/regulatory"
    cache_directory: str = ".cache"
    mock_mode: bool = True
    internal_token: str = ""
    max_document_bytes: int = Field(default=5_242_880, gt=0)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()
