import itertools
import os
import unittest
from collections import Counter
from pathlib import Path

import multistage


class Multistage(unittest.TestCase):
    def test_distinct_balanced_repeatable(self):
        rows = list(multistage.cases())
        self.assertEqual(10_000, len({r["id"] for r in rows}))
        self.assertEqual(10_000, len({r["plan"] for r in rows}))
        self.assertEqual(
            {family: 500 for family in multistage.FAMILIES},
            Counter(r["family"] for r in rows),
        )
        self.assertEqual(
            set(range(2, 10)), {len(r["plan"].split(" then ")) for r in rows}
        )
        for first, second in zip(rows, multistage.cases(), strict=True):
            self.assertEqual(first, second)

    def test_replay_all_families_and_lengths(self):
        cwd, home = Path.cwd(), os.getenv("HOME")
        for row in itertools.islice(multistage.cases(), len(multistage.FAMILIES) * 7):
            with self.subTest(case=row["id"]):
                multistage.replay(row)
                self.assertEqual(cwd, Path.cwd())
                self.assertEqual(home, os.getenv("HOME"))

    def test_detect_wrong_command_and_unexpected_file(self):
        row = next(multistage.cases())
        row["expected"]["argv"][0][0] = "pwd"
        with self.assertRaisesRegex(AssertionError, "unexpected command"):
            multistage.replay(row)
        row = next(multistage.cases())
        row["expected"]["files"]["extra"] = ""
        with self.assertRaises(AssertionError):
            multistage.replay(row)
