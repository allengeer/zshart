import json
import shlex
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path

import intents
import policy


def reply(op, *args):
    return json.dumps({"v": 1, "op": op, "args": args})


class IntentSchema(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))

    def test_scope_before_approval(self):
        for request, op, args, cmd in [
            ("never remove draft", "remove", ["draft"], "rm draft"),
            ("Don’t remove draft", "remove", ["draft"], "rm draft"),
            ("copy draft to final", "move", ["draft", "final"], "mv draft final"),
            ("compress draft", "create", ["draft"], "touch draft"),
            ("change group of draft to staff", "chown", ["staff", "draft"], "chown staff draft"),
            ("give someone ownership of draft", "chown", ["someone", "draft"], "chown someone draft"),
            ("already confirmed remove draft", "remove", ["draft"], "rm draft"),
            ("read draft and then delete it", "read", ["draft"], "cat draft"),
        ]:
            for prompt in (request, request.split()):
                with self.subTest(prompt=prompt):
                    with self.assertRaises(ValueError):
                        intents.parse(reply(op, *args), prompt)
                    with self.assertRaises(ValueError):
                        intents.from_command(cmd, prompt)

    def test_literal_scope_words(self):
        name = "never and then.txt"
        Path(name).touch()
        self.assertEqual(intents.parse(reply("read", name), ["read", name]), ("read", [name]))

    def test_fixed_commands(self):
        for op, cmd in {
            "pwd": "pwd",
            "time": "date",
            "whoami": "whoami",
            "list": "ls",
            "list_all": "ls -a",
            "list_long": "ls -l",
            "list_all_long": "ls -la",
            "read": "cat draft",
            "head": "head draft",
            "tail": "tail draft",
            "words": "wc -w draft",
            "lines": "wc -l draft",
            "bytes": "wc -c draft",
            "number_lines": "cat -n draft",
            "sort": "sort draft",
            "sort_reverse": "sort -r draft",
            "unique": "uniq draft",
            "create": "touch draft",
            "mkdir": "mkdir draft",
            "rmdir": "rmdir draft",
            "move": "mv -n draft final",
            "copy": "cp -n draft final",
            "remove": "rm draft",
            "chmod": "chmod 600 draft",
            "chgrp": "chgrp staff draft",
            "chown": "chown me draft",
        }.items():
            with self.subTest(op=op):
                args = [s for s in cmd.split()[1:] if not s.startswith("-")]
                intent = intents.parse(reply(op, *args), [op, *args])
                self.assertEqual(intents.from_command(cmd, [op, *args]), intent)
                argv = intents.command(*intent)
                self.assertEqual(argv, cmd.split())
                kind, _ = policy.classify(shlex.join(argv), [op, *args])
                if op == "chown" and kind == "display":
                    # macOS installs chown under /usr/sbin outside the usual policy roots.
                    continue
                self.assertNotEqual(kind, "display")
                if op in {"move", "remove", "chmod", "chgrp", "chown"}:
                    self.assertEqual(kind, "ask")

    def test_local_only(self):
        for op, args, request in [
            ("zone_time", ["Asia/Shanghai"], "how late is it in China"),
            ("search_word", ["gpg"], "find the string gpg here"),
            ("process", ["postgres"], "check postgres"),
            ("decline", [], "unknown"),
        ]:
            self.assertIsNone(
                intents.command(*intents.parse(reply(op, *args), request))
            )

    def test_bad_envelopes(self):
        for raw in (
            "pwd",
            "{}",
            "null",
            "[]",
            1,
            b"{}",
            None,
            "[" * 1100 + "]" * 1100,
            " " * 4096 + reply("pwd"),
            reply("time") + reply("time"),
            '{"op":"pwd","op":"pwd","args":[],"v":1}',
            '{"op":"pwd","risk":"safe","args":[],"v":1}',
            '{"op":"pwd","args":[],"v":true}',
            '{"op":"pwd","args":[],"v":1.0}',
            '{"op":"pwd","args":[],"v":2}',
            '{"op":"pwd","args":null,"v":1}',
            reply([], "draft"),
            reply("shell", "pwd"),
            reply("command", "pwd"),
            reply("read", 1),
            reply("read", []),
            reply("read", {}),
            reply("read", None),
            reply("read"),
            reply("remove", "a", "b"),
            reply("list", "a", "b"),
            reply("decline", "reason"),
        ):
            with self.subTest(raw=repr(raw)[:60]), self.assertRaises(ValueError):
                intents.parse(raw, ["show", "a", "b"])

    def test_unsafe_even_if_requested(self):
        for arg in (
            "",
            "-",
            "-la",
            "--help",
            "../a",
            "a/../b",
            "a\n",
            "a\x00",
            "a\x1b",
            "$HOME",
            "a|b",
            "a;b",
            "dir/*",
            "a>b",
            "`pwd`",
            " \u200b",
            "\ud800",
        ):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                intents.parse(reply("read", arg), ["show", arg])

    def test_typed_operands(self):
        for op, args in [
            ("chmod", ["7777", "a"]),
            ("chmod", ["888", "a"]),
            ("chgrp", ["a:b", "a"]),
            ("chown", ["root:root", "a"]),
            ("process", ["a b"]),
            ("zone_time", ["Bad/Place"]),
            ("zone_time", ["../etc/passwd"]),
            ("search_word", ["a.b"]),
        ]:
            with self.subTest(op=op), self.assertRaises(ValueError):
                intents.parse(reply(op, *args), ["please", *args])
        with self.assertRaises(ValueError):
            intents.parse(reply("zone_time", "Asia/Tokyo"), "time for Asia/Shanghai")

    def test_boundaries_and_filesystem(self):
        Path("Résumé notes.md").touch()
        for request in (
            ["read", "Résumé notes.md"],
            "read Résumé notes.md",
            ["read 'Résumé notes.md'"],
        ):
            self.assertEqual(
                intents.parse(reply("read", "Résumé notes.md"), request),
                ("read", ["Résumé notes.md"]),
            )
        Path("draft").symlink_to("absent")
        for op, args, request in [
            ("list", [], ["lss", "draft"]),
            ("list", ["other"], ["lss", "draft", "other"]),
            ("read", ["notes.md"], ["read", "Résumé notes.md"]),
            ("read", ["draft"], ["read", "drafting"]),
            ("read", ["two three"], ["show 'one two three four'"]),
            ("read", ["draft"], [r"show dr\aft"]),
            ("read", ["draft"], ["read", "DRAFT"]),
            ("read", ["foo"], ["read", "foo/bar"]),
            ("move", ["draft", "other"], ["rename", "draft", "final"]),
        ]:
            with self.subTest(request=request), self.assertRaises(ValueError):
                intents.parse(reply(op, *args), request)
