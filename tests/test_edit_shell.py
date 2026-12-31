"""Exercise the installed-style helper boundary in real interactive Zsh."""

import unittest
import test_shell


class EditShell(unittest.TestCase):
    setUp = test_shell.Shell.setUp
    start = test_shell.Shell.start
    runline = test_shell.Shell.runline
    predict = test_shell.Shell.predict

    def test_replace_and_undo(self):
        target = self.d / "my draft.md"
        original = b"apple apple\r\n"
        target.write_bytes(original)
        self.z.sendline("replace apple with pear in my draft.md")
        self.z.expect_exact("[first/all]")
        self.z.sendline("first")
        self.z.expect_exact("[y/N]")
        self.assertIn("pear", self.z.before)
        self.assertEqual(target.read_bytes(), original)
        self.runline("y")
        self.assertEqual(target.read_bytes(), b"pear apple\r\n")
        self.z.sendline("zshart-edit undo 'my draft.md'")
        self.z.expect_exact("[y/N]")
        self.runline("y")
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse((self.d / "requests").exists())

    def test_append_then_inference(self):
        target = self.d / "Résumé.txt"
        target.write_text("one\n")
        self.z.sendline("zshart-ask 'append localmarker to Résumé.txt'")
        self.z.expect_exact("[yes/no]")
        self.z.sendline("yes")
        self.z.expect_exact("[y/N]")
        self.runline("y")
        self.assertEqual(target.read_text(), "one\nlocalmarker\n")
        self.assertFalse((self.d / "requests").exists())
        self.predict("pwd")
        self.runline("zzpath")
        self.assertNotIn("localmarker", (self.d / "requests").read_text())

    def test_cancel_save(self):
        source = self.d / "source.txt"
        source.write_text("one\n")
        self.z.sendline("zshart-edit save one two source.txt 'new draft.txt'")
        self.z.expect_exact("[first/all]")
        self.z.sendline("all")
        self.z.expect_exact("[y/N]")
        self.runline("n")
        self.assertFalse((self.d / "new draft.txt").exists())
        self.assertEqual(source.read_text(), "one\n")
        self.assertFalse((self.d / "requests").exists())

    def test_ambiguous_request(self):
        self.assertIn("Use zshart-edit", self.runline("append to a to b to c"))
        self.assertFalse((self.d / "requests").exists())
