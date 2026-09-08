"""Application configuration.

`database_url` is read here so later phases have a single, validated entry point
and a clear failure mode when a database is actually required (the engine does
not connect to PostgreSQL yet).

`binance_base_url` is the base for Binance Spot public market-data REST calls
(Phase 2). It is public data and needs no API key; it is configurable so tests
can point at a mock server.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_NAME = "vsignal-engine"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Server-side only. Unset is valid because nothing uses the database yet;
    # operations that need it must call `require_database_url()`.
    database_url: str | None = None

    # Binance Spot public market-data REST base. No API key is used.
    binance_base_url: str = "https://api.binance.com"

    def require_database_url(self) -> str:
        """Return the configured DATABASE_URL or fail loudly.

        Later phases that touch persistence call this so a missing database
        configuration produces one explicit error instead of an obscure
        connection failure deeper in the stack.
        """
        if not self.database_url:
            raise RuntimeError(
                "DATABASE_URL is not configured. Copy .env.example to .env and "
                "set a PostgreSQL connection string."
            )
        return self.database_url


settings = Settings()
