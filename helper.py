import fcntl
import asyncio
import json
import os
import platform
import re
import shlex
import sys
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Isolated Python omits the script directory. Load only the installed siblings.
sys.path.insert(0, str(ROOT))
from dataset import build_request  # noqa: E402
import slot_model  # noqa: E402
import slot_scope  # noqa: E402
import intents  # noqa: E402
import intent_prompt  # noqa: E402
import workflow  # noqa: E402
import fallback  # noqa: E402
import local_requests  # noqa: E402
import policy  # noqa: E402
import providers  # noqa: E402
import settings  # noqa: E402
import onboarding  # noqa: E402


def system():
    return (
        "macOS " + platform.mac_ver()[0]
        if sys.platform == "darwin"
        else platform.system() + " " + platform.release()
    )


async def predict(args, history, version, model):
    from gpu_pipeline import InferenceClient

    client = InferenceClient(
        os.getenv("ZSHART_SOCKET", ROOT / "artifacts/pipeline.sock"),
        client_name="zshart",
    )
    payload = build_request(
        args,
        system(),
        version,
        history,
        encoding=os.getenv("ZSHART_CAPTURE_ENCODING", "argv-v1"),
        provider="gpupipeline",
        model=model,
    )
    job = await client.submit(model, dict(messages=payload["messages"]))
    r = await job.result()
    if r.get("error") or not r.get("output"):
        raise RuntimeError(r.get("error") or "empty prediction")
    answer = clean_answer(r["output"])
    return dict(
        answer=answer,
        request_metadata=payload["metadata"],
        tokens=r.get("output_tokens"),
        load=r["model_load_seconds"],
        inference=r["inference_seconds"],
    )


def clean_answer(raw):
    answer = raw.strip()
    if answer.startswith("<think>"):
        _, end, answer = answer.partition("</think>")
        if not end:
            raise ValueError("unfinished reasoning")
        answer = answer.strip()
    if not answer or not answer.isprintable() or len(answer) > 1024:
        raise ValueError("invalid prediction")
    return answer


async def capture():
    for line in sys.stdin:
        try:
            result = await asyncio.wait_for(
                predict(line.rstrip().split(), [], sys.argv[2], sys.argv[3]), 310
            )
        except Exception as exc:
            result = dict(error=str(exc))
        print(json.dumps(result), flush=True)


if __name__ == "__main__" and sys.argv[1:] and sys.argv[1] == "capture":
    asyncio.run(capture())
    sys.exit()


def ask(prompt):
    with open("/dev/tty", "w") as out, open("/dev/tty") as tty:
        print(prompt, end=" ", file=out, flush=True)
        return tty.readline().strip()


def select_provider(saved, channel, setup=False, status=False):
    cfg = settings.effective(saved)
    changes = {}
    if setup and not os.getenv("ZSHART_PROVIDER"):
        choice = ask("Provider [auto/gpupipeline/apple/ollama, blank cancels]")
        if choice not in ("auto", *settings.PROVIDERS):
            return None
        changes["provider"] = choice
        cfg["provider"] = choice
    if (
        setup
        and cfg["provider"] in ("auto", "ollama")
        and not os.getenv("ZSHART_OLLAMA_MODEL")
    ):
        cfg["ollama_model"] = ""
        if saved.get("ollama_model"):
            changes["ollama_model"] = ""
    while True:
        selected, names, reasons = providers.discover(cfg)
        if status or not selected:
            for reason in reasons:
                print(reason, file=sys.stderr)
        if status:
            print("Ready:", selected["provider"] if selected else "none")
            if selected and selected["provider"] == "gpupipeline":
                print("Requested model:", ascii(selected["model"]))
                print("Socket:", ascii(selected["socket"]))
                print("Catalog match only. Loaded model identity is unverified.")
            if names:
                print("Local models:", ", ".join(names))
            return selected
        if selected:
            if len(names) > 1:
                for index, name in enumerate(names, 1):
                    print(index, name, file=sys.stderr)
                value = ask("Local model number [blank cancels]")
                if (
                    not value.isascii()
                    or not value.isdigit()
                    or not 1 <= int(value) <= len(names)
                ):
                    return None
                changes["ollama_model"] = names[int(value) - 1]
                selected["ollama_model"] = changes["ollama_model"]
            elif names:
                selected["ollama_model"] = names[0]
            if changes:
                settings.update(**changes)
            return selected
        options = {}
        if cfg["provider"] in ("auto", "gpupipeline") and not os.getenv(
            "ZSHART_SOCKET"
        ):
            options["g"] = ("socket", "GPUPipeline socket")
        if cfg["provider"] in ("auto", "gpupipeline") and not os.getenv("ZSHART_MODEL"):
            options["m"] = ("model", "GPUPipeline model")
        if cfg["provider"] in ("auto", "ollama") and not os.getenv(
            "ZSHART_OLLAMA_PORT"
        ):
            options["o"] = ("ollama_port", "Ollama port")
        menu = " / ".join(f"{key} {label}" for key, (_, label) in options.items())
        reply = ask(
            (menu + " / " if menu else "")
            + "s disable session / d disable until enabled / c cancel"
        ).lower()
        if reply in options:
            key, label = options[reply]
            value = ask(label + " [blank cancels]")
            if not value:
                return None
            changes[key] = value
            cfg = settings.validate(dict(cfg, **changes))
            continue
        if reply == "s":
            os.write(channel, b"disable\n")
        elif reply == "d":
            settings.update(disabled=True)
        return None


def configure(action, channel):
    if action == "active":
        return int(settings.load().get("disabled", False))
    if action == "suggestions":
        settings.update(suggestions=sys.argv[4])
        print(
            "Suggestion-only output:",
            settings.effective(settings.load())["suggestions"],
        )
    elif action == "reset":
        settings.update(reset=True)
    elif action in ("enable", "disable"):
        settings.update(disabled=action == "disable")
    elif action in ("status", "setup"):
        saved = settings.load()
        if action == "status":
            print("Suggestion-only output:", settings.effective(saved)["suggestions"])
        if saved.get("disabled") and action == "status":
            print("Disabled until enabled")
            return 0
        if action == "setup" and not all(
            s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)
        ):
            return 127
        selected = select_provider(
            saved, channel, setup=action == "setup", status=action == "status"
        )
        if not selected:
            return 127
    else:
        return 1
    return 0


def still_current(before, paths):
    cfg = settings.load()
    if (
        cfg.get("disabled")
        or settings.effective(cfg)["suggestions"] == "on"
        or policy.fingerprint(paths) != before
    ):
        print("zshart: request cancelled. Target or settings changed.", file=sys.stderr)
        return False
    return True


def preview(action, risk, provider="local"):
    print(
        f"Zshart preview · Provider: {ascii(provider)} · Risk: {risk}", file=sys.stderr
    )
    print("Action:", action, file=sys.stderr)
    if settings.effective(settings.load())["suggestions"] == "on":
        return False
    choice = ask("[y run / e edit / n cancel]").lower()
    if choice == "e":
        raise SystemExit(125)
    cfg = settings.load()
    return (
        choice == "y"
        and not cfg.get("disabled")
        and settings.effective(cfg)["suggestions"] != "on"
    )


def confirm_cd(command, target):
    paths = [target]
    before = policy.fingerprint(paths)
    if os.getenv("ZSHART_PREVIEW") == "1":
        yes = preview(command, "change directory")
    else:
        yes = ask(f"Run {command}? [y once / n cancel]").lower() == "y"
    return yes and still_current(before, paths)


def approve(kind, argv, session, channel, provider="local"):
    cfg = settings.load()
    if cfg.get("disabled") or (
        os.environ.get("ZSHART_INTENTS") != "legacy"
        and settings.effective(cfg)["suggestions"] == "on"
    ):
        return False
    paths = argv[1:]
    if os.getenv("ZSHART_PREVIEW") == "1":
        before = policy.fingerprint(paths)
        return preview(
            shlex.join(argv), "low" if kind == "safe" else "approval required", provider
        ) and still_current(before, paths)
    key = policy.grant_key(argv)
    if kind == "safe":
        return True
    if kind == "grant" and (key in session or key in policy.grants()):
        return True
    before = policy.fingerprint(paths)
    options = "y once / n cancel"
    if kind == "grant":
        options += " / s session / a always"
    try:
        with open("/dev/tty", "w") as out, open("/dev/tty") as tty:
            print(f"Run {shlex.join(argv)}? [{options}] ", file=out, end="", flush=True)
            choice = tty.readline().strip().lower()
    except OSError:
        return False
    if choice in {"y", "s", "a"} and not still_current(before, paths):
        return False
    if choice == "y":
        return True
    if kind == "grant" and choice == "s":
        os.write(channel, (key + "\n").encode())
        return True
    if kind == "grant" and choice == "a":
        policy.update_grant(key)
        return True
    return False


def startup_export(name, value):
    # No shell evaluation. Always require a separate affirmative answer.
    path = Path(os.getenv("ZDOTDIR") or Path.home()) / ".zshrc"
    if not path.is_absolute() or not str(path).isprintable():
        return 127
    if path.exists() and path.lstat().st_mode & 0o077:
        print(
            "zshart declined: exports require a private .zshrc (mode 600). No permissions changed.",
            file=sys.stderr,
        )
        return 127
    before = policy.fingerprint([path])
    old = onboarding.read_rc(path)
    content = old or b""
    if re.search(rb"(?m)^\s*(?:export\s+)?" + name.encode() + rb"=", content):
        print(
            "zshart: variable already defined. Review the existing line.",
            file=sys.stderr,
        )
        return 127
    if (
        ask(f"Append export {name}=<hidden> to {path} in plain text? [y/N]").lower()
        != "y"
    ):
        return 127
    if not still_current(before, [path]):
        return 127
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_APPEND
    if old is None:
        flags |= os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as out:
        onboarding.check(out)
        settings.private(os.fstat(out.fileno()))
        fcntl.flock(out, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if out.read() != content:
            return 127
        out.write(("\nexport " + name + "=" + shlex.quote(value) + "\n").encode())
    print(f"Saved {name}. Open a new Zsh session to apply it.", file=sys.stderr)
    return 0


def doctor():
    print("Installation:", ascii(str(ROOT)))
    problems = 0
    for file in (
        "helper.py",
        "zshart.zsh",
        "settings.py",
        "providers.py",
        "policy.py",
        "dataset.py",
        "onboarding.py",
    ):
        if not (ROOT / file).is_file():
            print("Missing:", file)
            problems += 1
    rc = Path(os.getenv("ZDOTDIR") or Path.home()) / ".zshrc"
    try:
        content = onboarding.read_rc(rc) or b""
        print(
            "Startup:",
            "managed"
            if onboarding.block() in content
            else "custom"
            if b"zshart.zsh" in content
            else "not enabled",
        )
        if rc.exists() and rc.lstat().st_mode & 0o077:
            print("Exports blocked: .zshrc requires mode 600")
    except (OSError, ValueError):
        print("Startup: unsafe or unreadable .zshrc")
        problems += 1
    saved = settings.load()
    policy.grants()
    print("Settings and grants: readable or absent")
    print(
        "Recovery:", "disabled" if saved.get("disabled") else "enabled in configuration"
    )
    cfg = settings.effective(saved)
    available = []
    for provider in settings.PROVIDERS:
        try:
            selected, names = providers.probe(provider, cfg)
            available.append(provider)
            print(provider, "available", ", ".join(names))
            if provider == "gpupipeline":
                print(
                    "Requested model:",
                    ascii(selected["model"]),
                    "Socket:",
                    ascii(selected["socket"]),
                )
                print("Catalog match only. Loaded model identity is unverified.")
        except providers.Unavailable as exc:
            print(provider, str(exc))
    return int(
        bool(problems) or not available or cfg["provider"] not in ["auto", *available]
    )


def retry_empty(selected, context):
    return fallback.infer(selected, context, ask, clean_answer, primary_empty=True)


def request_scope(name, channel, local):
    destination = (
        "handle this export locally (longer grants also allow future values to reach a local model)"
        if local
        else "send this assignment including its value to a local model"
    )
    choice = ask(
        f"Private variable {name}: allow Zshart to {destination}? [o once / s session / h hour / d day / p permanent / n cancel]"
    ).lower()
    scope = {
        "o": "once",
        "s": "session",
        "h": "hour",
        "d": "day",
        "p": "permanent",
    }.get(choice, choice)
    if scope not in ("once", "session", "hour", "day", "permanent"):
        return False
    if scope == "session":
        os.write(channel, ("privacy:" + name + "\n").encode())
    elif scope != "once":
        settings.privacy(name, scope)
    return True


def absolute_directory(name):
    target = Path(name)
    if (
        not name.isprintable()
        or len(os.fsencode(name)) > 1024
        or not target.is_absolute()
        or name.startswith("//")
        or ".." in target.parts
    ):
        return False
    try:
        return (
            target.is_dir()
            and not target.is_symlink()
            and not any(parent.is_symlink() for parent in target.parents)
        )
    except OSError:
        return False


def volume(phrase):
    saved = settings.load()
    if saved.get("disabled"):
        return 127
    cfg = settings.effective(saved)
    if phrase.lower().startswith("go to /"):
        name = phrase[6:]
        if not absolute_directory(name):
            print("zshart: use an existing absolute directory without symlinks or '..'.", file=sys.stderr)
            return 127
        command = "cd -- " + shlex.quote(name)
        if cfg["suggestions"] == "on":
            print("zshart suggestion only:", command, file=sys.stderr)
            return 127
        if not confirm_cd(command, Path(name)) or not absolute_directory(name):
            return 127
        print(name)
        return 0
    if phrase.lower().startswith("go into "):
        name = phrase[8:]
        target = Path(name)
        if (
            not local_requests.child_name(name)
            or target.is_symlink()
            or not target.is_dir()
        ):
            print("zshart: specify a local directory by name", file=sys.stderr)
            return 127
        command = "cd -- " + shlex.quote("./" + name)
        if cfg["suggestions"] == "on":
            print("zshart suggestion only:", command, file=sys.stderr)
            return 127
        if not confirm_cd(command, target):
            return 127
        print("./" + name)
        return 0
    match = re.fullmatch(
        r"(?:go to (?:the )?(.+) volume|(?:find|search for) (?:the )?(.+) volume and go there)",
        phrase,
        re.I | re.ASCII,
    )
    name = (match[1] or match[2]) if match else ""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,254}", name):
        print("zshart: invalid volume name", file=sys.stderr)
        return 127
    root = Path("/Volumes")
    matches = [p for p in root.iterdir() if p.name.casefold() == name.casefold()]
    if len(matches) != 1 or not mounted(matches[0]):
        print("zshart: no unique mounted volume named", name, file=sys.stderr)
        return 127
    target = matches[0]
    command = "cd -- " + shlex.quote(str(target))
    if cfg["suggestions"] == "on":
        print("zshart suggestion only:", command, file=sys.stderr)
        return 127
    if not confirm_cd(command, target):
        return 127
    if not mounted(target):
        return 127
    print(target)
    return 0


def mounted(target):
    return target.is_dir() and not target.is_symlink() and os.path.ismount(target)


def local_edit(args):
    # Keep these requests local even if the phrasing is ambiguous.
    import editing

    if args[0] == "zshart-edit":
        return editing.run(args[1:])
    text = " ".join(args)
    if text.startswith("append ") and text.count(" to ") == 1:
        value, name = text[7:].split(" to ")
        if value and name:
            return editing.run(["append", value, name])
    if text.startswith("replace ") and text.count(" with ") == text.count(" in ") == 1:
        old, rest = text[8:].split(" with ")
        new, _, name = rest.partition(" in ")
        if old and new and name:
            return editing.run(["replace", old, new, name])
    print(
        "Use zshart-edit replace OLD NEW FILE or zshart-edit append TEXT FILE.",
        file=sys.stderr,
    )
    return 127


def word_request(prompt):
    return re.fullmatch(
        r"(?:find|list|show) (?:all )?files (?:with|containing) (?:the )?word ([A-Za-z0-9_]+)"
        r"(?: in them)?(?: in (?:the )?(?:current|this) (?:dir|directory|folder)| here)?",
        prompt,
        re.IGNORECASE,
    )


def word_search(word):
    return [
        "/usr/bin/find",
        ".",
        "-maxdepth",
        "1",
        "-type",
        "f",
        "-exec",
        "/usr/bin/grep",
        "-IlwF",
        "--",
        word,
        "{}",
        "+",
    ]


def legacy_shortcuts(args, session, channel, prompt, show):
    if " ".join(args).casefold() in {
        "current time",
        "what time is it",
        "what time id it",
    }:
        kind, argv = policy.classify("date", args)
        if kind != "safe":
            return 127
        return execute(kind, argv, session, channel)
    # An exact current-directory listing needs no history or inference.
    if " ".join(args) in {"show files", "list files"}:
        kind, argv = policy.classify("ls", args)
        if kind != "safe":
            return 127
        return execute(kind, argv, session, channel)
    if " ".join(args).strip().casefold().rstrip(".!") in {
        "not quite",
        "try again",
        "that's wrong",
        "wrong command",
    }:
        print(
            "zshart: please restate the request with the correction.", file=sys.stderr
        )
        return 127
    search = word_request(prompt)
    if search:
        # Fixed searches replace all operands with a word and ".". Never
        # reinterpret a request containing an existing filesystem name.
        if any(os.path.lexists(arg) for arg in args):
            raise ValueError("protected filesystem name")
        # Only the literal word comes from the request. Neither executable
        # nor any find/grep option is supplied by the model.
        kind, argv = (
            "ask",
            word_search(search[1]),
        )
        if show:
            print("zshart suggestion only:", shlex.join(argv), file=sys.stderr)
            return 127
        return execute(kind, argv, session, channel)
    return None


def run_intent(raw, request, session, channel, provider, private, decoder):
    """Never parse model output as shell text or use it to choose a risk tier."""
    try:
        op, fields = decoder(raw, request)
    except intents.MissingOperand as exc:
        print("zshart: declined,", exc, file=sys.stderr)
        return 127
    except ValueError:
        print("zshart: declined invalid or unsupported intent", file=sys.stderr)
        return 127
    if op == "decline":
        print("zshart: declined unclear or unsupported request", file=sys.stderr)
        return 127
    saved = settings.load()
    if saved.get("disabled"):
        return 127
    show = settings.effective(saved)["suggestions"] == "on"
    if op in {"process", "zone_time"}:
        label = f"{op} {fields[0]}"
        if show:
            print("zshart suggestion only:", label, file=sys.stderr)
            return 127
        if (private or os.getenv("ZSHART_PREVIEW") == "1") and not preview(
            label, "local inspection", provider
        ):
            return 127
        if op == "zone_time":
            from datetime import datetime
            from zoneinfo import ZoneInfo

            print(
                fields[0],
                datetime.now(ZoneInfo(fields[0])).strftime("%H:%M:%S %Z (%z)"),
            )
            return 0
        try:
            return local_requests.process_info(fields[0], None)
        except (OSError, subprocess.SubprocessError):
            print("zshart: process inspection failed", file=sys.stderr)
            return 127
    if op == "search_word":
        kind, argv = "ask", word_search(fields[0])
    else:
        command = intents.command(op, fields)
        if not command:
            return 127
        # Only locally constructed argument vectors enter the shared policy.
        kind, argv = policy.classify(shlex.join(command), request)
        if kind == "display" or not argv or argv[1:] != command[1:]:
            print("zshart: policy declined intent", file=sys.stderr)
            return 127
        if (
            op
            in {
                "read",
                "head",
                "tail",
                "words",
                "lines",
                "bytes",
                "number_lines",
                "sort",
                "sort_reverse",
                "unique",
                "match_lines",
            }
            and not Path(fields[-1]).is_file()
        ):
            print("zshart: no local file or not a regular file", file=sys.stderr)
            return 127
    if show:
        print("zshart suggestion only:", shlex.join(argv), file=sys.stderr)
        return 127
    return execute("ask" if private else kind, argv, session, channel, provider)


def main():
    op = sys.argv[1]
    if op == "volume":
        return volume(sys.argv[2])
    if op == "doctor":
        return doctor()
    if op == "clear-privacy":
        settings.update(rule=("", "clear"))
        return 0
    if op == "clear-grants":
        policy.update_grant("", clear=True)
        return 0
    if op == "privacy":
        if len(sys.argv) == 3 and sys.argv[2] == "list":
            for name, scope in sorted(settings.privacy_rules(settings.load()).items()):
                print(
                    name,
                    scope if isinstance(scope, str) else "until " + time.ctime(scope),
                )
        else:
            name, scope = sys.argv[2:]
            settings.privacy(name, scope)
            print(name, scope)
        return 0
    if op == "list":
        print(*sorted(policy.grants()), sep="\n")
        return 0
    if op == "revoke":
        policy.update_grant(sys.argv[2], revoke=True)
        return 0
    if op == "config":
        return configure(sys.argv[2], int(sys.argv[3]))
    saved = settings.load()
    if saved.get("disabled"):
        return 127
    version, depth, channel, *args = sys.argv[2:]
    stream = sys.stdin.buffer.read().decode().split("\0")
    session, history = stream[0].split(), stream[1:]
    local_rules = []
    if op == "run-scoped" and history and history[0].startswith("privacy:"):
        local_rules = history.pop(0)[8:].split()
    depth = int(depth)
    if args and re.match(r"^\s*(?:replace|append|zshart-edit)(?:\s|$)", args[0]):
        return local_edit(args)
    if args and args[0] == "zshart-plan":
        return workflow.run(args[1:])
    if os.getenv("ZSHART_PREVIEW") == "1" and policy.sensitive(" ".join(args)):
        print("zshart: private or unsupported preview request", file=sys.stderr)
        return 127
    assignments = [
        (i, arg.split("=", 1))
        for i, arg in enumerate(args)
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", arg)
    ]
    checked = args.copy()
    overridden = False
    if (
        len(assignments) == 1
        and len(" ".join(args)) <= 1024
        and " ".join(args).isprintable()
    ):
        i, (name, value) = assignments[0]
        checked[i] = "assignment"
        if not policy.sensitive(" ".join(checked)):
            overridden = name in local_rules or (
                name in settings.privacy_rules(saved)
                and settings.privacy(name, "consume")
            )
        local_export = (
            args[:2] == ["put", "export"]
            and i == 2
            and args[3:]
            in (
                ["in", ".zshrc"],
                ["in", "~/.zshrc"],
                ["in", str(Path.home() / ".zshrc")],
            )
        )
        if (
            not overridden
            and len(name) <= 255
            and not policy.sensitive(" ".join(checked))
        ):
            overridden = request_scope(name, int(channel), local_export)
        if overridden and local_export:
            return startup_export(name, value)
    try:
        history = policy.context(checked if overridden else args, history, depth)
    except policy.PrivateRequest as exc:
        reason = str(exc)
        if assignments and len(" ".join(args)) <= 1024 and " ".join(args).isprintable():
            reason = "variable assignments may contain secrets. Use zshart-config privacy NAME once|session|hour|day|permanent to allow one named variable."
        print(
            f"zshart declined locally: {reason} Nothing sent to a model.",
            file=sys.stderr,
        )
        return 127

    mode = os.environ.get("ZSHART_INTENTS", "auto")
    if mode not in {"auto", "strict", "legacy"}:
        print("zshart: ZSHART_INTENTS must be auto, strict or legacy", file=sys.stderr)
        return 127
    structured = mode != "legacy"
    configured = settings.effective(saved)
    # V3 cannot express these local-only actions in its command vocabulary.
    v3_local = (
        mode == "auto"
        and configured["provider"] in {"gpupipeline", "auto"}
        and configured["model"] in {"v3", "slot-v1"}
    )

    def confirm_local(argv, kind="ask"):
        if settings.effective(saved)["suggestions"] == "on":
            print("zshart suggestion only:", shlex.join(argv), file=sys.stderr)
            return False
        return approve(kind, argv, session, int(channel))

    def review_local(argv):
        if not confirm_local(argv):
            return 127
        os.close(int(channel))
        os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
        os.execve(
            argv[0], argv, {"PATH": "/usr/bin:/bin:/usr/sbin", "LANG": "en_US.UTF-8"}
        )

    try:
        local_result = local_requests.watch(
            " ".join(args), lambda argv: confirm_local(argv, "grant")
        )
        if local_result is None:
            local_result = local_requests.handle(
                args,
                review_local,
                history,
                (lambda text: preview(text, "local inspection"))
                if os.getenv("ZSHART_PREVIEW") == "1"
                else None,
                structured=structured and not v3_local,
            )
    except (OSError, subprocess.SubprocessError):
        print("zshart: local inspection failed", file=sys.stderr)
        return 127
    if local_result is not None:
        return local_result
    prompt = args[0] if len(args) == 1 else shlex.join(args)
    show = settings.effective(saved)["suggestions"] == "on"
    if v3_local and (search := word_request(prompt)):
        raw = json.dumps({"v": 1, "op": "search_word", "args": [search[1]]})
        return run_intent(
            raw, args, session, channel, "local", overridden, intents.parse
        )
    if not structured:
        result = legacy_shortcuts(args, session, channel, prompt, show)
        if result is not None:
            return result
    selected = select_provider(saved, int(channel))
    if not selected or settings.load().get("disabled"):
        return 127
    payload = build_request(
        args,
        system(),
        version,
        history,
        encoding=os.getenv("ZSHART_REQUEST_ENCODING", "text-v1"),
        provider=selected["provider"],
        model=selected.get("model")
        if selected["provider"] == "gpupipeline"
        else selected.get("ollama_model")
        if selected["provider"] == "ollama"
        else "on-device",
    )
    # Pin the wire format for the whole request, including consented retries.
    command_model = (
        mode == "auto"
        and selected["provider"] == "gpupipeline"
        and selected["model"] == "v3"
    )
    context = (
        intent_prompt.messages(payload)
        if structured and not command_model
        else payload["messages"]
    )
    use_slots = selected["provider"] == "gpupipeline" and selected["model"] == "slot-v1"
    if use_slots:
        if mode != "auto":
            print("zshart: slot-v1 requires ZSHART_INTENTS=auto", file=sys.stderr)
            return 127
        try:
            context, slots = slot_model.encode(context)
        except ValueError:
            print("zshart: cannot bind filename references", file=sys.stderr)
            return 127
    chosen = {}
    raw = fallback.infer(
        selected,
        context,
        ask,
        clean_answer,
        allow_retry=not overridden and not use_slots,
        on_selected=chosen.update,
        structured=structured,
    )
    if not raw:
        return 127
    if structured:
        if use_slots:
            try:
                raw = slot_scope.restore(raw, context, slots)
            except ValueError:
                print("zshart: declined invalid or unsupported intent", file=sys.stderr)
                return 127
        decoder = intents.from_command if command_model else intents.parse
        return run_intent(
            raw, args, session, channel, chosen["provider"], overridden, decoder
        )
    answer = policy.correct_typo(args, clean_answer(raw))
    kind, argv = policy.classify(answer, args)
    if argv:
        cmd = argv[1:] if os.path.basename(argv[0]) == "sudo" else argv
        if os.path.basename(cmd[0]) == "tail" and any(
            os.path.isdir(arg) for arg in cmd[1:]
        ):
            print(
                "zshart: tail needs a file. For directory changes use zshart-ask watch changes in PATH.",
                file=sys.stderr,
            )
            return 127
    if kind == "display":
        if show:
            print("zshart suggestion only:", ascii(answer), file=sys.stderr)
        else:
            print("zshart: declined unsupported command", file=sys.stderr)
        return 127
    if (
        os.path.basename(argv[0]) == "grep"
        and len(argv) >= 3
        and os.path.isdir(argv[-1])
    ):
        flags = argv[1:-2]
        if not any(
            f == "--recursive" or re.fullmatch("-[A-Za-z]*[rR][A-Za-z]*", f)
            for f in flags
        ):
            print(
                "zshart: grep needs files. Specify a current-directory or recursive search.",
                file=sys.stderr,
            )
            return 127
    # A listing of a nonexistent literal cannot answer a location question.
    if (
        prompt.startswith(("where is ", "where are "))
        and os.path.basename(argv[0]) == "ls"
    ):
        operands = [item for item in argv[1:] if not item.startswith("-")]
        if len(operands) == 1 and not os.path.lexists(operands[0]):
            target = operands[0]
            print("zshart: no such path:", ascii(target), file=sys.stderr)
            if not re.fullmatch(r"[A-Za-z0-9_. -]+", target) or prompt.split(" ", 2)[
                -1
            ] != shlex.quote(target):
                return 127
            kind, argv = "ask", ["/usr/bin/find", ".", "-name", target]
            if show:
                print("zshart suggestion only:", shlex.join(argv), file=sys.stderr)
                return 127
    return execute(
        "ask" if overridden else kind, argv, session, channel, chosen["provider"]
    )


def execute(kind, argv, session, channel, provider="local"):
    print("zshart →", shlex.join(argv), file=sys.stderr)
    if not approve(kind, argv, session, int(channel), provider):
        return 127
    os.close(int(channel))
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    os.execv(argv[0], argv)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except providers.Unavailable as exc:
        print("zshart: provider unavailable:", exc, file=sys.stderr)
        sys.exit(127)
    except PermissionError:
        print(
            "zshart: check ownership and permissions with zshart doctor.",
            file=sys.stderr,
        )
        sys.exit(127)
    except ValueError as exc:
        reason = str(exc)
        if reason not in {
            "invalid prediction",
            "invalid output",
            "empty command",
            "changed filesystem name",
            "protected filesystem name",
            "unconfirmed typo",
            "unfinished reasoning",
            "invalid provider",
            "invalid port",
            "invalid setting",
            "unsafe config",
            "invalid privacy rules",
            "invalid grant store",
            "unknown setting",
            "No closing quotation",
        }:
            reason = "invalid input, settings or provider response"
        print("zshart declined:", reason, file=sys.stderr)
        sys.exit(127)
    except Exception:
        print("zshart unavailable: run zshart doctor to check setup.", file=sys.stderr)
        sys.exit(127)
