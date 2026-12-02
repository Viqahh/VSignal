"""Terminal reporting stays visible after an account is disconnected."""

import json
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "VSignal.app/Contents/Resources"))
import onboarding  # noqa: E402


class TerminalFreshness(unittest.TestCase):
    def test_reporting_is_fresh_without_account_enrollment_or_host(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as tmp:
            files = Path(tmp)
            (files / "VSignalDemoState.json").write_text(json.dumps({
                "read_at_utc": now.isoformat(), "tick_at_utc": now.isoformat(),
                "account_binding": "bound", "is_demo": True}))
            (files / "VSignalHub.json").write_text(json.dumps({
                "read_at_utc": now.isoformat()}))
            template = files / "policy.json"
            template.write_text("{}")
            with (patch.object(onboarding, "env_of", return_value={
                    "VSIGNAL_MT5_DEMO_SERVER": "Demo", "VSIGNAL_MT5_DEMO_BINDING": "bound"}),
                  patch.object(onboarding, "note", return_value={}),
                  patch.object(onboarding, "terminal_open", return_value=True),
                  patch.object(onboarding, "discovery", return_value=None),
                  patch.object(onboarding, "files", return_value=files),
                  patch.object(onboarding, "template_of", return_value=template),
                  patch.object(onboarding.rs, "state_dir", return_value=files),
                  patch.object(onboarding.guide, "account_of", return_value=None)):
                state = onboarding.stage("markets4you", now)
                self.assertEqual(state["step"], "FINISH")
                self.assertIsNone(state["account_id"])
                self.assertTrue(state["data_fresh"])
                (files / "VSignalHub.json").write_text(json.dumps({
                    "read_at_utc": (now - timedelta(minutes=1)).isoformat()}))
                self.assertFalse(onboarding.stage("markets4you", now)["data_fresh"])
                (files / "VSignalHub.json").write_text(json.dumps({
                    "read_at_utc": now.isoformat()}))
                (files / "VSignalDemoState.json").write_text(json.dumps({
                    "read_at_utc": now.isoformat(),
                    "tick_at_utc": (now - timedelta(minutes=1)).isoformat(),
                    "account_binding": "bound", "is_demo": True}))
                self.assertFalse(onboarding.stage("markets4you", now)["data_fresh"])
                (files / "VSignalDemoState.json").write_text(json.dumps({
                    "read_at_utc": now.isoformat(), "tick_at_utc": now.isoformat(),
                    "account_binding": "another-account", "is_demo": True}))
                self.assertFalse(onboarding.stage("markets4you", now)["data_fresh"])


if __name__ == "__main__":
    unittest.main()
