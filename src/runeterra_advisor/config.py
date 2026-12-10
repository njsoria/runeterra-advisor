"""Application configuration backed by environment variables and .env files."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def default_cache_dir() -> Path:
    """Return the per-user cache directory for Data Dragon card metadata."""
    base = os.environ.get("XDG_CACHE_HOME")
    if base:
        return Path(base) / "runeterra-advisor"
    return Path.home() / ".cache" / "runeterra-advisor"


def default_capture_mode() -> str:
    """Prefer macOS window vision mode on macOS, Riot Local API on Windows."""
    env_mode = os.environ.get("DEFAULT_CAPTURE_MODE")
    if env_mode in {"vision", "local_api", "mock"}:
        return env_mode
    return "vision" if platform.system() == "Darwin" else "local_api"


@dataclass
class AppConfig:
    """Runtime settings for Runeterra Advisor."""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    lor_api_base_url: str = "http://127.0.0.1:21337"
    capture_mode: str = field(default_factory=default_capture_mode)
    preferred_window_name: str = "iPhone Mirroring"
    ddragon_locale: str = "en_us"
    cache_dir: Path = field(default_factory=default_cache_dir)
    poll_interval_ms: int = 1200
    vision_watch_interval_ms: int = 2500
    vision_change_threshold: float = 0.035
    overlay_opacity: float = 0.92
    always_on_top: bool = True

    @classmethod
    def load(cls, env_path: Path | None = None) -> AppConfig:
        """Load configuration from .env (if present) and process environment."""
        load_dotenv(dotenv_path=env_path, override=False)
        return cls(
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            lor_api_base_url=os.environ.get(
                "LOR_API_BASE_URL", "http://127.0.0.1:21337"
            ).rstrip("/"),
            capture_mode=default_capture_mode(),
            preferred_window_name=os.environ.get(
                "PREFERRED_WINDOW_NAME", "iPhone Mirroring"
            ).strip(),
            ddragon_locale=os.environ.get("DDRAGON_LOCALE", "en_us").strip(),
            cache_dir=default_cache_dir(),
        )
