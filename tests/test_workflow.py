import unittest
import zipfile
from unittest.mock import patch
import test_shell
import workflow


class Workflow(unittest.TestCase):
    setUp = test_shell.Shell.setUp
    start = test_shell.Shell.start
    runline = test_shell.Shell.runline

    def confirm(self):
        self.z.expect_exact("[y run / e edit / n cancel]")

    def begin(self):
        (self.d / "my draft.txt").write_text("two words\n")
        self.z.sendline(
            "zshart-plan copy 'my draft.txt' then count lines in 'new file'"
        )
        self.z.expect_exact("Destination name")
        self.z.sendline("new file")
        self.confirm()
        self.assertFalse((self.d / "new file").exists())

    def test_dependent(self):
        self.begin()
        self.z.sendline("y")
        self.confirm()
        self.assertEqual((self.d / "new file").read_text(), "two words\n")
        self.z.sendline("not quite")
        self.z.expect_exact("Replacement step")
        self.z.sendline("count words in new file")
        self.confirm()
        self.assertIn("/usr/bin/wc -w", self.z.before)
        out = self.runline("y")
        self.assertIn("2 new file", out)
        self.assertIn("Completed 2/2", out)
        self.assertFalse((self.d / "requests").exists())

    def test_cancel(self):
        self.begin()
        self.z.sendline("y")
        self.confirm()
        self.assertIn("Stopped after 1", self.runline("n"))
        self.assertTrue((self.d / "new file").exists())
        self.assertIn("normal", self.runline("print normal"))

    def test_target_change(self):
        self.begin()
        (self.d / "my draft.txt").write_text("different")
        self.assertIn("target or working directory changed", self.runline("y"))
        self.assertFalse((self.d / "new file").exists())

    def test_second_shell_disables(self):
        self.begin()
        original = self.z
        self.start()
        self.assertIn("independent", self.runline("print independent"))
        self.runline("zshart-config disable")
        self.z = original
        self.assertIn("disabled", self.runline("y"))
        self.assertFalse((self.d / "new file").exists())

    def test_unsupported_and_controls(self):
        (self.d / "a").write_text("sample")
        for step in [
            "run arbitrary",
            "read a; touch changed",
            "read a > changed",
            "read $(touch changed)",
        ]:
            out = self.runline("zshart-plan '" + step + "' then copy a to changed")
            self.assertIn("Stopped after 0", out)
            self.assertFalse((self.d / "changed").exists())
        self.assertIn(
            "suggestions only",
            self.runline("ZSHART_SUGGESTIONS=on zshart-plan copy a to changed"),
        )
        self.assertFalse((self.d / "changed").exists())
        self.assertFalse((self.d / "requests").exists())

    def test_interrupt(self):
        self.begin()
        self.z.sendcontrol("c")
        self.z.expect_exact("READY> ")
        self.assertNotIn("Traceback", self.z.before)
        self.assertFalse((self.d / "new file").exists())

    def test_zip(self):
        with zipfile.ZipFile(self.d / "data.zip", "w") as z:
            z.writestr("my file", "text")
            z.writestr("$(touch changed)", "text")
        self.z.sendline("zshart-plan extract one file from data.zip")
        self.z.expect_exact("y list")
        self.z.sendline("y")
        self.z.expect_exact("Member name")
        self.z.sendline("my file")
        self.z.expect_exact("Destination name")
        self.assertIn("extraction unsupported", self.runline("chosen"))
        self.assertFalse((self.d / "chosen").exists())
        self.assertFalse((self.d / "changed").exists())

    def test_timeout(self):
        with patch.object(workflow.settings, "load", return_value={}):
            with self.assertRaisesRegex(workflow.Stop, "timed out"):
                workflow.prompt("never read", 0)
