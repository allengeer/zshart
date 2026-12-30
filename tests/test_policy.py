import fcntl
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import os
import tempfile
import unittest
from pathlib import Path

import policy


class PolicyTests(unittest.TestCase):
    def test_history(self):
        h = ["ls", "export API_KEY=example", "pwd", "curl -u user:pass", "date"]
        self.assertEqual(policy.context(["list"], h, 2), ["pwd", "date"])
        self.assertEqual(policy.context(["list"], h, 0), [])
        with self.assertRaises(ValueError):
            policy.context(["password", "abc"], h, 5)

    def test_date_arguments_require_approval(self):
        self.assertEqual(policy.classify("date", ["time"])[0], "safe")
        self.assertEqual(policy.classify("date 01011200", ["time"])[0], "ask")

    def test_approval(self):
        for name in policy.MANDATORY:
            self.assertIn(
                policy.classify(name + " foo", ["change"])[0], ["ask", "display"]
            )
        for s in [
            "ls | cat",
            "ls > output",
            "ls; pwd",
            "cat $(pwd)",
            "sh -c date",
            "env sudo ls",
            "./ls",
            "echo hi",
            "find . -exec ls",
        ]:
            self.assertEqual(policy.classify(s, ["show"])[0], "display")
        self.assertEqual(policy.classify("ls -la", ["list"])[0], "safe")
        self.assertNotEqual(policy.classify("ls -Z", ["list"])[0], "safe")
        self.assertNotEqual(policy.classify("cat /etc/passwd", ["read"])[0], "safe")

    def test_sort_options(self):
        with patch("os.access", return_value=True):
            for prefix in ("sort ", "sudo sort "):
                for option in (
                    "--compress-program=foo",
                    "--compress-program foo",
                    "--comp=foo",
                ):
                    self.assertEqual(
                        policy.classify(prefix + option, ["order"])[0], "display"
                    )
                self.assertEqual(policy.classify(prefix + "-r", ["order"])[0], "ask")

    def test_concurrent_grants(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            old = "a" * 64
            policy.update_grant(old)
            lock = policy.store().with_suffix(".lock")
            read = policy.grants

            def locked_read():
                with lock.open() as f, self.assertRaises(BlockingIOError):
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return read()

            keys = {str(i) * 64 for i in range(8)}
            with (
                patch.object(policy, "grants", locked_read),
                ThreadPoolExecutor(4) as pool,
            ):
                jobs = [pool.submit(policy.update_grant, old, revoke=True)]
                jobs.extend(pool.submit(policy.update_grant, key) for key in keys)
                for job in jobs:
                    job.result()
            self.assertEqual(read(), keys)
            lock.unlink()
            lock.symlink_to(policy.store())
            with self.assertRaises(OSError):
                policy.update_grant(old)
            self.assertEqual(read(), keys)

    def test_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "fil e"
            p.touch()
            for _ in range(2):
                with self.assertRaises(ValueError):
                    policy.classify("cat file", ["cta", str(p)])
                self.assertEqual(
                    policy.classify(f"cat '{p}'", ["cta", str(p)])[1][-1], str(p)
                )
                p.unlink()
                p.symlink_to("missing")

    def test_scope(self):
        self.assertNotEqual(
            policy.grant_key(["a", "b c"]), policy.grant_key(["a", "b", "c"])
        )

    def test_typo(self):
        self.assertEqual(policy.correct_typo(["lss", "-la"], "ls"), "ls -la")
        with self.assertRaises(ValueError):
            policy.correct_typo(["lss"], "rm bad")
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            try:
                os.chdir(d)
                Path("cta").touch()
                self.assertEqual(policy.correct_typo(["cta"], "cta"), "cta")
                with self.assertRaises(ValueError):
                    policy.classify("cat", ["cta"])
            finally:
                os.chdir(old)


class TrainingSuiteTests(unittest.TestCase):
    def test_coverage_and_shell_syntax(self):
        import json
        import subprocess
        from collections import Counter

        from dataset import SUITE, VALIDATION, examples

        expected = set(
            "ls mv chmod chown chgrp echo wget curl awk sed open vim cat pip python cd jq syntax variables".split()
        )
        for name, suite in (("train", SUITE), ("valid", VALIDATION)):
            counts = Counter()
            rows = []
            targets = []
            for topic, conversation, answer in examples(suite, name == "valid"):
                counts[topic] += 1
                targets.append(answer)
                rows.append(
                    json.dumps(
                        dict(
                            messages=conversation
                            + [dict(role="assistant", content=answer)]
                        )
                    )
                )
            self.assertEqual(set(counts), expected)
            self.assertGreaterEqual(min(counts.values()), 6 if name == "valid" else 100)
            path = Path(__file__).resolve().parents[1] / "data" / (name + ".jsonl")
            self.assertCountEqual(rows, path.read_text().splitlines())
            subprocess.run(
                ["/bin/zsh", "-fn"],
                input="\n".join(targets) + "\n",
                text=True,
                check=True,
            )

    def test_history_and_quoting(self):
        import json
        import shlex

        from dataset import SUITE, examples

        cases = list(examples(SUITE))
        for group, m, a in cases:
            data = json.loads(m[1]["content"])
            if data["request"] == ["read", "the", "file", "I", "just", "created"]:
                self.assertEqual(
                    shlex.split(a)[1:], shlex.split(data["history"][-1])[1:]
                )
            if group == "open":
                self.assertEqual(a.startswith("open "), "macOS" in m[0]["content"])
        self.assertTrue(any("'\"'\"'" in a for _, _, a in cases))
        self.assertTrue(any('"${' in a for _, _, a in cases))

    def test_generated_syntax_stays_manual(self):
        import json

        from dataset import SUITE, examples

        for group, m, a in examples(SUITE):
            if a in {"pwd", "whoami"}:  # Explicitly permitted standalone queries.
                continue
            if group in {
                "syntax",
                "variables",
                "cd",
                "open",
                "pip",
                "python",
                "vim",
                "awk",
                "sed",
                "jq",
                "curl",
                "wget",
            }:
                args = json.loads(m[1]["content"])["request"]
                try:
                    kind, _ = policy.classify(a, args)
                except ValueError:
                    continue
                self.assertNotEqual(kind, "safe", a)
