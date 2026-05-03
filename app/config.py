from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── OpenAI ────────────────────────────────────────────────────────────
    openai_api_key: str = Field(..., description="OpenAI API key")

    # gpt-4o: supports temperature=0 → deterministic/audit-safe
    openai_model: str = "gpt-4o"
    # gpt-4o-mini: throughput model for bulk SAS migrations
    openai_model_bulk: str = "gpt-4o-mini"
    # o4-mini: reasoning model for complex/ambiguous jobs (no temperature param)
    openai_model_complex: str = "o4-mini"

    max_tokens: int = 4096
    max_reasoning_tokens: int = 16000
    temperature: float = 0.0
    max_retries: int = 2

    # ── Security ──────────────────────────────────────────────────────────
    api_keys: str = Field(default="", description="Comma-separated API keys")

    # ── App ───────────────────────────────────────────────────────────────
    debug: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    # ── Audit ─────────────────────────────────────────────────────────────
    audit_db_url: str = "sqlite+aiosqlite:///./audit.db"

    # ── Validation ────────────────────────────────────────────────────────
    max_validation_retries: int = 3

    @property
    def api_keys_set(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
