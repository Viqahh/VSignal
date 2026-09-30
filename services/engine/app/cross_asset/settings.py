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

from typing import Literal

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

    #: Alpha Vantage REST base. Public host only.
    alpha_vantage_base_url: str = "https://www.alphavantage.co"
    #: Alpha Vantage API key, read from the **existing**
    #: ``ALPHA_VANTAGE_API_KEY`` variable. This package reads that
    #: credential independently; it does not touch, import or modify the
    #: accepted A9 NEWS settings or semantics, which keep their own
    #: configuration surface.
    alpha_vantage_api_key: SecretStr | None = None

    #: Financial Modeling Prep REST base. Public host only.
    fmp_base_url: str = "https://financialmodelingprep.com"
    #: Financial Modeling Prep API key, package-local.
    fmp_api_key: SecretStr | None = None

    #: Massive REST base. Public host only.
    massive_base_url: str = "https://api.massive.com"
    #: Massive API key, package-local. The free account is sufficient for
    #: controlled candidate verification; absence means zero requests.
    massive_api_key: SecretStr | None = None

    #: cTrader Open API environment. **Demo only** for this integration:
    #: the operator authorized exactly one FP Markets demo account, and the
    #: adapter refuses any account the API reports as live. The two
    #: environments are fully separated hosts, so this also selects the host.
    ctrader_environment: Literal["demo"] = "demo"
    #: cTrader Open API application credentials ("VSignal Market Data").
    #: Both are required before any other message: the Open API rejects
    #: every request until ``ProtoOAApplicationAuthReq`` succeeds, so an
    #: access token alone cannot reach market data.
    ctrader_client_id: SecretStr | None = None
    ctrader_client_secret: SecretStr | None = None
    #: Trader access token, scoped to the accounts the operator authorized.
    ctrader_access_token: SecretStr | None = None
    #: Optional refresh token. Access tokens expire; without this, a stale
    #: token fails closed rather than silently serving nothing.
    ctrader_refresh_token: SecretStr | None = None

    @property
    def ctrader_host(self) -> str:
        """Public WebSocket host for the JSON protocol (port 5036).

        Only the demo host can be produced: ``ctrader_environment`` is a
        one-value ``Literal``, so a config typo cannot point this at the
        live proxy. Widening it is a deliberate, reviewable edit.
        """
        assert self.ctrader_environment == "demo"
        return "wss://demo.ctraderapi.com:5036"

    @staticmethod
    def _present(secret: SecretStr | None) -> bool:
        """Whitespace-only counts as missing -- a mis-set variable is not
        a credential, and treating it as present would report a provider
        as configured and then fail at the vendor with an opaque error."""
        return secret is not None and bool(secret.get_secret_value().strip())

    def has_alpha_vantage_credential(self) -> bool:
        return self._present(self.alpha_vantage_api_key)

    def has_fmp_credential(self) -> bool:
        return self._present(self.fmp_api_key)

    def has_massive_credential(self) -> bool:
        return self._present(self.massive_api_key)

    def has_ctrader_credentials(self) -> bool:
        """All three mandatory pieces, or nothing.

        Partial configuration is the dangerous state: an access token with
        no application credentials looks configured but cannot pass
        application auth, so the catalog would advertise a provider that
        can never serve a bar.
        """
        return all(
            self._present(secret)
            for secret in (
                self.ctrader_client_id,
                self.ctrader_client_secret,
                self.ctrader_access_token,
            )
        )

    def has_twelve_data_credential(self) -> bool:
        """Presence only. The value itself never leaves this module.

        A whitespace-only value counts as **missing**: `TWELVE_DATA_API_KEY=" "`
        in a `.env` is a mis-set variable, not a credential, and treating it as
        present would report a provider as configured and then fail at the
        vendor with an opaque auth error.
        """
        return self._present(self.twelve_data_api_key)


cross_asset_settings = CrossAssetSettings()
