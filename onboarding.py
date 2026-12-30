"""Opt-in shell startup integration for Homebrew and standalone use."""

import fcntl
import os
from pathlib import Path
import select
import shlex
import stat
import sys

ROOT = Path(__file__).resolve().parent
START = b"# >>> zshart >>>"
END = b"# <<< zshart <<<"


def block():
    script = shlex.quote(str(ROOT / "zshart.zsh"))
    return (
        START
        + b"\n"
        + f"[[ ! -r {script} ]] || source {script}\n".encode()
        + END
        + b"\n"
    )


def read_rc(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        check(stream)
        return stream.read()


def check(stream):
    info = os.fstat(stream.fileno())
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or info.st_mode & 0o022
    ):
        raise ValueError("expected a private, user-owned startup file")


def confirm(question, brew):
    try:
        with open("/dev/tty", "r") as reader, open("/dev/tty", "w") as out:
            if os.tcgetpgrp(reader.fileno()) != os.getpgrp():
                return False
            print(question, "[y/N]", file=out, end=" ", flush=True)
            if brew and not select.select([reader], [], [], 30)[0]:
                print(file=out)
                return False
            return reader.readline().strip().lower() in {"y", "yes"}
    except OSError:
        return False


def setup(path, remove=False, brew=False):
    if not path.is_absolute() or path.name != ".zshrc" or not str(path).isprintable():
        raise ValueError("invalid startup path")
    old = read_rc(path)
    content = old or b""
    managed = block()
    present = content.count(managed) == 1
    if content.count(START) != int(present) or content.count(END) != int(present):
        raise ValueError("edited or duplicate Zshart block; review it manually")
    if (remove and not present) or (not remove and present):
        print("Zshart startup already " + ("absent" if remove else "configured") + ".")
        return
    if not remove and b"zshart.zsh" in content:
        raise ValueError("existing custom Zshart startup line; review it manually")
    if remove:
        if (
            content.index(managed)
            and content[content.index(managed) - 1 : content.index(managed)] != b"\n"
        ):
            raise ValueError("startup block must begin on a new line")
        question = f"Remove the Zshart startup block from {path}?"
    else:
        question = (
            f"Enable Zshart in new interactive Zsh sessions by adding a block to {path}?\n"
            "Local AI receives failed requests and up to five recent filtered commands. "
            "Validated low-risk commands may run automatically."
        )
    if not confirm(question, brew):
        print("Startup unchanged. Run zshart init to enable later.")
        return
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    if old is None:
        flags |= os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(path, flags, 0o600), "r+b") as stream:
        check(stream)
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if stream.read() != content:
            raise ValueError("startup file changed during setup")
        if remove:
            offset = content.index(managed)
            stream.seek(offset)
            stream.write(content[offset + len(managed) :])
            stream.truncate()
        else:
            stream.seek(0, os.SEEK_END)
            stream.write(
                (b"\n" if content and not content.endswith(b"\n") else b"") + managed
            )
        stream.flush()
        os.fsync(stream.fileno())
    print(
        "Startup block removed."
        if remove
        else "Zshart enabled. Open a new Terminal window and run zshart-config."
    )


def main(args):
    brew = len(args) == 3 and args[:2] == ["init", "--brew"]
    if args not in (["init"], ["uninit"]) and not brew:
        print("Usage: zshart init | uninit")
        return 1
    if brew and (
        os.getenv("CI")
        or os.getenv("HOMEBREW_NONINTERACTIVE")
        or os.getenv("NONINTERACTIVE")
    ):
        print("Unattended install. Run zshart init to enable.")
        return 0
    path = (
        Path(args[2]) if brew else Path(os.getenv("ZDOTDIR") or Path.home()) / ".zshrc"
    )
    if brew and os.getenv("ZDOTDIR") and Path(os.environ["ZDOTDIR"]) != path.parent:
        print("Custom ZDOTDIR detected. Run zshart init in your shell.")
        return 0
    try:
        setup(path, args == ["uninit"], brew)
    except (OSError, ValueError) as exc:
        print(
            f"Zshart setup deferred ({exc}). Run zshart init from your shell.",
            file=sys.stderr,
        )
        return 0 if brew else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
