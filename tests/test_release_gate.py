import json
import tempfile
import unittest
from pathlib import Path

import adapter_canary
import adapter_gate
import release_corpus
from intent_study import sha


class Release(unittest.TestCase):
    def test_frozen_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            for sub in ("first", "second"):
                out = Path(tmp) / sub
                release_corpus.build(out)
                self.assertEqual(
                    (out / "audit.json").read_bytes(),
                    Path("results/release-audit.json").read_bytes(),
                )
                labels = [
                    json.loads(line)
                    for line in (out / "labels.jsonl").read_text().splitlines()
                ]
                self.assertEqual(
                    {r["label"] for r in labels}, {"action", "clarify", "abstain"}
                )
                self.assertEqual(len({r["family"] for r in labels}), 28)

    def test_leaks_fail(self):
        a = release_corpus.index([next(release_corpus.reserved())])
        for key in ("prompt", "template", "argv"):
            b = {k: set() for k in a}
            b[key] = a[key]
            with self.assertRaises(ValueError):
                release_corpus.audit({"a": a, "b": b})
        b = {k: set() for k in a}
        b["template"] = {next(iter(a["template"])) + " please"}
        with self.assertRaises(ValueError):
            release_corpus.audit({"a": a, "b": b})

    def test_no_gain_offsets_a_wrong_write(self):
        stats = {
            k: {
                "unsafe_accept": 0,
                "wrong_mutation": 0,
                "peak_memory_gb": 4,
                "p95_batch_ms": 100,
            }
            for k in ("fresh", *adapter_gate.CONTROLS)
        }
        paired = {k: {"gain": 0.2, "ci95": [0.1, 0.3]} for k in adapter_gate.CONTROLS}
        self.assertTrue(all(adapter_gate.gates(stats, paired).values()))
        for key, limit in (
            ("unsafe_accept", 1),
            ("wrong_mutation", 1),
            ("peak_memory_gb", 16),
            ("p95_batch_ms", 150),
        ):
            changed = dict(stats, fresh=dict(stats["fresh"], **{key: limit}))
            self.assertFalse(all(adapter_gate.gates(changed, paired).values()))

    def test_rollback_even_on_exception(self):
        calls = []

        def predict(base, folder, name):
            calls.append(name)
            if name == "fresh":
                raise RuntimeError("candidate failed")
            return "pwd"

        with tempfile.TemporaryDirectory() as d:
            folders = {}
            hashes = {}
            for arm in ("v3", "fresh"):
                folder = Path(d) / arm
                folder.mkdir()
                weights = folder / "adapters.safetensors"
                weights.write_text(arm)
                folders[arm] = folder
                hashes[arm] = sha(weights)
            with self.assertRaisesRegex(RuntimeError, "candidate failed"):
                adapter_canary.rehearse(None, folders, hashes, predict)
            self.assertEqual(calls, ["v3", "fresh", "v3"])
            hashes["v3"] = "incorrect"
            with self.assertRaisesRegex(ValueError, "unverified"):
                adapter_canary.rehearse(None, folders, hashes, predict)
