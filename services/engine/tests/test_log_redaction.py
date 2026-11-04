"""Provider credentials must never reach a log line.

The production leak was not application code logging a URL -- no adapter
does -- but `httpx`'s own per-request INFO line, which includes the whole
query string and therefore the Twelve Data / FMP / Alpha Vantage API key.
These tests cover both halves of the remedy: the line is not emitted, and
if a deployment re-enables it, the key in it is destroyed.

Fully offline: the one end-to-end test drives a real `httpx.Client`
against an `httpx.MockTransport`, so a real request is logged without a
real request being sent.
"""

from __future__ import annotations

import logging

import httpx
import pytest

from app.log_redaction import (
    REDACTED,
    SECRET_QUERY_PARAMS,
    SecretRedactingFilter,
    install_provider_log_redaction,
    redact_secrets,
)

_SECRET = "s3cr3t-live-key-do-not-log"


@pytest.mark.parametrize("param", SECRET_QUERY_PARAMS)
def test_every_declared_secret_parameter_is_redacted(param):
    url = f"https://api.example.com/time_series?symbol=XAU/USD&{param}={_SECRET}"
    redacted = redact_secrets(url)
    assert _SECRET not in redacted
    # The parameter name survives, so the line still says which
    # credential was involved.
    assert f"{param}={REDACTED}" in redacted
    assert "symbol=XAU/USD" in redacted


def test_uppercase_and_mixed_case_parameters_are_redacted():
    for spelling in ("APIKEY", "ApiKey", "Api_Key"):
        assert _SECRET not in redact_secrets(f"https://x/y?{spelling}={_SECRET}")


def test_a_parameter_that_merely_ends_in_a_secret_name_is_not_a_false_match():
    """`monkey=`/`broken=` are not credentials; a greedy pattern that
    redacted them would make real log lines unreadable."""
    for benign in ("monkey", "broken", "turkey"):
        text = f"https://x/y?{benign}=visible"
        assert redact_secrets(text) == text


def test_non_secret_query_parameters_are_left_intact():
    url = "https://api.example.com/time_series?symbol=EUR/USD&interval=5min&order=ASC"
    assert redact_secrets(url) == url


def test_redaction_survives_several_secrets_in_one_line():
    text = f"first apikey={_SECRET} then token={_SECRET}"
    redacted = redact_secrets(text)
    assert _SECRET not in redacted
    assert redacted.count(REDACTED) == 2


def test_filter_redacts_a_record_built_from_logging_arguments():
    """`httpx` logs with `%s` arguments, not a pre-formatted string, so
    the filter has to redact the interpolated message and then stop the
    arguments being interpolated a second time."""
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='HTTP Request: %s %s "%s %d %s"',
        args=(
            "GET",
            f"https://api.twelvedata.com/time_series?symbol=XAU/USD&apikey={_SECRET}",
            "HTTP/1.1",
            429,
            "Too Many Requests",
        ),
        exc_info=None,
    )
    assert SecretRedactingFilter().filter(record) is True
    message = record.getMessage()
    assert _SECRET not in message
    assert f"apikey={REDACTED}" in message
    # The rest of the diagnostic survives -- a redacted line is still
    # useful, which is why the record is rewritten rather than dropped.
    assert "429" in message and "Too Many Requests" in message


def test_filter_never_raises_on_an_unformattable_record():
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="%d",
        args=("not-a-number",),
        exc_info=None,
    )
    assert SecretRedactingFilter().filter(record) is True


def test_installation_is_idempotent():
    install_provider_log_redaction()
    install_provider_log_redaction()
    filters = [
        f for f in logging.getLogger("httpx").filters if isinstance(f, SecretRedactingFilter)
    ]
    assert len(filters) == 1


def test_importing_the_app_silences_the_httpx_request_line():
    import app.main  # noqa: F401  -- import installs the redaction

    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING


def test_a_real_httpx_request_logs_no_credential(caplog):
    """End to end against a mock transport: force `httpx` back to INFO
    (what a debugging deployment would do), make a request whose URL
    carries a key, and assert the captured log stream has no key in it."""
    install_provider_log_redaction()
    httpx_logger = logging.getLogger("httpx")
    previous_level = httpx_logger.level
    httpx_logger.setLevel(logging.INFO)
    try:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(429, json={"code": 429, "status": "error"})
        )
        with caplog.at_level(logging.INFO, logger="httpx"):
            with httpx.Client(transport=transport, base_url="https://api.twelvedata.com") as client:
                response = client.get(
                    "/time_series",
                    params={"symbol": "XAU/USD", "interval": "5min", "apikey": _SECRET},
                )
        assert response.status_code == 429
    finally:
        httpx_logger.setLevel(previous_level)

    captured = "\n".join(record.getMessage() for record in caplog.records)
    assert _SECRET not in captured
    assert captured, "the request line was not captured, so this test proved nothing"
    assert f"apikey={REDACTED}" in captured
