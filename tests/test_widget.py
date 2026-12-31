"""Interactive ZLE acceptance cases; all provider replies are scripted."""

import json
import shlex
import unittest

if __package__:
    from . import test_shell
else:
    import test_shell

PREVIEW = "\x18\x01"
SNAPSHOT = "\x18\x02"
CHOICE = "[y run / e edit / n cancel]"


class Widget(unittest.TestCase):
    # Share the isolated fake-provider shell without inheriting its test cases.
    start = test_shell.Shell.start
    runline = test_shell.Shell.runline
    predict = test_shell.Shell.predict

    def setUp(self):
        test_shell.Shell.setUp(self)
        self.runline(
            "bindkey -e; bindkey '^X^A' zshart-preview; "
            '_snap() { print -r -- "$CURSOR|$BUFFER" > "$HOME/snapshot"; '
            "BUFFER=''; zle -M SNAPSHOT; }; "
            "zle -N _snap; bindkey '^X^B' _snap"
        )
        self.predict("pwd")

    def check_buffer(self, text, cursor=None):
        self.z.send(SNAPSHOT)
        self.z.expect_exact("SNAPSHOT")
        if cursor is None:
            cursor = len(text)
        self.assertEqual((self.d / "snapshot").read_text(), f"{cursor}|{text}\n")

    def requests(self):
        path = self.d / "requests"
        if not path.exists():
            return []
        return [
            json.loads(json.loads(row)["messages"][1]["content"])["request"]
            for row in path.read_text().splitlines()
        ]

    def test_native_passthrough_and_reload(self):
        self.runline("bindkey '^X^A' backward-char")
        self.runline("source " + shlex.quote(str(test_shell.ROOT / "zshart.zsh")))
        self.assertIn("backward-char", self.runline("bindkey '^X^A'"))
        self.assertIn("accept-line", self.runline("bindkey '^M'"))
        (self.d / "marker").write_text("@(#)native-marker\n")
        self.assertIn("./marker", self.runline("find . -name marker"))
        self.assertIn("native-marker", self.runline("what marker"))
        self.assertEqual(self.requests(), [])

    def test_disabled_and_multiline_paste(self):
        text = "find .\ntouch never"
        self.z.send("\x1b[200~" + text + "\x1b[201~" + PREVIEW)
        self.z.expect_exact("Zshart preview needs a single line")
        self.check_buffer(text)
        self.runline("_za_disabled=1")
        self.z.send("find files" + PREVIEW)
        self.z.expect_exact("Zshart is disabled")
        self.check_buffer("find files")
        self.assertFalse((self.d / "never").exists())
        self.assertEqual(self.requests(), [])

    def test_partial_acceptance(self):
        # Simulate accepting one word while the rest stays in POSTDISPLAY.
        self.runline(
            "_partial() { LBUFFER+=' files'; POSTDISPLAY=' tomorrow'; }; "
            "zle -N _partial; bindkey '^X^P' _partial"
        )
        self.z.send("find\x18\x10")
        self.check_buffer("find files")
        self.assertEqual(self.requests(), [])

    def test_literal_buffer_and_cursor(self):
        text = """find "my notes" *.txt $(touch never)"""
        self.z.send(text + "\x02" + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.z.sendline("n")
        self.z.expect_exact("READY> ")
        self.check_buffer(text, len(text) - 1)
        self.assertFalse((self.d / "never").exists())
        self.assertEqual(self.requests(), [text])

    def test_edit_requires_another_preview(self):
        text = "find my reports"
        self.z.send(text + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.z.sendline("e")
        self.z.expect_exact("READY> ")
        self.z.send(" please" + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.z.sendline("y")
        self.z.expect_exact("READY> ")
        self.assertIn(str(self.d), self.z.before)
        self.check_buffer("")
        self.assertEqual(self.requests(), [text, text + " please"])

    def test_private_buffer(self):
        text = "set DEMO=example"
        self.z.send(text + PREVIEW)
        self.z.expect_exact("private or unsupported preview request")
        self.z.expect_exact("READY> ")
        self.check_buffer(text)
        self.assertEqual(self.requests(), [])

    def test_suggestion_only(self):
        self.runline("export ZSHART_SUGGESTIONS=on")
        self.predict("mkdir newfolder")
        text = "create newfolder"
        self.z.send(text + PREVIEW)
        self.z.expect_exact("READY> ")
        self.assertIn("mkdir newfolder", self.z.before)
        self.check_buffer(text)
        self.assertFalse((self.d / "newfolder").exists())
        self.assertEqual(self.requests(), [text])

    def test_local_clock_preview(self):
        self.z.send("time in china" + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.assertIn("local inspection", self.z.before)
        self.z.sendline("n")
        self.z.expect_exact("READY> ")
        self.check_buffer("time in china")
        self.assertEqual(self.requests(), [])

    def test_local_directory(self):
        (self.d / "my docs").mkdir()
        self.z.send("go into my docs" + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.assertIn("Provider: 'local'", self.z.before)
        self.assertIn("cd -- './my docs'", self.z.before)
        self.z.sendline("y")
        self.z.expect_exact("READY> ")
        self.assertIn("/my docs", self.runline("pwd"))
        self.assertEqual(self.requests(), [])

    def test_stale_target(self):
        target = self.d / "marker"
        target.write_text("before")
        self.predict("rm marker")
        text = "remove marker"
        self.z.send(text + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.assertIn("Provider: 'gpupipeline'", self.z.before)
        self.assertIn("Risk: approval required", self.z.before)
        self.assertIn("/bin/rm marker", self.z.before)
        target.write_text("changed before approval")
        self.z.sendline("y")
        self.z.expect_exact("READY> ")
        self.assertIn("request cancelled", self.z.before)
        self.check_buffer(text)
        self.assertEqual(target.read_text(), "changed before approval")
        self.assertEqual(self.requests(), [text])

    def test_interrupt(self):
        self.z.send("find something" + PREVIEW)
        self.z.expect_exact(CHOICE)
        self.z.sendcontrol("c")
        self.z.expect_exact("READY> ")
        self.assertNotIn("Traceback", self.z.before)
        self.check_buffer("find something")
        self.assertEqual(self.requests(), ["find something"])
