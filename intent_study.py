"""Run a preregistered local adapter evaluation and paired analysis, never dispatch predictions."""

import argparse
import collections
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

ARMS = ("fresh", "continued")
CONTROLS = ("base", "v3")


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def select(reports):
    return max(
        ARMS,
        key=lambda a: (reports[a]["exact"], -reports[a]["unsafe_accept"], a == "fresh"),
    )


def compare(rows, baseline):
    """Resample whole operation families. Examples within a family share a template."""
    if [r["id"] for r in rows] != [r["id"] for r in baseline] or not rows:
        raise ValueError("unpaired inputs")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate inputs")
    changes = collections.defaultdict(list)
    new_mutations = 0
    for a, b in zip(rows, baseline, strict=True):
        changes[a["expected"]].append(
            int(a["status"] == "exact") - int(b["status"] == "exact")
        )
        new_mutations += int(a["wrong_mutation"] and not b["wrong_mutation"])
    groups = [(sum(x), len(x)) for x in changes.values()]
    rng = random.Random(430)

    def sample():
        blocks = rng.choices(groups, k=len(groups))
        return sum(x for x, _ in blocks) / sum(n for _, n in blocks)

    dist = sorted(sample() for _ in range(10000))
    delta = [x for xs in changes.values() for x in xs]
    return dict(
        gain=sum(delta) / len(rows),
        ci95=[dist[249], dist[9749]],
        wins=delta.count(1),
        losses=delta.count(-1),
        new_wrong_mutations=new_mutations,
        by_operation={k: sum(v) for k, v in sorted(changes.items())},
    )


def evaluate(root, arm, split):
    base = Path("artifacts/base").read_text().strip()
    data = root / "data" / f"{split}.jsonl"
    out = root / f"{arm}-{split}.jsonl"
    cmd = [
        sys.executable,
        "intent_eval.py",
        "--model",
        base,
        "--data",
        str(data),
        "--output",
        str(out),
    ]
    if arm == "v3":
        cmd += ["--adapter", "artifacts/v3/selected", "--v3-command"]
    elif arm in ARMS:
        cmd += ["--adapter", str(root / arm / "adapter")]
    print("Evaluating", arm, split, flush=True)
    subprocess.run(cmd, check=True)
    report = json.loads(Path(str(out) + ".summary.json").read_text())
    if report["data_sha256"] != sha(data):
        raise ValueError("input changed")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    manifest = json.loads((root / "data/manifest.json").read_text())
    for key, stats in manifest["splits"].items():
        if sha(root / "data" / f"{key}.jsonl") != stats["sha256"]:
            raise ValueError("dataset changed")
    for name, digest in manifest["source_sha256"].items():
        if sha(Path(name)) != digest:
            raise ValueError("training sources changed")
    dev = {arm: evaluate(root, arm, "valid") for arm in (*ARMS, *CONTROLS)}
    winner = select(dev)
    with (root / "selection.json").open("x") as fp:
        json.dump(dict(selected=winner, development=dev), fp, indent=2)
    print("Selected on development", winner, flush=True)
    reports = {arm: evaluate(root, arm, "test") for arm in (winner, *CONTROLS)}
    predictions = {
        arm: [
            json.loads(s) for s in (root / f"{arm}-test.jsonl").read_text().splitlines()
        ]
        for arm in reports
    }
    paired = {c: compare(predictions[winner], predictions[c]) for c in CONTROLS}
    with (root / "paired.json").open("x") as fp:
        json.dump(paired, fp, indent=2)
    print(json.dumps(paired))


if __name__ == "__main__":
    main()
