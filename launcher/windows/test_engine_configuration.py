"""The VPS engine receives every provider, AI, signing and History setting.

Reproduces what `vsignal.ps1 RunEngine` exports: settings.json values plus the
DPAPI provider secrets plus the service token. A fresh process, so module-level
settings read this environment exactly as on Windows. No network is used.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "windows_config", Path(__file__).with_name("validate_config.py")
)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)

PROBE = r"""
import json
from fastapi.testclient import TestClient
from app.ai_provider_config import resolve_ai_provider
from app.chart_review.gemini_config import GeminiChartSettings
from app.chart_review.openai_config import OpenAiChartSettings
from app.config import Settings
from app.cross_asset.settings import CrossAssetSettings
from app.explanations.gemini_config import GeminiSettings
from app.explanations.openai_config import OpenAiSettings
from app.history.config import history_signing_available
from app.main import app
from app.multi_strategy.settings import NewsSettings

cross, core = CrossAssetSettings(), Settings()
client = TestClient(app)
catalog = client.get("/api/v1/cross-assets", headers={"authorization": "Bearer " + "t" * 40})
print(json.dumps({
    "twelve_data": cross.has_twelve_data_credential(),
    "fmp": cross.has_fmp_credential(),
    "alpha_vantage": cross.has_alpha_vantage_credential(),
    "massive": cross.has_massive_credential(),
    "ctrader": cross.has_ctrader_credentials(),
    "news": NewsSettings().alpha_vantage_api_key is not None,
    "ai_provider": str(resolve_ai_provider()),
    "gemini": GeminiSettings().gemini_api_key is not None,
    "gemini_chart": GeminiChartSettings().gemini_api_key is not None,
    "openai": OpenAiSettings().openai_api_key is not None,
    "openai_chart": OpenAiChartSettings().openai_api_key is not None,
    "signing": history_signing_available(),
    "database": core.database_url,
    "binance": core.binance_base_url,
    "unauthenticated": client.get("/api/v1/cross-assets").status_code,
    "catalog": catalog.status_code,
    "statuses": {i["instrument"]: i["data_status"] for i in catalog.json()["instruments"]},
}))
"""

SECRET_VALUES = {
    "TWELVE_DATA_API_KEY": "td-test", "FMP_API_KEY": "fmp-test",
    "ALPHA_VANTAGE_API_KEY": "av-test", "MASSIVE_API_KEY": "massive-test",
    "CTRADER_CLIENT_ID": "id-test", "CTRADER_CLIENT_SECRET": "secret-test",
    "CTRADER_ACCESS_TOKEN": "access-test", "CTRADER_REFRESH_TOKEN": "refresh-test",
    "GEMINI_API_KEY": "gemini-test", "OPENAI_API_KEY": "openai-test",
    "VSIGNAL_HISTORY_SIGNING_KEY": "s" * 64,
    "DATABASE_URL": "postgresql://history:pw@db.company.example/history?sslmode=require",
}


def test_secret_fixture_covers_every_secret_and_passes_validation():
    assert set(SECRET_VALUES) == set(validator.SECRET_ENV)
    for name, value in SECRET_VALUES.items():
        validator.check_secret(name, value)


def test_vps_engine_receives_every_setting(tmp_path):
    document = json.loads((Path(__file__).with_name("settings.example.json")).read_text())
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VSIGNAL_", "CTRADER_"))}
    for name in validator.SECRET_ENV + ("AI_PROVIDER", "BINANCE_BASE_URL"):
        env.pop(name, None)
    env.update(document["environment"])  # Set-Environment
    env["VSIGNAL_PLATFORM_ENABLED"] = "false"  # keep this probe away from a platform DB
    env.update(SECRET_VALUES)  # Set-EngineSecrets
    env["VSIGNAL_SERVICE_API_TOKEN"] = "t" * 40
    env["PYTHONPATH"] = f"{ROOT / 'services/engine'}{os.pathsep}{ROOT}"
    assert document["environment"]["VSIGNAL_CROSS_ASSET_SOURCE"] == "VENDOR"

    result = subprocess.run(
        [sys.executable, "-c", PROBE], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=120, check=True,
    )
    probe = json.loads(result.stdout.strip().splitlines()[-1])
    statuses = probe.pop("statuses")
    assert probe == {
        "twelve_data": True, "fmp": True, "alpha_vantage": True, "massive": True,
        "ctrader": True, "news": True, "ai_provider": "GEMINI",
        "gemini": True, "gemini_chart": True, "openai": True, "openai_chart": True,
        "signing": True, "database": SECRET_VALUES["DATABASE_URL"],
        "binance": "https://api.binance.com", "unauthenticated": 401, "catalog": 200,
    }
    assert statuses["EURUSD"] == statuses["XAUUSD"] == statuses["SPX"] == "PROVIDER_CONFIGURED"
