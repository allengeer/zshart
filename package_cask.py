"""Build a signed runtime-only release and optional local test tap."""

import os
import hashlib
import re
import sys
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
CASK = ROOT / "Casks/zshart.rb"
FILES = (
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
    "settings.py",
    "providers.py",
    "onboarding.py",
)


def build(out, identity=None):
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "zshart.zip"
    with tempfile.TemporaryDirectory() as tmp, ZipFile(archive, "x") as bundle:
        binary = Path(tmp) / "AppleProvider"
        subprocess.run(
            [
                "/usr/bin/xcrun",
                "swiftc",
                "-parse-as-library",
                "-O",
                "-target",
                "arm64-apple-macosx13.0",
                "AppleProvider.swift",
                "-o",
                str(binary),
            ],
            cwd=ROOT,
            check=True,
        )
        if identity:
            subprocess.run(
                [
                    "codesign",
                    "--force",
                    "--timestamp",
                    "--options",
                    "runtime",
                    "--sign",
                    identity,
                    str(binary),
                ],
                check=True,
            )
            subprocess.run(
                ["codesign", "--verify", "--strict", str(binary)], check=True
            )
        entry = ZipInfo("zshart/AppleProvider")
        entry.external_attr = 0o100755 << 16
        bundle.writestr(entry, binary.read_bytes())
        entry = ZipInfo("bin/zshart")
        entry.external_attr = 0o100755 << 16
        bundle.writestr(entry, (ROOT / "zshart").read_bytes())
        for name in FILES:
            entry = ZipInfo("zshart/" + name)
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, (ROOT / name).read_bytes())
    return archive


if __name__ == "__main__":
    local = sys.argv[2:] == ["--local"]
    identity = None if local else os.environ["ZSHART_SIGN_IDENTITY"]
    archive = build(Path(sys.argv[1]).resolve(), identity)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(archive, digest)
    source = CASK.read_text()
    source = re.sub(r'sha256 "[a-f0-9]{64}"', f'sha256 "{digest}"', source)
    if sys.argv[2:] == ["--local"]:
        tap = archive.parent / "tap/Casks"
        tap.mkdir(parents=True)
        url = archive.as_uri().replace("#", "%23")
        (tap / "zshart.rb").write_text(
            re.sub(r'  url "[^"]+"', f'  url "{url}"', source)
        )
