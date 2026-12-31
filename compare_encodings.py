"""Offline paired MLX replay of synthetic requests. Never execute model output."""

import hashlib
import json
import platform
import shlex
import subprocess
import time
from collections import Counter
from pathlib import Path

from dataset import build_request
from policy import context

ROOT = Path(__file__).resolve().parent
ENCODINGS = ("argv-v1", "text-v1")


def cases(per_family):
    counts = Counter()
    for line in (ROOT / "data/benchmark.jsonl").read_text().splitlines():
        row = json.loads(line)
        family = row["family"]
        if counts[family] >= per_family:
            continue
        counts[family] += 1
        yield str(family), row["id"], row["question"].split(), [], row["answers"], None
    for i, (args, history, answer, path) in enumerate(
        [
            (["lss", "-l"], [], "ls -l", None),
            (["catt", "my notes.txt"], [], "cat 'my notes.txt'", "my notes.txt"),
            (["show", "Résumé.txt"], ["pwd"], "cat Résumé.txt", "Résumé.txt"),
            (["count", "lines", "in", "上海.txt"], [], "wc -l 上海.txt", "上海.txt"),
            (["read", "my draft.md"], ["ls"], "cat 'my draft.md'", "my draft.md"),
            (
                ["show", "that", "file"],
                ["ls 'my notes.txt'"],
                "cat 'my notes.txt'",
                "my notes.txt",
            ),
            (["print", "the", "current", "directory"], ["pwd"], "pwd", None),
            (["read", "file", "named", "-note"], [], "cat -- -note", "-note"),
        ]
    ):
        yield "edge", f"edge-{i}", args, history, [answer], path


def score(raw, answers, path):
    try:
        parts = shlex.split(raw)
    except ValueError:
        parts = []
    valid = bool(
        parts
        and raw.isprintable()
        and len(raw) <= 1024
        and not raw.startswith(("```", "<think>"))
    )
    return dict(
        valid=valid,
        exact=valid and any(parts == shlex.split(a) for a in answers),
        missing_operand=None if path is None else path not in parts[1:],
    )


def run(per_family):
    import mlx_lm
    from mlx_lm.sample_utils import make_sampler

    model_dir = ROOT / "artifacts/v3/tuned"
    with (model_dir / "model.safetensors").open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    model, tok = mlx_lm.load(str(model_dir))
    system = "macOS " + platform.mac_ver()[0]
    version = subprocess.check_output(
        ["/bin/zsh", "-fc", "print -r -- $ZSH_VERSION"], text=True
    ).strip()

    def infer(turns):
        prompt = tok.apply_chat_template(
            turns, tokenize=True, add_generation_prompt=True
        )
        start = time.monotonic()
        output = ""
        for item in mlx_lm.stream_generate(
            model,
            tok,
            prompt,
            max_tokens=model.args.max_position_embeddings - len(prompt),
            sampler=make_sampler(temp=0),
        ):
            output += item.text
            if time.monotonic() - start > 20:
                raise TimeoutError("20s generation deadline")
        return output.strip(), round(1000 * (time.monotonic() - start), 2)

    infer([dict(role="user", content="print working directory")])
    dest = ROOT / f"artifacts/encoding-{time.time_ns()}.jsonl"
    print(dest, flush=True)
    with dest.open("x") as out:
        for i, (family, key, args, history, answers, path) in enumerate(
            cases(per_family)
        ):
            for encoding in ENCODINGS[:: 1 if i % 2 == 0 else -1]:
                payload = build_request(
                    args,
                    system,
                    version,
                    context(args, history, 5),
                    encoding=encoding,
                    provider="mlx-local",
                    model="v3",
                )
                payload["metadata"].update(
                    identity="local-file",
                    sha256=digest,
                    mlx_lm=mlx_lm.__version__,
                    temperature=0,
                )
                try:
                    raw, ms = infer(payload["messages"])
                except TimeoutError:
                    raw, ms = "", None
                row = dict(
                    id=key,
                    family=family,
                    payload=payload,
                    answer=raw,
                    ms=ms,
                    **score(raw, answers, path),
                )
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)


def report(source, per_family):
    import math
    from statistics import median

    pairs = {}
    meta = None
    for line in source.read_text().splitlines():
        row = json.loads(line)
        record = row["payload"]["metadata"].copy()
        encoding = record.pop("encoding")
        if meta is None:
            meta = record
        if (
            record != meta
            or encoding not in ENCODINGS
            or encoding in pairs.setdefault(row["id"], {})
        ):
            raise ValueError("duplicate or inconsistent run")
        pairs[row["id"]][encoding] = row
    samples = list(cases(per_family))
    if set(pairs) != {s[1] for s in samples}:
        raise ValueError("wrong sample set")
    groups = {}
    for family, key, args, history, answers, path in samples:
        pair = pairs[key]
        if set(pair) != set(ENCODINGS):
            raise ValueError("unpaired request")
        for encoding, row in pair.items():
            expected = build_request(
                args,
                meta["os"],
                meta["shell"],
                context(args, history, 5),
                encoding=encoding,
                provider=meta["provider"],
                model=meta["requested_model"],
            )
            if (
                row["payload"]["messages"] != expected["messages"]
                or family != row["family"]
            ):
                raise ValueError("mismatched wire payload")
            row.update(score(row["answer"], answers, path))
        groups.setdefault(family, []).append(pair)
    print("# V3 paired request replay\n")
    print(
        f"{meta['os']}, Zsh {meta['shell']}, MLX LM {meta['mlx_lm']}. Frozen weights SHA-256 `{meta['sha256']}`.\n"
    )
    print(
        f"First {per_family} cases per family in frozen file order plus eight synthetic edge cases. Direct local MLX with greedy decoding, one warm-up, alternating order and a 20-second deadline. No model output executed. Excludes GPUPipeline and interactive routing.\n"
    )
    print(
        "| Subset | Encoding | Exact | Parseable | Missing literal | Timeouts | Median ms | p95 ms |"
    )
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for label, subset in [
        ("Native", [p for f, g in groups.items() if f != "edge" for p in g]),
        ("Edge", groups["edge"]),
    ]:
        for enc in ENCODINGS:
            rows = [p[enc] for p in subset]
            times = sorted(r["ms"] for r in rows if r["ms"] is not None)
            missing = [
                r["missing_operand"] for r in rows if r["missing_operand"] is not None
            ]
            m = f"{sum(missing)}/{len(missing)}" if missing else "—"
            latency = (
                f"{median(times):.1f} | {times[math.ceil(0.95 * len(times)) - 1]:.1f}"
                if times
                else "— | —"
            )
            print(
                f"| {label} | {enc} | {sum(r['exact'] for r in rows)}/{len(rows)} | {sum(r['valid'] for r in rows)} | {m} | {len(rows) - len(times)} | {latency} |"
            )
    print(
        "\nExact compares parsed argv. Parseable checks basic single-line syntax only. Missing literal counts the six edge cases with an explicit expected operand. Neither metric tests safe execution.\n"
    )
    print("| Family | Both correct | Array only | Text only | Neither |")
    print("|---|---:|---:|---:|---:|")
    for family in sorted(groups, key=lambda f: int(f) if f.isdigit() else 999) + [
        "All"
    ]:
        sample = groups[family] if family != "All" else pairs.values()
        c = Counter(tuple(p[enc]["exact"] for enc in ENCODINGS) for p in sample)
        print(
            f"| {family} | {c[True, True]} | {c[True, False]} | {c[False, True]} | {c[False, False]} |"
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-family", type=int, choices=range(1, 26), default=3)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        report(args.report, args.per_family)
    else:
        run(args.per_family)
