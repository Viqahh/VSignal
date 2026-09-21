"""A9C package-local NEWS provider settings.

Owns only the two Alpha Vantage connection facts (`ALPHA_VANTAGE_API_KEY`/
`ALPHA_VANTAGE_BASE_URL`). No NEWS threshold, lookback, ticker mapping,
strategy policy, risk policy, or `AUTO` policy is environment-configurable
-- those remain frozen in `news.py`/`strategies.py`/`router.py`. Does not
modify `app.config`; this is a package-owned settings object, not a
project-wide one.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["NewsSettings"]

#: Frozen default per the accepted A9A design. Not itself environment-
#: configurable beyond an override of the base URL for tests.
_DEFAULT_ALPHA_VANTAGE_BASE_URL = "https://www.alphavantage.co/query"


class NewsSettings(BaseSettings):
    """A missing API key is a valid startup state -- it means the NEWS
    provider is unavailable, never an application startup failure. A
    blank/whitespace-only key normalizes to `None` so a misconfigured
    empty environment variable behaves identically to an absent one."""

    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    alpha_vantage_api_key: str | None = None
    alpha_vantage_base_url: str = _DEFAULT_ALPHA_VANTAGE_BASE_URL

    def model_post_init(self, __context: object) -> None:
        if self.alpha_vantage_api_key is not None and not self.alpha_vantage_api_key.strip():
            object.__setattr__(self, "alpha_vantage_api_key", None)
