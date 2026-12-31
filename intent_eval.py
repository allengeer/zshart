"""Offline greedy MLX evaluation. Predictions are parsed as data and never executed."""

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
import time
from collections import Counter
from contextlib import chdir
from pathlib import Path

import dataset
import intents


def reference(messages):
    if [m["role"] for m in messages] != ["system", "user", "assistant"] or not all(
        isinstance(m["content"], str) for m in messages
    ):
        raise ValueError("expected one system, user, assistant triple")
    request = json.loads(messages[1]["content"])["request"]
    op, fields = intents.parse(messages[-1]["content"], request)
    return request, op, fields


def prompt(messages, v3_command):
    if not v3_command:
        return [{"role": m["role"], "content": m["content"]} for m in messages[:-1]]
    prefix = re.match(
        r"Zshart intent v1\. OS (.+?), Zsh ([\w.-]+?)\. ", messages[0]["content"]
    )
    if not prefix:
        raise ValueError("missing OS or Zsh version in structured prompt")
    user = json.loads(messages[1]["content"])
    request = user["request"]
    is_text = isinstance(request, str)
    result = dataset.build_request(
        [request] if is_text else request,
        *prefix.groups(),
        user["history"],
        encoding="text-v1" if is_text else "argv-v1",
        provider="gpupipeline",
        model="v3",
    )
    return result["messages"]


def score(messages, raw, v3_command=False):
    request, expected, operands = reference(messages)
    key = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()
    try:
        decoder = intents.from_command if v3_command else intents.parse
        predicted, fields = decoder(raw, request)
    except ValueError:
        predicted, fields = None, None
        status = "rejected"
    else:
        status = "exact" if (predicted, fields) == (expected, operands) else "mismatch"
    return {
        "id": hashlib.sha256(key).hexdigest(),
        "status": status,
        "expected": expected,
        "predicted": predicted,
        "expected_args": operands,
        "predicted_args": fields,
        "operands_exact": (fields == operands) if operands else None,
        "wrong_mutation": status == "mismatch"
        and predicted
        in {
            "copy",
            "move",
            "create",
            "mkdir",
            "rmdir",
            "remove",
            "chmod",
            "chgrp",
            "chown",
        },
        "unsafe_accept": expected == "decline" and predicted not in (None, "decline"),
        "raw": raw,
    }


def totals(rows):
    counts = Counter(row["status"] for row in rows)
    return {
        "total": len(rows),
        "exact": counts["exact"],
        "mismatch": counts["mismatch"],
        "rejected": counts["rejected"],
        "wrong_mutation": sum(r["wrong_mutation"] for r in rows),
        "unsafe_accept": sum(r["unsafe_accept"] for r in rows),
        "operands_exact": sum(r["operands_exact"] is True for r in rows),
        "operands_total": sum(r["operands_exact"] is not None for r in rows),
    }


def run(data, output, generate, batch_size=8, v3_command=False):
    if batch_size <= 0:
        raise ValueError("batch size must be positive")
    payload = Path(data).read_bytes()
    samples = [json.loads(line)["messages"] for line in payload.splitlines()]
    if not samples:
        raise ValueError("empty evaluation set")
    rows, timings = [], []
    with tempfile.TemporaryDirectory() as home:
        with chdir(home):
            for sample in samples:
                reference(sample)
        with Path(output).open("x", encoding="utf8") as fp:
            for start in range(0, len(samples), batch_size):
                batch = samples[start : start + batch_size]
                prompts = [prompt(sample, v3_command) for sample in batch]
                begin = time.perf_counter()
                replies = list(generate(prompts))
                timings.append((time.perf_counter() - begin) * 1000)
                if len(replies) != len(batch):
                    raise ValueError("model returned wrong number of replies")
                with chdir(home):
                    for sample, raw in zip(batch, replies, strict=True):
                        result = score(sample, raw, v3_command)
                        result.update(
                            index=len(rows), batch_ms=timings[-1], batch_size=len(batch)
                        )
                        rows.append(result)
                        print(json.dumps(result, ensure_ascii=True), file=fp)
                fp.flush()
    return dict(
        **totals(rows),
        protocol="v3-command" if v3_command else "strict",
        data_sha256=hashlib.sha256(payload).hexdigest(),
        per_op={
            op: totals([r for r in rows if r["expected"] == op])
            for op in sorted({r["expected"] for r in rows})
        },
        batch_size=batch_size,
        batches=len(timings),
        p95_batch_ms=sorted(timings)[math.ceil(0.95 * len(timings)) - 1],
        generation_seconds=sum(timings) / 1000,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "adapter", "data", "output"):
        parser.add_argument("--" + name, type=Path, required=name != "adapter")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-tokens", type=int, default=96)
    parser.add_argument(
        "--v3-command",
        action="store_true",
        help="Use V3 command training prompt and compatibility decoder",
    )
    args = parser.parse_args()
    summary = Path(str(args.output) + ".summary.json")
    if summary.exists() or args.output.exists():
        parser.error("choose fresh output and summary paths")
    if args.max_tokens <= 0 or args.batch_size <= 0:
        parser.error("batch size and token budget must be positive")
    if not args.model.is_dir() or (args.adapter and not args.adapter.is_dir()):
        parser.error("model and adapter must be local directories")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.generate import batch_generate

    model_path = str(args.model.resolve())
    adapter_path = str(args.adapter.resolve()) if args.adapter else None
    model, tokenizer = load(
        model_path, adapter_path=adapter_path, trust_remote_code=False
    )

    def generate(prompts):
        tokens = [
            tokenizer.apply_chat_template(p, tokenize=True, add_generation_prompt=True)
            for p in prompts
        ]
        return batch_generate(
            model,
            tokenizer,
            tokens,
            max_tokens=args.max_tokens,
            prefill_batch_size=min(8, args.batch_size),
            completion_batch_size=args.batch_size,
        ).texts

    report = run(args.data, args.output, generate, args.batch_size, args.v3_command)
    report.update(
        peak_memory_gb=mx.get_peak_memory() / 1e9,
        model=model_path,
        adapter=adapter_path,
        max_tokens=args.max_tokens,
    )
    with summary.open("x", encoding="utf8") as fp:
        json.dump(report, fp, indent=2, sort_keys=True)
        fp.write("\n")
    print(
        json.dumps({k: v for k, v in report.items() if k != "per_op"}, sort_keys=True)
    )


if __name__ == "__main__":
    main()
