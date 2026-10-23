"""Application configuration via environment variables."""
from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    environment: str = "development"
    secret_key: str = "change-me"
    api_key: Optional[str] = None
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./vulnfixer.db"

    # ── GitHub ────────────────────────────────────────────────────────────────
    github_token: Optional[str] = None
    github_app_id: Optional[str] = None
    github_private_key_path: Optional[str] = None

    # ── LLM ──────────────────────────────────────────────────────────────────
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None

    # ── OSV ──────────────────────────────────────────────────────────────────
    osv_api_base_url: str = "https://api.osv.dev/v1"

    # ── Sandbox ───────────────────────────────────────────────────────────────
    sandbox_timeout_seconds: int = 120
    max_repair_attempts: int = 3
    max_concurrent_scans: int = 3

    # ── Derived paths ─────────────────────────────────────────────────────────
    workspace_base_dir: str = "./workspaces"
    checkpoint_dir: str = "./checkpoints"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
