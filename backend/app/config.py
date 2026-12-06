from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

_DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-before-any-deployment-000"
_DEV_WEBHOOK_SECRET = "dev-only-insecure-webhook-secret-change-before-deployment-000"
_SECRET_PREFIX = "dev-only-insecure"


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["development", "test", "production"] = "development"

    database_url: str = "postgresql+psycopg://triage:triage@localhost:5432/triagedesk"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: float = 30.0
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: SecretStr = SecretStr(_DEV_JWT_SECRET)
    jwt_expire_minutes: int = 60
    webhook_secret: SecretStr = SecretStr(_DEV_WEBHOOK_SECRET)

    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    rate_limit_per_minute: int = 120
    max_request_bytes: int = Field(default=1_048_576, gt=0)

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_threads: int = 2
    classifier_path: str = "ml/models/classifier-v1.joblib"
    classifier_min_confidence: float = 0.39
    dedupe_threshold: float = 0.81
    dedupe_window_days: int = 30

    sla_p1_minutes: int = 60
    sla_p2_minutes: int = 240
    sla_p3_minutes: int = 1440
    sla_p4_minutes: int = 4320

    sweeper_pending_after_seconds: int = 120
    # A healthy task cannot exceed the 120 s hard limit, so a two-minute-old
    # processing row is definitely abandoned. Recovers much faster than 5 min.
    sweeper_processing_after_seconds: int = 120
    max_task_retries: int = 5

    llm_provider: Literal["none", "ollama", "gemini"] = "none"
    ollama_url: str = ""
    ollama_model: str = "llama3.2"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.0-flash"
    llm_timeout_seconds: float = 60.0
    llm_failures_before_open: int = 3
    llm_cooldown_seconds: int = 300

    log_level: str = "INFO"

    @field_validator("jwt_secret", "webhook_secret")
    @classmethod
    def _secrets_must_be_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters")
        return value

    @field_validator("log_level")
    @classmethod
    def _log_level_must_be_known(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalised = value.upper()
        if normalised not in allowed:
            raise ValueError(f"must be one of {sorted(allowed)}")
        return normalised

    @model_validator(mode="after")
    def _reject_development_secrets_in_production(self) -> "Settings":
        if self.environment == "production":
            if self.jwt_secret.get_secret_value().startswith(_SECRET_PREFIX):
                raise ValueError("JWT_SECRET still holds the development placeholder")
            if self.webhook_secret.get_secret_value().startswith(_SECRET_PREFIX):
                raise ValueError("WEBHOOK_SECRET still holds the development placeholder")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def classifier_path_resolved(self) -> Path:
        """Resolve the artifact relative to the repo checkout or the container workdir.

        Host commands run from `backend/`, while the image installs `app` into the
        virtualenv and copies `ml/` to `/app/ml`, so a relative path has to be
        tried against the working directory too.
        """
        path = Path(self.classifier_path)
        if path.is_absolute():
            return path
        backend_relative = BACKEND_DIR / path
        if backend_relative.exists():
            return backend_relative
        working_relative = Path.cwd() / path
        return working_relative if working_relative.exists() else backend_relative

    def sla_minutes(self, priority: str) -> int:
        return {
            "p1": self.sla_p1_minutes,
            "p2": self.sla_p2_minutes,
            "p3": self.sla_p3_minutes,
            "p4": self.sla_p4_minutes,
        }[priority]


@lru_cache
def get_settings() -> Settings:
    return Settings()
