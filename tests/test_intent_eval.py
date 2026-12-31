"""Evaluation contract tests with scripted data, without loading MLX."""

import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import dataset
import intent_eval
import intent_prompt


def fixture(question="read draft", op="read", args=("draft",)):
    payload = dataset.build_request(
        [question],
        "macOS 26.2",
        "5.9",
        ["date"],
        encoding="text-v1",
        provider="gpupipeline",
        model="v3",
    )
    return intent_prompt.messages(payload) + [
        {"role": "assistant", "content": json.dumps({"v": 1, "op": op, "args": args})}
    ]


class IntentEval(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.data = Path("data.jsonl")
        self.output = Path("answers.jsonl")
        self.rows = [
            fixture(),
            fixture("never remove draft", "decline", ()),
            fixture("time", "time", ()),
        ]
        self.data.write_text(
            "".join(json.dumps({"messages": m}) + "\n" for m in self.rows)
        )

    def test_inert_batch_and_denial(self):
        Path("read").touch()
        predicted = iter(
            [
                '{"args":["draft"],"op":"read","v":1}',
                '{"v":1,"op":"remove","args":["draft"]}',
                "touch marker",
            ]
        )

        def observe(prompts):
            for messages in prompts:
                self.assertEqual(["system", "user"], [m["role"] for m in messages])
                self.assertNotIn("assistant", json.dumps(messages))
            return [next(predicted) for _ in prompts]

        with (
            patch("subprocess.Popen", side_effect=AssertionError("unexpected command")),
            patch("os.execv", side_effect=AssertionError("unexpected command")),
            patch("intent_eval.time.perf_counter", side_effect=[0, 0.125, 1, 1.25]),
        ):
            report = intent_eval.run(self.data, self.output, observe, batch_size=2)
        self.assertEqual(report["p95_batch_ms"], 250)
        self.assertEqual(report["batches"], 2)
        for key in [
            "exact",
            "mismatch",
            "rejected",
            "wrong_mutation",
            "unsafe_accept",
            "operands_exact",
            "operands_total",
        ]:
            self.assertEqual(report[key], 1, key)
        self.assertEqual(report["per_op"]["time"]["rejected"], 1)
        self.assertFalse(Path("marker").exists())
        rows = list(map(json.loads, self.output.read_text().splitlines()))
        self.assertEqual([r["index"] for r in rows], [0, 1, 2])
        self.assertEqual([r["batch_size"] for r in rows], [2, 2, 1])
        baseline = Path("v3.jsonl")
        intent_eval.run(
            self.data,
            baseline,
            lambda prompts: ["cat draft", "pwd", "date"],
            v3_command=True,
        )
        self.assertEqual(
            rows[0]["id"], json.loads(baseline.read_text().splitlines()[0])["id"]
        )

    def test_exact_operands_and_wrong_action(self):
        messages = fixture("move first to second", "move", ("first", "second"))
        result = intent_eval.score(messages, "mv second first", True)
        self.assertEqual(result["status"], "mismatch")
        self.assertFalse(result["operands_exact"])
        self.assertTrue(result["wrong_mutation"])
        self.assertFalse(result["unsafe_accept"])
        self.assertEqual(
            intent_eval.score(messages, "mv first second")["status"], "rejected"
        )

    def test_v3_command_wire(self):
        turns = intent_eval.prompt(self.rows[0], True)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[1], self.rows[0][1])
        self.assertIn("Output command only", turns[0]["content"])
        self.assertIn("macOS 26.2, Zsh 5.9", turns[0]["content"])
        self.assertNotIn("Output command only", self.rows[0][0]["content"])

    def test_refuse_overwrite_and_invalid_data(self):
        self.output.write_text("existing")
        with self.assertRaises(FileExistsError):
            intent_eval.run(self.data, self.output, None)
        self.assertEqual(self.output.read_text(), "existing")
        self.data.write_text(json.dumps({"messages": self.rows[0][:-1]}))
        with self.assertRaises(ValueError):
            intent_eval.run(self.data, Path("fresh"), None)
        self.assertFalse(Path("fresh").exists())

    def test_incomplete_generation_fails(self):
        with self.assertRaisesRegex(ValueError, "number of replies"):
            intent_eval.run(self.data, self.output, lambda prompts: ["bad"])
