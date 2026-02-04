"""Application configuration."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Application
    app_env: str = "development"
    log_level: str = "INFO"
    secret_key: str = "change-me-in-production"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/trading_rails"
    database_sync_url: str = "postgresql://postgres:postgres@localhost:5432/trading_rails"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Interactive Brokers
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 7497
    ibkr_client_id: int = 1
    ibkr_paper_trading: bool = True

    # Claude API
    anthropic_api_key: str = ""

    # Polygon.io
    polygon_api_key: str = ""

    # Risk Management Defaults
    default_max_position_size: float = 10000.0
    default_daily_loss_limit: float = 1000.0
    default_max_drawdown_pct: float = 10.0
    default_max_portfolio_concentration_pct: float = 20.0


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
