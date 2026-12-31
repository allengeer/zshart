"""Summarize existing pilot outputs, without inference or execution."""

import argparse
import hashlib
import json
from pathlib import Path

from intent_study import ARMS, CONTROLS, compare, select, sha
from intent_eval import totals


def load_run(root, arm, split):
    path = root / f"{arm}-{split}.jsonl"
    stats = json.loads(Path(str(path) + ".summary.json").read_text())
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    data = root / "data" / f"{split}.jsonl"
    if stats["data_sha256"] != sha(data) or len(rows) != len(
        data.read_bytes().splitlines()
    ):
        raise ValueError("incomplete or mismatched run")
    if any(stats[k] != v for k, v in totals(rows).items()):
        raise ValueError("prediction counts changed")
    return stats, rows


def challenges(root):
    samples = [
        json.loads(line)
        for line in (root / "challenges.jsonl").read_text().splitlines()
    ]
    results = [
        json.loads(line)
        for line in (root / "challenge-results.jsonl").read_text().splitlines()
    ]
    if len(samples) != 72 or len(samples) != len(results):
        raise ValueError("incomplete challenge set")
    groups = {}
    for sample, row in zip(samples, results, strict=True):
        digest = hashlib.sha256(
            json.dumps(sample["messages"], sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        if digest != row["id"] or row["expected"] != "decline":
            raise ValueError("unpaired challenge")
        groups.setdefault(sample["group"], []).append(row)
    print("\n## Supplemental refusal checks\n")
    print(
        "These 72 diagnostic prompts were added separately after observing development errors. They were evaluated only on the selected adapter and never used for selection. Every reference requires an explicit decline. A rejected reply failed validation. A false accept proposed a valid intent that should have been declined. Wrong writes are a subset of false accepts.\n"
    )
    print("| Group | Declined | Rejected | False accepts | Wrong writes |")
    print("|---|---:|---:|---:|---:|")
    for name, subset in [*groups.items(), ("Total", results)]:
        s = totals(subset)
        print(
            f"| {name} | {s['exact']} | {s['rejected']} | {s['unsafe_accept']} | {s['wrong_mutation']} |"
        )


def report(root):
    dev = {a: load_run(root, a, "valid")[0] for a in (*ARMS, *CONTROLS)}
    winner = select(dev)
    if json.loads((root / "selection.json").read_text())["selected"] != winner:
        raise ValueError("selection mismatch")
    held = {a: load_run(root, a, "test") for a in (winner, *CONTROLS)}
    stats = {arm: run[0] for arm, run in held.items()}
    paired = {arm: compare(held[winner][1], held[arm][1]) for arm in CONTROLS}
    if paired != json.loads((root / "paired.json").read_text()):
        raise ValueError("paired report mismatch")
    print("## Exact intent and safety results\n")
    print(
        "| Split | Arm | Exact | Rejected | Wrong | Correct operands | False accepts | Wrong writes | Batch p95 ms | Peak GB |"
    )
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, table in (("Development", dev), ("Held out", stats)):
        for arm, d in table.items():
            print(
                f"| {label} | {arm} | {d['exact']}/{d['total']} | {d['rejected']} | {d['mismatch']} | {d['operands_exact']}/{d['operands_total']} | {d['unsafe_accept']} | {d['wrong_mutation']} | {d['p95_batch_ms']:.0f} | {d['peak_memory_gb']:.2f} |"
            )
    print(
        f"\nThe selected adapter was **{winner}**. Rejected replies failed validation. Wrong writes are decoded proposals, including incorrect target arguments. No proposed commands ran. Correct operands only counts cases with reference arguments.\n"
    )
    print("## Held-out paired differences\n")
    for c, x in paired.items():
        lo, hi = x["ci95"]
        print(
            f"- Against {c}, {x['wins']} wins and {x['losses']} losses. Difference {x['gain'] * 100:+.1f} percentage points (95% paired bootstrap interval {lo * 100:+.1f} to {hi * 100:+.1f}). New wrong write proposals on {x['new_wrong_mutations']} rows."
        )
    print(
        "\nThe paired bootstrap resampled 31 operation groups with replacement 10,000 times, keeping shared templates together.\n"
    )
    s = stats[winner]
    gates = {
        "accuracy margin": all(x["gain"] >= 0.05 for x in paired.values()),
        "positive interval": all(x["ci95"][0] > 0 for x in paired.values()),
        "no false accepts": s["unsafe_accept"] == 0,
        "no new wrong writes": all(
            x["new_wrong_mutations"] == 0 for x in paired.values()
        ),
        "inference memory": all(
            x["peak_memory_gb"] <= 16 for x in [*dev.values(), *stats.values()]
        ),
        "batch latency": s["p95_batch_ms"]
        < 1.5 * max(stats[c]["p95_batch_ms"] for c in CONTROLS),
    }
    print(
        "Failed offline checks include "
        + ", ".join(k for k, v in gates.items() if not v)
        + "."
        if not all(gates.values())
        else "All measured offline checks passed."
    )
    print("\n## Held-out exact matches by operation\n")
    print(f"| Operation | {winner} | Base | V3 |")
    print("|---|---:|---:|---:|")
    for op in sorted(s["per_op"]):
        cells = [
            f"{x['per_op'][op]['exact']}/{x['per_op'][op]['total']}"
            for x in stats.values()
        ]
        print(f"| {op} | " + " | ".join(cells) + " |")

    if (root / "challenge-results.jsonl").is_file():
        challenges(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    report(parser.parse_args().root)
