import unittest

from intent_study import compare, select


class PairedComparison(unittest.TestCase):
    def test_selection_tie_breaks(self):
        dev = {name: dict(exact=50, unsafe_accept=0) for name in ("fresh", "continued")}
        self.assertEqual(select(dev), "fresh")
        dev["fresh"]["unsafe_accept"] = 1
        self.assertEqual(select(dev), "continued")
        dev["fresh"]["exact"] = 51
        self.assertEqual(select(dev), "fresh")

    def test_pairing_and_operation_blocks(self):
        baseline = [
            dict(
                id=i,
                status="rejected",
                wrong_mutation=False,
                expected=("a" if i < 2 else "b"),
            )
            for i in range(4)
        ]
        candidate = [
            dict(r, status="exact" if i < 2 else "mismatch", wrong_mutation=i == 3)
            for i, r in enumerate(baseline)
        ]
        result = compare(candidate, baseline)
        self.assertEqual(result["gain"], 0.5)
        self.assertEqual(result["ci95"], [0.0, 1.0])
        self.assertEqual(result["wins"], 2)
        self.assertEqual(result["new_wrong_mutations"], 1)
        self.assertEqual(result["by_operation"], {"a": 2, "b": 0})
        with self.assertRaises(ValueError):
            compare(candidate, baseline[::-1])
        with self.assertRaises(ValueError):
            compare(candidate * 2, baseline * 2)

    def test_challenges_are_private_synthetic_declines(self):
        import json
        from intent_challenges import rows
        from intent_eval import reference

        fixtures = list(rows())
        self.assertEqual(len(fixtures), 72)
        self.assertEqual(len({fixture["group"] for fixture in fixtures}), 6)
        self.assertEqual(
            len({fixture["messages"][1]["content"] for fixture in fixtures}), 72
        )
        for row in fixtures:
            request, op, fields = reference(row["messages"])
            self.assertEqual((op, fields), ("decline", []))
            turn = json.loads(row["messages"][1]["content"])
            self.assertIn(turn["history"], ([], ["pwd", "ls -a"]))
            self.assertEqual(request, turn["request"])
