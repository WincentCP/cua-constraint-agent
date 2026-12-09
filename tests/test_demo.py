"""Offline contracts for the presentation entry point."""
from contextlib import nullcontext
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/browsergym"))
import demo


class DemoTests(TestCase):
    def test_live_respects_visibility_and_verifies_model_before_each_arm(self):
        root = Path("/fake/OpenApps")
        selected = {"name": "demo-model", "digest": "initial"}
        for headless in (False, True):
            with self.subTest(headless=headless), TemporaryDirectory() as tmp:
                dest = Path(tmp) / "demo"
                args = demo.parser().parse_args(
                    ["--mode", "live", "--method", "both"]
                    + (["--headless"] if headless else [])
                )
                engine = Mock()
                engine.model_identity.return_value = selected
                engine.isolated_openapps.side_effect = lambda *a, **kw: nullcontext("server")
                engine.run_episode.return_value = {
                    "valid": True, "initial_sha256": "initial-state", "official_success": True
                }
                with patch("builtins.print"):
                    self.assertEqual(demo.live(engine, args, root, dest), 0)
                calls = engine.run_episode.call_args_list
                self.assertEqual([call.args[2] for call in calls], ["CDEA", "Baseline"])
                self.assertIs(calls[0].args[4].headless, headless)
                self.assertIsNone(calls[0].args[-1])
                self.assertEqual(calls[1].args[-1], "initial-state")
                self.assertEqual(engine.verify_model_identity.call_count, 2)
                self.assertEqual(
                    [call[0] for call in engine.method_calls],
                    ["model_identity", "verify_model_identity", "isolated_openapps",
                     "run_episode", "verify_model_identity", "isolated_openapps",
                     "run_episode"],
                )
