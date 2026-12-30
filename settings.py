"""Owner-only preferences. Environment overrides are never copied to disk."""

import fcntl
import json
import os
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
    if not isinstance(data, dict) or set(data) - set(DEFAULTS) - {"disabled"}:
        raise ValueError("unknown setting")
    if type(data.get("disabled", False)) is not bool:
        raise ValueError("invalid disable flag")
    for key, value in data.items():
        if key == "disabled":
            continue
        if not isinstance(value, str) or not value.isprintable() or len(value) > 1024:
            raise ValueError("invalid setting")
        if key == "suggestions" and value not in ("on","off"):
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


def load():
    p = path()
    try:
        private(p.parent.lstat(), True)
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd) as f:
        private(os.fstat(fd))
        return validate(json.load(f))


def effective(saved):
    values = {
        k: os.getenv("ZSHART_" + k.upper()) or saved.get(k) or v
        for k, v in DEFAULTS.items()
    }
    return validate(values)


def update(reset=False, **changes):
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
        if reset:
            p.unlink(missing_ok=True)
            return
        data = validate({**load(), **changes})
        with tempfile.NamedTemporaryFile(dir=p.parent, mode="w", delete=False) as f:
            try:
                json.dump(data, f)
                f.close()
                os.replace(f.name, p)
            finally:
                Path(f.name).unlink(missing_ok=True)
    finally:
        os.close(fd)
