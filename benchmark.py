import json
import os
import platform
import shlex
import statistics
import subprocess
import sys
import time
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)


VERSIONS = {f"v{i}" for i in range(2, 10)} | {
    "fresh",
    "from-v3",
    "small",
    "small-base",
    "large-control",
    "shellper",
    "shellper-default",
    "coder-raw",
}


def run(model):
    if model not in VERSIONS | {"base", "tuned"}:
        raise ValueError(model)
    target = Path(
        f"artifacts/{model}/native.jsonl"
        if model in VERSIONS
        else f"results/{model}.jsonl"
    )
    resume = os.getenv("ZSHART_RESUME") == "1" and target.exists()
    tasks = [
        json.loads(line)
        for line in Path("data/benchmark.jsonl").read_text().splitlines()
    ]
    done = (
        [json.loads(line)["id"] for line in target.read_text().splitlines()]
        if resume
        else []
    )
    if done != [item["id"] for item in tasks[: len(done)]]:
        raise ValueError("Incomplete run does not match frozen benchmark order")
    env = dict(os.environ, ZSHART_CAPTURE="1", ZSHART_MODEL=model)
    script = 'source ./zshart.zsh; while IFS= read -r q; do _zshart_missing_ "$q" || exit 127; done'
    with (
        subprocess.Popen(
            ["/bin/zsh", "-ifc", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=env,
        ) as z,
        target.open("a" if resume else "w") as out,
    ):
        for index, r in enumerate(tasks[len(done) :]):
            start = time.monotonic()
            print(r["question"], file=z.stdin, flush=True)
            result = json.loads(z.stdout.readline())
            result["seconds"] = time.monotonic() - start
            if (
                "error" in result
                and index == 0
                and "Interactive inference timeout" not in result["error"]
            ):
                raise ValueError(result)
            try:
                result["correct"] = any(
                    shlex.split(result.get("answer", "")) == shlex.split(a)
                    for a in r["answers"]
                )
            except ValueError:
                result["correct"] = False
            print(json.dumps(dict(id=r["id"], **result)), file=out, flush=True)
        z.stdin.close()
        assert z.wait() == 0


def validation_path(model):
    version = model if model in VERSIONS else "v2"
    return Path(f"artifacts/{version}/{model}-validation.jsonl")


async def validation(model, external=False):
    """Run fixed conversations without executing a predicted command."""
    from gpu_pipeline import InferenceClient

    from dataset import VALIDATION, examples

    client = InferenceClient(
        Path("artifacts/pipeline.sock").resolve(), client_name="zshart-validation"
    )
    grouped = {answer: group for group, _, answer in examples(VALIDATION, True)}
    scores = {}
    source = Path(
        "artifacts/external/external.jsonl" if external else "data/valid.jsonl"
    )
    output = (
        Path(f"artifacts/external/{model}-holdout.jsonl")
        if external
        else validation_path(model)
    )
    with (
        source.open() as data,
        output.open("w") as out,
    ):
        for line in data:
            m = json.loads(line)["messages"]
            ref = m[-1]["content"]
            job = await client.submit(model, {"messages": m[:-1]})
            result = await job.result()
            if (
                result.get("error")
                and "Interactive inference timeout" not in result["error"]
            ):
                raise RuntimeError(result["error"])
            prediction = (result.get("output") or "").rsplit("</think>", 1)[-1].strip()
            family = ref.split()[0] if external else grouped[ref]
            scores.setdefault(family, []).append(prediction == ref)
            print(
                json.dumps(
                    dict(
                        family=family,
                        reference=ref,
                        prediction=prediction,
                        tokens=result.get("output_tokens"),
                        error=result.get("error"),
                        correct=prediction == ref,
                    )
                ),
                file=out,
                flush=True,
            )
    print(
        model,
        sum(map(sum, scores.values())),
        {k: sum(v) for k, v in scores.items()},
        flush=True,
    )


if __name__ == "__main__":
    import asyncio

    for model in sys.argv[1:]:
        if model.startswith("holdout-"):
            alias = model.removeprefix("holdout-")
            if alias not in {
                "v3",
                "from-v3",
                "fresh",
                "small",
                "small-base",
                "large-control",
                "shellper",
                "shellper-default",
                "coder-raw",
            }:
                raise ValueError(alias)
            asyncio.run(validation(alias, external=True))
        elif model.startswith("validate-"):
            alias = model.removeprefix("validate-")
            if alias not in VERSIONS | {"base", "tuned"}:
                raise ValueError(alias)
            asyncio.run(validation(alias))
        else:
            run(model)


def unwrapped_match(row, question):
    text = row.get("answer", "").strip()
    lines = text.splitlines()
    if (
        len(lines) == 3
        and lines[0] in ("```sh", "```bash", "```zsh", "```shell", "```")
        and lines[-1] == "```"
    ):
        text = lines[1]
    elif text.startswith("`") and text.endswith("`") and text.count("`") == 2:
        text = text[1:-1]
    try:
        return any(shlex.split(text) == shlex.split(a) for a in question["answers"])
    except ValueError:
        return False


def report():
    import math
    from collections import Counter

    questions = {q["id"]: q for q in map(json.loads, open("data/benchmark.jsonl"))}
    assert len(questions) == 1000

    def times(values):
        if not values:
            return "— | —"
        return f"{1000 * statistics.median(values):.1f} | {1000 * sorted(values)[math.ceil(0.95 * len(values)) - 1]:.1f}"

    lines = [
        "# Native Zsh command benchmark",
        "",
        f"{platform.platform()} · {subprocess.check_output(['/bin/zsh', '--version'], text=True).strip()}",
        "",
        "The same 1,000 Linux-target prompts ran through an interactive macOS Zsh command-not-found handler for each model. A synthetic missing verb forces lookup failure even when a prompt begins with a builtin. The handler strips the verb and sends only the question, with empty history, to a persistent capture helper. No prediction executes.",
        "",
        "A match requires the same argv after POSIX quote parsing. Markdown wrappers, alternate utilities, equivalent flag orders and platform-specific alternatives can miss. This measures strict reference matching, not semantic correctness. There are 40 task templates with 25 paths each. Treat scores as descriptive of those templates, not 1,000 independent tasks.",
        "",
        "## Results",
        "",
        "| Model | Matches | Accuracy | Errors | Cold n | Cold median ms | Cold p95 ms | Warm n | Warm median ms | Warm p95 ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    families = {}
    normalized = {}
    for model in ["base", "tuned"]:
        rows = list(map(json.loads, open(f"results/{model}.jsonl")))
        assert len(rows) == 1000 and {r["id"] for r in rows} == set(questions)
        good = sum(r["correct"] for r in rows)
        normalized[model] = sum(unwrapped_match(r, questions[r["id"]]) for r in rows)
        cold = [r["seconds"] for r in rows if r.get("load", 0) > 0]
        warm = [r["seconds"] for r in rows if r.get("load") == 0]
        errors = sum("error" in r for r in rows)
        lines.append(
            f"| {model} | {good} | {good / 10:.1f}% | {errors} | {len(cold)} | {times(cold)} | {len(warm)} | {times(warm)} |"
        )
        families[model] = Counter(
            questions[r["id"]]["family"] for r in rows if r["correct"]
        )
    delta = sum(families["tuned"].values()) - sum(families["base"].values())
    lines += [
        "",
        f"Tuning changed the strict match rate by {delta / 10:+.1f} percentage points. Latency spans shell dispatch through receipt of the prediction, excluding the interactive approval path and normal per-command Python startup. Cold means GPUPipeline reported a model load. One cold sample cannot establish a latency distribution. Errors are counted as misses.",
        "",
        "## Formatting sensitivity",
        "",
        f"Removing only a single Markdown code wrapper raises or preserves the reference match rates at {normalized['base'] / 10:.1f}% for the base model and {normalized['tuned'] / 10:.1f}% for the adapter. This diagnostic does not change the primary score or authorize execution.",
        "",
        f"The adapter matched at least one example in {len(families['tuned'])} of 40 task families. The models ran sequentially, so changes in host load can affect latency comparisons.",
        "",
        "## Matches by task",
        "",
        "| Example request | Base / 25 | Tuned / 25 |",
        "|---|---:|---:|",
    ]
    for i in range(40):
        lines.append(
            f"| {questions[i * 25]['question']} | {families['base'][i]} | {families['tuned'][i]} |"
        )
    Path("results/report.md").write_text("\n".join(lines) + "\n")


if (
    __name__ == "__main__"
    and not sys.argv[1:]
    and all(Path("results/" + m + ".jsonl").exists() for m in ["base", "tuned"])
):
    report()


def suite_report():
    """Summarize generated text without running it or flattening shell syntax."""
    import re
    from collections import Counter

    root = Path("artifacts/v2")

    def strip_fence(s):
        match = re.fullmatch(r"```(?:sh|bash|shell|zsh)?\n([^\n]+)\n```|`([^`\n]+)`", s)
        return (match[1] or match[2]) if match else s

    lines = [
        "# Expanded training suite",
        "",
        "Exact command text is compared after trimming outer whitespace. The diagnostic column removes one Markdown wrapper only. Quoting, variables and redirection stay significant. Each topic has one held-out task exercised with six operand sets. Validation examples are used for loss monitoring and are not an independent test set.",
        "",
        "| Model | Exact / 114 | Without Markdown / 114 |",
        "|---|---:|---:|",
    ]
    scores = {}
    refs = [
        json.loads(l)["messages"][-1]["content"]
        for l in Path("data/valid.jsonl").read_text().splitlines()
    ]
    for model in ("base", "tuned", "v2", "v3"):
        rows = [json.loads(l) for l in validation_path(model).read_text().splitlines()]
        assert [r["reference"] for r in rows] == refs
        scores[model] = Counter(r["family"] for r in rows if r["correct"])
        clean = sum(strip_fence(r["prediction"]) == r["reference"] for r in rows)
        lines.append(f"| {model} | {sum(scores[model].values())} | {clean} |")
    lines += [
        "",
        "## Exact matches out of six",
        "",
        "| Topic | Base | V1 | V2 | V3 |",
        "|---|---:|---:|---:|---:|",
    ]
    for group in sorted({r["family"] for r in rows}):
        lines.append(
            f"| {group} | " + " | ".join(str(scores[m][group]) for m in scores) + " |"
        )
    q = {
        r["id"]: r
        for r in map(json.loads, Path("data/benchmark.jsonl").read_text().splitlines())
    }
    lines += [
        "",
        "## Native Zsh benchmark",
        "",
        "Same 1,000 Linux-target questions in interactive macOS Zsh. Reference argv comparison uses the original scoring method. The first three runs are historical. Hardware load varied, so latency is descriptive. The persistent capture helper excludes approval and normal per-request Python startup. No predictions are executed.",
        "",
        "| Model | Exact | Without Markdown | Errors | Warm median ms | Warm p95 ms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, path in [
        ("base", Path("results/base.jsonl")),
        ("tuned", Path("results/tuned.jsonl")),
        ("v2", root / "native.jsonl"),
        ("v3", Path("artifacts/v3/native.jsonl")),
    ]:
        rows = [json.loads(l) for l in path.read_text().splitlines()]
        assert len(rows) == 1000 and {r["id"] for r in rows} == set(q)
        warm = sorted(r["seconds"] * 1000 for r in rows if r.get("load") == 0)
        good = sum(r["correct"] for r in rows)
        clean = sum(unwrapped_match(r, q[r["id"]]) for r in rows)
        errors = sum("error" in r for r in rows)
        lines.append(
            f"| {name} | {good / 10:.1f}% | {clean / 10:.1f}% | {errors} | {statistics.median(warm):.1f} | {warm[(95 * len(warm) - 1) // 100]:.1f} |"
        )
    Path("artifacts/v3/report.md").write_text("\n".join(lines) + "\n")


def rounds_report():
    """Use paired frozen IDs to distinguish gains from regressions."""
    import math
    from collections import Counter

    q = {
        r["id"]: r
        for r in map(json.loads, Path("data/benchmark.jsonl").read_text().splitlines())
    }
    assert len(q) == 1000
    refs = [
        json.loads(l)["messages"][-1]["content"]
        for l in Path("data/valid.jsonl").read_text().splitlines()
    ]
    assert len(refs) == 114
    lines = [
        "# Six rounds of Zsh command recovery",
        "",
        "Each round started from the previous adapter with fresh Adam state. Each saw 896 distinct rows from the V3 pool and 128 paired requests, in 64 batches of 16. The learning rate was 0.00001. V3 is the prior baseline. The benchmark and validation sets were unchanged.",
        "",
        "## Results",
        "",
        "| Model | Added practice | Native matches / 1,000 | Validation / 114 | Corrected vs V3 | Lost vs V3 | Errors | Warm median ms | Warm p95 ms |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    topics = [
        "Baseline",
        "Listings and moves",
        "Permissions",
        "Text processing",
        "HTTP and opening files",
        "Editors, Python and directories",
        "Shell variables and redirection",
    ]
    family_hits = {}
    native_hits = {}
    for i, topic in enumerate(topics, 3):
        name = f"v{i}"
        root = Path("artifacts") / name
        val = list(map(json.loads, validation_path(name).read_text().splitlines()))
        assert [r["reference"] for r in val] == refs
        family_hits[name] = Counter(r["family"] for r in val if r["correct"])
        rows = list(map(json.loads, (root / "native.jsonl").read_text().splitlines()))
        assert len(rows) == 1000 and {r["id"] for r in rows} == set(q)
        hits = {r["id"] for r in rows if r["correct"]}
        native_hits[name] = hits
        warm = sorted(r["seconds"] * 1000 for r in rows if r.get("load") == 0)
        errors = sum("error" in r for r in rows)
        lines.append(
            f"| {name} | {topic} | {len(hits)} | {sum(family_hits[name].values())} | {len(hits - native_hits['v3'])} | {len(native_hits['v3'] - hits)} | {errors} | {statistics.median(warm):.1f} | {warm[math.ceil(0.95 * len(warm)) - 1]:.1f} |"
        )
    lines += [
        "",
        "Native scores compare argument lists after POSIX quote parsing. Validation compares literal command text on six variants of one task per topic. Both sets are repeated regression measures. Scores do not demonstrate safe execution. The native macOS Zsh capture path uses a persistent Python helper, excludes approval time and never executes predictions. Runtime load can affect latency.",
        "",
        "## Validation by topic",
        "",
        "| Topic | V3 | V4 | V5 | V6 | V7 | V8 | V9 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in sorted({r["family"] for r in val}):
        lines.append(
            "| "
            + group
            + " | "
            + " | ".join(str(c[group]) for c in family_hits.values())
            + " |"
        )
    lines += [
        "",
        "## Native reference matches by task",
        "",
        "| Example | V3 | V4 | V5 | V6 | V7 | V8 | V9 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for j in range(40):
        ids = {k for k, r in q.items() if r["family"] == j}
        lines.append(
            "| "
            + q[min(ids)]["question"]
            + " | "
            + " | ".join(str(len(ids & hits)) for hits in native_hits.values())
            + " |"
        )
    Path("artifacts/rounds.md").write_text("\n".join(lines) + "\n")


def external_report():
    import math
    from collections import Counter

    def rows(path):
        return list(map(json.loads, Path(path).read_text().splitlines()))

    def score(records, source):
        refs = [r["messages"][-1]["content"] for r in rows(source)]
        assert [r["reference"] for r in records] == refs
        return sum(r["correct"] for r in records)

    exp = Path("artifacts/external")
    meta = json.loads((exp / "manifest.json").read_text())
    q = {r["id"]: r for r in rows("data/benchmark.jsonl")}
    lines = [
        "# External training comparison",
        "",
        "Both runs used Qwen2.5-1.5B-Instruct with a rank-8 adapter on the last eight layers. The continuation loaded V3 adapter weights. The fresh run initialized a new adapter. Both reset Adam and used the same seed (1042), data order, prompt masking, batch size (8), learning rate (0.00002) and final step (174). Each ran one complete epoch. V3 is an unchanged historical control, with new external predictions.",
        "",
        "The shared training set includes 871 [Tellina](https://github.com/TellinaTool/nl2bash/tree/master/data/bash) records, 49 [AnishJoshi](https://huggingface.co/datasets/AnishJoshi/nl2bash-custom) records, 8 [Kindext](https://huggingface.co/datasets/BelugaDataSetCoder/KindextThinkDataSet) records and 464 Zsh examples. The latter come from the prior V3 training pool. External filtering removed duplicate prompts and answers, restricted utilities and capped repeated patterns. Related tasks may remain. External responses were treated as inert text.",
        "",
        f"Training SHA-256 `{meta['sha256']}`",
        "",
        "| Model | Native / 1,000 | Validation / 114 | External / 96 | Native errors | Warm median ms | Warm p95 ms |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    hits = {}
    family = {}
    for model in ["v3", "from-v3", "fresh"]:
        native = rows(f"artifacts/{model}/native.jsonl")
        assert len(native) == 1000 and {r["id"] for r in native} == set(q)
        hits[model] = {r["id"] for r in native if r["correct"]}
        valid = rows(validation_path(model))
        family[model] = Counter(r["family"] for r in valid if r["correct"])
        val_score = score(valid, "data/valid.jsonl")
        held_score = score(rows(exp / f"{model}-holdout.jsonl"), exp / "external.jsonl")
        warm = sorted(1000 * r["seconds"] for r in native if r.get("load") == 0)
        lines.append(
            f"| {model} | {len(hits[model])} | {val_score} | {held_score} | {sum('error' in r for r in native)} | {statistics.median(warm):.1f} | {warm[math.ceil(0.95 * len(warm)) - 1]:.1f} |"
        )
    a, b = hits["from-v3"], hits["fresh"]
    lines += [
        "",
        f"On the native set, {len(a & b)} predictions matched for both, {len(a - b)} only for continuation and {len(b - a)} only for fresh. Both missed {len(set(q) - (a | b))}.",
        "",
        "Interactive macOS Zsh captures GPUPipeline predictions without executing commands. Native reference matching compares parsed arguments for 40 templates with 25 paths each. The persistent helper excludes approval and normal Python startup overhead. Timings depend on host load. Validation and external scores require exact command text after trimming outer whitespace. Equivalent answers may miss. The external set contains 96 Tellina examples from held-out groups of utilities and flags. It was excluded from training and loss monitoring. The validation set was used for monitoring. None of these measures establishes execution safety.",
        "",
        "## Validation matches out of six",
        "",
        "| Topic | V3 | From V3 | Fresh |",
        "|---|---:|---:|---:|",
    ]
    for key in sorted({r["family"] for r in valid}):
        lines.append(
            "| " + key + " | " + " | ".join(str(c[key]) for c in family.values()) + " |"
        )
    Path("results/external.md").write_text("\n".join(lines) + "\n")


def size_report():
    import math
    from collections import Counter

    def rows(path):
        return list(map(json.loads, Path(path).read_text().splitlines()))

    def score(records, source):
        assert [r["reference"] for r in records] == [
            r["messages"][-1]["content"] for r in rows(source)
        ]
        return sum(r["correct"] for r in records)

    exp = Path("artifacts/external")
    q = {r["id"]: r for r in rows("data/benchmark.jsonl")}
    assert len(q) == 1000
    lines = [
        "# Qwen2.5 Instruct size comparison",
        "",
        "The 0.5B and 1.5B adapters started from the corresponding unmodified Instruct checkpoints. Both used the same 1,392 examples (928 external and 464 Zsh-specific), rank 8 on the last eight layers, masked prompts, seed 1042, batch size 8, learning rate 0.00002 and 174 updates. The 1.5B control reloads the prior fresh adapter fused into its base. The 0.5B baseline has no adapter.",
        "",
        "| Model | Native / 1,000 | Without Markdown / 1,000 | Validation / 114 | External / 96 | Warm median ms | Warm p95 ms | Errors | Weights MB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    hits = {}
    family = {}
    models = [
        (
            "small-base",
            "0.5B original",
            Path(Path("artifacts/small/base").read_text().strip()),
        ),
        ("small", "0.5B tuned", Path("artifacts/small/tuned")),
        ("large-control", "1.5B tuned", Path("artifacts/fresh/tuned")),
    ]
    for model, label, path in models:
        native = rows(f"artifacts/{model}/native.jsonl")
        assert len(native) == 1000 and {r["id"] for r in native} == set(q)
        hits[model] = {r["id"] for r in native if r["correct"]}
        valid = rows(validation_path(model))
        family[model] = Counter(r["family"] for r in valid if r["correct"])
        val = score(valid, "data/valid.jsonl")
        held = score(rows(exp / f"{model}-holdout.jsonl"), exp / "external.jsonl")
        warm = sorted(1000 * r["seconds"] for r in native if r.get("load") == 0)
        size = sum(p.stat().st_size for p in path.glob("model*.safetensors")) / 1e6
        clean = sum(unwrapped_match(r, q[r["id"]]) for r in native)
        lines.append(
            f"| {label} | {len(hits[model])} | {clean} | {val} | {held} | {statistics.median(warm):.1f} | {warm[math.ceil(0.95 * len(warm)) - 1]:.1f} | {sum('error' in r for r in native)} | {size:.1f} |"
        )
    a, b, c = hits.values()
    lines += [
        "",
        f"Tuning the smaller model added {len(b - a)} matches and lost {len(a - b)}. The tuned models shared {len(b & c)} matches, with {len(b - c)} only for 0.5B and {len(c - b)} only for 1.5B. Both missed {1000 - len(b | c)}.",
        "",
        "Native scoring uses parsed arguments on Linux-target prompts in interactive macOS Zsh, with 40 templates and 25 paths each. The second score removes one Markdown wrapper. Validation and external holdout scores compare literal command text. Equivalent commands can miss. Predictions are captured without execution. These checks measure matching, not operational safety.",
        "",
        "The three aliases ran sequentially through a private GPUPipeline service. Warm timings include dispatch through a persistent capture helper and exclude per-command Python startup, loading and approval. Hardware load can still vary. Weight sizes are decimal MB on disk, not peak memory.",
        "",
        "## Validation matches out of six",
        "",
        "| Topic | 0.5B original | 0.5B tuned | 1.5B tuned |",
        "|---|---:|---:|---:|",
    ]
    for key in sorted({r["family"] for r in valid}):
        lines.append(
            "| " + key + " | " + " | ".join(str(c[key]) for c in family.values()) + " |"
        )
    lines += [
        "",
        "## Native matches out of 25",
        "",
        "| Example | 0.5B original | 0.5B tuned | 1.5B tuned |",
        "|---|---:|---:|---:|",
    ]
    for j in range(40):
        ids = {k for k, r in q.items() if r["family"] == j}
        lines.append(
            "| "
            + q[min(ids)]["question"]
            + " | "
            + " | ".join(str(len(ids & h)) for h in hits.values())
            + " |"
        )
    Path("results/size.md").write_text("\n".join(lines) + "\n")


def raw_report():
    import math
    from collections import Counter

    def rows(path):
        return list(map(json.loads, Path(path).read_text().splitlines()))

    def score(records, source):
        assert [r["reference"] for r in records] == [
            r["messages"][-1]["content"] for r in rows(source)
        ]
        return sum(r["correct"] for r in records)

    q = {r["id"]: r for r in rows("data/benchmark.jsonl")}
    assert len(q) == 1000
    lines = [
        "# Unmodified model comparison",
        "",
        "SHELLper is the supplied Schneider101 distil-qwen3-0.6b-shellper-q4_k_m.gguf running under llama.cpp. Its SHA-256 matched the local receipt. In a preliminary probe all 41 answers began with a thinking block. Those records are excluded. The uncapped default template produced no usable command on the first validation prompt. On the second, over 20,000 tokens were generated before the service timed out at 300 seconds. The incomplete run is excluded. A separate quiet run prefills a closed empty thinking block and requests reasoning off. Qwen/Qwen2.5-Coder-1.5B is the base model at revision df3ce67c0e24480f20468b6ef2894622d69eb73b served by MLX with its own tokenizer template. All 11 initial Coder requests without a line stop exceeded the interactive deadline. The separate scored Coder run stops at the first newline, consistent with the single-command format. Neither checkpoint received additional training. The original Qwen2.5-0.5B-Instruct scores are a historical reference.",
        "",
        "The project system message and JSON inputs use temperature zero. SHELLper used unlimited prediction with the native 40,960-token context. The MLX server requires a positive token count, so Coder uses its 32,768-token model window. The historical 0.5B reference used the previous 48-token cap and is not directly comparable. Only text after a closing thinking tag is scored when present. The 1,000-prompt native run sends Linux-target requests from interactive macOS Zsh to private GPUPipeline. Generated commands never run. The main score compares parsed arguments, with a separate diagnostic removing one Markdown wrapper. Validation and holdout use literal matches after trimming outer whitespace. Equivalent commands can miss. Timings include the persistent capture path, excluding model loading, normal Python startup and approval time. Runtimes, quantization and host load differ.",
        "",
        "| Model | Native / 1,000 | Without Markdown / 1,000 | Validation / 114 | External / 96 | Warm median ms | Warm p95 ms | Native errors |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    hits = {}
    errors = []
    topics = {}
    for model, label in [
        ("small-base", "0.5B Instruct"),
        ("shellper", "SHELLper Q4 quiet"),
        ("coder-raw", "Coder 1.5B base"),
    ]:
        native = rows(f"artifacts/{model}/native.jsonl")
        assert len(native) == 1000 and {r["id"] for r in native} == set(q)
        hits[model] = {r["id"] for r in native if r["correct"]}
        valid = rows(validation_path(model))
        topics[model] = Counter(r["family"] for r in valid if r["correct"])
        val = score(valid, "data/valid.jsonl")
        held = score(
            rows(f"artifacts/external/{model}-holdout.jsonl"),
            "artifacts/external/external.jsonl",
        )
        checks = rows(f"artifacts/external/{model}-holdout.jsonl")

        def failures(records):
            return sum(bool(r.get("error")) for r in records)

        errors.append(
            f"| {label} | {failures(native)} | {failures(valid)} | {failures(checks)} |"
        )
        warm = sorted(1000 * r["seconds"] for r in native if r.get("load") == 0)
        clean = sum(unwrapped_match(r, q[r["id"]]) for r in native)
        lines.append(
            f"| {label} | {len(hits[model])} | {clean} | {val} | {held} | {statistics.median(warm):.1f} | {warm[math.ceil(0.95 * len(warm)) - 1]:.1f} | {sum('error' in r for r in native)} |"
        )
    lines += [
        "",
        "## Errors included as misses",
        "",
        "Each scored raw-model run used a 20-second inference deadline to release stalled jobs. The service unloaded the private runtime on timeout. Successful warm calls alone contribute to the latency figures. The two diagnostic settings differ, so use these as compatibility tests for the Zshart request format.",
        "",
        "| Model | Native | Validation | External |",
        "|---|---:|---:|---:|",
        *errors,
    ]
    lines += [
        "",
        "## Validation matches out of six",
        "",
        "| Topic | 0.5B Instruct | Quiet | Coder |",
        "|---|---:|---:|---:|",
    ]
    for key in sorted({r["family"] for r in valid}):
        lines.append(
            "| " + key + " | " + " | ".join(str(c[key]) for c in topics.values()) + " |"
        )
    lines += [
        "",
        "## Native matches out of 25",
        "",
        "| Example | 0.5B Instruct | Quiet | Coder |",
        "|---|---:|---:|---:|",
    ]
    for j in range(40):
        ids = {k for k, r in q.items() if r["family"] == j}
        lines.append(
            "| "
            + q[min(ids)]["question"]
            + " | "
            + " | ".join(str(len(ids & h)) for h in hits.values())
            + " |"
        )
    Path("results/raw.md").write_text("\n".join(lines) + "\n")
