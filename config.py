"""Central settings for StudyMate AI.

Everything configurable lives here. Values come from environment variables
(or a local ".env" file), so secrets such as your OpenAI API key are never
written inside the source code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Read the ".env" file (if it exists) into environment variables.
# override=False means real environment variables always win over the file.
load_dotenv(BASE_DIR / ".env", override=False)

SAMPLE_SYLLABUS_PATH = BASE_DIR / "data" / "sample_syllabus.json"
SAMPLE_PDF_PATH = BASE_DIR / "sample_data" / "programming_in_c_notes.pdf"


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable, falling back to a default."""
    raw = os.getenv(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    """Read a float environment variable, falling back to a default."""
    raw = os.getenv(name, "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """All settings used by the app. Frozen = cannot be changed by accident."""

    openai_api_key: str
    chat_model: str
    embedding_model: str
    storage_dir: Path
    chunk_size: int
    chunk_overlap: int
    retrieval_k: int
    max_distance: float
    max_upload_mb: int
    min_chars_per_page: int
    request_timeout: int

    @property
    def has_api_key(self) -> bool:
        """True when a real-looking key is present (not the .env.example text)."""
        key = self.openai_api_key.strip()
        return bool(key) and not key.lower().startswith("your")

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "studymate.db"

    @property
    def chroma_dir(self) -> Path:
        return self.storage_dir / "chroma"


def load_settings() -> Settings:
    """Build a Settings object from the current environment."""
    storage = os.getenv("STUDYMATE_STORAGE_DIR", "").strip()
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        chat_model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        embedding_model=(
            os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small").strip()
            or "text-embedding-3-small"
        ),
        storage_dir=Path(storage) if storage else BASE_DIR / "storage",
        chunk_size=_env_int("STUDYMATE_CHUNK_SIZE", 1000),
        chunk_overlap=_env_int("STUDYMATE_CHUNK_OVERLAP", 150),
        retrieval_k=_env_int("STUDYMATE_RETRIEVAL_K", 5),
        max_distance=_env_float("STUDYMATE_MAX_DISTANCE", 1.0),
        max_upload_mb=_env_int("STUDYMATE_MAX_UPLOAD_MB", 30),
        min_chars_per_page=_env_int("STUDYMATE_MIN_CHARS_PER_PAGE", 40),
        request_timeout=_env_int("STUDYMATE_REQUEST_TIMEOUT", 60),
    )
