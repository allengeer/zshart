"""Trace the synthetic source boundary and check independent regression inputs."""

import json
import runpy
import tempfile
from contextlib import chdir
from pathlib import Path

import intent_training
from intent_study import sha
from release_corpus import index, norm, reserved


def inventory():
    sources = {}
    rows = list(reserved())
    with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
        prompts = index(rows)["prompt"]
    for path in map(
        Path,
        (
            "data/train.jsonl",
            "data/valid.jsonl",
            "data/benchmark.jsonl",
            "tests/stress_zsh.py",
        ),
    ):
        if path.suffix == ".py":
            requests = [q for _, q, _ in runpy.run_path(str(path))["cases"]()]
        else:
            requests = []
            for line in path.read_text().splitlines():
                record = json.loads(line)
                if "question" in record:
                    requests.append(record["question"])
                else:
                    req = json.loads(record["messages"][1]["content"])["request"]
                    requests.append(" ".join(req) if isinstance(req, list) else req)
        shared = prompts.intersection(map(norm, requests))
        if shared:
            raise ValueError("confirmation request seen in legacy inputs")
        sources[str(path)] = {
            "sha256": sha(path),
            "records": len(requests),
            "confirmation_prompt_overlap": len(shared),
        }
    with tempfile.TemporaryDirectory() as tmp:
        generated = intent_training.build(Path(tmp) / "data")
    pilot = json.loads(Path("results/intent-pilot-manifest.json").read_text())
    if generated["splits"] != pilot["splits"]:
        raise ValueError("training data changed")
    return {
        "origin": "Zshart contributors, original synthetic prompts and responses",
        "terms": "Project evaluation only. No separate redistribution grant assumed.",
        "upstream_revision": "a1e8bebc3941974e98522df811b52f3f509cb030",
        "external_rows": 0,
        "inputs": sources,
        "generator_sha256": {
            p: sha(Path(p))
            for p in (
                "release_corpus.py",
                "intent_training.py",
                "intent_prompt.py",
                "dataset.py",
                "intents.py",
                "policy.py",
            )
        },
        "pilot_splits": {
            s: {"rows": v["rows"], "sha256": v["sha256"]}
            for s, v in generated["splits"].items()
        },
    }


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
