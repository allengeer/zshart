import asyncio
import json
import os
import platform
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Isolated Python omits the script directory. Load only the installed siblings.
sys.path.insert(0, str(ROOT))
from dataset import messages  # noqa: E402
import policy  # noqa: E402
import providers  # noqa: E402
import settings  # noqa: E402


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
    job = await client.submit(
        model, dict(messages=messages(args, system(), version, history))
    )
    r = await job.result()
    if r.get("error") or not r.get("output"):
        raise RuntimeError(r.get("error") or "empty prediction")
    answer = clean_answer(r["output"])
    return dict(
        answer=answer,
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


def approve(kind, argv, session, channel):
    key = policy.grant_key(argv)
    if kind == "safe":
        return True
    if kind == "grant" and (key in session or key in policy.grants()):
        return True
    options = "y once / n cancel"
    if kind == "grant":
        options += " / s session / a always"
    try:
        with open("/dev/tty", "w") as out, open("/dev/tty") as tty:
            print(f"Run {shlex.join(argv)}? [{options}] ", file=out, end="", flush=True)
            choice = tty.readline().strip().lower()
    except OSError:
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


def main():
    op = sys.argv[1]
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
    history = policy.context(args, history, int(depth))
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
    selected = select_provider(saved, int(channel))
    if not selected or settings.load().get("disabled"):
        return 127
    # Preserve word boundaries for quoted paths while sending one request string.
    prompt = args[0] if len(args) == 1 else shlex.join(args)
    raw = providers.infer(selected, messages(prompt, system(), version, history))
    if not raw.strip():
        print(
            f"zshart unavailable: {selected['provider']} returned an empty response. "
            "Check the requested model and socket with zshart-config status.",
            file=sys.stderr,
        )
        return 127
    answer = policy.correct_typo(args, clean_answer(raw))
    # Limit this precise content search to regular files in the current
    # directory. Never execute a generated find expression or shell pipeline.
    search = re.fullmatch(
        r"(?:find|list|show) (?:all )?files (?:with|containing) (?:the )?word ([A-Za-z0-9_]+)"
        r"(?: in them)?(?: in (?:the )?(?:current|this) (?:dir|directory|folder)| here)",
        prompt,
        re.IGNORECASE,
    )
    show = selected["suggestions"] == "on"
    if search:
        # Fixed searches replace all operands with a word and ".". Never
        # reinterpret a request containing an existing filesystem name.
        if any(os.path.lexists(arg) for arg in args):
            raise ValueError("protected filesystem name")
        # Only the literal word comes from the request. Neither executable
        # nor any find/grep option is supplied by the model.
        kind, argv = (
            "ask",
            [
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
                search[1],
                "{}",
                "+",
            ],
        )
        if show:
            print("zshart suggestion only:", shlex.join(argv), file=sys.stderr)
            return 127
    else:
        kind, argv = policy.classify(answer, args)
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
    return execute(kind, argv, session, channel)


def execute(kind, argv, session, channel):
    print("zshart →", shlex.join(argv), file=sys.stderr)
    if not approve(kind, argv, session, int(channel)):
        return 127
    os.close(int(channel))
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    os.execv(argv[0], argv)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("zshart declined or unavailable:", type(e).__name__, file=sys.stderr)
        sys.exit(127)
