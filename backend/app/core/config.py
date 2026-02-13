"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field


class Settings(BaseModel):
    """Typed runtime settings for the backend application."""

    app_name: str = Field(default="Quant Research Agent")
    app_env: Literal["local", "development", "staging", "production"] = "local"
    database_url: str = Field(default="sqlite+pysqlite:///./quant_research_agent.db")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/0")
    celery_result_backend: str = Field(default="redis://localhost:6379/0")
    celery_task_default_queue: str = Field(default="quant_jobs")
    celery_task_always_eager: bool = Field(default=False)
    celery_task_eager_propagates: bool = Field(default=True)
    optuna_storage_url: str | None = Field(default=None)
    optuna_sampler_seed: int | None = Field(default=42)
    jobs_api_key: str | None = Field(default=None)
    bcb_sgs_base_url: str = Field(default="https://api.bcb.gov.br/dados/serie/bcdata.sgs")
    bcb_sgs_cdi_series_id: int = Field(default=12)
    cors_allow_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    @property
    def resolved_optuna_storage_url(self) -> str:
        """Return an Optuna-compatible storage URL derived from configured database settings."""
        if self.optuna_storage_url:
            return self.optuna_storage_url

        if self.database_url.startswith("sqlite+pysqlite:///"):
            return self.database_url.replace("sqlite+pysqlite:///", "sqlite:///")
        return self.database_url

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from environment variables with local-friendly defaults."""
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        cors_allow_origins_raw = os.getenv(
            "CORS_ALLOW_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        )
        cors_allow_origins = [origin.strip() for origin in cors_allow_origins_raw.split(",") if origin.strip()]
        return cls(
            app_name=os.getenv("APP_NAME", "Quant Research Agent"),
            app_env=os.getenv("APP_ENV", "local"),
            database_url=os.getenv(
                "DATABASE_URL",
                "sqlite+pysqlite:///./quant_research_agent.db",
            ),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            redis_url=redis_url,
            celery_broker_url=os.getenv("CELERY_BROKER_URL", redis_url),
            celery_result_backend=os.getenv("CELERY_RESULT_BACKEND", redis_url),
            celery_task_default_queue=os.getenv("CELERY_TASK_DEFAULT_QUEUE", "quant_jobs"),
            celery_task_always_eager=os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true",
            celery_task_eager_propagates=os.getenv("CELERY_TASK_EAGER_PROPAGATES", "true").lower() == "true",
            optuna_storage_url=os.getenv("OPTUNA_STORAGE_URL"),
            optuna_sampler_seed=(
                int(os.getenv("OPTUNA_SAMPLER_SEED"))
                if os.getenv("OPTUNA_SAMPLER_SEED") is not None
                else 42
            ),
            jobs_api_key=os.getenv("JOBS_API_KEY"),
            bcb_sgs_base_url=os.getenv("BCB_SGS_BASE_URL", "https://api.bcb.gov.br/dados/serie/bcdata.sgs"),
            bcb_sgs_cdi_series_id=int(os.getenv("BCB_SGS_CDI_SERIES_ID", "12")),
            cors_allow_origins=cors_allow_origins,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance for dependency injection."""
    return Settings.from_env()
