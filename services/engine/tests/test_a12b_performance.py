"""A12B offline rate and gate tests. No provider, DB or sealed dataset needed."""
import os
import subprocess
import sys
from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app
from app.performance.rates import AnalyticsError, rate, require_disclosable, target_metrics


def test_default_unmounted():
    client = TestClient(app)
    for suffix in (
        "/api/v1/performance/forward",
        "/api/v1/performance/historical",
        "/api/v1/performance/forward/",
        "/api/v1/performance/forward/signals/test",
        "/api/v1/PERFORMANCE/forward",
    ):
        assert client.get(suffix).status_code == 404


def test_rate_semantics_and_suppression():
    assert rate(0, 0, "resolved")["suppression_reason"] == "ZERO_DENOMINATOR"
    assert rate(0, 1, "resolved")["value"] is None
    assert rate(0, 30, "resolved")["value"] == "0E-12"
    assert rate(1, 30, "resolved")["value"] == str(
        (Decimal(1) / Decimal(30)).quantize(Decimal("1E-12"))
    )
    assert target_metrics({
        "tp_hit": 1, "sl_hit": 0, "expired": 20, "ambiguous": 9
    })["tp_vs_sl"]["suppression_reason"] == "BELOW_MIN_RESOLVED"
    assert target_metrics({
        "tp_hit": 1, "sl_hit": 0, "expired": 20, "ambiguous": 9
    })["resolution_rate"]["denominator"] == 30


def test_small_group_refusal():
    for a, b in [(1, 1), (31, 1), (29, 29)]:
        try:
            require_disclosable(a, b)
        except AnalyticsError as exc:
            assert exc.code == "POPULATION_BELOW_DISCLOSURE_FLOOR"
        else:
            raise AssertionError("subfloor slice was exposed")
    require_disclosable(30, 30)


def test_dotenv_cannot_mount_route(tmp_path):
    (tmp_path / ".env").write_text("VSIGNAL_FORWARD_ANALYTICS_EXPOSED=true\n")
    env = {**os.environ, "VSIGNAL_FORWARD_ANALYTICS_EXPOSED": "false"}
    code = (
        "from app.main import app; "
        "assert not any('/performance/' in r.path for r in app.routes)"
    )
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, check=True)
