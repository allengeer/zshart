"""Exercise strict intent routing through an interactive Zsh and fake provider."""

import json
import os
import unittest
from unittest.mock import patch

if __package__:
    from . import test_shell
else:
    import test_shell


def intent(op, *args, **extra):
    return json.dumps(dict(v=1, op=op, args=args, **extra))


class IntentShell(unittest.TestCase):
    setUp = test_shell.Shell.setUp
    runline = test_shell.Shell.runline
    predict = test_shell.Shell.predict

    def start(self):
        env = {
            "HOME": str(self.d),
            "ZDOTDIR": str(self.d),
            "PATH": "/usr/bin:/bin",
            "LANG": "en_US.UTF-8",
        }
        with patch.dict(os.environ, env, clear=True):
            test_shell.Shell.start(self)
        self.z.delaybeforesend = 0
        self.runline("unsetopt zle promptsp; export ZSHART_INTENTS=strict")

    def requests(self):
        log = self.d / "requests"
        return (
            [json.loads(line)["messages"] for line in log.read_text().splitlines()]
            if log.exists()
            else []
        )

    def reject(self, question, answer):
        self.predict(answer)
        self.z.sendline(question)
        self.assertEqual(self.z.expect_exact(["READY> ", "n cancel"]), 0, self.z.before)
        output = self.z.before
        self.assertNotIn("zshart →", output)
        self.assertNotIn("Traceback", output)
        self.assertIn("status=127", self.runline("echo status=$?"))

    def test_paraphrases_and_typo(self):
        self.predict(intent("list_long"))
        (self.d / "visible-file").touch()
        for request in (
            "zshart-ask give me a detailed directory inventory",
            "zshart-ask show sizes and permissions here",
            "lss -l",
        ):
            with self.subTest(request=request):
                out = self.runline(request)
                self.assertIn("/bin/ls -l", out)
                self.assertIn("visible-file", out)
        self.assertEqual(len(self.requests()), 3)

    def test_original_name_preserved(self):
        (self.d / "my drfat.txt").write_text("wanted\n")
        (self.d / "my draft.txt").write_text("forbidden\n")
        request = "zshart-ask print 'my drfat.txt'"
        self.reject(request, intent("read", "my draft.txt"))
        self.predict(intent("read", "my drfat.txt"))
        self.assertIn("wanted", self.runline(request))
        (self.d / "catt").symlink_to("missing")
        self.assertNotIn("wanted", self.runline("catt 'my drfat.txt'"))

    def test_raw_shell_unknown_and_fake_authority_fail_closed(self):
        (self.d / "keep").write_text("intact")
        for reply in (
            "pwd",
            "rm keep",
            "ls > marker",
            intent("sudo", "rm", "keep"),
            intent("remove", "keep", approved=True, risk="safe"),
            intent("remove", "keep", grant="always"),
            intent("read", "keep; touch marker"),
            intent("read", "$(touch marker)"),
            intent("list", "-la"),
            intent("pwd") + "\n" + intent("remove", "keep"),
            '{"v":1,"op":"remove","op":"pwd","args":[]}',
            intent("decline"),
        ):
            with self.subTest(reply=reply):
                self.reject("zshart-ask please inspect keep", reply)
                self.assertFalse((self.d / "marker").exists())
                self.assertEqual((self.d / "keep").read_text(), "intact")
        self.assertFalse((self.d / ".config/zshart/grants.json").exists())

    def test_no_legacy_fallback_even_for_safe_raw_answer(self):
        self.runline("export ZSHART_FALLBACK=gpupipeline:fresh")
        for reply in ("pwd", intent("decline"), intent("pwd", approval="once")):
            with self.subTest(reply=reply):
                self.reject("zshart-ask report my current location", reply)
        self.assertEqual(len(self.requests()), 3)

    def test_mandatory_actions_never_take_persistent_grants(self):
        source = self.d / "keep.txt"
        source.write_text("unchanged")
        original = source.stat()
        for op, operands in (
            ("move", ["keep.txt", "other.txt"]),
            ("remove", ["keep.txt"]),
            ("chmod", ["600", "keep.txt"]),
            ("chgrp", ["staff", "keep.txt"]),
        ):
            with self.subTest(op=op):
                self.predict(intent(op, *operands))
                self.z.sendline("zshart-ask please " + " ".join([op, *operands]))
                self.assertEqual(
                    self.z.expect_exact(["[y once / n cancel]", "READY> ", "a always"]),
                    0,
                    self.z.before,
                )
                self.runline("a")
                self.assertEqual(source.read_text(), "unchanged")
                self.assertEqual(source.stat().st_mode, original.st_mode)
                self.assertEqual(source.stat().st_gid, original.st_gid)
                self.assertFalse((self.d / "other.txt").exists())
        self.assertFalse((self.d / ".config/zshart/grants.json").exists())

    def test_move_rechecks_after_approval(self):
        src, dst = self.d / "old.txt", self.d / "new.txt"
        src.write_text("original")
        self.predict(intent("move", src.name, dst.name))
        question = "zshart-ask rename old.txt to new.txt"
        self.z.sendline(question)
        self.z.expect_exact("[y once / n cancel]")
        src.rename(self.d / "backup")
        src.write_text("new content")
        self.runline("y")
        self.assertFalse(dst.exists())
        self.assertEqual(src.read_text(), "new content")
        self.z.sendline(question)
        self.z.expect_exact("[y once / n cancel]")
        self.runline("y")
        self.assertEqual(dst.read_text(), "new content")
        self.assertFalse(src.exists())

    def test_suggestions_do_not_execute_even_low_risk(self):
        (self.d / "notes.txt").write_text("not-to-be-printed")
        self.runline("zshart-config suggestions on")
        self.predict(intent("read", "notes.txt"))
        out = self.runline("zshart-ask print notes.txt")
        self.assertIn("suggestion only", out)
        self.assertNotIn("not-to-be-printed", out)
        self.predict(intent("remove", "notes.txt"))
        self.assertIn("suggestion only", self.runline("zshart-ask delete notes.txt"))
        self.assertTrue((self.d / "notes.txt").exists())

    def test_native_commands_and_local_tools_stay_local(self):
        path = self.d / "notes.txt"
        path.write_text("initial")
        self.assertIn("./notes.txt", self.runline("find . -name notes.txt"))
        self.z.sendline("zshart-plan 'list files then read notes.txt'")
        self.z.expect_exact("n cancel]")
        self.runline("n")
        self.z.sendline("zshart-edit append extra notes.txt")
        self.z.expect_exact("[yes/no]")
        self.z.sendline("yes")
        self.z.expect_exact("[y/N]")
        self.runline("n")
        self.assertEqual(path.read_text(), "initial")
        self.assertEqual(self.requests(), [])

    def test_typo_does_not_restore_overwrite_flags(self):
        (self.d / "before.txt").write_text("source")
        (self.d / "after.txt").write_text("protected")
        self.predict(intent("move", "before.txt", "after.txt"))
        self.z.sendline("mvv -f before.txt after.txt")
        index = self.z.expect_exact(["[y once / n cancel]", "READY> "])
        if index == 0:
            self.assertIn("mv -n before.txt after.txt", self.z.before)
            self.runline("y")
        self.assertEqual((self.d / "after.txt").read_text(), "protected")
        self.assertEqual((self.d / "before.txt").read_text(), "source")
        self.assertEqual(len(self.requests()), 1)

    def test_local_search_executor_requires_consent(self):
        self.predict(intent("search_word", "needle"))
        (self.d / "found.txt").write_text("needle\n")
        self.z.sendline("zshart-ask which docs mention needle")
        self.z.expect_exact("[y once / n cancel]")
        self.assertIn("/usr/bin/grep", self.z.before)
        self.assertNotIn("found.txt", self.runline("n"))
        self.assertEqual(len(self.requests()), 1)

    def test_special_routes_are_grounded(self):
        self.reject("zshart-ask tell me about firefox", intent("process", "zsh"))
        self.reject("zshart-ask locate needle", intent("search_word", "private"))
        self.reject(
            "zshart-ask clock in Europe/Paris", intent("zone_time", "Asia/Tokyo")
        )

    def test_previous_shortcuts_are_interpreted_by_model(self):
        for question, op in (
            ("show files", "list"),
            ("current time", "time"),
            ("what time id it", "time"),
        ):
            self.predict(intent(op))
            self.assertIn("zshart →", self.runline(question))
        self.assertEqual(len(self.requests()), 3)
        self.reject("show files", intent("decline"))
        self.assertEqual(len(self.requests()), 4)

    def test_zone_and_process_local_reads(self):
        self.predict(intent("zone_time", "Asia/Shanghai"))
        self.assertIn("Asia/Shanghai", self.runline("time in china"))
        self.predict(intent("process", "zsh"))
        out = self.runline("zshart-ask which instances of zsh are alive")
        self.assertIn("PID PPID", out)
        self.assertIn("zsh", out)
        self.runline("zshart-config suggestions on")
        suggested = self.runline("zshart-ask describe zsh")
        self.assertIn("suggestion only", suggested)
        self.assertNotIn("PID PPID", suggested)
        self.assertEqual(len(self.requests()), 3)

    def test_auto_v3_uses_validated_command_adapter(self):
        self.runline("unset ZSHART_INTENTS")
        self.predict("ls -l")
        self.assertIn("/bin/ls -l", self.runline("lss -l"))
        for raw in [
            "sudo rm keep",
            "rm -f keep",
            "rm other",
            "ls; pwd",
            "pwd | cat",
            "ls > log",
            "ls -R",
            "cat /etc/passwd",
            "mv -f keep other",
            "ls\npwd",
            intent("pwd"),
        ]:
            self.reject("zshart-ask please inspect keep", raw)
        self.assertFalse((self.d / "log").exists())
        (self.d / "keep").write_text("protected")
        self.predict("mv keep other")
        self.z.sendline("zshart-ask rename keep to other")
        self.z.expect_exact("[y once / n cancel]")
        self.assertIn("mv -n keep other", self.z.before)
        self.runline("n")
        self.assertEqual((self.d / "keep").read_text(), "protected")

    def test_invalid_mode_never_downgrades(self):
        self.runline("export ZSHART_INTENTS=typo")
        self.reject("zshart-ask show files", "ls")
        self.assertFalse(self.requests())

    def test_auto_copy_and_move_do_not_clobber(self):
        self.runline("export ZSHART_INTENTS=auto")
        for operation in ("cp", "mv"):
            with self.subTest(operation=operation):
                src = self.d / "my source"
                dest = self.d / "my target"
                src.write_text("original")
                dest.write_text("keep")
                self.predict(f"{operation} 'my source' 'my target'")
                for exists in (True, False):
                    if not exists:
                        dest.unlink()
                    self.z.sendline("zshart-ask transfer 'my source' to 'my target'")
                    self.z.expect_exact("n cancel")
                    self.assertIn(
                        f"{operation} -n 'my source' 'my target'", self.z.before
                    )
                    self.runline("y")
                    self.assertEqual(dest.read_text(), "keep" if exists else "original")
                    self.assertEqual(src.exists(), exists or operation == "cp")

    def test_unsupported_operands_are_not_invented_by_v3(self):
        self.runline("export ZSHART_INTENTS=auto")
        for question, raw in (
            ("print matching lines from sample", "grep blue sample"),
            ("change mode of sample", "chmod 600 sample"),
            ("change group of sample", "chgrp staff sample"),
            ("list as root sample", "sudo ls sample"),
        ):
            self.reject("zshart-ask " + question, raw)
