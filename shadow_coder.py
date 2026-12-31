"""Run the command-protocol comparison on a local GGUF over a private socket."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

import intent_eval


def evaluate(model, data, output):
    model = model.resolve(strict=True)
    with model.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        sock = str(Path(tmp) / "model.sock")
        curl = ["curl", "-fsS", "--max-time", "60", "--unix-socket", sock]
        start = time.monotonic()
        server = subprocess.Popen(
            [
                "llama-server",
                "--offline",
                "--host",
                sock,
                "-m",
                str(model),
                "-c",
                "4096",
                "-np",
                "1",
                "--alias",
                "shadow",
            ]
        )
        try:
            while server.poll() is None and time.monotonic() - start < 90:
                if (
                    Path(sock).exists()
                    and subprocess.run(
                        curl + ["http://localhost/health"],
                        check=False,
                        capture_output=True,
                    ).returncode
                    == 0
                ):
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("local GGUF server failed to start")
            cold = time.monotonic() - start

            def generate(prompts):
                for messages in prompts:
                    payload = {
                        "model": "shadow",
                        "messages": messages,
                        "temperature": 0,
                        "max_tokens": 96,
                        "cache_prompt": False,
                        "seed": 430,
                    }
                    response = json.loads(
                        subprocess.check_output(
                            curl
                            + [
                                "-H",
                                "Content-Type: application/json",
                                "--data-binary",
                                "@-",
                                "http://localhost/v1/chat/completions",
                            ],
                            input=json.dumps(payload).encode(),
                        )
                    )
                    yield response["choices"][0]["message"]["content"]

            report = intent_eval.run(data, output, generate, 1, True)
            report.update(model=model.name, sha256=digest, load_seconds=cold)
            with Path(str(output) + ".summary.json").open("x") as fp:
                json.dump(report, fp, indent=2)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "data", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    evaluate(args.model, args.data, args.output)
