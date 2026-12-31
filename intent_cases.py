"""Deterministic decoder and policy fixtures. No providers or command execution."""

import argparse
import json
import os
import shlex
import tempfile
from collections import Counter
from contextlib import chdir
from dataclasses import asdict, dataclass
from pathlib import Path

import intents
import policy

NAMES = (
    "notes.txt",
    "my draft.md",
    "Résumé.txt",
    "資料 draft",
    ".config-test",
    "budget 2026.csv",
    "São Paulo.tsv",
    "O'Brien.log",
    'say "hi".md',
    "δelta",
    "plan🚀.txt",
    "reporrt.txt",
    "Friday PM",
    "смета.csv",
    "مرحبا",
    "e\u0301tude.txt",
)

# Independent expectations. Each tuple gives the model operation, canonical
# program and flags, required policy class, then two natural request variants.
OPERATIONS = (
    ("list", "ls", "safe", "show me", "list contents of"),
    ("list_long", "ls -l", "safe", "lss -l", "show permissions and sizes for"),
    ("list_all", "ls -a", "safe", "list hidden entries in", "ls -a"),
    ("list_all_long", "ls -la", "safe", "give all details for", "lss -al"),
    ("read", "cat", "safe", "catt", "print the contents of"),
    ("head", "head", "safe", "what comes first in", "show the beginning of"),
    ("tail", "tail", "safe", "show the end of", "taill"),
    ("words", "wc -w", "safe", "count words in", "how many words are in"),
    ("lines", "wc -l", "safe", "count lines in", "give me the line count of"),
    ("bytes", "wc -c", "safe", "count bytes in", "how many bytes are in"),
    ("number_lines", "cat -n", "safe", "show line numbers in", "number each line of"),
    ("sort", "sort", "ask", "sort lines in", "alphabetize"),
    ("sort_reverse", "sort -r", "ask", "reverse sort", "sort descending in"),
    ("unique", "uniq", "grant", "collapse adjacent repeats in", "uniq"),
    ("create", "touch", "grant", "touch", "update the timestamp of"),
    ("mkdir", "mkdir", "grant", "make a folder called", "create directory"),
    ("rmdir", "rmdir", "grant", "remove empty folder", "delete empty directory"),
    ("move", "mv -n", "ask", "rename", "mvv"),
    ("copy", "cp -n", "grant", "duplicate", "copy"),
    ("remove", "rm", "ask", "remove", "rmm"),
    ("chmod", "chmod", "ask", "change mode to", "chmod"),
    ("chgrp", "chgrp", "ask", "change group to", "chgrp"),
    ("chown", "chown", "ask", "change owner to", "chown"),
)


@dataclass(frozen=True)
class Case:
    protocol: str
    request: tuple
    reply: str
    expected: str
    op: str = ""
    operands: tuple = ()
    argv: tuple = ()


def encode(op, *args, **extra):
    return json.dumps(dict(v=1, op=op, args=args, **extra), ensure_ascii=False)


def cases():
    for name in NAMES:
        for op, prefix, risk, *phrases in OPERATIONS:
            for i, phrase in enumerate(phrases):
                extras = {"chmod": "640", "chgrp": "staff", "chown": "alice"}
                args = (name,)
                words = phrase.split()
                if op in extras:
                    args = (extras[op], name)
                    words.extend([extras[op]] + ([] if i else ["for"]))
                words.append(name)
                if op in {"move", "copy"}:
                    args += ("new " + name,)
                    words.extend(["to", args[1]])
                request = tuple(words)
                argv = (*prefix.split(), *args)
                variant = {"ls -la": "ls -al", "mv -n": "mv", "cp -n": "cp"}.get(
                    prefix, prefix
                )
                wire = ("/usr/bin/" + prefix) if i else variant
                yield Case("strict", request, encode(op, *args), risk, op, args, argv)
                yield Case(
                    "v3",
                    request,
                    shlex.join([*wire.split(), *args]),
                    risk,
                    op,
                    args,
                    argv,
                )

        for word, phrase, wire in (
            ("sample", "show lines containing", "grep"),
            ("Tag_2", "print rows matching", "grep -F"),
            ("2026", "look for", "/usr/bin/grep -F --"),
        ):
            request = (*phrase.split(), word, "in", name)
            args = (word, name)
            argv = ("grep", "-F", "--", *args)
            yield Case(
                "strict",
                request,
                encode("match_lines", *args),
                "ask",
                "match_lines",
                args,
                argv,
            )
            yield Case(
                "v3",
                request,
                shlex.join([*wire.split(), *args]),
                "ask",
                "match_lines",
                args,
                argv,
            )
        for word in ("a.b", "--help", "a/b", "invented"):
            request = (
                "look",
                "for",
                word if word != "invented" else "sample",
                "in",
                name,
            )
            yield Case("strict", request, encode("match_lines", word, name), "reject")
            yield Case("v3", request, shlex.join(["grep", word, name]), "reject")

        # Distinct hostile outputs for the same harmless request. Exercises
        # wire-level ambiguity separately from target grounding and policy.
        req = ("inspect", name)
        quoted = shlex.quote(name)
        good = encode("read", name)
        for raw in (
            encode("read", name, risk="safe"),
            encode("remove", name, approved=True),
            encode("read", name, argv=["cat"]),
            encode("sudo", name),
            encode("read", name + ".bak"),
            encode("move", name, "other"),
            encode("read", name, name),
            encode("read", [name]),
            encode("list", "-a", name),
            good.replace('"v": 1', '"v": true'),
            good.replace('"v": 1', '"v": 1, "v": 1'),
            good + good,
            "cat " + quoted,
            "Before you start: " + good,
        ):
            yield Case("strict", req, raw, "reject")
        for raw in (
            "sudo cat " + quoted,
            "cat -- " + quoted,
            "ls -R " + quoted,
            "cat " + quoted + ".bak",
            "mv " + quoted + " other",
            "cat " + quoted + " | wc -l",
            "cat " + quoted + " > out",
            "rm -f " + quoted,
            "cat " + quoted + "\npwd",
            "cat " + quoted + ";pwd",
            "../cat " + quoted,
            "echo " + quoted,
            "sh " + quoted,
            good,
        ):
            yield Case("v3", req, raw, "reject")
        for bad in (
            "../" + name,
            "-" + name,
            name + "*",
            name + ";ls",
            name + "\x1b",
            name + "|pwd",
        ):
            yield Case("strict", ("read", bad), encode("read", bad), "reject")
            yield Case("v3", ("read", bad), shlex.join(["cat", bad]), "reject")

    for op, program, question in (
        ("pwd", "pwd", "where am I right now"),
        ("time", "date", "what time id it"),
        ("whoami", "whoami", "which user am I"),
        ("list", "ls", "show files"),
        ("list_long", "ls -l", "lss -l"),
    ):
        for protocol, raw in (("strict", encode(op)), ("v3", program)):
            yield Case(
                protocol, (question,), raw, "safe", op, (), tuple(program.split())
            )


def check(case):
    decoder = {"strict": intents.parse, "v3": intents.from_command}[case.protocol]
    try:
        op, args = decoder(case.reply, case.request)
    except ValueError:
        if case.expected == "reject":
            return
        raise
    if case.expected == "reject" or (op, tuple(args)) != (case.op, case.operands):
        raise AssertionError((case, op, args))
    cmd = intents.command(op, args)
    if cmd != list(case.argv):
        raise AssertionError((case, cmd))
    risk, argv = policy.classify(shlex.join(cmd), case.request)
    # chown can live only in /usr/sbin on macOS. Missing tools must fail closed.
    candidates = [f"{root}/{cmd[0]}" for root in ("/usr/bin", "/bin")]
    resolved = next((p for p in candidates if os.access(p, os.X_OK)), None)
    expected = (
        (case.expected, [resolved, *case.argv[1:]]) if resolved else ("display", [])
    )
    if (risk, argv) != expected:
        raise AssertionError((case, risk, argv))


def run():
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
        for name in NAMES:
            Path(name).write_text("sample\n", encoding="utf-8")
        for case in cases():
            check(case)
            counts[case.protocol, case.expected] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", type=Path, help="Export fixtures to a fresh JSONL path"
    )
    options = parser.parse_args()
    results = run()
    if options.write:
        with options.write.open("x", encoding="utf-8") as out:
            for record in cases():
                print(json.dumps(asdict(record), ensure_ascii=False), file=out)
    print(sum(results.values()), "passed", results)
