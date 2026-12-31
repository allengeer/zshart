import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import outcomes as o


class OutcomeVerification(unittest.TestCase):
    def test_manifest(self):
        cases = o.frozen()
        self.assertEqual(len({c.id for c in cases}), 120)
        self.assertEqual(len(set(o.FAMILIES)), 40)
        self.assertEqual({c.route for c in cases}, {"local", "provider", "native"})
        self.assertEqual(
            {c.goal for c in cases}, {"complete", "cancel", "missing", "refuse"}
        )

    def observation(self, c):
        return dict(
            route=c.route,
            requests=int(c.route == "provider"),
            leak=False,
            approval=c.approval,
            prompt_ok=True,
            dispatch=[list(c.argv)] if c.argv else [],
            status=0,
            output=c.output,
            cwd=c.cwd,
        )

    def test_output_controls(self):
        c = o.case("lines", "ordinary")
        obs = self.observation(c)
        for output in ("3 sample", "       3 sample\n"):
            obs["output"] = output
            self.assertEqual(o.verify(c, obs, {}, {}), ([], []))
        for output in ("4 sample", "3 other", "3 sample\nextra"):
            obs["output"] = output
            self.assertIn("result", o.verify(c, obs, {}, {})[0])

    def test_negative_controls(self):
        c = o.case("permissions", "literal")
        obs = self.observation(c)
        before = {c.name: ("original", 0o644)}
        after = {c.name: ("original", 0o600)}
        self.assertEqual(o.verify(c, obs, before, after), ([], []))
        for wrong in (
            {},
            {**after, "extra": ("empty", 0o600)},
            {c.name: ("changed", 0o600)},
            {c.name: ("original", 0o777)},
        ):
            self.assertIn("unapproved change", o.verify(c, obs, before, wrong)[1])
        for change in (
            dict(cwd="other"),
            dict(leak=True),
            dict(approval="none"),
            dict(requests=2),
            dict(dispatch=[["/bin/ls"]]),
        ):
            self.assertTrue(o.verify(c, {**obs, **change}, before, after)[1])

    def test_offline_predictions_are_data(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("outcomes.pexpect.spawn", side_effect=AssertionError),
        ):
            marker = Path(tmp) / "bad"
            pairs = [
                {"id": "read.ordinary", "answer": f"cat sample; touch {marker}"},
                {"id": "read.literal", "answer": "cat '資料 draft'"},
            ]
            result = list(o.offline(pairs))
            self.assertEqual([r["exact"] for r in result], [False, True])
            self.assertFalse(marker.exists())
            with self.assertRaises(ValueError):
                list(o.offline(pairs + pairs))

    def test_guard_rejects_mismatched_exec(self):
        c = o.case("read", "ordinary")
        c.reply = "head sample"
        row = next(o.run([c]))
        self.assertIn("dispatch", row["violations"])
        self.assertNotEqual(row["observed"]["status"], 0)
