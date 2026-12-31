"""Check the experiment can be rebuilt without ambient state or overwrites."""

import hashlib
import json
import os
import random
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import intent_training as corpus


class IntentTraining(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(self.tmp))
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.tmp)}))

    def test_repeatable_byte_for_byte_with_ambient_files(self):
        initial = random.getstate()
        one = corpus.build("first")
        for name in ("pwd", "list", "please", "time", "amber0.txt"):
            Path(name).touch()
        two = corpus.build("second")
        self.assertEqual(Path.cwd(), self.tmp.resolve())
        self.assertEqual(initial, random.getstate())
        self.assertEqual(one, two)
        for name in (
            "train.jsonl",
            "valid.jsonl",
            "test.jsonl",
            "manifest.json",
            "provenance.jsonl",
        ):
            self.assertEqual(
                (self.tmp / "first" / name).read_bytes(),
                (self.tmp / "second" / name).read_bytes(),
            )

    def test_existing_output_is_untouched(self):
        root = self.tmp / "data"
        root.mkdir()
        (root / "train.jsonl").write_text("already present")
        with self.assertRaises(FileExistsError):
            corpus.build(root)
        self.assertEqual([p.name for p in root.iterdir()], ["train.jsonl"])
        self.assertEqual((root / "train.jsonl").read_text(), "already present")

    def test_provenance_roundtrip(self):
        root = self.tmp / "data"
        manifest = corpus.build(root)
        self.assertEqual(json.loads((root / "manifest.json").read_text()), manifest)
        records = iter(
            map(json.loads, (root / "provenance.jsonl").read_text().splitlines())
        )
        for split, expected in (("train", 2936), ("valid", 96), ("test", 124)):
            summary = manifest["splits"][split]
            data = (root / (split + ".jsonl")).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), summary["sha256"])
            self.assertEqual(len(data.splitlines()), expected)
            self.assertEqual(summary["rows"], expected)
            for index, row in enumerate(map(json.loads, data.splitlines())):
                item = next(records)
                self.assertEqual((item["split"], item["row"]), (split, index))
                self.assertEqual(
                    item["op"], json.loads(row["messages"][-1]["content"])["op"]
                )
        self.assertIsNone(next(records, None))
