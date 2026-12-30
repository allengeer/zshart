import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, call
import helper
import providers as p
import settings


class Discovery(unittest.TestCase):
    def setUp(self):
        self.cfg = settings.DEFAULTS.copy()

    def test_priority_and_pin(self):
        with patch.object(
            p, "probe", side_effect=[p.Unavailable("missing"), (self.cfg, [])]
        ) as probe:
            selected, _, _ = p.discover(self.cfg)
            self.assertEqual(selected["provider"], "apple")
            self.assertEqual(
                probe.call_args_list,
                [call("gpupipeline", self.cfg), call("apple", self.cfg)],
            )
        with patch.object(p, "probe", side_effect=p.Unavailable("missing")) as probe:
            self.assertIsNone(p.discover(dict(self.cfg, provider="apple"))[0])
            self.assertEqual(probe.call_count, 1)

    def test_automatic_failure(self):
        with (
            patch.object(p, "probe", side_effect=p.Unavailable("offline")),
            patch.object(helper, "ask", return_value="c"),
            patch("sys.stderr") as err,
            patch.dict(os.environ, {}, clear=True),
        ):
            self.assertIsNone(helper.select_provider({}, -1))
            for name in settings.PROVIDERS:
                err.write.assert_any_call(name + ": offline")

    def test_selection_and_cancel(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(
                p,
                "discover",
                return_value=(dict(self.cfg, provider="ollama"), ["one", "two"], []),
            ),
            patch.object(helper, "ask", side_effect=["", "2"]),
            patch.object(settings, "update") as save,
        ):
            self.assertIsNone(helper.select_provider({}, -1))
            save.assert_not_called()
            self.assertEqual(helper.select_provider({}, -1)["ollama_model"], "two")
            save.assert_called_once_with(ollama_model="two")

    def test_timeout_no_replay(self):
        with patch.object(
            p.subprocess, "run", side_effect=subprocess.TimeoutExpired("probe", 1)
        ) as run:
            with self.assertRaises(p.Unavailable):
                p.infer(dict(self.cfg, provider="apple"), [{"content": "synthetic"}])
            self.assertEqual(run.call_count, 1)

    def test_loopback_no_redirect(self):
        with patch.object(p.http.client, "HTTPConnection") as connection:
            connection.return_value.getresponse.return_value.status = 302
            with self.assertRaises(p.Unavailable):
                p.api(11434, "tags")
            connection.assert_called_once_with("127.0.0.1", 11434, timeout=2)
            self.assertEqual(connection.return_value.request.call_count, 1)

    def test_ollama_local_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            blob = Path(root) / "blobs" / ("sha256-" + "a" * 64)
            blob.parent.mkdir()
            blob.write_bytes(b"fixture")
            local = dict(capabilities=["completion"], modelfile="FROM " + str(blob))
            rows = {
                "models": [
                    {"name": "alias", "remote_host": "external"},
                    {"name": "cloud:latest"},
                    {"name": "ambiguous"},
                    {"name": "local"},
                ]
            }
            with patch.object(p, "api", side_effect=[rows, {}, local]) as api:
                self.assertEqual(
                    json.loads(p.ollama_worker(dict(port="11434", model=""))), ["local"]
                )
                self.assertEqual(
                    [c.args[1] for c in api.call_args_list], ["tags", "show", "show"]
                )
            with patch.object(
                p,
                "api",
                side_effect=[
                    {"models": [{"name": "local"}]},
                    dict(local, remote_model="external"),
                ],
            ) as api:
                with self.assertRaises(p.Unavailable):
                    p.ollama_worker(
                        dict(port="11434", model="local", messages=["private"])
                    )
                self.assertEqual(api.call_count, 2)

    def test_identity(self):
        p.verify_identity({"model": "v3"}, "v3", Path("/model"))
        with self.assertRaises(p.ModelMismatch):
            p.verify_identity(
                {"model": "v3", "runtime_model": "another"}, "v3", Path("/model")
            )

    def test_empty_retry(self):
        selected = dict(self.cfg, provider="gpupipeline")
        context = [{"content": "synthetic"}]
        with (
            patch.object(p, "probe", return_value=(selected, [])),
            patch.object(helper, "ask", side_effect=["n", "y"]),
            patch.object(helper.settings, "load", return_value={}),
            patch.object(p, "infer", return_value="pwd") as infer,
        ):
            self.assertEqual(helper.retry_empty(selected, context), "")
            infer.assert_not_called()
            self.assertEqual(helper.retry_empty(selected, context), "pwd")
            infer.assert_called_once_with(dict(selected, provider="apple"), context)
            self.assertEqual(selected["provider"], "gpupipeline")
