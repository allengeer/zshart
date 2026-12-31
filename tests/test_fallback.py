import io
import json
import os
import time
import unittest
from unittest.mock import Mock, patch

import fallback
import helper
import providers
import settings


class Fallback(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(settings.DEFAULTS, provider="gpupipeline")
        self.context = [
            dict(content=json.dumps(dict(request="hidden input", history=["pwd"])))
        ]
        self.ask = Mock(return_value="y")
        self.log = io.StringIO()
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch("sys.stderr", self.log))
        self.load = self.enterContext(patch.object(settings, "load", return_value={}))
        self.call = self.enterContext(patch.object(providers, "infer"))
        self.probe = self.enterContext(
            patch.object(providers, "probe", side_effect=lambda n, c: (c, []))
        )

    def run_case(self, responses, **kwargs):
        self.call.side_effect = responses
        return fallback.infer(
            self.cfg, self.context, self.ask, helper.clean_answer, **kwargs
        )

    def test_malformed_reply_is_a_decline(self):
        os.environ["ZSHART_FALLBACK"] = "off"
        self.assertEqual(self.run_case(["cat 'broken"]), "")
        self.assertIn("declined malformed output", self.log.getvalue())
        self.assertNotIn("unavailable", self.log.getvalue())
        self.ask.assert_not_called()

    def test_multiple_aliases(self):
        os.environ["ZSHART_FALLBACK"] = (
            "gpupipeline:v3,gpupipeline:v4,gpupipeline:v4,apple"
        )
        callback = Mock()
        self.assertEqual(
            self.run_case(["", "ls '", "pwd"], on_selected=callback), "pwd"
        )
        self.assertEqual(
            [fallback.identity(c.args[0]) for c in self.call.call_args_list],
            [("gpupipeline", "v3"), ("gpupipeline", "v4"), ("apple", "on-device")],
        )
        self.assertEqual(self.ask.call_count, 2)
        self.assertIn("filtered history", self.ask.call_args.args[0])
        self.assertIn("v4", self.ask.call_args_list[0].args[0])
        callback.assert_called_once_with(dict(self.cfg, provider="apple"))
        self.assertEqual(self.cfg["model"], "v3")
        self.assertNotIn("hidden input", self.log.getvalue())

    def test_skip_missing_and_retry_mismatch(self):
        self.probe.side_effect = [
            providers.Unavailable("missing"),
            (self.cfg, ["local:latest"]),
        ]
        self.assertEqual(
            self.run_case([providers.ModelMismatch("secret"), "pwd"]), "pwd"
        )
        self.assertEqual(self.call.call_args.args[0]["ollama_model"], "local:latest")
        self.assertIn("model mismatch", self.log.getvalue())
        self.assertIn("unverified", self.log.getvalue())
        self.assertNotIn("secret", self.log.getvalue())

    def test_retry_timeout(self):
        self.context = [dict(content='{"history":[]}')]
        self.assertEqual(
            self.run_case([providers.Unavailable("timed out"), "pwd"]), "pwd"
        )
        self.assertIn("without history", self.ask.call_args.args[0])
        self.assertEqual(self.call.call_count, 2)

    def test_disabled_and_override(self):
        for mode in [
            "off",
            "https://remote",
            "apple:bad",
            "ollama:q:cloud",
            "gpupipeline:http://example",
        ]:
            os.environ["ZSHART_FALLBACK"] = mode
            self.assertEqual(self.run_case([""]), "")
        self.assertEqual(self.run_case([""], allow_retry=False), "")
        self.ask.assert_not_called()
        self.probe.assert_not_called()

    def test_refusal_never_retries(self):
        for answer in [
            "rm keep",
            "ls ; rm keep",
            "ls > file",
            "python secret.py",
            "ls\npwd",
        ]:
            self.assertEqual(self.run_case([answer]), answer)
        self.probe.assert_not_called()
        self.ask.assert_not_called()

    def test_no_replay_after_cancel_or_disable(self):
        self.ask.side_effect = ["n", "yes"]
        self.assertEqual(self.run_case([""]), "")
        self.load.side_effect = [{}, {"disabled": True}]
        self.assertEqual(self.run_case([""]), "")
        self.assertEqual(self.call.call_count, 2)

    def test_attempt_limit(self):
        os.environ["ZSHART_FALLBACK"] = "gpupipeline:b,gpupipeline:c,gpupipeline:d"
        self.assertEqual(self.run_case(["", "", ""]), "")
        self.assertEqual(self.call.call_count, 3)

    def test_deadline_expires_during_consent(self):
        self.ask.side_effect = lambda _: time.sleep(0.5) or "yes"
        with patch.object(fallback, "MAX_SECONDS", 0.02):
            self.assertEqual(self.run_case([""]), "")
        self.assertEqual(self.call.call_count, 1)
        self.assertIsNone(providers.deadline.get())

    def test_duplicate_primary_only(self):
        os.environ["ZSHART_FALLBACK"] = "gpupipeline:v3,gpupipeline"
        self.assertEqual(self.run_case([""]), "")
        self.assertEqual(self.call.call_count, 1)
        self.probe.assert_not_called()


class TerminalFallback(unittest.TestCase):
    def test_consent_then_standard_policy(self):
        if __package__:
            from .test_shell import Shell
        else:
            from test_shell import Shell

        shell = Shell()
        self.addCleanup(shell.doCleanups)
        shell.setUp()
        shell.runline("export ZSHART_FALLBACK=gpupipeline:fresh")
        for i, (choice, reply, expected, requests) in enumerate(
            [
                ("n", "pwd", None, 1),
                ("y", "pwd", "zshart → /bin/pwd", 3),
                ("y", "ls > unsafe", "unsupported command", 5),
            ]
        ):
            shell.predict("")
            shell.z.sendline(f"zzwhich{i}")
            shell.z.expect_exact("gpupipeline ('fresh') once? [y/N]")
            shell.predict(reply)
            answer = shell.runline(choice)
            if expected:
                self.assertEqual(answer.count(expected), 1)
                self.assertIn("runtime identity unverified", answer)
            else:
                self.assertNotIn("zshart →", answer)
            self.assertFalse((shell.d / "unsafe").exists())
            self.assertEqual(
                len((shell.d / "requests").read_text().splitlines()), requests
            )
