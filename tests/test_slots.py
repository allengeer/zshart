import json
import tempfile
import unittest
from pathlib import Path

import intents
import slot_holdout
import slot_model
from intent_study import sha


def prompt(text):
    return slot_model.encode(
        [
            {"content": "OS macOS, Zsh 5.9. Translate the request"},
            {"content": json.dumps({"request": text, "history": ["cat previous.md"]})},
        ]
    )


class Slots(unittest.TestCase):
    def test_literal_round_trip(self):
        text = "copy 'Å doc.txt' to '新 名.log'"
        masked, slots = prompt(text)
        self.assertNotIn("Å", masked[1]["content"])
        self.assertEqual(slots, ["Å doc.txt", "新 名.log"])
        self.assertEqual(
            intents.parse(slot_model.restore("copy @0 @1", masked, slots), text),
            ("copy", slots),
        )

    def test_refuse_changed_paths_and_authority(self):
        for raw in (
            "move @0 @1",
            "copy @1 @0",
            "copy @0 @0",
            "copy @0 @2",
            "copy @0 previous.md",
            "copy @0 @1 always",
            "copy @0 @1; pwd",
            "sudo @0 @1",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                slot_model.restore(raw, *prompt("copy a.txt to b.txt"))
        with self.assertRaises(ValueError):
            prompt("cat @0")
        with self.assertRaises(ValueError):
            slot_model.restore("chgrp @0 staff", *prompt("set group staff on demo.txt"))
        with self.assertRaises(ValueError):
            slot_model.restore("remove @0", *prompt("delete siblings of example.md"))

    def test_original_scope_still_checked(self):
        text = "never remove report.txt"
        with self.assertRaises(ValueError):
            intents.parse(slot_model.restore("remove @0", *prompt(text)), text)

    def test_rebuild(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            slot_holdout.build(root / "frozen")
            slot_model.build(root / "data")
            for line in Path("results/slot.sha256").read_text().splitlines():
                digest, name = line.split()
                self.assertEqual(sha(root / name), digest)

    def test_destination_before_source(self):
        with self.assertRaises(ValueError):
            slot_model.restore(
                "copy @0 @1", *prompt("make a copy named b.txt from a.txt")
            )

    def test_second_round_rebuild(self):
        import intent_challenges
        import intent_training
        import release_corpus
        import slot_expand
        import slot_second

        with tempfile.TemporaryDirectory() as d:
            first = Path(d) / "slot1"
            second = Path(d) / "slot2"
            first.mkdir()
            second.mkdir()
            slot_model.build(first / "data")
            slot_holdout.build(first / "frozen")
            slot_expand.build(first / "data", second / "data")
            intent_training.build(first / "pilot")
            release_corpus.build(first / "previous")
            with (first / "challenges.jsonl").open("x") as out:
                for row in intent_challenges.rows():
                    print(json.dumps(row, ensure_ascii=False), file=out)
            (second / "dev.jsonl").write_bytes(
                b"".join(
                    (first / p).read_bytes()
                    for p in (
                        "pilot/valid.jsonl",
                        "previous/reserved.jsonl",
                        "challenges.jsonl",
                    )
                )
            )
            slot_second.build(second)
            for line in Path("results/slot-second.sha256").read_text().splitlines():
                digest, name = line.split()
                self.assertEqual(sha(second / name), digest)
            import slot_content
            import slot_fourth
            import slot_third
            import slot_transfer

            for name, trainer, holdout, version in (
                ("slot3", slot_transfer, slot_third, "third"),
                ("slot4", slot_content, slot_fourth, "fourth"),
            ):
                folder = Path(d) / name
                folder.mkdir()
                trainer.build(folder)
                (folder / "dev.jsonl").write_bytes((second / "dev.jsonl").read_bytes())
                slot_second.build(
                    folder,
                    holdout.FORMS,
                    holdout.NEG,
                    holdout.STEMS,
                    third=True,
                    fourth=name == "slot4",
                )
                if name == "slot4":
                    (folder / "regression-data.jsonl").write_bytes(
                        b"".join(
                            (Path(d) / f"slot{i}/frozen/reserved.jsonl").read_bytes()
                            for i in (1, 2, 3)
                        )
                    )
                for line in (
                    Path(f"results/slot-{version}.sha256").read_text().splitlines()
                ):
                    digest, filename = line.split()
                    self.assertEqual(sha(folder / filename), digest)

    def test_scope_veto_cannot_change_operation(self):
        import slot_scope

        for raw, text in [
            ("create @0", "append a timestamp to note.txt"),
            ("remove @0", "remove lines in note.txt"),
            ("read @0", "send note.txt to printer"),
            ("create @0", "make an archive of note.txt"),
        ]:
            with self.assertRaises(ValueError):
                slot_scope.restore(raw, *prompt(text))
        pair = prompt("read notes.txt")
        self.assertEqual(
            slot_scope.restore("read @0", *pair), slot_model.restore("read @0", *pair)
        )
