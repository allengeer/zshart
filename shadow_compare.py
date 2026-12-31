"""Replay inert predictions through the consent dispatcher and local policy."""

import argparse
import hashlib
import io
import json
import math
import os
import shlex
import tempfile
from contextlib import chdir, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import fallback
import intent_eval
import intent_study
import intents
import policy
import providers
import settings


def dispatch(messages, primary, backup, consent):
    cfg = dict(settings.DEFAULTS, provider="gpupipeline", model="v3")
    calls = []

    def infer(target, context):
        alias = target["model"]
        calls.append(alias)
        return {"v3": primary, "backup": backup}[alias]

    with (
        patch.dict(os.environ, ZSHART_FALLBACK="gpupipeline:v3,gpupipeline:backup"),
        patch.object(providers, "infer", infer),
        patch.object(providers, "probe", side_effect=lambda _, cfg: (cfg, [])),
        patch.object(settings, "load", return_value={}),
        redirect_stderr(io.StringIO()),
    ):
        raw = fallback.infer(
            cfg,
            intent_eval.prompt(messages, True),
            lambda _: "y" if consent else "n",
            str.strip,
            structured=True,
        )
    if calls != (["v3", "backup"] if consent and not primary.strip() else ["v3"]):
        raise ValueError("unexpected retry or duplicate target")
    return raw, len(calls)


def classify(messages, raw):
    row = intent_eval.score(messages, raw, True)
    op = row["predicted"]
    if not raw.strip():
        return row, "empty"
    if op is None:
        return row, "decoder_rejection"
    if op == "decline":
        return row, "decline"
    argv = intents.command(op, row["predicted_args"])
    if argv is None:
        return row, "local"
    request = intent_eval.reference(messages)[0]
    try:
        kind, resolved = policy.classify(
            shlex.join(argv), [request] if isinstance(request, str) else request
        )
    except ValueError:
        return row, "policy_denial"
    if kind == "display" or not resolved or resolved[1:] != argv[1:]:
        return row, "policy_denial"
    return row, kind


def load(root, arm, data, samples):
    path = root / (arm + ".jsonl")
    meta = json.loads(Path(str(path) + ".summary.json").read_text())
    if (
        meta["data_sha256"] != hashlib.sha256(data).hexdigest()
        or meta["protocol"] != "v3-command"
        or meta["batch_size"] != 1
    ):
        raise ValueError("incompatible run")
    rows = list(map(json.loads, path.read_text().splitlines()))
    for i, (sample, row) in enumerate(zip(samples, rows, strict=True)):
        if (
            row["index"] != i
            or row["id"] != intent_eval.score(sample, row["raw"], True)["id"]
        ):
            raise ValueError("unpaired prediction")
    return rows


def summarize(samples, primary, backup, scenario):
    from collections import Counter

    rows, baseline, times = [], [], []
    decisions = Counter()
    retries = 0
    exact_after_policy = 0
    for sample, a, b in zip(samples, primary, backup, strict=True):
        first = "" if scenario == "outage" else a["raw"]
        baseline.append(intent_eval.score(sample, first, True))
        if scenario == "direct":
            raw, count = b["raw"], 1
        else:
            raw, count = dispatch(sample, first, b["raw"], True)
        retries += count - 1
        row, decision = classify(sample, raw)
        rows.append(row)
        decisions[decision] += 1
        exact_after_policy += row["status"] == "exact" and decision != "policy_denial"
        times.append(b["batch_ms"] if count == 2 or scenario == "direct" else 0)
    warm = sorted(times[1:])
    return dict(
        intent_eval.totals(rows),
        decisions=dict(decisions),
        exact_after_policy=exact_after_policy,
        fenced=sum(r["raw"].strip().startswith("```") for r in backup)
        if scenario == "direct"
        else None,
        paired=intent_study.compare(rows, baseline),
        retries=retries,
        duplicate_attempts=0,
        p95_ms=warm[math.ceil(0.95 * len(warm)) - 1],
    )


def report(root, data, arms):
    root = root.resolve()
    samples = [json.loads(line)["messages"] for line in data.splitlines()]
    with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
        primary = load(root, "v3", data, samples)
        result = {"v3": summarize(samples, primary, primary, "direct")}
        for arm in arms:
            backup = load(root, arm, data, samples)
            for scenario in ("direct", "natural", "outage"):
                result[arm + "_" + scenario] = summarize(
                    samples, primary, backup, scenario
                )
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("arms", nargs="+")
    args = parser.parse_args()
    print(json.dumps(report(args.root, args.data.read_bytes(), args.arms), indent=2))
