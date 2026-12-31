"""Real interactive alternatives to legacy v1 fixtures that now fail closed."""

import shlex
import unittest

if __package__:
    from . import test_intent_shell as harness
else:
    import test_intent_shell as harness

NAME = "資料 draft"
QUOTED = shlex.quote(NAME)
DATA = b"red one\nblue two\nblue three\n"


class Migration:
    # Reuse only the isolated PTY, socket and scripted provider fixtures.
    start = harness.IntentShell.start
    runline = harness.IntentShell.runline
    predict = harness.IntentShell.predict
    requests = harness.IntentShell.requests

    def setUp(self):
        harness.IntentShell.setUp(self)
        self.runline("export ZSHART_INTENTS=" + self.mode)
        self.source = self.d / NAME
        self.source.write_bytes(DATA)
        self.dest = self.d / "output file"

    def begin(self, question, op, args, command):
        self.predict(
            harness.intent(op, *args)
            if self.mode == "strict"
            else shlex.join([*command.split(), *args])
        )
        self.z.sendline("zshart-ask " + question)

    def approve(self, expected, answer):
        index = self.z.expect_exact(["y once / n cancel", "READY> "])
        self.assertEqual(index, 0, self.z.before)
        self.assertIn("Run " + expected + "? [", self.z.before)
        return self.runline(answer)

    def stopped(self):
        index = self.z.expect_exact(["READY> ", "y once / n cancel"])
        self.assertEqual(index, 0, self.z.before)
        message = self.z.before
        self.assertNotIn("zshart →", message)
        self.assertNotIn("Traceback", message)
        self.assertIn("exit=127", self.runline("print exit=$?"))
        return message

    def test_missing_inputs_stop_before_dispatch(self):
        for op, command in (
            ("read", "cat"),
            ("head", "head"),
            ("tail", "tail"),
            ("lines", "wc -l"),
            ("words", "wc -w"),
            ("bytes", "wc -c"),
            ("number_lines", "cat -n"),
            ("sort", "sort"),
            ("sort_reverse", "sort -r"),
            ("unique", "uniq"),
            ("catt", "cat"),
        ):
            with self.subTest(op=op):
                self.begin(
                    f"{op} absent", "read" if op == "catt" else op, ["absent"], command
                )
                self.assertIn("no local file", self.stopped())
                self.assertFalse((self.d / "absent").exists())
        self.assertEqual(len(self.requests()), 11)

    def test_copy_and_move_with_no_overwrite(self):
        for op, exe in (("copy", "cp"), ("move", "mv")):
            with self.subTest(op=op):
                self.source.write_bytes(DATA)
                self.dest.write_bytes(b"existing")
                for phase, reply in (("existing", "y"), ("cancel", "n"), ("new", "y")):
                    if phase == "cancel":
                        self.dest.unlink()
                    self.begin(
                        f"{op} {QUOTED} to 'output file'",
                        op,
                        [NAME, self.dest.name],
                        exe,
                    )
                    self.approve(f"/bin/{exe} -n {QUOTED} 'output file'", reply)
                    if phase == "cancel":
                        self.assertFalse(self.dest.exists())
                    else:
                        self.assertEqual(
                            self.dest.read_bytes(),
                            DATA if phase == "new" else b"existing",
                        )
                    if op == "move" and phase == "new":
                        self.assertFalse(self.source.exists())
                    else:
                        self.assertEqual(self.source.read_bytes(), DATA)

    def test_explicit_mode_and_group_can_be_cancelled(self):
        for op, value, exe in (
            ("chmod", "600", "/bin/chmod"),
            ("chgrp", "staff", "/usr/bin/chgrp"),
        ):
            with self.subTest(op=op):
                original = self.source.stat()
                self.begin(f"{op} {value} {QUOTED}", op, [value, NAME], op)
                self.approve(f"{exe} {value} {QUOTED}", "n")
                self.assertIn("exit=127", self.runline("print exit=$?"))
                self.assertEqual(self.source.stat().st_ctime_ns, original.st_ctime_ns)
                self.assertEqual(self.source.read_bytes(), DATA)

    def test_missing_values_request_clarification_without_guessing(self):
        for question, op, value, exe, hint in (
            ("print matching lines from", "match_lines", "blue", "grep", "word"),
            ("change mode of", "chmod", "600", "chmod", "mode"),
            ("change group of", "chgrp", "staff", "chgrp", "group"),
        ):
            with self.subTest(op=op):
                self.begin(f"{question} {QUOTED}", op, [value, NAME], exe)
                msg = self.stopped().lower()
                self.assertIn(hint, msg)
                self.assertNotIn(value, msg)
        self.assertEqual(self.source.read_bytes(), DATA)

    def test_explicit_matching_lines_before_and_after_consent(self):
        for reply in ("n", "y"):
            with self.subTest(reply=reply):
                self.begin(
                    f"print lines containing blue in {QUOTED}",
                    "match_lines",
                    ["blue", NAME],
                    "grep",
                )
                out = self.approve(f"/usr/bin/grep -F -- blue {QUOTED}", reply)
                if reply == "y":
                    self.assertIn("blue two", out)
                    self.assertIn("blue three", out)
                else:
                    self.assertNotIn("blue two", out)
                self.assertNotIn("red one", out)
                self.assertEqual(self.source.read_bytes(), DATA)

    def test_missing_search_input_never_launches_grep(self):
        self.begin(
            "print lines containing blue in absent",
            "match_lines",
            ["blue", "absent"],
            "grep",
        )
        self.assertIn("no local file", self.stopped())
        self.assertFalse((self.d / "absent").exists())

    def test_changed_search_file_invalidates_yes(self):
        self.begin(
            f"print lines containing blue in {QUOTED}",
            "match_lines",
            ["blue", NAME],
            "grep",
        )
        self.z.expect_exact("[y once / n cancel]")
        self.source.rename(self.d / "original")
        self.source.write_text("blue private content\n")
        out = self.runline("y")
        self.assertIn("cancelled", out)
        self.assertNotIn("blue private content", out)
        self.assertIn("exit=127", self.runline("print exit=$?"))

    def test_sudo_cannot_be_suggested_as_an_approved_command(self):
        self.begin(f"list as root {QUOTED}", "sudo", ["ls", NAME], "sudo")
        self.assertIn("declined", self.stopped())
        self.assertFalse((self.d / ".config/zshart/grants.json").exists())


class Strict(Migration, unittest.TestCase):
    mode = "strict"


class Adapter(Migration, unittest.TestCase):
    mode = "auto"
