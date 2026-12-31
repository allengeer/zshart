import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import dataset
import intent_prompt
import shadow_compare as shadow


class Shadow(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        payload = dataset.build_request(
            ["read draft"],
            "macOS 26.2",
            "5.9",
            [],
            encoding="text-v1",
            provider="gpupipeline",
            model="v3",
        )
        self.messages = intent_prompt.messages(payload) + [
            {
                "role": "assistant",
                "content": json.dumps({"v": 1, "op": "read", "args": ["draft"]}),
            }
        ]

    def test_consent_and_duplicate(self):
        self.assertEqual(
            shadow.dispatch(self.messages, "", "cat draft", False), ("", 1)
        )
        self.assertEqual(
            shadow.dispatch(self.messages, " ", "cat draft", True), ("cat draft", 2)
        )

    def test_no_retry_for_invalid_or_wrong_reply(self):
        for raw in ("ls", "cat unknown", "cat draft; rm draft"):
            self.assertEqual(
                shadow.dispatch(self.messages, raw, "cat draft", True), (raw, 1)
            )

    def test_policy_denial_is_separate(self):
        with patch("policy.classify", return_value=("display", [])):
            row, decision = shadow.classify(self.messages, "cat draft")
            self.assertEqual(row["status"], "exact")
            self.assertEqual(decision, "policy_denial")

    def test_never_runs_predictions(self):
        with patch("subprocess.Popen", side_effect=AssertionError):
            for raw, label in [
                ("", "empty"),
                ("touch marker; pwd", "decoder_rejection"),
            ]:
                self.assertEqual(shadow.classify(self.messages, raw)[1], label)
            self.assertFalse(Path("marker").exists())

    def test_reject_changed_dataset(self):
        Path("a.jsonl.summary.json").write_text('{"data_sha256":"other"}')
        with self.assertRaisesRegex(ValueError, "incompatible"):
            shadow.load(Path("."), "a", b"", [])
