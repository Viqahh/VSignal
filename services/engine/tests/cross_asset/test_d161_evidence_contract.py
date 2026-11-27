"""D161 capability-contract hardening regressions — offline only.

Mocked `httpx` transports throughout. **No live provider request is made
by this module, or anywhere else in D161.**
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.cross_asset import (
    CANONICAL_INSTRUMENTS,
    VERIFIED_CAPABILITIES,
    CapabilityEvidence,
    CapabilityResult,
    CapabilityStatus,
    DataKind,
    EvidenceScope,
    build_catalog,
)
from app.cross_asset.alpha_vantage import AlphaVantageCrossAssetProvider
from app.cross_asset.capability import (
    INTRADAY_TIMEFRAMES,
    KNOWN_PROVIDER_IDS,
    PROBE_PLAN,
    evidence_from_result,
)
from app.cross_asset.errors import CrossAssetDataInvalid
from app.cross_asset.preflight import run_free_preflight
from app.cross_asset.quotes import ProviderQuote, QuoteKind
from app.cross_asset.settings import CrossAssetSettings


class Recorder:
    def __init__(self, body):
        self.body = body
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json=self.body)

    def query(self) -> dict[str, list[str]]:
        return parse_qs(urlparse(str(self.requests[0].url)).query)


def _av(body):
    rec = Recorder(body)
    provider = AlphaVantageCrossAssetProvider(
        CrossAssetSettings(
        _env_file=None,
            alpha_vantage_base_url="https://av.invalid",
            alpha_vantage_api_key=SecretStr("k"),
        ),
        client=httpx.Client(
            transport=httpx.MockTransport(rec), base_url="https://av.invalid"
        ),
    )
    return provider, rec


# ===== FINDING 1 — GOLD_SILVER_SPOT response contract ======================


def test_d161_01_flat_top_level_spot_record_parses():
    """The vendor documents the endpoint, not an envelope, so a flat
    record must parse rather than being assumed away."""
    provider, rec = _av({"symbol": "XAU", "price": "2000.55"})
    with provider:
        quote = provider.fetch_metal_spot(instrument="XAUUSD")

    assert rec.query()["function"] == ["GOLD_SILVER_SPOT"]
    assert rec.query()["symbol"] == ["XAU"]
    assert isinstance(quote, ProviderQuote)
    assert quote.kind is QuoteKind.SPOT
    assert quote.price == Decimal("2000.55")


def test_d161_02_nested_and_list_forms_use_the_same_strict_parser():
    for body in (
        {"data": {"symbol": "XAU", "price": "2000.55"}},
        {"data": [{"symbol": "XAU", "price": "2000.55"}]},
    ):
        provider, _ = _av(body)
        with provider:
            assert provider.fetch_metal_spot(
                instrument="XAUUSD"
            ).price == Decimal("2000.55")

    # a non-positive price is refused in every envelope
    for body in (
        {"symbol": "XAU", "price": "0"},
        {"data": {"symbol": "XAU", "price": "-1"}},
        {"data": [{"symbol": "XAU", "price": "NaN"}]},
    ):
        provider, _ = _av(body)
        with provider:
            with pytest.raises(CrossAssetDataInvalid):
                provider.fetch_metal_spot(instrument="XAUUSD")


def test_d161_03_unrecognized_envelope_is_a_typed_error_not_a_guess():
    for body in ({}, {"data": []}, {"data": "nope"}, {"note": "hi"}):
        provider, _ = _av(body)
        with provider:
            with pytest.raises(CrossAssetDataInvalid):
                provider.fetch_metal_spot(instrument="XAUUSD")


def test_d161_04_spot_symbol_mismatch_is_rejected_in_either_position():
    for body in (
        {"symbol": "XAG", "price": "24.10"},
        {"symbol": "XAU", "data": {"symbol": "XAG", "price": "24.10"}},
    ):
        provider, _ = _av(body)
        with provider:
            with pytest.raises(CrossAssetDataInvalid):
                provider.fetch_metal_spot(instrument="XAUUSD")


def test_d161_05_explicit_offset_timestamp_normalizes_to_utc():
    provider, _ = _av({
        "symbol": "XAU", "price": "2000.55",
        "timestamp": "2024-03-01T12:00:00+02:00",
    })
    with provider:
        quote = provider.fetch_metal_spot(instrument="XAUUSD")
    assert quote.as_of == datetime(2024, 3, 1, 10, 0, tzinfo=UTC)
    assert quote.as_of.utcoffset() == timedelta(0)


def test_d161_06_absent_timestamp_yields_none():
    provider, _ = _av({"symbol": "XAU", "price": "2000.55"})
    with provider:
        assert provider.fetch_metal_spot(instrument="XAUUSD").as_of is None


@pytest.mark.parametrize(
    "stamp", ["2024-03-01 12:00:00", "2024-03-01T12:00:00", "not-a-date", ""]
)
def test_d161_07_naive_or_unparsable_timestamp_never_becomes_invented_utc(stamp: str):
    """This endpoint establishes no timezone, so a naive stamp must not be
    labelled UTC -- that silently shifts the observation."""
    provider, _ = _av({"symbol": "XAU", "price": "2000.55", "timestamp": stamp})
    with provider:
        quote = provider.fetch_metal_spot(instrument="XAUUSD")
    assert quote.as_of is None


def test_d161_08_local_wall_clock_is_never_used_as_a_provider_timestamp():
    before = datetime.now(UTC)
    provider, _ = _av({"symbol": "XAU", "price": "2000.55"})
    with provider:
        quote = provider.fetch_metal_spot(instrument="XAUUSD")
    assert quote.as_of is None
    # nothing near "now" was substituted
    assert quote.as_of is None or abs((quote.as_of - before).total_seconds()) > 60


def test_d161_09_provider_quote_accepts_none_but_still_rejects_bad_times():
    base = dict(provider="ALPHA_VANTAGE", instrument="XAUUSD",
                kind=QuoteKind.SPOT, price=Decimal("1"))
    assert ProviderQuote(**base).as_of is None
    with pytest.raises(ValidationError):           # naive
        ProviderQuote(**base, as_of=datetime(2024, 3, 1, 12))
    with pytest.raises(ValidationError):           # aware but not UTC
        ProviderQuote(
            **base,
            as_of=datetime(2024, 3, 1, 12, tzinfo=timezone(timedelta(hours=2))),
        )


class SpotOnlyAv:
    """Serves only the spot capability, with no timestamp."""

    def __init__(self):
        self.calls = 0

    def fetch_metal_spot(self, *, instrument):
        self.calls += 1
        return ProviderQuote(
            provider="ALPHA_VANTAGE", instrument=instrument,
            kind=QuoteKind.SPOT, price=Decimal("2000.55"),
        )

    def fetch_metal_daily(self, *, instrument, limit=5):
        self.calls += 1
        return ()

    def fetch_crude_daily(self, *, instrument, limit=5):
        self.calls += 1
        return ()

    def close(self):
        pass


def test_d161_10_preflight_tolerates_a_timestampless_spot_quote():
    report = run_free_preflight(
        settings=CrossAssetSettings(_env_file=None, alpha_vantage_api_key=SecretStr("k")),
        alpha_vantage_factory=SpotOnlyAv,
    )
    spots = [r for r in report if r.data_kind is DataKind.SPOT_QUOTE]
    assert spots
    for result in spots:
        assert result.status is CapabilityStatus.PASS
        assert result.latest_observation is None     # absent, not invented
        assert result.timeframe is None


def test_d161_11_operator_output_never_carries_a_price():
    report = run_free_preflight(
        settings=CrossAssetSettings(_env_file=None, alpha_vantage_api_key=SecretStr("k")),
        alpha_vantage_factory=SpotOnlyAv,
    )
    for result in report:
        dumped = result.model_dump()
        assert "price" not in dumped and "value" not in dumped
        assert "2000.55" not in str(dumped)


# ===== FINDING 2 — result + evidence invariants ============================


def test_d161_12_capability_result_carries_a_structured_timeframe():
    assert "timeframe" in CapabilityResult.model_fields
    report = run_free_preflight(settings=CrossAssetSettings(_env_file=None))  # no credentials
    by_key = {(r.provider, r.instrument, r.data_kind): r for r in report}
    for probe in PROBE_PLAN:
        result = by_key[(probe.provider, probe.instrument, probe.data_kind)]
        # structured, and matching the plan -- not prose in `note`
        assert result.timeframe == probe.timeframe


def test_d161_13_evidence_rejects_a_non_canonical_instrument_or_provider():
    base = dict(data_kind=DataKind.DAILY_REFERENCE, timeframe=None,
                verified_in="D159")
    for bad in ("BTCUSDT", "SPY", "NOPE", ""):
        with pytest.raises(ValidationError):
            CapabilityEvidence(provider="ALPHA_VANTAGE", instrument=bad, **base)
    for bad in ("YAHOO", "alpha_vantage", "", "TWELVEDATA"):
        with pytest.raises(ValidationError):
            CapabilityEvidence(provider=bad, instrument="WTIUSD", **base)
    assert KNOWN_PROVIDER_IDS == {
        "CTRADER",
        "TWELVE_DATA",
        "ALPHA_VANTAGE",
        "FMP",
        "MASSIVE",
        # The monitored MT5 terminal: a candle source like any other here.
        "MT5_BROKER",
            "MT5_REFERENCE",
    }


@pytest.mark.parametrize("blank", ["", " ", "\t", "\n"])
def test_d161_14_evidence_requires_a_nonblank_verified_in(blank: str):
    with pytest.raises(ValidationError):
        CapabilityEvidence(
            provider="ALPHA_VANTAGE", instrument="WTIUSD",
            data_kind=DataKind.DAILY_REFERENCE, timeframe=None, verified_in=blank,
        )


@pytest.mark.parametrize("timeframe", INTRADAY_TIMEFRAMES)
def test_d161_15_intraday_evidence_requires_an_intraday_timeframe(timeframe: str):
    evidence = CapabilityEvidence(
        provider="TWELVE_DATA", instrument="EURUSD",
        data_kind=DataKind.INTRADAY_CANDLES, timeframe=timeframe,
        verified_in="TEST",
    )
    assert evidence.timeframe == timeframe

    for bad in (None, "D1", "W1", "m15"):
        with pytest.raises(ValidationError):
            CapabilityEvidence(
                provider="TWELVE_DATA", instrument="EURUSD",
                data_kind=DataKind.INTRADAY_CANDLES, timeframe=bad,
                verified_in="TEST",
            )


def test_d161_16_d1_evidence_requires_exactly_d1():
    assert CapabilityEvidence(
        provider="FMP", instrument="SPX", data_kind=DataKind.D1_CANDLES,
        timeframe="D1", verified_in="TEST",
    ).timeframe == "D1"
    for bad in (None, "M15", "H4"):
        with pytest.raises(ValidationError):
            CapabilityEvidence(
                provider="FMP", instrument="SPX", data_kind=DataKind.D1_CANDLES,
                timeframe=bad, verified_in="TEST",
            )


@pytest.mark.parametrize(
    "kind", [DataKind.SPOT_QUOTE, DataKind.DAILY_REFERENCE]
)
def test_d161_17_timeframeless_kinds_must_have_no_timeframe(kind: DataKind):
    assert CapabilityEvidence(
        provider="ALPHA_VANTAGE", instrument="WTIUSD", data_kind=kind,
        timeframe=None, verified_in="TEST",
    ).timeframe is None
    for bad in ("M15", "D1", "H1"):
        with pytest.raises(ValidationError):
            CapabilityEvidence(
                provider="ALPHA_VANTAGE", instrument="WTIUSD", data_kind=kind,
                timeframe=bad, verified_in="TEST",
            )


def test_d161_18_unavailable_is_never_evidence():
    for timeframe in (None, "M15", "D1"):
        with pytest.raises(ValidationError):
            CapabilityEvidence(
                provider="FMP", instrument="SPX", data_kind=DataKind.UNAVAILABLE,
                timeframe=timeframe, verified_in="TEST",
            )


def test_d161_19_evidence_from_result_copies_every_field():
    result = CapabilityResult(
        provider="TWELVE_DATA", instrument="EURUSD",
        data_kind=DataKind.INTRADAY_CANDLES, timeframe="M15",
        status=CapabilityStatus.PASS, sample_count=5,
    )
    evidence = evidence_from_result(result, verified_in="D161")
    assert (evidence.provider, evidence.instrument) == ("TWELVE_DATA", "EURUSD")
    assert evidence.data_kind is DataKind.INTRADAY_CANDLES
    assert evidence.timeframe == "M15"
    assert evidence.scope is EvidenceScope.CONTROLLED_PREFLIGHT
    assert evidence.verified_in == "D161"


@pytest.mark.parametrize(
    "status",
    [
        CapabilityStatus.BLOCKED,
        CapabilityStatus.CREDENTIAL_MISSING,
        CapabilityStatus.ENTITLEMENT_UNAVAILABLE,
        CapabilityStatus.NOT_PROBED,
    ],
)
def test_d161_20_only_a_pass_result_converts(status: CapabilityStatus):
    """A probe that observed nothing cannot become evidence of anything."""
    result = CapabilityResult(
        provider="TWELVE_DATA", instrument="EURUSD",
        data_kind=DataKind.INTRADAY_CANDLES, timeframe="M15", status=status,
    )
    with pytest.raises(ValueError):
        evidence_from_result(result, verified_in="D161")


def test_d161_21_conversion_still_enforces_the_relational_rules():
    """A malformed PASS result cannot smuggle bad evidence through."""
    bad = CapabilityResult(
        provider="TWELVE_DATA", instrument="EURUSD",
        data_kind=DataKind.INTRADAY_CANDLES, timeframe=None,   # missing
        status=CapabilityStatus.PASS,
    )
    with pytest.raises(ValidationError):
        evidence_from_result(bad, verified_in="D161")


def test_d161_22_catalog_asserts_evidence_belongs_to_its_entry():
    catalog = build_catalog()
    for entry in catalog.instruments:
        for record in entry.verified_capabilities:
            assert record.instrument == entry.instrument
    # and the recorded D159 evidence is preserved alongside D162
    by_instrument = {e.instrument: e for e in catalog.instruments}
    for instrument in ("WTIUSD", "BRENTUSD"):
        records = by_instrument[instrument].verified_capabilities
        assert {record.verified_in for record in records} == {
            "D159", "D162", "D163A"
        }
        assert all(record.data_kind is DataKind.DAILY_REFERENCE for record in records)
        assert all(record.timeframe is None for record in records)
        assert all(record.provider == "ALPHA_VANTAGE" for record in records)

    xau = by_instrument["XAUUSD"].verified_capabilities
    assert {record.verified_in for record in xau} == {
            "D162", "D163A", "D163A1", "D163F", "D163F.1", "AM1E"
    }
    spot = [record for record in xau if record.data_kind is DataKind.SPOT_QUOTE]
    candles = [
        record for record in xau
        if record.data_kind is DataKind.INTRADAY_CANDLES
        and record.provider != "MT5_BROKER"
    ]
    broker = [record for record in xau if record.provider == "MT5_BROKER"]
    assert {record.timeframe for record in broker} == {"M15", "H1"}
    assert all(record.verified_in == "AM1E" for record in broker)
    assert {record.verified_in for record in spot} == {"D162", "D163A"}
    assert all(record.timeframe is None for record in spot)
    assert all(record.provider == "ALPHA_VANTAGE" for record in spot)
    assert {record.timeframe for record in candles} == {
        "M1", "M5", "M15", "M30", "H1", "H4"
    }
    assert all(record.provider == "TWELVE_DATA" for record in candles)
    assert next(record for record in candles if record.timeframe == "M15").verified_in == "D163A1"
    assert all(
        record.verified_in == "D163F"
        for record in candles
        if record.timeframe != "M15"
    )


def test_d161_23_every_stored_record_satisfies_the_contract():
    for instrument, records in VERIFIED_CAPABILITIES.items():
        assert instrument in CANONICAL_INSTRUMENTS
        for record in records:
            # round-trips through validation unchanged
            assert CapabilityEvidence(**record.model_dump()) == record
