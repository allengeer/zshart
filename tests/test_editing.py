"""Exercise the local editor with real files and a scripted approval terminal."""

import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import editing
import settings


class Editing(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {"HOME": str(home)}, clear=True))
        self.work = home / "working directory"
        self.work.mkdir(mode=0o700)
        self.enterContext(contextlib.chdir(self.work))
        self.recovery = home / ".config/zshart/undo"
        self.file = Path("Résumé draft.txt")
        self.original = "apple apple\r\ncafé\r\n".encode()
        self.file.write_bytes(self.original)
        self.file.chmod(0o640)
        self.replace = ["replace", "apple", "pear", self.file.name]
        self.undo = ["undo", self.file.name]
        self.enterContext(
            patch("providers.infer", side_effect=AssertionError("inference"))
        )

    def invoke(self, args, *answers, status=0):
        replies = iter(answers)
        stream = io.StringIO()
        self.prompts = []

        def respond(label, deadline):
            self.prompts.append((label, stream.getvalue()))
            answer = next(replies, None)
            self.assertIsNotNone(answer, f"Unexpected prompt {label!r}")
            return answer() if callable(answer) else answer

        with (
            patch.object(editing, "prompt", respond),
            contextlib.redirect_stderr(stream),
            contextlib.redirect_stdout(stream),
        ):
            actual = editing.run(args)
        self.assertEqual(actual, status, stream.getvalue())
        return stream.getvalue()

    @staticmethod
    def snapshot(path):
        st = path.stat()
        return (path.read_bytes(), st.st_ino, st.st_mode, st.st_mtime_ns)

    def test_preview_then_replace_all_and_undo(self):
        before = self.snapshot(self.file)

        def inspect():
            self.assertEqual(before, self.snapshot(self.file))
            label, preview = self.prompts[-1]
            self.assertIn("Apply", label)
            self.assertIn("draft.txt", preview)
            self.assertIn("apple apple", preview)
            self.assertIn("pear pear", preview)
            self.assertIn("2", preview)
            return "y"

        self.invoke(self.replace, "all", inspect)
        self.assertEqual(
            self.file.read_bytes(), self.original.replace(b"apple", b"pear")
        )
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o640)
        self.assertTrue(self.recovery.is_dir())
        self.assertTrue(any(self.recovery.iterdir()))
        for entry in [self.recovery, *self.recovery.rglob("*")]:
            self.assertFalse(entry.is_symlink())
            self.assertEqual(entry.stat().st_mode & 0o077, 0)
        self.invoke(self.undo, "y")
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o640)

    def test_replace_first_is_literal(self):
        self.file.write_bytes(b"a.b axb a.b")
        self.invoke(["replace", "a.b", "x", self.file.name], "first", "y")
        self.assertEqual(self.file.read_bytes(), b"x axb a.b")

    def test_append_crlf_and_empty_file(self):
        append = ["append", "hello", self.file.name]
        self.invoke(append, "yes", "y")
        self.assertEqual(self.file.read_bytes(), self.original + b"hello\r\n")
        empty = Path("empty")
        empty.touch()
        self.invoke(["append", "hello", empty.name], "no", "y")
        self.assertEqual(empty.read_bytes(), b"hello")

    def test_save_without_overwrite_and_undo(self):
        dest = Path("new copy.txt")
        save = ["save", *self.replace[1:], dest.name]
        before = self.snapshot(self.file)
        self.invoke(save, "all", "y")
        self.assertEqual(dest.read_bytes(), self.original.replace(b"apple", b"pear"))
        after = self.snapshot(dest)
        self.invoke(save, "all", "y", status=127)
        self.assertEqual(after, self.snapshot(dest))
        self.invoke(["undo", dest.name], "y")
        self.assertFalse(dest.exists())
        self.assertEqual(before, self.snapshot(self.file))

    def test_destination_appears_after_preview(self):
        dest = Path("new.txt")

        def race():
            dest.write_bytes(b"someone else's work")
            return "y"

        self.invoke(["save", *self.replace[1:], dest.name], "all", race, status=127)
        self.assertEqual(dest.read_bytes(), b"someone else's work")

    def test_decline_and_suggestion_mode(self):
        before = self.snapshot(self.file)
        self.invoke(self.replace, "first", "n", status=127)
        self.assertEqual(before, self.snapshot(self.file))
        with patch.dict(os.environ, ZSHART_SUGGESTIONS="on"):
            self.invoke(self.replace, "all", "y", status=127)
            self.assertFalse(any("Apply" in label for label, _ in self.prompts))
        self.assertEqual(before, self.snapshot(self.file))
        self.assertFalse(self.recovery.exists())

    def test_disable_while_waiting(self):
        before = self.snapshot(self.file)

        def disable():
            settings.update(disabled=True)
            return "y"

        self.invoke(self.replace, "all", disable, status=127)
        self.assertEqual(before, self.snapshot(self.file))

    def test_no_match_and_read_only(self):
        before = self.snapshot(self.file)
        self.invoke(["replace", "absent", "x", self.file.name], "all", status=127)
        self.assertEqual(before, self.snapshot(self.file))
        self.file.chmod(0o440)
        before = self.snapshot(self.file)
        self.invoke(self.replace, "first", "y", status=127)
        self.assertEqual(before, self.snapshot(self.file))

    def test_invalid_encodings_and_binary(self):
        for data in (b"apple\0text", b"apple\xff"):
            with self.subTest(data=data):
                self.file.write_bytes(data)
                before = self.snapshot(self.file)
                self.invoke(self.replace, "all", "y", status=127)
                self.assertEqual(before, self.snapshot(self.file))

    def test_link_and_special_file_rejection(self):
        Path("alias").symlink_to(self.file)
        os.link(self.file, "linked")
        os.mkfifo("pipe")
        for name in ("alias", "linked", "pipe", ".", "../outside"):
            with self.subTest(name=name):
                self.invoke(["append", "test", name], "yes", "y", status=127)
        self.assertTrue(Path("alias").is_symlink())
        self.assertTrue(Path("pipe").is_fifo())
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertEqual(Path("linked").read_bytes(), self.original)

    def test_symlink_swap_after_preview(self):
        other = Path("other")
        other.write_bytes(self.original)
        before = self.snapshot(other)

        def swap():
            self.file.unlink()
            self.file.symlink_to(other)
            return "y"

        self.invoke(self.replace, "all", swap, status=127)
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(before, self.snapshot(other))

    def test_same_size_content_change_with_restored_mtime(self):
        st = self.file.stat()
        changed = self.original.replace(b"apple", b"grape")

        def overwrite():
            self.file.write_bytes(changed)
            os.utime(self.file, ns=(st.st_atime_ns, st.st_mtime_ns))
            return "y"

        self.invoke(self.replace, "all", overwrite, status=127)
        self.assertEqual(self.file.read_bytes(), changed)

    def test_undo_after_newer_edits(self):
        self.invoke(self.replace, "all", "y")
        self.file.write_bytes(b"subsequent changes")
        before = self.snapshot(self.file)
        self.invoke(self.undo, "y", status=127)
        self.assertEqual(before, self.snapshot(self.file))

    def test_interrupt_before_atomic_replace(self):
        before = self.snapshot(self.file)
        replace = os.replace
        interrupted = []

        def fail_commit(src, dst, **kwargs):
            if Path(dst).name == self.file.name:
                interrupted.append(dst)
                raise KeyboardInterrupt
            return replace(src, dst, **kwargs)

        with patch("editing.os.replace", fail_commit):
            self.invoke(self.replace, "all", "y", status=130)
        self.assertTrue(interrupted)
        self.assertEqual(before, self.snapshot(self.file))
        self.assertEqual(list(Path(".").iterdir()), [self.file])

    def test_batch_requires_separate_approvals(self):
        second = Path("second")
        second.write_bytes(self.original)
        before = self.snapshot(second)
        self.invoke([*self.replace, second.name], "all", "y", "n", status=127)
        self.assertEqual(
            self.file.read_bytes(), self.original.replace(b"apple", b"pear")
        )
        self.assertEqual(before, self.snapshot(second))
        self.assertIn(second.name, self.prompts[-1][1])

    def test_save_declines_changed_source(self):
        dest = Path("changed.txt")

        def race():
            self.file.write_bytes(b"replacement source")
            return "y"

        self.invoke(["save", *self.replace[1:], dest.name], "all", race, status=127)
        self.assertFalse(dest.exists())
        self.assertEqual(self.file.read_bytes(), b"replacement source")

    def test_bounded_preview(self):
        self.file.write_bytes(b"apple " * 8000)
        before = self.snapshot(self.file)
        output = self.invoke(self.replace, "all", "n", status=127)
        self.assertIn("8000", output)
        self.assertLess(len(output), 16000)
        self.assertEqual(before, self.snapshot(self.file))

    def test_undo_decline_and_change_during_prompt(self):
        self.invoke(self.replace, "all", "y")
        before = self.snapshot(self.file)
        self.invoke(self.undo, "n", status=127)
        self.assertEqual(before, self.snapshot(self.file))

        def race():
            self.file.write_bytes(b"replacement source")
            return "y"

        self.invoke(self.undo, race, status=127)
        self.assertEqual(self.file.read_bytes(), b"replacement source")

    def test_preserves_utf8_bom_and_non_ascii(self):
        original = b"\xef\xbb\xbf" + self.original
        self.file.write_bytes(original)
        self.invoke(["replace", "café", "奶茶", self.file.name], "all", "y")
        self.assertEqual(
            self.file.read_bytes(), original.replace("café".encode(), "奶茶".encode())
        )
        self.invoke(self.undo, "y")
        self.assertEqual(self.file.read_bytes(), original)

    def test_size_limit_before_and_after_transform(self):
        for size in [1024 * 1024, 1024 * 1024 + 1]:
            with self.subTest(size=size):
                self.file.write_bytes(b"a" * size)
                before = self.snapshot(self.file)
                self.invoke(
                    ["replace", "a", "bb", self.file.name], "all", "y", status=127
                )
                self.assertEqual(before, self.snapshot(self.file))

    def test_directory_permissions_changed_during_approval(self):
        before = self.snapshot(self.file)

        def share():
            self.work.chmod(0o777)
            return "y"

        self.invoke(self.replace, "first", share, status=127)
        self.assertEqual(before, self.snapshot(self.file))

    def test_interrupted_backup_leaves_no_orphan(self):
        before = self.snapshot(self.file)
        write = editing.write

        def interrupt(path, *args, **kwargs):
            if path.resolve().is_relative_to(self.recovery):
                with patch("editing.os.fsync", side_effect=KeyboardInterrupt):
                    return write(path, *args, **kwargs)
            return write(path, *args, **kwargs)

        with patch("editing.write", interrupt):
            self.invoke(self.replace, "all", "y", status=130)
        self.assertEqual(before, self.snapshot(self.file))
        self.assertEqual(list(self.recovery.glob("*")), [])
        self.assertEqual(list(Path(".").iterdir()), [self.file])

    @unittest.skipUnless(sys.platform == "darwin", "macOS file metadata")
    def test_macos_metadata_survives_replace_and_undo(self):
        attr = "org.zshart.test"
        subprocess.run(["/usr/bin/xattr", "-w", attr, "test", self.file], check=True)
        for args, replies in [(self.replace, ["all", "y"]), (self.undo, ["y"])]:
            self.invoke(args, *replies)
            self.assertEqual(
                subprocess.check_output(
                    ["/usr/bin/xattr", "-p", attr, self.file]
                ).strip(),
                b"test",
            )
