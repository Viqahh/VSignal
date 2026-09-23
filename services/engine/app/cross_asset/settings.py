"""Package-local cross-asset provider settings.

Deliberately its own ``BaseSettings`` rather than new fields on the
accepted ``app.config.Settings``: adding cross-asset provider credentials
to the legacy application config would broaden an accepted surface for a
sibling boundary's benefit.

Credentials are read from the environment (and ``.env``) by Pydantic in
the normal way. Nothing here ever prints, logs, serializes or returns a
key: the only thing this module exposes publicly is whether a credential
is *present*, which is what the catalog's data status needs.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class CrossAssetSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    #: Twelve Data REST base. Public host only -- never a credential.
    twelve_data_base_url: str = "https://api.twelvedata.com"
    #: Twelve Data API key. Unset is a valid state: the affected
    #: instruments then report ``PROVIDER_NOT_AVAILABLE`` and every fetch
    #: fails closed. ``SecretStr`` so an accidental repr/log cannot leak it.
    twelve_data_api_key: SecretStr | None = None

    def has_twelve_data_credential(self) -> bool:
        """Presence only. The value itself never leaves this module.

        A whitespace-only value counts as **missing**: `TWELVE_DATA_API_KEY=" "`
        in a `.env` is a mis-set variable, not a credential, and treating it as
        present would report a provider as configured and then fail at the
        vendor with an opaque auth error.
        """
        secret = self.twelve_data_api_key
        return secret is not None and bool(secret.get_secret_value().strip())


cross_asset_settings = CrossAssetSettings()
