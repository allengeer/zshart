"""Offline generation, with separate raw decoding diagnostics. Never dispatch."""

import argparse
import json
import os
from pathlib import Path

import intent_eval
import slot_model
import slot_scope


def evaluate(data, out, adapter, scoped=False):
    if (adapter / "SCOPED").exists() and not scoped:
        raise ValueError("use --scoped for this adapter")
    restore = slot_scope.restore if scoped else slot_model.restore
    os.environ["HF_HUB_OFFLINE"] = "1"
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.generate import batch_generate

    model, tokenizer = load(
        Path("artifacts/base").read_text().strip(),
        adapter_path=str(adapter),
        trust_remote_code=False,
    )

    def predict(prompts):
        batch = [slot_model.encode(messages) for messages in prompts]
        tokens = [
            tokenizer.apply_chat_template(m, tokenize=True, add_generation_prompt=True)
            for m, _ in batch
        ]
        raw = batch_generate(
            model,
            tokenizer,
            tokens,
            max_tokens=96,
            prefill_batch_size=8,
            completion_batch_size=8,
        ).texts
        for output, (masked, slots) in zip(raw, batch, strict=True):
            try:
                proposal = restore(output, masked, slots)
            except ValueError:
                proposal = ""
            print(json.dumps(output), file=log)
            yield proposal

    with Path(str(out) + ".raw").open("x") as log:
        report = intent_eval.run(data, out, predict)
    report.update(
        peak_memory_gb=mx.get_peak_memory() / 1e9,
        protocol="scoped" if scoped else "slot",
        max_tokens=96,
    )
    Path(str(out) + ".summary.json").write_text(json.dumps(report, indent=2))
    print({k: v for k, v in report.items() if k != "per_op"})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("data", "out", "adapter"):
        p.add_argument(key, type=Path)
    p.add_argument("--scoped", action="store_true")
    args = p.parse_args()
    evaluate(args.data, args.out, args.adapter, args.scoped)
