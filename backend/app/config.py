import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

APP_VERSION = "1.0.0"

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["development", "production"] = "development"
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://ml-based-bgmi-project.vercel.app",
        "https://cheat-check-bgmi.vercel.app",
    ]
    cors_origin_regex: str = "^https://cheat-check-bgmi-(?:git-)?[a-zA-Z0-9_-]+\\.vercel\\.app$"
    max_upload_mb: int = Field(default=8, ge=1)
    ocr_engine: Literal["easyocr", "tesseract"] = "tesseract" if os.getenv("VERCEL") else "easyocr"
    ocr_langs: str = "en"
    ocr_gpu: bool = False
    ocr_max_side: int = Field(default=1600, ge=256)
    ocr_concurrency: int = Field(default=1, ge=1)
    easyocr_model_dir: str = ""
    warmup_ocr: bool = True
    rate_limit_per_minute: int = Field(default=20, ge=0)
    model_path: str = "app/ml/artifacts/model.joblib"
    cheat_threshold: int = Field(default=70, ge=0, le=100)
    suspicious_threshold: int = Field(default=45, ge=0, le=100)
    damage_field_mode: Literal["average", "total"] = "average"
    min_matches_for_confidence: int = Field(default=20, ge=0)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            parts = [part.strip() for part in value.split(",")]
            return [part for part in parts if part]
        return value

    @model_validator(mode="after")
    def validate_thresholds(self) -> Self:
        if self.cheat_threshold <= self.suspicious_threshold:
            raise ValueError("cheat_threshold must be greater than suspicious_threshold")
        return self

    @property
    def resolved_model_path(self) -> Path:
        candidate = Path(self.model_path)
        if candidate.is_absolute():
            return candidate
        return BACKEND_DIR / candidate


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
