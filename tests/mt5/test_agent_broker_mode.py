"""The authenticated agent uses the accepted broker scheduler with explicit D5 bounds."""

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from mt5.local_gold_scheduler import Bounds, CycleUnavailable, MODE_MT5_BROKER, read_policy_window
from mt5.vsignal_agent import AgentError, ApprovalMirror, Mt5FileCapture, Pipeline, REAL_DEPLOYMENT, main


class BrokerAgentMode(unittest.TestCase):
    def test_capture_witness_waits_past_terminal_file_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            observed = {}
            validated = mock.Mock()
            validated.model_dump_json.return_value = "{}"

            def challenge(_directory, _nonce, _timeframe):
                path = directory / "VSignal_MT5_2A_challenge.txt"
                path.write_text("nonce")
                (directory / "VSignal_MT5_2A_XAUUSD_m_1.txt").write_text("snapshot")
                return path

            def evidence(_path, *, timeframe, identity):
                observed["published"] = datetime.now(UTC)
                return {"capture_challenge": "a" * 32}

            def validate(document):
                observed["witnessed"] = datetime.fromisoformat(document["host_observed_after_utc"])
                return validated

            with mock.patch("mt5.local_gold_bridge.write_challenge", side_effect=challenge), \
                 mock.patch("mt5.local_gold_bridge.collect", side_effect=evidence), \
                 mock.patch("app.local_gold.BrokerEvidence.model_validate", side_effect=validate):
                Mt5FileCapture(directory, timeout_seconds=1)("M15", "a" * 32)
            self.assertGreaterEqual((observed["witnessed"] - observed["published"]).total_seconds(), 0.09)

    def test_real_cycle_refreshes_broker_book_before_observation(self):
        with tempfile.TemporaryDirectory() as folder:
            sequence = []
            backend = mock.Mock()
            backend.challenge.return_value = {"challenge": "a" * 32}
            backend.observe.side_effect = lambda *_: (sequence.append("observe") or {
                "state": "OBSERVED", "cycle": {"verification": "BROKER_VERIFIED"},
            })
            bridge = mock.Mock()
            bridge.refresh_state.side_effect = lambda **_: sequence.append("refresh")
            capture = Mt5FileCapture(Path(folder))
            with mock.patch.object(Mt5FileCapture, "__call__", return_value=b"capture"), \
                 mock.patch.object(Mt5FileCapture, "history", return_value="history"):
                answer = Pipeline(backend, capture, terminal_bridge=bridge)(
                    "H1", datetime.now(UTC) - timedelta(hours=1))
            self.assertEqual(answer["verification"], "BROKER_VERIFIED")
            self.assertEqual(sequence, ["refresh", "observe"])

    def test_observation_refusal_preserves_backend_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            backend = mock.Mock()
            backend.challenge.return_value = {"challenge": "a" * 32}
            backend.observe.return_value = {"state": "EVIDENCE_NOT_FRESH",
                                            "detail": "Broker tick stale or future dated"}
            capture = Mt5FileCapture(Path(folder))
            with mock.patch.object(Mt5FileCapture, "__call__", return_value=b"capture"), \
                 mock.patch.object(Mt5FileCapture, "history", return_value="history"):
                with self.assertRaises(CycleUnavailable) as refusal:
                    Pipeline(backend, capture)("M15", datetime.now(UTC)-timedelta(minutes=15))
            self.assertEqual(refusal.exception.reason, "EVIDENCE_NOT_FRESH")
            self.assertEqual(refusal.exception.detail, "Broker tick stale or future dated")

    def test_real_agent_refuses_paid_or_unconfigured_backend(self):
        class Capture:
            source = REAL_DEPLOYMENT

        for market_data in ("", "LIVE", "SYNTHETIC"):
            backend = mock.Mock()
            backend.heartbeat.return_value = {
                "deployment": REAL_DEPLOYMENT, "market_data": market_data,
            }
            with self.assertRaises(CycleUnavailable):
                Pipeline(backend, Capture()).confirm_deployment()

    def test_real_capture_requires_d5_before_starting(self):
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch("mt5.vsignal_agent.REAL_CAPTURE_AUTHORIZED", True):
            state = Path(folder) / "state.json"
            with self.assertRaisesRegex(AgentError, "D5 monitoring bounds"):
                main(["run", "--state", str(state), "--mt5-files", folder])
            self.assertFalse(state.exists())

    def test_mirrored_broker_approval_satisfies_existing_scheduler_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            mirror = ApprovalMirror(Path(folder), ("M15",))
            now = datetime.now(UTC)
            mirror.update({"M15": {
                "approval_id": "approved", "timeframe": "M15",
                "valid_from_utc": (now - timedelta(minutes=1)).isoformat(),
                "valid_until_utc": (now + timedelta(hours=1)).isoformat(),
                "utc_dst_proof_id": "utc-proof", "source_rights_id": "source-proof",
                "host_clock_proof_id": "clock-proof",
                "max_host_clock_drift_seconds": "2",
            }})
            self.assertEqual(
                read_policy_window(mirror.paths["M15"], "M15", broker_only=True).approval_id,
                "approved",
            )
            self.assertEqual(MODE_MT5_BROKER, "MT5_BROKER")
            self.assertEqual(Bounds(2, 3, 1).max_provider_calls_per_day, 1)


if __name__ == "__main__":
    unittest.main()
