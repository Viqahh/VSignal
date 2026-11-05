"""Follow-up to the P0 cross-asset single-clock patch: the A11D forward
acquisition path.

The P0 patch threaded the request instant from `CrossAssetAnalysisService`
into the adapters the live gateway builds. `CrossAssetForwardAcquisition.
acquire()` is the protocol's *other* production consumer: it already owns an
explicit `reference_time`, stamps it into every `provider_as_of`, and
re-filters on `expected_close_time(...) <= reference_time` -- but it did not
state that instant to the gateway, so bar closedness was still decided by
the adapter's own wall clock.

A11D was never *unsafe* here: the window's upper bound and the close-time
filter each independently reject a bar that closed after `reference_time`.
What was wrong is narrower and is what these tests pin -- closedness
depended on wall-clock skew rather than on the stated instant, so the rows
an adapter returned were not reproducible from the stated instant alone.

No provider request is saved. The gateway call is issued either way and
its `limit` is derived from the window, never from the clock; only which
rows come back changes. Nor does any of this address Twelve Data's
documented post-close publication lag, which is correct vendor behaviour
and is untouched here.

Every transport is an `httpx.MockTransport`. No live request, no credential,
no database, no quota.
"""

from __future__ import annotations

import importlib.util
import inspect
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import LiveCrossAssetMarketDataGateway
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider
from app.forward_tracking.policy import expected_close_time
from app.forward_tracking.runtime.acquisition import CrossAssetForwardAcquisition
from app.forward_tracking.runtime.capture import cross_asset_capture

from . import _artifacts as art
from . import _fakes as fk

M5 = timedelta(minutes=5)
BAR_OPEN = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
_FIXTURE_BASE_URL = "https://fixture.invalid"


def _cross_signal(timeframe: str = "M5"):
    analysis = art.cross_asset_analysis(
        timeframe=timeframe, latest_observation=BAR_OPEN.isoformat()
    )
    signal = cross_asset_capture(analysis, sealed_at=BAR_OPEN).signal
    assert signal is not None
    return signal


# =====================================================================
# 1. the instant reaches the gateway
# =====================================================================


def test_acquisition_states_its_reference_instant_to_the_gateway() -> None:
    """`acquire()` must hand the gateway the same instant it validates
    against, not leave the adapter to read a wall clock."""
    signal = _cross_signal()
    key = signal.first_admissible_market_key
    reference_time = key + 2 * M5
    gateway = fk.FakeCrossAssetGateway([fk.cross_candle(key)])

    CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=key, reference_time=reference_time
    )

    assert len(gateway.calls) == 1
    assert gateway.calls[0]["reference_time"] == reference_time


def test_a_capped_gateway_is_given_the_instant_too() -> None:
    """The count-capped shape (Twelve Data's `outputsize`, cTrader's fixed
    trendbar count) is the same protocol and gets the same instant."""
    signal = _cross_signal()
    key = signal.first_admissible_market_key
    reference_time = key + 3 * M5
    gateway = fk.CappedCrossAssetGateway(
        [fk.cross_candle(key), fk.cross_candle(key + M5)], cap=1
    )

    CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=key, reference_time=reference_time
    )

    assert [call["reference_time"] for call in gateway.calls] == [reference_time]


# =====================================================================
# 2. a candle boundary occurring during the fetch
# =====================================================================


def _fixture_settings() -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        twelve_data_base_url=_FIXTURE_BASE_URL,
        twelve_data_api_key=SecretStr("offline-test-only"),
        fmp_api_key=None,
        massive_api_key=None,
    )


def _vendor_rows(first_open: datetime, count: int) -> dict:
    values = [
        {
            "datetime": (first_open + M5 * index).strftime("%Y-%m-%d %H:%M:%S"),
            "open": "100",
            "high": "101",
            "low": "99",
            "close": "100",
        }
        for index in range(count)
    ]
    return {"meta": {"symbol": "EUR/USD", "interval": "5min"}, "values": values}


@pytest.fixture
def live_gateway_on_fixture_transport(monkeypatch):
    """The real gateway and the real Twelve Data adapter, with only the
    socket replaced. Returns the request log."""
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        return httpx.Response(200, json=_vendor_rows(BAR_OPEN, 4))

    def provider_factory(**kwargs):
        return TwelveDataCrossAssetProvider(
            _fixture_settings(),
            client=httpx.Client(
                base_url=_FIXTURE_BASE_URL, transport=httpx.MockTransport(handler)
            ),
            **kwargs,
        )

    monkeypatch.setattr(service_module, "TwelveDataCrossAssetProvider", provider_factory)
    return requests


def test_the_adapter_drops_the_boundary_bar_once_it_is_given_the_instant(
    live_gateway_on_fixture_transport,
) -> None:
    """The vendor publishes four bars. At `reference_time` the fourth has
    not closed, so a gateway told the instant must not return it; the same
    gateway left on a later default clock still does.

    This is the behavioural difference the follow-up makes, isolated from
    A11D's own filters."""
    from app.api.cross_asset_analysis_service import resolve_runtime_capability

    capability = resolve_runtime_capability(instrument="EURUSD", timeframe="M5")
    # Bars open at 00:00, 00:05, 00:10, 00:15. The 00:15 bar closes 00:20.
    reference_time = BAR_OPEN + 3 * M5 + timedelta(seconds=30)

    stated = LiveCrossAssetMarketDataGateway().fetch(
        capability, instrument="EURUSD", limit=4, reference_time=reference_time
    )
    assert [row.open_time for row in stated] == [BAR_OPEN + M5 * i for i in range(3)]

    # Backward compatibility: a direct caller stating no instant keeps the
    # real-clock default, which here is well past every fixture bar.
    unstated = LiveCrossAssetMarketDataGateway().fetch(
        capability, instrument="EURUSD", limit=4
    )
    assert len(unstated) == 4

    assert live_gateway_on_fixture_transport == ["/time_series", "/time_series"]


def test_a11d_evidence_semantics_survive_the_boundary_end_to_end(
    live_gateway_on_fixture_transport,
) -> None:
    """Through `acquire()`: the unfinished bar is not evidence, every bar
    that is evidence carries the stated instant as `provider_as_of`, and
    no coverage is certified from a count-only adapter."""
    signal = _cross_signal()
    key = signal.first_admissible_market_key
    assert key == BAR_OPEN + M5  # the causal cut, unchanged by this follow-up
    reference_time = BAR_OPEN + 3 * M5 + timedelta(seconds=30)

    outcome = CrossAssetForwardAcquisition(LiveCrossAssetMarketDataGateway()).acquire(
        signal, next_market_key=key, reference_time=reference_time
    )

    assert outcome.failure is None
    assert outcome.provider == "TWELVE_DATA"
    assert outcome.data_semantics == "OHLC"
    # 00:05 and 00:10 are admissible; 00:00 is pre-causal and 00:15 is unfinished.
    assert [bar.market_key for bar in outcome.bars] == [BAR_OPEN + M5, BAR_OPEN + 2 * M5]
    assert all(bar.provider_as_of == reference_time for bar in outcome.bars)
    assert all(
        expected_close_time(bar.market_key, "M5") <= reference_time
        for bar in outcome.bars
    )
    # "Bars yes, coverage no": a count-only adapter proves no request scope,
    # so A11D still claims no window and no watermark. Stating the instant
    # must not turn returned rows into certified completeness.
    assert outcome.coverage_watermark is None
    assert outcome.requested_window_start is None
    assert outcome.requested_window_end is None
    assert live_gateway_on_fixture_transport == ["/time_series"]


# =====================================================================
# 3. fail-closed behaviour is unchanged
# =====================================================================


def test_a_gateway_failure_still_proves_nothing_and_keeps_its_request_id() -> None:
    signal = _cross_signal()
    key = signal.first_admissible_market_key
    gateway = fk.FakeCrossAssetGateway([], error=RuntimeError("provider down"))

    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=key, reference_time=key + 2 * M5
    )

    assert outcome.failure == "RuntimeError"
    assert outcome.bars == ()
    assert outcome.coverage_watermark is None
    assert outcome.requested_window_start is None
    assert outcome.requested_window_end is None
    assert outcome.acquisition_request_id is not None


def test_budget_exhaustion_is_never_absorbed_into_durable_evidence() -> None:
    """`acquire()` catches `Exception`. A11E's `BudgetExhausted` is a
    `BaseException` precisely so an exhausted budget leaves no
    `EVIDENCE_UNAVAILABLE` behind, and threading the instant must not
    weaken that."""
    from app.forward_tracking.runtime.smoke import BudgetExhausted

    assert issubclass(BudgetExhausted, BaseException)
    assert not issubclass(BudgetExhausted, Exception)

    signal = _cross_signal()
    key = signal.first_admissible_market_key
    gateway = fk.FakeCrossAssetGateway([], error=BudgetExhausted("spent"))

    with pytest.raises(BudgetExhausted):
        CrossAssetForwardAcquisition(gateway).acquire(
            signal, next_market_key=key, reference_time=key + 2 * M5
        )


# =====================================================================
# 4. A11E operator compatibility -- no transport, no budget spent
# =====================================================================


def _operator():
    """Load the operator script as a module (``scripts/`` is not a package)."""
    path = (
        Path(__file__).resolve().parents[3] / "scripts" / "a11e_controlled_forward_smoke.py"
    )
    spec = importlib.util.spec_from_file_location("a11e_operator_clock", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_counted_gateway_accepts_both_caller_shapes() -> None:
    """`observe` reaches the counted gateway through
    `CrossAssetAnalysisService` (which states the instant) and `advance`
    through `CrossAssetForwardAcquisition` (which now also does). Both must
    bind, and the instant must stay optional so no third caller is forced.

    Signature-only: nothing is invoked, so no client is built and no
    budget is charged."""
    signature = inspect.signature(_operator().CountedTwelveDataGateway.fetch)

    assert "reference_time" in signature.parameters
    assert signature.parameters["reference_time"].default is None
    capability = object()
    signature.bind(
        None, capability, instrument="EURUSD", limit=12, reference_time=BAR_OPEN
    )
    signature.bind(None, capability, instrument="EURUSD", limit=12)


def test_the_budget_is_still_charged_inside_the_transport() -> None:
    """The ceiling is enforced in the httpx transport, not at the gateway,
    so a clock argument cannot route around it. Asserted structurally
    against the operator's own counted client."""
    operator = _operator()
    source = inspect.getsource(operator.CountedTwelveDataGateway.fetch)

    # The gateway hands the adapter a pre-counted client; it never builds
    # an uncounted one and never reserves budget itself.
    assert "_counted_client(self._budget" in source
    assert "client=client" in source
