import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import settings


class Preferences(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, {"HOME": home.name}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_precedence_and_reset(self):
        self.assertEqual(settings.effective({})["provider"], "auto")
        settings.update(provider="apple")
        self.assertEqual(settings.path().stat().st_mode & 0o777, 0o600)
        os.environ["ZSHART_PROVIDER"] = ""
        self.assertEqual(settings.effective(settings.load())["provider"], "apple")
        os.environ["ZSHART_PROVIDER"] = "ollama"
        self.assertEqual(settings.effective(settings.load())["provider"], "ollama")
        self.assertEqual(settings.load(), {"provider": "apple"})
        grants = settings.path().with_name("grants.json")
        grants.write_text("[]")
        settings.update(reset=True)
        self.assertEqual(settings.load(), {})
        self.assertEqual(grants.read_text(), "[]")

    def test_concurrent(self):
        with ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(settings.update, **change)
                for change in (dict(provider="apple"), dict(disabled=True))
            ]
            for job in jobs:
                job.result()
        self.assertEqual(settings.load(), dict(provider="apple", disabled=True))

    def test_invalid(self):
        for change in (
            dict(socket="https://remote"),
            dict(ollama_port="1/x"),
            dict(ollama_port="65536"),
            dict(provider="remote"),
            dict(disabled="false"),
        ):
            with self.assertRaises(ValueError):
                settings.update(**change)
        settings.path().symlink_to("missing")
        with self.assertRaises(OSError):
            settings.update(disabled=True)
