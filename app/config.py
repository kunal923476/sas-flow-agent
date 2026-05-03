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

    # ── Anthropic ─────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(..., description="Anthropic API key")

    # claude-opus-4-6: supports temperature=0 → deterministic/audit-safe
    anthropic_model: str = "claude-opus-4-6"
    # claude-sonnet-4-6: throughput model for bulk SAS migrations
    anthropic_model_bulk: str = "claude-sonnet-4-6"
    # claude-opus-4-7: extended thinking model for complex/ambiguous jobs
    # NOTE: does NOT accept temperature — uses thinking={type:adaptive} instead
    anthropic_model_complex: str = "claude-opus-4-7"

    max_tokens: int = 4096
    # claude-opus-4-7 shares its token budget between thinking and output.
    # 16 000 is the safe minimum to leave enough room for the diagram text.
    max_thinking_tokens: int = 16000
    temperature: float = 0.0          # deterministic — required for audit reproducibility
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
