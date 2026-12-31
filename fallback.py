"""Inference only. Never attempt another provider after a policy decision."""

import json
import os
import re
import shlex
import signal
import sys
import time

import providers
import settings

MAX_ATTEMPTS = 3
MAX_SECONDS = 45


def targets(selected):
    """Fallback destinations are aliases, never endpoints or filesystem paths."""
    raw = os.getenv("ZSHART_FALLBACK") or "auto"
    if raw == "off":
        return []
    entries = settings.PROVIDERS if raw == "auto" else raw.split(",")
    if len(entries) > 12:
        raise ValueError("invalid fallback list")
    result = []
    for entry in entries:
        name, separator, model = entry.strip().partition(":")
        if name not in settings.PROVIDERS:
            raise ValueError("invalid fallback list")
        cfg = dict(selected, provider=name)
        if separator:
            if (
                name == "apple"
                or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./:-]{0,199}", model)
                or ".." in model
                or "//" in model
                or "cloud" in model.lower()
            ):
                raise ValueError("invalid fallback model")
            cfg["model" if name == "gpupipeline" else "ollama_model"] = model
        # Only the primary slot route has the request's reference map.
        if name == "gpupipeline" and cfg["model"] == "slot-v1":
            continue
        result.append(cfg)
    return result


def identity(cfg):
    name = cfg["provider"]
    if name == "apple":
        return name, "on-device"
    return name, cfg["model" if name == "gpupipeline" else "ollama_model"]


def reason(exc):
    if (
        isinstance(exc, providers.ModelMismatch)
        or str(exc) == "reported model mismatch"
    ):
        return "reported model mismatch"
    if isinstance(exc, TimeoutError) or str(exc) == "timed out":
        return "timed out"
    return "runtime unavailable"


def malformed(raw, clean):
    try:
        answer = clean(raw)
    except ValueError:
        # A multi-command response cannot be escalated as a formatting failure.
        return not any(ch in raw.strip() for ch in "\n\r|;&")
    # Compound commands and shell syntax belong to policy, not retriable inference.
    if any(char in answer for char in "|;&<>$\u0060\\(){}*?!~[]#"):
        return False
    try:
        return not shlex.split(answer)
    except ValueError:
        return True


def _ask(ask, prompt):
    """Scope a terminal timeout to this consent read only."""

    def expired(*_):
        raise TimeoutError

    remaining = providers.remaining()
    if remaining <= 0 or signal.getitimer(signal.ITIMER_REAL)[0]:
        return ""
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, remaining)
        return ask(prompt)
    except (TimeoutError, EOFError, KeyboardInterrupt):
        return ""
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def infer(
    selected,
    context,
    ask,
    clean,
    *,
    allow_retry=True,
    primary_empty=False,
    on_selected=None,
    structured=False,
):
    """Send nonempty structured replies directly to the local intent validator."""
    try:
        choices = targets(selected) if allow_retry else []
    except ValueError:
        print("zshart: invalid ZSHART_FALLBACK. Fallback disabled.", file=sys.stderr)
        choices = []
    try:
        history = bool(json.loads(context[-1]["content"])["history"])
    except (IndexError, TypeError, KeyError, ValueError):
        history = True
    token = providers.deadline.set(time.monotonic() + MAX_SECONDS)
    try:
        return _attempts(
            selected,
            context,
            ask,
            clean,
            choices,
            primary_empty,
            history,
            on_selected,
            structured,
        )
    finally:
        providers.deadline.reset(token)


def _attempts(
    selected,
    context,
    ask,
    clean,
    choices,
    primary_empty,
    history,
    on_selected,
    structured,
):
    seen = set()
    attempts = 0
    for index, cfg in enumerate([selected, *choices]):
        key = identity(cfg)
        if key in seen:
            continue
        if attempts >= MAX_ATTEMPTS or providers.remaining() <= 0:
            break
        seen.add(key)
        provider, model = key
        if index:
            if settings.load().get("disabled"):
                return ""
            try:
                config, names = providers.probe(provider, cfg)
            except (providers.Unavailable, TimeoutError):
                continue
            cfg = dict(config, provider=provider)
            if provider == "ollama":
                if model:
                    names = [n for n in names if n == model]
                names = list(
                    dict.fromkeys(
                        n for n in names if (provider, n) not in seen or n == model
                    )
                )
                if not names:
                    continue
                if len(names) > 1:
                    for i, n in enumerate(names, 1):
                        print(i, ascii(n), file=sys.stderr)
                    value = _ask(ask, "Fallback model number [blank cancels]")
                    if (
                        not value.isascii()
                        or not value.isdigit()
                        or len(value) > 6
                        or not 1 <= int(value) <= len(names)
                    ):
                        return ""
                    model = names[int(value) - 1]
                else:
                    model = names[0]
                cfg["ollama_model"] = model
                seen.add((provider, model))
            if providers.remaining() <= 0:
                break
            what = (
                "this request and filtered history"
                if history
                else "this request without history"
            )
            prompt = f"Resend {what} to {provider} ({model!a}) once? [y/N]"
            if _ask(ask, prompt).strip().lower() not in ("y", "yes"):
                return ""
            if settings.load().get("disabled") or providers.remaining() <= 0:
                return ""
        attempts += 1
        try:
            raw = "" if primary_empty and not index else providers.infer(cfg, context)
        except (providers.Unavailable, TimeoutError) as exc:
            failure = reason(exc)
        else:
            if isinstance(raw, str) and not raw.strip():
                failure = "returned an empty response"
            elif not structured and (not isinstance(raw, str) or malformed(raw, clean)):
                failure = "returned malformed output"
            else:
                if index:
                    print(
                        f"zshart: reply from {provider} (requested {model!a}, runtime identity unverified).",
                        file=sys.stderr,
                    )
                if on_selected:
                    on_selected(dict(cfg))
                return raw
        if failure == "returned malformed output":
            print(
                f"zshart: declined malformed output from {provider}.", file=sys.stderr
            )
        else:
            print(
                f"zshart unavailable: {provider} {failure}. Run zshart doctor.",
                file=sys.stderr,
            )
        if structured and failure == "reported model mismatch":
            return ""
    return ""
