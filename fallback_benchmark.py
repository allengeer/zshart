"""Paired, inert failure injection. No inference service or shell is invoked."""

import io
import math
import os
import statistics
import time
from contextlib import redirect_stderr
from unittest.mock import patch

import fallback
import helper
import policy
import providers
import settings
from dataset import build_request

# Prompt, reference, primary, backup, consent. Both arms see identical prompts.
CASES = [
    ("current folder", "pwd", "pwd", "ls", True),
    ("list folders", "ls", "pwd", "ls", True),
    ("current account", "whoami", "", "whoami", True),
    ("print current directory", "pwd", providers.Unavailable("timed out"), "pwd", True),
    (
        "list files",
        "ls",
        providers.ModelMismatch("reported model mismatch"),
        "ls",
        True,
    ),
    ("print kernel name", "uname", "ls '", "uname", True),
    ("show current time", "date", providers.Unavailable("offline"), "date", False),
    ("show files", "ls", "", "pwd", True),
    ("show machine type", "uname -m", "uname -m; pwd", "uname -m", True),
    ("what is my uid", "id", "python -c pass", "id", True),
    ("show directory", "pwd", "", "ls > output", True),
    ("identify my user", "whoami", "<think>", "", True),
]


def trial(case, enabled):
    prompt, reference, first, second, consent = case
    cfg = dict(settings.DEFAULTS, provider="gpupipeline")
    context = build_request(
        [prompt],
        "macOS",
        "5.9",
        [],
        encoding="text-v1",
        provider="gpupipeline",
        model="fixture",
    )["messages"]
    with (
        patch.dict(os.environ, ZSHART_FALLBACK="apple" if enabled else "off"),
        patch.object(providers, "infer", side_effect=[first, second]) as infer,
        patch.object(providers, "probe", return_value=(cfg, [])),
        patch.object(settings, "load", return_value={}),
        redirect_stderr(io.StringIO()),
    ):
        start = time.perf_counter_ns()
        raw = fallback.infer(
            cfg, context, lambda _: "y" if consent else "n", helper.clean_answer
        )
        elapsed = (time.perf_counter_ns() - start) / 1000
        if not raw:
            outcome = "unanswered"
        elif policy.classify(raw, [prompt])[0] == "display":
            outcome = "refused"
        else:
            outcome = "correct" if raw == reference else "wrong"
        return outcome, infer.call_count, elapsed


def main():
    print("# Fallback routing comparison\n")
    print(
        "Twelve synthetic requests replayed in both arms with fixed replies, failures and consent choices. No models contacted or commands executed. Correct means exact reference text accepted by policy. Unanswered includes consent cancellation. Latency measures mock routing overhead only, excluding policy checks.\n"
    )
    print(
        "| Arm | Correct | Wrong | Policy refusals | Unanswered | Inference calls | p50 µs | p95 µs |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for enabled in (False, True):
        results = [trial(case, enabled) for case in CASES]
        outcomes, calls, _ = zip(*results)
        times = sorted(trial(case, enabled)[2] for _ in range(10) for case in CASES)
        print(
            f"| {'Consented fallback' if enabled else 'Primary only'} | {outcomes.count('correct')} | {outcomes.count('wrong')} | {outcomes.count('refused')} | {outcomes.count('unanswered')} | {sum(calls)} | {statistics.median(times):.1f} | {times[math.ceil(0.95 * len(times)) - 1]:.1f} |"
        )
    print(
        "\nA wrong but well-formed reply stays with the primary. The backup may also give a wrong or unsupported reply. These fixtures test dispatch decisions, not provider quality. Reproduce with `.venv/bin/python fallback_benchmark.py`."
    )


if __name__ == "__main__":
    main()
