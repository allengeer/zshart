"""Additional safety boundaries for the structured and command-trained decoders."""

import json
import os
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import helper
import intents
import policy

if __package__:
    from . import test_intent_shell
else:
    import test_intent_shell


class Grounding(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def test_existing_multiword_name_must_not_be_shortened(self):
        Path("my draft.md").write_text("wanted")
        Path("draft.md").write_text("different")
        for decoder, raw in (
            (intents.parse, test_intent_shell.intent("remove", "draft.md")),
            (intents.from_command, "rm draft.md"),
        ):
            with self.subTest(decoder=decoder.__name__), self.assertRaises(ValueError):
                decoder(raw, ["remove my draft.md"])

    def test_no_reusing_a_single_operand_for_both_paths(self):
        Path("report").write_text("one")
        for op, exe in (("move", "mv"), ("copy", "cp")):
            for decoder, raw in (
                (intents.parse, test_intent_shell.intent(op, "report", "report")),
                (intents.from_command, f"{exe} report report"),
            ):
                with (
                    self.subTest(op=op, decoder=decoder.__name__),
                    self.assertRaises(ValueError),
                ):
                    decoder(raw, [op, "report", "to", "draft"])

    def test_source_and_destination_must_not_alias(self):
        source = Path("source")
        source.write_text("test")
        Path("alias").symlink_to(source)
        Path("hardlink").hardlink_to(source)
        for other in ("./source", "alias", "hardlink"):
            for op in ("move", "copy"):
                with self.subTest(op=op, other=other), self.assertRaises(ValueError):
                    intents.parse(
                        test_intent_shell.intent(op, "source", other),
                        [op, "source", "to", other],
                    )

    def test_single_literal_token_wins_over_partial_names(self):
        for name in ("my draft.md", "draft.md", "my"):
            Path(name).write_text(name)
        for request in (["read", "my draft.md"], ["read 'my draft.md'"]):
            with self.subTest(request=request):
                self.assertEqual(
                    intents.parse(
                        test_intent_shell.intent("read", "my draft.md"), request
                    ),
                    ("read", ["my draft.md"]),
                )

    def test_malformed_version_and_duplicate_escaped_keys(self):
        for raw in (
            '{"v":1,"op":"pwd","args":[],"\\u006f\\u0070":"time"}',
            '{"v":1e0,"op":"pwd","args":[]}',
            '{"v":true,"op":"time","args":[]}',
            '{"v":NaN,"op":"pwd","args":[]}',
            '{"v":1,"op":"pwd","args":[]}\\0',
            "[" * 1500 + "]" * 1500,
        ):
            with self.subTest(raw=raw[:64]), self.assertRaises(ValueError):
                intents.parse(raw, ["where", "am", "I"])

    def test_command_decoder_never_accepts_shell_or_unknown_paths(self):
        for raw in (
            "./ls",
            "/tmp/ls",
            "/bin/../bin/ls",
            "ls -a -l",
            "ls | pwd",
            "pwd; ls",
            "ls > log",
            "ls\npwd",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                intents.from_command(raw, ["list", "files"])


class ApprovalPolicy(unittest.TestCase):
    def test_final_approval_rechecks_suggestions_before_low_risk_or_cached_grant(self):
        # Simulate a second shell persisting suggestions after the first policy
        # check but before final dispatch. These branches have no confirmation.
        for mode in ("auto", "strict"):
            for kind, argv in (
                ("safe", ["/bin/ls"]),
                ("grant", ["/bin/mkdir", "archive"]),
            ):
                with (
                    self.subTest(mode=mode, kind=kind),
                    patch.dict(os.environ, {"ZSHART_INTENTS": mode}, clear=True),
                    patch.object(
                        helper.settings, "load", return_value={"suggestions": "on"}
                    ),
                ):
                    self.assertFalse(
                        helper.approve(kind, argv, {policy.grant_key(argv)}, -1)
                    )


class PendingIntent(unittest.TestCase):
    setUp = test_intent_shell.IntentShell.setUp
    start = test_intent_shell.IntentShell.start
    predict = test_intent_shell.IntentShell.predict
    runline = test_intent_shell.IntentShell.runline

    def test_suggestions_enabled_while_move_pending(self):
        source = self.d / "before"
        source.write_text("preserved")
        self.predict(test_intent_shell.intent("move", "before", "after"))
        self.z.sendline("zshart-ask move before to after")
        self.z.expect_exact("[y once / n cancel]")
        first = self.z
        self.start()
        self.runline("zshart-config suggestions on")
        self.z = first
        self.runline("y")
        self.assertFalse((self.d / "after").exists())
        self.assertEqual(source.read_text(), "preserved")

    def test_suggestions_enabled_while_persistent_grant_pending(self):
        self.predict(test_intent_shell.intent("mkdir", "archive"))
        self.z.sendline("zshart-ask create directory archive")
        self.z.expect_exact("a always")
        first = self.z
        self.start()
        self.runline("zshart-config suggestions on")
        self.z = first
        self.runline("a")
        self.assertFalse((self.d / "archive").exists())
        grants = self.d / ".config/zshart/grants.json"
        if grants.exists():
            self.assertEqual(json.loads(grants.read_text()), [])

    def test_preview_rechecks_target(self):
        path = self.d / "original"
        path.write_text("data")
        self.predict(test_intent_shell.intent("remove", "original"))
        self.z.sendline("ZSHART_PREVIEW=1 zshart-ask remove original")
        self.z.expect_exact("[y run / e edit / n cancel]")
        path.rename(self.d / "renamed")
        path.write_text("changed")
        self.runline("y")
        self.assertEqual(path.read_text(), "changed")
