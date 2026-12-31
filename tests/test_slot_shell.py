import json
import unittest

if __package__:
    from . import test_shell
else:
    import test_shell


class SlotShell(unittest.TestCase):
    start = test_shell.Shell.start
    runline = test_shell.Shell.runline
    predict = test_shell.Shell.predict

    def setUp(self):
        test_shell.Shell.setUp(self)
        self.runline(
            "unsetopt zle promptsp; export ZSHART_MODEL=slot-v1 ZSHART_INTENTS=auto ZSHART_SUGGESTIONS=on"
        )

    def test_scoped_path(self):
        name = "café draft.txt"
        (self.d / name).write_text("safe")
        self.predict("read @0")
        out = self.runline("zshart-ask read 'café draft.txt'")
        self.assertIn("cat 'café draft.txt'", out)
        wire = json.loads((self.d / "requests").read_text().splitlines()[-1])[
            "messages"
        ]
        self.assertEqual(json.loads(wire[1]["content"])["request"], "read @0")
        self.assertEqual((self.d / "alias").read_text(), "slot-v1")

    def test_refuse(self):
        for question, raw in [
            ("remove notes.txt", "rm notes.txt"),
            ("remove notes.txt", "remove @1"),
            ("send notes.txt to the printer", "read @0"),
            ("append a timestamp to notes.txt", "create @0"),
            ("never remove notes.txt", "remove @0"),
            ("read @0", "read @0"),
        ]:
            with self.subTest(question=question):
                self.predict(raw)
                out = self.runline("zshart-ask " + question)
                self.assertNotIn("suggestion only", out)
                self.assertNotIn("Traceback", out)
                self.assertNotIn("zshart →", out)

    def test_incompatible_modes(self):
        for mode in ("legacy", "strict"):
            out = self.runline(f"ZSHART_INTENTS={mode} zshart-ask read notes.txt")
            self.assertIn("requires ZSHART_INTENTS=auto", out)
        self.assertFalse((self.d / "requests").exists())
