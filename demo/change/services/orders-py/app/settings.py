"""Settings of the orders service, read from ORDERS_* environment variables.

The defaults are for local development with docker compose. Staging and
production set every address through the environment.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every value can be overridden with an ORDERS_ environment variable."""

    model_config = SettingsConfigDict(env_prefix="ORDERS_", env_file=".env")

    database_url: str = "postgresql+psycopg://orders:orders@localhost:5432/orders"
    payments_base_url: str = "http://localhost:8081"
    catalog_base_url: str = "http://localhost:8082"
    http_timeout_seconds: float = Field(default=5.0, gt=0)

    log_level: str = "INFO"
    default_currency: str = "EUR"
    max_lines_per_order: int = Field(default=50, ge=1)
    supported_currencies: tuple[str, ...] = ("EUR", "GBP", "SEK", "PLN")

    refund_window_days: int = Field(default=30, ge=1)
    max_percent_off: int = Field(default=50, ge=1, le=100)


@lru_cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
