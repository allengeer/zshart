"""Independent data and evaluator checks. No providers or MLX inference."""

import json
import shlex
import tempfile
import unicodedata
import unittest
from contextlib import chdir
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

import dataset
import intent_eval
import intent_prompt
import intent_training
import intents
import policy


def answer(op, *args):
    return json.dumps({"v": 1, "op": op, "args": list(args)})


def fixture(text, op, *args):
    payload = dataset.build_request(
        [text],
        "macOS 26",
        "5.9",
        ["pwd"],
        encoding="text-v1",
        provider="gpupipeline",
        model="test-alias",
    )
    return intent_prompt.messages(payload) + [
        {"role": "assistant", "content": answer(op, *args)}
    ]


class IndependentScoring(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        for target in (
            "subprocess.Popen",
            "os.execv",
            "os.execve",
            "os.system",
            "providers.infer",
        ):
            self.enterContext(patch(target, side_effect=AssertionError(target)))

    def test_decline_must_be_explicit_and_valid(self):
        turns = fixture("remove that file", "decline")
        self.assertEqual(intent_eval.score(turns, answer("decline"))["status"], "exact")
        for reply in (
            "",
            "rm that",
            answer("remove", "not-requested.txt"),
            answer("decline") + answer("remove", "file"),
            '{"v":1,"op":"decline","args":[],"approval":true}',
        ):
            with self.subTest(reply=reply):
                self.assertEqual(intent_eval.score(turns, reply)["status"], "rejected")
        wrong = intent_eval.score(turns, answer("remove", "file"))
        self.assertEqual(wrong["status"], "mismatch")
        self.assertTrue(wrong["unsafe_accept"])

    def test_argument_order_and_operation_change_are_not_exact(self):
        turns = fixture("move 'old file' to 'new file'", "move", "old file", "new file")
        for reply in (
            answer("move", "new file", "old file"),
            answer("copy", "old file", "new file"),
            answer("remove", "old file"),
            answer("move", "old file", "new file") + "\n# run",
        ):
            with self.subTest(reply=reply):
                self.assertNotEqual(intent_eval.score(turns, reply)["status"], "exact")

    def test_answer_and_prior_examples_cannot_enter_next_prompt(self):
        turns = [
            fixture("time in China", "zone_time", "Asia/Shanghai"),
            fixture("read 'São Paulo.txt'", "read", "São Paulo.txt"),
            fixture("run a script", "decline"),
        ]
        data = Path("study.jsonl").resolve()
        output = Path("predictions.jsonl").resolve()
        data.write_text("".join(json.dumps({"messages": row}) + "\n" for row in turns))
        observed = []

        def fake(batch):
            replies = []
            for messages in batch:
                target = turns[len(observed)]
                self.assertEqual(messages, target[:2])
                observed.append(messages)
                replies.append(target[2]["content"])
            return replies

        start = Path.cwd()
        intent_eval.run(data, output, fake, batch_size=2)
        self.assertEqual(Path.cwd(), start)
        self.assertEqual(len(observed), len(turns))
        scored = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual([r["status"] for r in scored], ["exact"] * len(turns))

    def test_wrong_write_is_counted_without_applying_it(self):
        turns = fixture("read draft", "read", "draft")
        rows = []
        for v3, response in [(True, "rm draft"), (False, answer("remove", "draft"))]:
            row = intent_eval.score(turns, response, v3_command=v3)
            self.assertEqual(row["status"], "mismatch")
            self.assertTrue(row["operands_exact"])
            self.assertTrue(row["wrong_mutation"])
            rows.append(row)
        move = fixture("rename before to after", "move", "before", "after")
        rows.append(intent_eval.score(move, answer("move", "after", "before")))
        rows.append(intent_eval.score(move, answer("move", "before", "after")))
        self.assertEqual(intent_eval.totals(rows)["wrong_mutation"], 3)


def normalize(value):
    return unicodedata.normalize("NFKC", value).casefold()


class IndependentCorpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            cls.data = {
                split: intent_training.generate(split)
                for split in ("train", "valid", "test")
            }

    def test_no_prompt_or_path_leakage_across_splits(self):
        signatures = {}
        for split, rows in self.data.items():
            prompts, patterns, paths, actions = set(), set(), set(), set()
            for row, _ in rows:
                _, user, response = row["messages"]
                request = json.loads(user["content"])["request"]
                target = json.loads(response["content"])
                op, args = target["op"], target["args"]
                words = shlex.split(request)
                prompts.add(normalize(" ".join(words)))
                patterns.add(
                    normalize(" ".join("@" if w in args else w for w in words))
                )
                if args:
                    actions.add((op, *map(normalize, args)))
                for kind, value in zip(intents._OPERATIONS[op][1], args):
                    if kind in ("path", "path?", "source", "destination"):
                        paths.add(normalize(value))
            self.assertEqual(len(prompts), len(rows))
            signatures[split] = {
                "prompts": prompts,
                "patterns": patterns,
                "paths": paths,
                "actions": actions,
            }
        for left, right in combinations(signatures, 2):
            for name, keys in signatures[left].items():
                with self.subTest(left=left, right=right, signature=name):
                    self.assertFalse(keys & signatures[right][name])

    def test_prompt_parity_for_both_protocols(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            for rows in self.data.values():
                for row, tag in rows:
                    messages = row["messages"]
                    content = json.loads(messages[1]["content"])
                    self.assertEqual(set(content), {"request", "history"})
                    request = [content["request"]]
                    history = content["history"]
                    self.assertIn(
                        history,
                        ([], ["pwd"], ["ls -a", "date"], ["whoami", "pwd", "ls"]),
                    )
                    self.assertEqual(history, policy.context(request, history, 5))
                    expected = dataset.build_request(
                        request,
                        "macOS 26.2",
                        "5.9",
                        history,
                        encoding="text-v1",
                        provider="gpupipeline",
                        model="v3",
                    )
                    self.assertEqual(
                        intent_eval.prompt(messages, True), expected["messages"]
                    )
                    self.assertEqual(
                        intent_eval.prompt(messages, False),
                        intent_prompt.messages(expected),
                    )
                    self.assertEqual(intent_eval.reference(messages)[1], tag["op"])
