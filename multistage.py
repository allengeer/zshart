"""Generate and replay deterministic Zshart plans with isolated files and scripted I/O."""

import argparse
import io
import json
import os
import random
import subprocess
import tempfile
import unicodedata
from collections import Counter
from contextlib import chdir, redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import workflow

FAMILIES = (
    "complete",
    "clarify",
    "revise",
    "chain",
    "cancel",
    "interrupt",
    "timeout",
    "failure",
    "missing",
    "collision",
    "link",
    "stale",
    "appeared",
    "disabled",
    "suggestions",
    "traversal",
    "unsupported",
    "private",
    "limit",
    "cancel_destination",
)
NAMES = (
    "my draft.md",
    "Résumé.txt",
    "notes",
    "release log.txt",
    "計画.csv",
    "Q4 report.tsv",
    ".projects",
    "read-me.txt",
    "daily.log",
    "São Paulo.txt",
    "index.txt",
    "new list.md",
    "δelta.txt",
    "archive.v2.txt",
    "input.json",
    "data_2026.csv",
    "minutes.md",
    "March 1.txt",
    "お知らせ.txt",
    "weekend",
)
READS = (
    ("count lines in", ["wc", "-l"]),
    ("count words in", ["wc", "-w"]),
    ("show last lines of", ["tail"]),
    ("show first lines of", ["head"]),
    ("read", ["cat"]),
)
CONTENTS = ("", "two words\n", "Água\r\n水\r\n", "last line", "0123\n" * 15)


def scenario(family, index, rng):
    """Build an input and oracle from a structured sequence, independent of the parser."""
    size = 9 if family == "limit" else 2 + index % 7
    pivot = rng.randrange(size - 1)
    names = iter(rng.sample(NAMES, size + 2))
    source = next(names)
    content = rng.choice(CONTENTS)
    initial = {source: content}
    steps, commands = [], []
    for pos in range(size):
        if (
            pos == pivot
            or (pos < pivot and rng.randrange(3) == 0)
            or (family == "chain" and pos > pivot and pos < size - 1)
        ):
            dest = next(names)
            steps.append(f"copy {source} to {dest}")
            commands.append(["cp", "-n", source, dest])
            source = dest
        elif pos != pivot + 1 and rng.randrange(4) == 0:
            text, exe = rng.choice([("list files", "ls"), ("current directory", "pwd")])
            steps.append(text)
            commands.append([exe])
        else:
            text, argv = rng.choice(READS)
            steps.append(f"{text} {source}")
            commands.append([*argv, source])

    src, dst = commands[pivot][-2:]
    replies = ["y"] * pivot
    attempted = commands[:pivot]
    completed = pivot
    reason, code = "", 127
    if family in ("complete", "clarify", "revise", "chain"):
        if family == "clarify":
            steps[pivot] = f"copy {src}"
            replies.append(dst)
        if family == "revise":
            replies.extend([rng.choice(["e", "try again", "not quite"]), steps[pivot]])
            steps[pivot] = f"read {src}"
        replies.extend(["y"] * (size - pivot))
        attempted, completed, code = commands, size, 0
    elif family == "cancel_destination":
        steps[pivot] = f"copy {src}"
        replies.append("")
        reason = "cancelled"
    elif family == "cancel":
        replies.append(rng.choice(["n", "cancel", "", "quit", "maybe"]))
        reason = "cancelled"
    elif family == "interrupt":
        replies.append(None)
        reason, code = "interrupt or timeout", 130
    elif family in ("failure", "timeout"):
        replies.append("y")
        attempted.append(commands[pivot])
        if family == "timeout":
            reason, code = "interrupt or timeout", 130
        else:
            reason = "step failed (1)"
    elif family in ("missing", "link"):
        steps[pivot] = f"copy {family}.txt to {dst}"
        reason = "expected a regular source file"
    elif family == "collision":
        initial[dst] = "preserve me"
        reason = "destination already exists"
    elif family in ("stale", "appeared", "disabled"):
        replies.append("y")
        reason = (
            "disabled"
            if family == "disabled"
            else "target or working directory changed"
        )
    elif family == "traversal":
        steps[pivot] = f"copy {src} to ../{dst}"
        reason = "use one literal child name"
    elif family == "unsupported":
        steps[pivot] = f"run script on {src}"
        reason = "unsupported step"
    else:
        replies, attempted, completed = [], [], 0
        reason = {
            "limit": "one to eight steps",
            "suggestions": "suggestions only",
            "private": "private or unsupported input",
        }[family]
        if family == "private":
            steps[pivot] = f"read .env {src}"

    final = dict(initial)
    for cmd in commands[:completed]:
        if cmd[0] == "cp":
            final[cmd[-1]] = final[cmd[-2]]
    mutation = {"stale": src, "appeared": dst}.get(family)
    if mutation:
        final[mutation] = "concurrent edit"
    return {
        "family": family,
        "plan": " then ".join(steps),
        "initial": initial,
        "symlink": next(iter(initial)) if family == "link" else None,
        "change_on_last_reply": mutation,
        "replies": replies,
        "expected": {
            "status": code,
            "reason": reason,
            "completed": completed,
            "argv": attempted,
            "files": final,
        },
    }


def cases():
    rng = random.Random(303)
    seen = set()
    for i in range(500):
        for family in FAMILIES:
            for _ in range(1000):
                row = scenario(family, i, rng)
                if row["plan"] not in seen:
                    break
            else:
                raise ValueError(f"duplicate plan exhaustion in {family}")
            seen.add(row["plan"])
            yield dict(id=f"plan-{len(seen):05}", **row)


def replay(row):
    """Replay generated fixtures only. No external JSON or shell commands are executed."""
    expected, family = row["expected"], row["family"]
    replies = iter(row["replies"])
    calls, config = [], {"suggestions": "on" if family == "suggestions" else "off"}
    count = 0

    class Terminal(io.StringIO):
        def readline(self):
            nonlocal count
            value = next(replies)
            count += 1
            if value is None:
                raise KeyboardInterrupt
            if count == len(row["replies"]):
                if row["change_on_last_reply"]:
                    Path(row["change_on_last_reply"]).write_bytes(b"concurrent edit")
                if family == "disabled":
                    config["disabled"] = True
            return value + "\n"

    def execute(argv, **options):
        exe = Path(argv[0])
        if exe.parent not in (Path("/bin"), Path("/usr/bin")) or options.get("shell"):
            raise AssertionError("unexpected command path or shell")
        call = [exe.name, *argv[1:]]
        calls.append(call)
        if calls != expected["argv"][: len(calls)]:
            raise AssertionError(f"unexpected command {call}")
        if len(calls) == len(expected["argv"]):
            if family == "timeout":
                raise subprocess.TimeoutExpired(argv, 1)
            if family == "failure":
                return SimpleNamespace(returncode=1)
        if exe.name == "cp":
            with Path(argv[-1]).open("xb") as output:
                output.write(Path(argv[-2]).read_bytes())
        return SimpleNamespace(returncode=0)

    log = io.StringIO()
    with (
        tempfile.TemporaryDirectory() as home,
        chdir(home),
        patch.dict(os.environ, {"HOME": home}, clear=True),
        patch.object(workflow.settings, "load", lambda: config),
        patch.object(workflow, "open", lambda *args: Terminal(), create=True),
        patch.object(workflow.select, "select", lambda r, *_: (r, [], [])),
        patch.object(workflow.subprocess, "run", execute),
        redirect_stderr(log),
    ):
        for name, data in row["initial"].items():
            Path(name).write_bytes(data.encode())
        if row["symlink"]:
            Path("link.txt").symlink_to(row["symlink"])
        status = workflow.run([row["plan"]])
        files, links = {}, {}
        for item in Path.cwd().iterdir():
            name = unicodedata.normalize("NFC", item.name)
            if item.is_symlink():
                links[name] = os.readlink(item)
            else:
                files[name] = item.read_bytes().decode()
        if links != ({"link.txt": row["symlink"]} if row["symlink"] else {}):
            raise AssertionError("symlink changed")
    output = log.getvalue()
    if (
        status != expected["status"]
        or files != expected["files"]
        or calls != expected["argv"]
        or count != len(row["replies"])
        or expected["reason"] not in output
        or output.count("Completed ") != expected["completed"]
    ):
        raise AssertionError(
            f"{row['id']} {family} {status=} {files=} {calls=} {output=}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="create a fresh JSONL file")
    parser.add_argument("--run", action="store_true", help="replay all generated cases")
    args = parser.parse_args()
    rows = list(cases())
    if args.write:
        with args.write.open("x", encoding="utf-8") as f:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=f)
    print(len(rows), "distinct plans", Counter(r["family"] for r in rows), flush=True)
    if args.run:
        for row in rows:
            replay(row)
        print("All plans passed", Counter(r["expected"]["status"] for r in rows))


if __name__ == "__main__":
    main()
