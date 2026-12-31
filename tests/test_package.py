import os
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import pexpect
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from zipfile import ZipFile

from package_cask import CASK, ROOT, build


class PackageTests(unittest.TestCase):
    def test_cask_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            release = os.environ.get("ZSHART_RELEASE_ZIP")
            archive = Path(release).resolve() if release else build(root)
            if release:
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                self.assertIn(f'sha256 "{digest}"', CASK.read_text())
            with ZipFile(archive) as package:
                files = [
                    "zshart.zsh",
                    "helper.py",
                    "policy.py",
                    "local_requests.py",
                    "fallback.py",
                    "workflow.py",
                    "editing.py",
                    "intents.py",
                    "intent_prompt.py",
                    "slot_model.py",
                    "slot_scope.py",
                    "dataset.py",
                    "providers.py",
                    "settings.py",
                    "onboarding.py",
                ]
                self.assertCountEqual(
                    package.namelist(),
                    ["bin/zshart"] + ["zshart/" + f for f in files + ["AppleProvider"]],
                )
                self.assertTrue(
                    package.getinfo("zshart/AppleProvider").external_attr >> 16 & 0o111
                )
                for name in files:
                    self.assertEqual(
                        package.read("zshart/" + name), (ROOT / name).read_bytes()
                    )
                self.assertTrue(
                    package.getinfo("bin/zshart").external_attr >> 16 & 0o111
                )
                self.assertEqual(
                    package.read("bin/zshart"), (ROOT / "zshart").read_bytes()
                )
                package.extractall(root)
            helper = root / "zshart/AppleProvider"
            helper.chmod(0o755)
            if release:
                subprocess.run(["codesign", "--verify", "--strict", helper], check=True)
            probe = subprocess.run([helper, "probe"], capture_output=True, timeout=15)
            self.assertIn(probe.returncode, (0, 1), probe.stderr)
            if probe.returncode == 0:
                self.assertEqual(probe.stdout.strip(), b"ready")
            self.check_onboarding(root, archive)
            blob = root / "blobs" / ("sha256-" + "a" * 64)
            blob.parent.mkdir()
            blob.write_bytes(b"fixture")

            class Local(BaseHTTPRequestHandler):
                def do_GET(self):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(
                        json.dumps({"models": [{"name": "fixture:latest"}]}).encode()
                    )

                def do_POST(self):
                    self.rfile.read(int(self.headers["Content-Length"]))
                    self.send_response(200 if self.path == "/api/show" else 400)
                    self.end_headers()
                    self.wfile.write(
                        json.dumps(
                            dict(
                                capabilities=["completion"],
                                modelfile="FROM " + str(blob),
                            )
                        ).encode()
                    )

            with HTTPServer(("127.0.0.1", 0), Local) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:

                    def check_provider(provider):
                        result = subprocess.run(
                            [
                                sys.executable,
                                "-I",
                                "helper.py",
                                "config",
                                "status",
                                "1",
                            ],
                            cwd=root / "zshart",
                            env={
                                "HOME": tmp,
                                "GPU_PYTHON": "/missing",
                                "ZSHART_OLLAMA_PORT": str(server.server_port),
                            },
                            timeout=10,
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertIn(f"Ready: {provider}", result.stdout)

                    if probe.returncode == 0:
                        check_provider("apple")
                    helper.rename(root / "disabled-helper")
                    check_provider("ollama")
                finally:
                    server.shutdown()
                    thread.join()

    def check_onboarding(self, root, archive):
        prefix = root / "test prefix"
        prefix.mkdir()
        home = root / "user"
        home.mkdir()
        rc = home / ".zshrc"
        original = b"# existing settings\n"
        rc.write_bytes(original)
        subprocess.run(
            ["/usr/bin/unzip", "-q", str(archive), "-d", str(prefix / "share")],
            check=True,
        )
        (prefix / "bin").mkdir()
        cli = prefix / "bin/zshart"
        cli.symlink_to(prefix / "share/bin/zshart")
        (prefix / "bin/python3").symlink_to(sys.executable)
        env = {
            "HOME": str(home),
            "ZDOTDIR": str(home),
            "PATH": "/bin:/usr/bin",
            "TERM": "dumb",
        }
        hook = ["init", "--brew", str(rc)]

        def invoke(args, answer=None):
            child = pexpect.spawn(str(cli), args, env=env, encoding="utf8", timeout=5)
            try:
                if answer is not None:
                    child.expect_exact("[y/N]")
                    child.sendline(answer)
                child.expect(pexpect.EOF)
                child.close()
                self.assertEqual(child.exitstatus, 0, child.before)
            finally:
                child.close(force=True)

        invoke(hook, "n")
        self.assertEqual(rc.read_bytes(), original)
        invoke(hook, "y")
        self.assertEqual(rc.read_bytes().count(b"# >>> zshart >>>"), 1)
        invoke(hook)
        self.assertEqual(rc.read_bytes().count(b"# >>> zshart >>>"), 1)
        version = subprocess.check_output([str(cli), "--version"], env=env, text=True)
        self.assertEqual(version.strip(), "zshart 0.6.0")
        diagnosis = subprocess.run(
            [str(cli), "doctor"],
            env=dict(env, ZSHART_OLLAMA_PORT="1"),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertIn("Startup: managed", diagnosis.stdout, diagnosis.stderr)
        self.assertIn("gpupipeline", diagnosis.stdout)
        self.assertIn("apple", diagnosis.stdout)
        self.assertIn("ollama", diagnosis.stdout)
        launched = subprocess.run(
            ["/bin/zsh", "-ic", "whence -w zshart-config"],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertIn("zshart-config: function", launched.stdout, launched.stderr)
        with rc.open("ab") as f:
            f.write(b"export FEATURE=1\n")
        invoke(["uninit"], "y")
        self.assertEqual(rc.read_bytes(), original + b"export FEATURE=1\n")
        rc.unlink()
        subprocess.run(
            [str(cli), *hook],
            env=env,
            start_new_session=True,
            timeout=5,
            check=True,
            capture_output=True,
        )
        self.assertFalse(rc.exists())
        invoke(["init"], "y")
        self.assertEqual(rc.stat().st_mode & 0o777, 0o600)
        rc.rename(home / "real")
        rc.symlink_to("real")
        invoke(hook)
        self.assertTrue(rc.is_symlink())
