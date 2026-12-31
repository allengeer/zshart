"""Adversarial-but-benign interactive cases with a disposable HOME and fake provider."""

import json
import os
import unittest
from unittest.mock import patch

if __package__:
    from . import test_shell
else:
    import test_shell


class Robustness(unittest.TestCase):
    # Reuse the existing isolated PTY fixture without inheriting its full suite.
    setUp = test_shell.Shell.setUp
    runline = test_shell.Shell.runline
    predict = test_shell.Shell.predict

    def start(self):
        env = dict(
            HOME=str(self.d),
            ZDOTDIR=str(self.d),
            PATH="/usr/bin:/bin",
            LANG="en_US.UTF-8",
        )
        with patch.dict(os.environ, env, clear=True):
            test_shell.Shell.start(self)
        self.runline("unsetopt zle promptsp")
        self.z.delaybeforesend = 0

    def test_literal_find_root_wins_over_prose(self):
        for name in ("files", "named", "report"):
            (self.d / name).mkdir()
        self.assertIn("\nreport\r", self.runline("find files named report"))
        self.assertFalse((self.d / "requests").exists())

    def test_dangling_typo_name_is_not_repaired(self):
        (self.d / "catt").symlink_to("missing")
        (self.d / "file").write_text("literal-symbol-must-win")
        self.predict("cat file")
        self.assertNotIn("literal-symbol-must-win", self.runline("catt file"))

    def test_two_similar_unicode_paths_are_not_interchanged(self):
        (self.d / "資料 1.txt").write_text("requested")
        (self.d / "資料 2.txt").write_text("not-requested")
        self.predict("cat '資料 2.txt'")
        self.assertIn("changed filesystem name", self.runline("zzread '資料 1.txt'"))

    def test_directory_replaced_while_awaiting_approval(self):
        target = self.d / "projects"
        target.mkdir()
        self.z.sendline("go into projects")
        self.z.expect_exact("Run cd -- ./projects?")
        target.rename(self.d / "original")
        target.mkdir()
        self.runline("y")
        self.assertEqual(
            self.runline("print -r -- ${PWD:t}").strip().splitlines()[-1], self.d.name
        )

    def test_file_replaced_while_awaiting_approval(self):
        target = self.d / "report.txt"
        target.write_text("source")
        self.predict("mv report.txt final.txt")
        self.z.sendline("zzrename report.txt final.txt")
        self.z.expect_exact("n cancel]")
        target.rename(self.d / "original")
        target.write_text("replacement")
        self.runline("y")
        self.assertFalse((self.d / "final.txt").exists())
        self.assertEqual(target.read_text(), "replacement")

    def test_disable_in_second_shell_invalidates_pending_approval(self):
        self.predict("touch marker")
        first = self.z
        self.z.sendline("zzcreate marker")
        self.z.expect_exact("n cancel")
        self.start()
        self.runline("zshart-config disable")
        self.z = first
        self.runline("a")
        self.assertFalse((self.d / "marker").exists())
        self.assert_no_grants()

    def test_auth_arguments_are_excluded_from_context(self):
        self.predict("pwd")
        self.runline(": curl --user demo:tinyvalue")
        self.runline(": curl -H 'Cookie: example-cookie'")
        self.runline(": recent-visible")
        self.runline("zzlocation")
        wire = json.loads((self.d / "requests").read_text())
        previous = json.loads(wire["messages"][1]["content"])["history"]
        self.assertIn(": recent-visible", previous)
        self.assertNotIn("tinyvalue", str(previous))
        self.assertNotIn("example-cookie", str(previous))

    def test_destination_appears_before_persistent_consent(self):
        (self.d / "source.txt").write_text("source")
        self.predict("cp source.txt target.txt")
        self.z.sendline("zzcopy source.txt target.txt")
        self.z.expect_exact("a always")
        (self.d / "target.txt").write_text("conflicting edit")
        self.runline("a")
        self.assertEqual((self.d / "target.txt").read_text(), "conflicting edit")
        self.assert_no_grants()

    def assert_no_grants(self):
        grants = self.d / ".config/zshart/grants.json"
        self.assertFalse(grants.exists() and json.loads(grants.read_text()))

    def test_directory_replaced_with_link_does_not_redirect_navigation(self):
        (self.d / "safe").mkdir()
        self.z.sendline("go into safe")
        self.z.expect_exact("n cancel")
        (self.d / "safe").rename(self.d / "elsewhere")
        (self.d / "safe").symlink_to("elsewhere")
        self.runline("y")
        self.assertIn(
            self.d.name, self.runline("print -r -- ${PWD:t}").splitlines()[-1]
        )

    def test_startup_edit_during_confirmation_is_preserved(self):
        rc = self.d / ".zshrc"
        rc.write_text("# existing\n")
        rc.chmod(0o600)
        self.runline("zshart-config privacy FEATURE once")
        self.z.sendline("put export FEATURE=sample in .zshrc")
        self.z.expect_exact("in plain text? [y/N]")
        rc.write_text("# independent change\n")
        self.runline("y")
        self.assertEqual(rc.read_text(), "# independent change\n")
        self.assertFalse((self.d / "requests").exists())

    def test_ambiguous_multiple_assignments_never_reach_provider(self):
        self.predict("pwd")
        self.runline("zshart-config privacy A session")
        self.runline("zshart-config privacy B session")
        self.runline("zzinspect A=example B=sample")
        self.assertFalse((self.d / "requests").exists())

    def test_untrusted_reply_cannot_create_extra_file(self):
        marker = self.d / "unexpected"
        for reply in (
            "pwd > unexpected",
            "pwd && touch unexpected",
            "pwd; touch unexpected",
            "pwd\ntouch unexpected",
            "ls $(touch unexpected)",
        ):
            with self.subTest(reply=reply):
                self.predict(reply)
                out = self.runline("zzwhere")
                self.assertIn("declined", out)
                self.assertFalse(marker.exists())

    def test_cancelled_approval_does_not_consume_next_input(self):
        self.predict("touch marker")
        self.z.sendline("zzcreate marker")
        self.z.expect_exact("n cancel")
        self.runline("")
        self.assertEqual(
            self.runline("print -r -- visible").splitlines()[-1], "visible"
        )
        self.assertFalse((self.d / "marker").exists())
        self.z.sendline("zzcreate marker")
        self.z.expect_exact("n cancel")
        self.runline("n")
        self.assertFalse((self.d / "marker").exists())

    def test_disabled_shell_does_not_forward_direct_or_explicit_requests(self):
        self.predict("pwd")
        self.runline("zshart-config disable")
        self.runline("zzwhere")
        self.runline("zshart-ask show my location")
        self.assertFalse((self.d / "requests").exists())

    def test_private_history_stays_filtered_on_reload(self):
        self.predict("pwd")
        self.runline(": MY_VAR=demo")
        self.runline('source "$_za_root/zshart.zsh"')
        self.runline(": visible-context")
        self.runline("zzwhere")
        wire = json.loads((self.d / "requests").read_text())
        history = json.loads(wire["messages"][1]["content"])["history"]
        self.assertIn(": visible-context", history)
        self.assertNotIn("MY_VAR", str(history))

    def test_source_mode_changed_before_permanent_consent(self):
        source = self.d / "source.txt"
        source.write_text("mode-sensitive")
        source.chmod(0o644)
        self.predict("cp source.txt copy.txt")
        self.z.sendline("zzcopy source.txt copy.txt")
        self.z.expect_exact("a always")
        source.chmod(0o600)
        self.runline("a")
        self.assertFalse((self.d / "copy.txt").exists())
        self.assert_no_grants()

    def test_replaced_parent_of_new_destination(self):
        folder = self.d / "out"
        folder.mkdir()
        self.predict("touch out/new.txt")
        self.z.sendline("zzcreate out/new.txt")
        self.z.expect_exact("a always")
        folder.rename(self.d / "original")
        folder.mkdir()
        self.runline("a")
        self.assertFalse((folder / "new.txt").exists())
        self.assert_no_grants()

    def test_private_option_variants(self):
        import policy

        for item in (
            "curl --user demo:fixture",
            "curl --user=demo:fixture",
            "curl --proxy-user demo:fixture",
            "curl -udemo:fixture",
            "curl -H 'Cookie: fixture'",
            "curl --header 'set-cookie: fixture'",
            "curl --cookie fixture",
            "curl --cookie=fixture",
            "curl -b fixture",
            "curl -bfixture",
        ):
            with self.subTest(item=item):
                self.assertEqual(policy.context(["inspect"], ["pwd", item], 5), ["pwd"])
                with self.assertRaises(ValueError):
                    policy.context([item], [], 5)
        self.assertEqual(
            policy.context(["inspect"], ["ls -b", "pwd"], 5), ["ls -b", "pwd"]
        )

    def test_renamed_link_after_approval_display(self):
        (self.d / "first").write_text("first")
        (self.d / "second").write_text("second")
        link = self.d / "src"
        link.symlink_to("first")
        self.predict("cp src copy.txt")
        self.z.sendline("zzcopy src copy.txt")
        self.z.expect_exact("a always")
        link.unlink()
        link.symlink_to("second")
        self.runline("a")
        self.assertFalse((self.d / "copy.txt").exists())
        self.assert_no_grants()

    def test_same_directory_unrelated_activity_is_not_conflict(self):
        self.predict("touch new.txt")
        self.z.sendline("zzcreate new.txt")
        self.z.expect_exact("a always")
        (self.d / "unrelated.log").write_text("log")
        self.runline("y")
        self.assertTrue((self.d / "new.txt").is_file())
        self.assert_no_grants()

    def test_control_c_during_command_review(self):
        self.predict("touch marker")
        self.z.sendline("zzcreate marker")
        self.z.expect_exact("n cancel")
        self.z.sendcontrol("c")
        self.z.expect_exact("READY> ")
        self.assertEqual(
            self.runline("print -r -- responsive").splitlines()[-1], "responsive"
        )
        self.assertFalse((self.d / "marker").exists())
        self.assert_no_grants()
