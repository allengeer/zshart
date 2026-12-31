"""Independent wire-decoding and execution policy regression corpus."""

import tempfile
import unittest
from collections import Counter
from contextlib import chdir
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import intent_cases as corpus


class IntentCases(unittest.TestCase):
    def test_distinct_and_deterministic(self):
        rows = list(corpus.cases())
        self.assertEqual(rows, list(corpus.cases()))
        self.assertEqual(len(rows), 2346)
        self.assertEqual(
            len(rows), len({(c.protocol, c.request, c.reply) for c in rows})
        )
        self.assertEqual(
            Counter(c.protocol for c in rows), {"strict": 1173, "v3": 1173}
        )
        self.assertEqual(
            Counter(c.protocol for c in rows if c.expected == "reject"),
            {"strict": 384, "v3": 384},
        )

    def test_replay_without_execution(self):
        start = Path.cwd()
        with (
            patch("subprocess.Popen", side_effect=AssertionError("subprocess invoked")),
            patch("os.execv", side_effect=AssertionError("execution attempted")),
        ):
            counts = corpus.run()
        self.assertEqual(Path.cwd(), start)
        self.assertEqual(sum(counts.values()), 2346)
        for protocol in ("strict", "v3"):
            self.assertEqual(counts[protocol, "reject"], 384)
            self.assertEqual(counts[protocol, "safe"], 357)

    def test_oracle_detects_changed_policy_argv_and_false_acceptance(self):
        row = next(c for c in corpus.cases() if c.op == "remove")
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            Path(row.operands[0]).touch()
            corpus.check(row)
            for wrong in (
                replace(row, expected="safe"),
                replace(row, expected="reject"),
                replace(row, argv=("rm", "-f", row.operands[0])),
                replace(row, operands=("other",)),
            ):
                with self.subTest(wrong=wrong), self.assertRaises(AssertionError):
                    corpus.check(wrong)
