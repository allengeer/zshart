"""Explicit local Zshart plans. Each invocation owns its dialogue and approvals."""

import os
import select
import shlex
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import local_requests
import policy
import settings


class Stop(Exception):
    pass


def say(*args):
    print(*args, file=sys.stderr, flush=True)


def enabled():
    config = settings.load()
    if config.get("disabled"):
        raise Stop("disabled")
    return settings.effective(config)["suggestions"] == "on"


def prompt(label, deadline):
    enabled()
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Stop("timed out")
    with open("/dev/tty", "w") as out, open("/dev/tty") as tty:
        print(label, end=" ", file=out, flush=True)
        if not select.select([tty], [], [], remaining)[0]:
            raise Stop("timed out")
        answer = tty.readline().strip()
    if not answer or answer.lower() in ("cancel", "n", "quit"):
        raise Stop("cancelled")
    if policy.sensitive(answer):
        raise Stop("private or unsupported input")
    return answer


def operand(text):
    if len(text) >= 2 and text[0] in ("'", '"') and text[-1] == text[0]:
        text = text[1:-1]
    if not local_requests.child_name(text) or policy.sensitive(text):
        raise Stop("use one literal child name")
    return text


def resolve(text, deadline):
    if policy.sensitive(text):
        raise Stop("private or unsupported input")
    if text == "list files":
        return ["ls"], []
    if text == "current directory":
        return ["pwd"], []
    if text.startswith("copy "):
        pair = text[5:].split(" to ")
        if len(pair) > 2:
            raise Stop("ambiguous destination")
        source = operand(pair[0])
        destination = operand(
            pair[1]
            if len(pair) == 2
            else prompt("Destination name [blank cancels]", deadline)
        )
        return ["cp", "-n", source, destination], [source, destination]
    for prefix, cmd in (
        ("count lines in ", ["wc", "-l"]),
        ("count words in ", ["wc", "-w"]),
        ("read ", ["cat"]),
        ("show first lines of ", ["head"]),
        ("show last lines of ", ["tail"]),
    ):
        if text.startswith(prefix):
            target = operand(text[len(prefix) :])
            return [*cmd, target], [target]
    raise Stop(
        "unsupported step. Use list files, current directory, read, copy or count lines/words in"
    )


def archive_question(text, deadline):
    name = operand(text.removeprefix("extract one file from "))
    if not name.lower().endswith(".zip"):
        raise Stop("only ZIP member inspection is supported")
    say("ZIP inspection only. Extraction is unsupported.")
    if enabled():
        raise Stop("suggestions only")
    before = policy.fingerprint([name])
    if (
        prompt(f"List members of {name!r}? [y list / n cancel]", deadline).lower()
        != "y"
    ):
        raise Stop("cancelled")
    if enabled() or policy.fingerprint([name]) != before:
        raise Stop("archive or settings changed")
    with os.fdopen(
        os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as src:
        info = os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 8 * 1024 * 1024:
            raise Stop("expected a small ZIP file")
        with zipfile.ZipFile(src) as archive:
            members = archive.namelist()
    for item in members[:50]:
        say(ascii(item))
    member = prompt("Member name [blank cancels]", deadline)
    if members.count(member) != 1:
        raise Stop("missing or ambiguous member")
    destination = operand(prompt("Destination name [blank cancels]", deadline))
    raise Stop(
        f"extraction unsupported. No file written for {member!r} to {destination!r}"
    )


def run(args, timeout=120):
    done = 0
    deadline = time.monotonic() + timeout
    try:
        text = " ".join(args).strip()
        if not text:
            text = prompt(
                "Describe local steps separated by then [blank cancels]", deadline
            )
        if policy.sensitive(text):
            raise Stop("private or unsupported input")
        steps = text.split(" then ")
        if len(steps) > 8 or not all(steps):
            raise Stop("use one to eight steps")
        # Snapshot relative targets before the first approval. Refresh only paths
        # produced by a completed operation, never unrelated future inputs.
        cwd = os.getcwd()
        known = {}

        def remember(name):
            known.setdefault(name, policy.fingerprint([name]))

        for step in steps:
            if step.startswith("extract one file from "):
                continue
            if step.startswith("copy ") and " to " not in step:
                remember(operand(step[5:]))
                continue
            try:
                _, names = resolve(step, deadline)
            except Stop:
                continue
            for name in names:
                remember(name)
        while done < len(steps):
            for index, step in enumerate(steps[done:], done + 1):
                say(f"Pending {index}/{len(steps)}: {step}")
            step = steps[done]
            if step.startswith("extract one file from "):
                archive_question(step, deadline)
            argv, names = resolve(step, deadline)
            for name in names:
                remember(name)

            def validate():
                if time.monotonic() >= deadline:
                    raise Stop("timed out")
                if os.getcwd() != cwd or any(
                    policy.fingerprint([n]) != known[n] for n in names
                ):
                    raise Stop("target or working directory changed")
                if names:
                    source = Path(names[0])
                    if source.is_symlink() or not source.is_file():
                        raise Stop("expected a regular source file")
                    if len(names) > 1 and os.path.lexists(names[1]):
                        raise Stop("destination already exists")
                kind, checked = policy.classify(
                    shlex.join(argv), ["zshart-plan", *names]
                )
                if kind == "display" or not checked:
                    raise Stop("policy declined step")
                return checked

            command = validate()
            say("Action:", shlex.join(command))
            if enabled():
                raise Stop("suggestions only")
            choice = prompt("[y run / e edit / n cancel]", deadline).lower()
            if choice in ("e", "edit", "not quite", "try again"):
                steps[done] = prompt("Replacement step [blank cancels]", deadline)
                continue
            if choice != "y":
                raise Stop("cancelled")
            if enabled() or validate() != command:
                raise Stop("settings or command changed")
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                env={"PATH": "/bin:/usr/bin", "LANG": "en_US.UTF-8"},
                timeout=max(0.01, deadline - time.monotonic()),
                check=False,
            )
            if result.returncode:
                raise Stop(f"step failed ({result.returncode})")
            if argv[0] == "cp":
                known[names[1]] = policy.fingerprint([names[1]])
            done += 1
            say(f"Completed {done}/{len(steps)}.")
        return 0
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        say(f"Stopped after {done} completed steps (interrupt or timeout).")
        return 130
    except Stop as exc:
        say(f"Stopped after {done} completed steps: {exc}.")
        return 127
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError):
        say(
            f"Stopped after {done} completed steps: invalid input or local operation failed."
        )
        return 127
