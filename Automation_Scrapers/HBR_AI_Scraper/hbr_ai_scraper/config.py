from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _env(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    if val is None:
        return default
    val = val.strip()
    return val if val != "" else default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class AppConfig:
    ai_provider: str
    gemini_api_key: str | None
    gemini_model: str
    openai_api_key: str | None
    openai_model: str
    hbr_cookie: str | None

    base_url: str
    request_delay_seconds: int
    http_timeout_seconds: int

    output_dir: str
    data_dir: str
    log_file: str

    @staticmethod
    def load(env_file: str | None = None) -> "AppConfig":
        load_dotenv(dotenv_path=env_file, override=False)

        ai_provider = (_env("AI_PROVIDER", "gemini") or "gemini").lower()

        return AppConfig(
            ai_provider=ai_provider,
            gemini_api_key=_env("GEMINI_API_KEY"),
            gemini_model=_env("GEMINI_MODEL", "gemini-2.0-flash") or "gemini-2.0-flash",
            openai_api_key=_env("OPENAI_API_KEY"),
            openai_model=_env("OPENAI_MODEL", "gpt-4.1-mini") or "gpt-4.1-mini",
            hbr_cookie=_env("HBR_COOKIE"),
            base_url=_env("BASE_URL", "https://hbrturkiye.com") or "https://hbrturkiye.com",
            request_delay_seconds=_env_int("REQUEST_DELAY_SECONDS", 2),
            http_timeout_seconds=_env_int("HTTP_TIMEOUT_SECONDS", 30),
            output_dir=_env("OUTPUT_DIR", "output") or "output",
            data_dir=_env("DATA_DIR", "data") or "data",
            log_file=_env("LOG_FILE", "scraping_log.txt") or "scraping_log.txt",
        )

