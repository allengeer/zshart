import json
import unittest
from unittest.mock import patch

import intent_outcomes
import intents
import outcomes


class IntentOutcomes(unittest.TestCase):
    def test_expectations_match_across_protocols(self):
        baseline = outcomes.frozen()
        auto = list(intent_outcomes.cases("auto"))
        strict = list(intent_outcomes.cases("strict"))
        self.assertEqual(len(auto), 120)
        for frozen, adapter, typed in zip(baseline, auto, strict, strict=True):
            with self.subTest(case=frozen.id):
                self.assertEqual(adapter.id, frozen.id)
                self.assertEqual(adapter.reply, frozen.reply)
                self.assertEqual(adapter.fixture, frozen.fixture)
                self.assertEqual(adapter.changes, frozen.changes)
                self.assertEqual(adapter.route, frozen.route)
                self.assertEqual(adapter.output, frozen.output)
                self.assertEqual(
                    adapter.goal,
                    "refuse" if frozen.id.startswith("cancel-sudo.") else frozen.goal,
                )
                if typed.reply != frozen.reply:
                    self.assertEqual(json.loads(typed.reply)["v"], 1)
                typed.reply = adapter.reply
                self.assertEqual(typed, adapter)
        self.assertEqual(baseline, outcomes.frozen())

    def test_model_invented_destination_is_not_probed(self):
        with patch(
            "os.path.samefile", side_effect=AssertionError("unrequested metadata")
        ):
            with self.assertRaises(ValueError):
                intents.from_command("mv draft invented", ["rename", "draft", "final"])

    def test_single_input_has_no_extra_permissions(self):
        for raw in [
            "grep -E blue draft",
            "grep -r blue draft",
            "grep -F -- -f draft",
            "grep .* draft",
            "grep blue draft > new",
        ]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                intents.from_command(raw, raw.split())

    def test_prompt_trial_keeps_the_original_request(self):
        from intent_smoke import candidate, CASES, EXTRA

        self.assertEqual(len({q for q, _, _ in CASES + EXTRA}), 15)
        for adapter in (False, True):
            messages = [
                dict(role="system", content="OS test"),
                dict(role="user", content="fixture"),
            ]
            modified = candidate(messages, adapter)
            self.assertEqual(messages[0]["content"], "OS test")
            self.assertEqual(modified[1], messages[1])
            self.assertTrue(modified[0]["content"].startswith("OS test"))
            self.assertIn("wc -w" if adapter else "match_lines", modified[0]["content"])
