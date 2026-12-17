"""Application configuration loaded from environment variables via python-dotenv."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class AppConfig:
    """Central configuration for SupportMind AI."""

    groq_api_key: str
    groq_model: str
    hindsight_base_url: str
    hindsight_api_key: str | None
    sqlite_db_path: Path

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key != "your_groq_api_key_here")

    @property
    def has_hindsight_url(self) -> bool:
        return bool(self.hindsight_base_url)


def load_config() -> AppConfig:
    """Load fresh configuration from environment variables."""
    load_dotenv(BASE_DIR / ".env", override=True)
    raw_db_path = os.getenv("SQLITE_DB_PATH", "data/supportmind.db").strip()
    db_path = Path(raw_db_path)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    api_key = os.getenv("HINDSIGHT_API_KEY", "").strip() or None
    return AppConfig(
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile",
        hindsight_base_url=os.getenv("HINDSIGHT_BASE_URL", "http://localhost:8888").strip().rstrip("/"),
        hindsight_api_key=api_key,
        sqlite_db_path=db_path,
    )
