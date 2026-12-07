"""Environment settings for the pinned v1 classifier and history service."""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from ml.prompts import CLIP_MODEL, CLIP_PRETRAINED

ROOT = Path(__file__).resolve().parents[2]
MIB = 1024 * 1024
UPLOAD_OVERHEAD = 64 * 1024


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: SecretStr | None = None
    clip_model: str = CLIP_MODEL
    clip_pretrained: str = CLIP_PRETRAINED
    prompt_version: str = "v1"
    max_upload_mb: int = Field(default=10, ge=1, le=10)
    model_path: Path | None = None
    fixmyblock_root: Path | None = None
    allow_model_download: bool = False
    eval_receipt: Path = ROOT / "docs/measurements/train-report-2026-12-05.json"
    text_eval_receipt: Path = ROOT / "docs/measurements/eval-text-2026-12-05.json"
    pilot_log_path: Path | None = None
    allowed_origins: Annotated[tuple[str, ...], NoDecode] = ("http://localhost:5173",)
    clip_threads: int = Field(default=2, ge=1, le=16)
    official_311_form_url: str = "https://iframe.publicstuff.com/#?client_id=242"

    @field_validator("official_311_form_url")
    @classmethod
    def require_https_form_url(cls, value: str) -> str:
        url = urlsplit(value.strip())
        if url.scheme != "https" or not url.hostname:
            raise ValueError("OFFICIAL_311_FORM_URL must be an HTTPS URL with a valid hostname.")
        return value.strip()

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, value):
        if isinstance(value, str):
            return tuple(origin.strip() for origin in value.split(",") if origin.strip())
        return value

    @field_validator("allowed_origins")
    @classmethod
    def require_explicit_origins(cls, origins):
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username
                or url.password
                or url.path
                or url.query
                or url.fragment
                or "*" in origin
            ):
                raise ValueError("Use explicit HTTP origins without a path, such as localhost.")
            # Accessing the port also validates its syntax and range.
            _ = url.port
        return origins

    @property
    def upload_limit(self) -> int:
        return self.max_upload_mb * MIB

    @property
    def checkpoint(self) -> Path | None:
        if self.model_path is not None:
            return self.model_path
        if self.fixmyblock_root is None:
            return None
        return (
            self.fixmyblock_root / "models/vit-b-32-laion2b-s34b-b79k/open_clip_model.safetensors"
        )
