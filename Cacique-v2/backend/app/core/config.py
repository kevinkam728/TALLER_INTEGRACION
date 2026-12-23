from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://cacique:cacique@localhost:5432/cacique_v2",
        validation_alias="DATABASE_URL",
    )
    database_url_sync: str = Field(
        default="postgresql+psycopg2://cacique:cacique@localhost:5432/cacique_v2",
        validation_alias="DATABASE_URL_SYNC",
    )

    # Timezone
    timezone: str = Field(
        default="America/Argentina/Buenos_Aires",
        validation_alias="TIMEZONE",
    )

    # CORS
    cors_origins: str = Field(
        default="http://localhost:3000",
        validation_alias="CORS_ORIGINS",
    )

    # Background workers
    enable_background_workers: bool = Field(
        default=True,
        validation_alias="ENABLE_BACKGROUND_WORKERS",
    )

    # ESPN
    espn_timeout_seconds: int = Field(
        default=10,
        validation_alias="ESPN_TIMEOUT_SECONDS",
    )
    enrichment_cache_ttl_live: int = Field(
        default=60,
        validation_alias="ENRICHMENT_CACHE_TTL_LIVE",
    )
    enrichment_incomplete_retry_cooldown_seconds: int = Field(
        default=600,
        validation_alias="ENRICHMENT_INCOMPLETE_RETRY_COOLDOWN_SECONDS",
    )
    enrichment_incomplete_max_attempts: int = Field(
        default=3,
        validation_alias="ENRICHMENT_INCOMPLETE_MAX_ATTEMPTS",
    )
    pending_enrichment_enabled: bool = Field(
        default=True,
        validation_alias="PENDING_ENRICHMENT_ENABLED",
    )
    pending_enrichment_interval_seconds: int = Field(
        default=180,
        validation_alias="PENDING_ENRICHMENT_INTERVAL_SECONDS",
    )
    pending_enrichment_batch_size: int = Field(
        default=12,
        validation_alias="PENDING_ENRICHMENT_BATCH_SIZE",
    )
    pending_enrichment_concurrency: int = Field(
        default=2,
        validation_alias="PENDING_ENRICHMENT_CONCURRENCY",
    )
    pending_enrichment_finalizado_days: int = Field(
        default=30,
        validation_alias="PENDING_ENRICHMENT_FINALIZADO_DAYS",
    )
    pending_enrichment_programado_window_hours: float = Field(
        default=3.0,
        validation_alias="PENDING_ENRICHMENT_PROGRAMADO_WINDOW_HOURS",
    )

    # Security / JWT
    secret_key: str = Field(
        default="change-me-in-production-use-secrets-token-urlsafe-32",
        validation_alias="SECRET_KEY",
    )
    jwt_algorithm: str = Field(
        default="HS256",
        validation_alias="JWT_ALGORITHM",
    )
    jwt_expire_minutes: int = Field(
        default=60 * 24 * 7,  # 7 days
        validation_alias="JWT_EXPIRE_MINUTES",
    )

    # Telegram
    telegram_bot_token: str = Field(
        default="",
        validation_alias="TELEGRAM_BOT_TOKEN",
    )
    telegram_bot_username: str = Field(
        default="",
        validation_alias="TELEGRAM_BOT_USERNAME",
    )
    telegram_alerts_enabled: bool = Field(
        default=True,
        validation_alias="TELEGRAM_ALERTS_ENABLED",
    )
    frontend_url: str = Field(
        default="",
        validation_alias="FRONTEND_URL",
    )

    # Backups
    pg_dump_path: str | None = Field(
        default=None,
        validation_alias="PG_DUMP_PATH",
    )
    backup_docker_container: str = Field(
        default="cacique-db",
        validation_alias="BACKUP_DOCKER_CONTAINER",
    )
    backup_docker_timeout_seconds: int = Field(
        default=120,
        validation_alias="BACKUP_DOCKER_TIMEOUT_SECONDS",
    )

    # LLM
    llm_api_key: str | None = Field(
        default=None,
        validation_alias="LLM_API_KEY",
    )
    llm_model: str = Field(
        default="gpt-3.5-turbo",
        validation_alias="LLM_MODEL",
    )
    llm_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias="LLM_BASE_URL",
    )
    llm_timeout_seconds: int = Field(
        default=30,
        validation_alias="LLM_TIMEOUT_SECONDS",
    )


settings = Settings()


def get_timezone():
    """Get zoneinfo ZoneInfo for the configured timezone."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(settings.timezone)
    except Exception:
        import pytz

        return pytz.timezone(settings.timezone)
