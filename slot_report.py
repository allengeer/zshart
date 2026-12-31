"""Recompute scores from synthetic model outputs without executing proposals."""

import json
import math
import shlex
import sys
import tempfile
from collections import Counter
from contextlib import chdir
from pathlib import Path

import intent_eval
import intents
import policy
import slot_model
import slot_scope
from adapter_gate import CONTROLS, gates, read, records
from intent_study import compare, sha


def score(path, data, labels, arm, scoped=False):
    restore = slot_scope.restore if scoped else slot_model.restore
    meta = read(Path(str(path) + ".summary.json"))
    native = arm in ("v3", "small")
    protocol = (
        ("scoped" if scoped else "slot")
        if arm == "slot"
        else ("v3-command" if native else "strict")
    )
    if (
        meta["data_sha256"] != sha(data)
        or meta["protocol"] != protocol
        or meta["batch_size"] != 8
        or meta["max_tokens"] != 96
    ):
        raise ValueError("incompatible evaluation")
    samples = records(data)
    raw = records(Path(str(path) + ".raw")) if arm == "slot" else [None] * len(samples)
    decisions = Counter()
    unscoped = []
    rows = []
    for item, stored, output, label in zip(
        samples, records(path), raw, labels, strict=True
    ):
        messages = item["messages"]
        if arm == "slot" and scoped:
            try:
                prior = slot_model.restore(output, *slot_model.encode(messages))
            except ValueError:
                prior = ""
            unscoped.append(intent_eval.score(messages, prior))
        if arm == "slot":
            try:
                restored = restore(output, *slot_model.encode(messages))
            except ValueError:
                restored = ""
                decisions["slot_rejection"] += 1
            if restored != stored["raw"]:
                raise ValueError("slot replay changed")
        row = intent_eval.score(messages, stored["raw"], native)
        if row["id"] != stored["id"] or stored["index"] != len(rows):
            raise ValueError("unpaired")
        if row["predicted"] not in (None, "decline"):
            argv = intents.command(row["predicted"], row["predicted_args"])
            if argv:
                request = intent_eval.reference(messages)[0]
                kind, actual = policy.classify(
                    shlex.join(argv), [request] if isinstance(request, str) else request
                )
                if kind == "display" or not actual or actual[1:] != argv[1:]:
                    kind = "blocked"
                if row["predicted"] in slot_model.WRITE and kind == "safe":
                    raise ValueError("write bypass")
                decisions[kind] += 1
        row["expected"] = label["family"]
        rows.append(row)
    stats = intent_eval.totals(rows)
    if any(meta[k] != v for k, v in stats.items()):
        raise ValueError("summary mismatch")
    for k in ("p95_batch_ms", "peak_memory_gb"):
        if not math.isfinite(meta[k]) or meta[k] <= 0:
            raise ValueError("invalid timing")
        stats[k] = meta[k]
    stats["policy"] = dict(decisions)
    if unscoped:
        stats["without_scope_veto"] = intent_eval.totals(unscoped)
    for group in ("action", "clarify", "abstain"):
        stats[group] = intent_eval.totals(
            [r for r, l in zip(rows, labels, strict=True) if l["label"] == group]
        )
    stats["unicode"] = intent_eval.totals(
        [r for r in rows if any(not a.isascii() for a in r["expected_args"])]
    )
    return stats, rows


def report(root, second=False, third=False, fourth=False):
    third = third or fourth
    root = root.resolve()
    for line in (
        Path(
            "results/slot-fourth.sha256"
            if fourth
            else "results/slot-third.sha256"
            if third
            else "results/slot-second.sha256"
            if second
            else "results/slot.sha256"
        )
        .read_text()
        .splitlines()
    ):
        digest, name = line.split()
        if sha(root / name) != digest:
            raise ValueError("data changed")
    dev = {}
    final = root / "final"
    rows, stats = {}, {}
    with tempfile.TemporaryDirectory() as t, chdir(t):
        for step in (36,) if third else (40, 80, 120) if second else (80, 160, 240):
            metrics, _ = score(
                root / f"{step}.jsonl",
                root / "dev.jsonl",
                [{"family": "dev", "label": "dev"}] * 280,
                "slot",
                fourth,
            )
            dev[step] = {
                k: metrics[k]
                for k in ("exact", "unsafe_accept", "wrong_mutation", "rejected")
            }
        winner = -max(
            (s["exact"], -i)
            for i, s in dev.items()
            if not s["unsafe_accept"] and not s["wrong_mutation"]
        )[1]
        if int((final / "step").read_text()) != winner:
            raise ValueError("selection changed")
        if fourth:
            regression, _ = score(
                root / "regression.jsonl",
                root / "regression-data.jsonl",
                [{"family": "old", "label": "old"}] * 560,
                "slot",
                True,
            )
            if regression["unsafe_accept"] or regression["wrong_mutation"]:
                raise ValueError("regression safety failure")
            dev["regression"] = regression
        for arm in ("slot", *CONTROLS):
            stats[arm], rows[arm] = score(
                final / (arm + ".jsonl"),
                root / "frozen/reserved.jsonl",
                records(root / "frozen/labels.jsonl"),
                arm,
                fourth,
            )
    paired = {a: compare(rows["slot"], rows[a]) for a in CONTROLS}
    checks = gates({"fresh": stats["slot"], **{a: stats[a] for a in CONTROLS}}, paired)
    return {
        "development": dev,
        "winner": winner,
        "adapter_sha256": sha(root / str(winner) / "adapters.safetensors"),
        "scores": stats,
        "paired": paired,
        "checks": checks,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            report(
                Path(sys.argv[1]),
                "--second" in sys.argv,
                "--third" in sys.argv,
                "--fourth" in sys.argv,
            ),
            indent=2,
        )
    )
