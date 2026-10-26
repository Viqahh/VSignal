"""A11D package-local forward-tracking settings.

Owns exactly one fact: whether the forward decision population is recorded
at the accepted analysis boundaries. **`app.config` is deliberately not
modified** -- it is frozen legacy production code pinned by the research
guards, and a package-owned settings object is the accepted pattern here
(`NewsSettings`, `NewsSettings`'s cross-asset sibling).

Default **off**, and deliberately **not** inferred from `DATABASE_URL`.
Treating a configured connection string as consent would start durable
writes in every environment that happens to have one -- including a test
run or a developer machine whose `.env` points at production. Enabling
forward tracking is an explicit, server-owned act.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["ForwardTrackingSettings"]


class ForwardTrackingSettings(BaseSettings):
    #: **No `env_file`.** This flag enables durable production writes, so it
    #: must not be readable from a shared local `.env` -- the file that
    #: already carries `DATABASE_URL` on developer machines, sometimes
    #: pointing at production. Reading it there would let an unrelated test
    #: run or a stray script activate real tracking writes. The process or
    #: deployment environment is the only source.
    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=None,
        extra="ignore",
    )

    #: `VSIGNAL_FORWARD_TRACKING_ENABLED`. No policy, threshold, provider or
    #: interval is environment-configurable -- only the switch.
    vsignal_forward_tracking_enabled: bool = False

    @property
    def enabled(self) -> bool:
        return self.vsignal_forward_tracking_enabled
