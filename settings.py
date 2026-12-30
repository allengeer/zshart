"""Owner-only preferences. Environment overrides are never copied to disk."""

import fcntl
import json
import os
import re
import time
import stat
import tempfile
from pathlib import Path

PROVIDERS = ("gpupipeline", "apple", "ollama")
DEFAULTS = {
    "provider": "auto",
    "suggestions": "off",
    "model": "v3",
    "socket": "",
    "ollama_port": "11434",
    "ollama_model": "",
}


def path():
    return Path.home() / ".config/zshart/config.json"


def validate(data):
    if not isinstance(data, dict) or set(data) - set(DEFAULTS) - {
        "disabled",
        "privacy",
    }:
        raise ValueError("unknown setting")
    if type(data.get("disabled", False)) is not bool:
        raise ValueError("invalid disable flag")
    for key, value in data.items():
        if key == "privacy":
            if not isinstance(value, dict) or any(
                not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,254}", name)
                or not (v in ("once", "permanent") or (type(v) is int and v > 0))
                for name, v in value.items()
            ):
                raise ValueError("invalid privacy rules")
            continue
        if key == "disabled":
            continue
        if not isinstance(value, str) or not value.isprintable() or len(value) > 1024:
            raise ValueError("invalid setting")
        if key == "suggestions" and value not in ("on", "off"):
            raise ValueError("expected on or off")
        if key == "model" and not value.strip():
            raise ValueError("invalid model")
        if key == "provider" and value not in ("auto", *PROVIDERS):
            raise ValueError("invalid provider")
        if key == "socket" and value and not Path(value).is_absolute():
            raise ValueError("absolute socket required")
        if key == "ollama_port" and not (
            value.isascii() and value.isdigit() and 1 <= int(value) <= 65535
        ):
            raise ValueError("invalid port")
    return data


def private(st, directory=False):
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError("unsafe config")


def _read(p):
    try:
        private(p.parent.lstat(), True)
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd) as f:
        private(os.fstat(fd))
        return validate(json.load(f))


def _write(p, data):
    with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
        staged = Path(tmp) / p.name
        with os.fdopen(
            os.open(staged, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
        ) as stream:
            json.dump(data, stream)
        os.replace(staged, p)


def load():
    data = _read(path())
    if "privacy" in data:
        return update(migrate=True)
    return {**data, **_privacy_file()}


def _privacy_file():
    rules = _read(path().with_name("privacy.json"))
    if set(rules) - {"privacy"}:
        raise ValueError("unexpected privacy data")
    return rules


def effective(saved):
    values = {
        k: os.getenv("ZSHART_" + k.upper()) or saved.get(k) or v
        for k, v in DEFAULTS.items()
    }
    return validate(values)


def update(reset=False, rule=None, migrate=False, **changes):
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    private(p.parent.lstat(), True)
    fd = os.open(
        p.with_suffix(".lock"),
        os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    try:
        private(os.fstat(fd))
        fcntl.flock(fd, fcntl.LOCK_EX)
        sidecar = p.with_name("privacy.json")
        if reset:
            p.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
            invalidate("privacy")
            return
        config = _read(p)
        if "privacy" in config:
            legacy = config.pop("privacy")
            if not sidecar.exists():
                _write(sidecar, {"privacy": legacy})
            _write(p, config)
        data = validate({**config, **_privacy_file(), **changes})
        if migrate:
            return data
        if rule:
            name, scope = rule
            rules = privacy_rules(data)
            if scope == "consume" and rules.get(name) != "once":
                return name in rules
            if scope == "clear":
                rules.clear()
                invalidate("privacy")
            elif scope in ("consume", "session", "revoke"):
                rules.pop(name, None)
            elif scope in ("hour", "day"):
                rules[name] = int(time.time()) + (3600 if scope == "hour" else 86400)
            else:
                rules[name] = scope
            _write(sidecar, {"privacy": rules})
        else:
            data.pop("privacy", None)
            _write(p, data)
        return True
    finally:
        os.close(fd)


def privacy_rules(data):
    return {
        k: v
        for k, v in data.get("privacy", {}).items()
        if isinstance(v, str) or v > time.time()
    }


def privacy(name, scope):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,254}", name):
        raise ValueError("invalid variable name")
    if scope not in (
        "once",
        "session",
        "hour",
        "day",
        "permanent",
        "revoke",
        "consume",
    ):
        raise ValueError("invalid privacy scope")
    return update(rule=(name, scope))


def invalidate(kind):
    _write(path().with_name(kind + ".epoch"), os.urandom(16).hex())
