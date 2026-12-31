"""Local, literal UTF-8 editing with per-file consent and one level of undo."""

import codecs
import hashlib
import os
import select
import stat
import sys
import tempfile
import time
from pathlib import Path

import settings
from workflow import Stop, enabled, say

LIMIT = 1024 * 1024


def prompt(label, deadline):
    with open("/dev/tty", "w") as out, open("/dev/tty") as tty:
        print(label, end=" ", file=out, flush=True)
        if not select.select([tty], [], [], max(0, deadline - time.monotonic()))[0]:
            raise Stop("timed out")
        return tty.readline().strip().lower()


def snapshot(path, private=False):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Stop("expected a regular file without links")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        current = os.fstat(fd)
        if not os.path.samestat(info, current) or not stat.S_ISREG(current.st_mode):
            raise Stop("file changed")
        if private:
            settings.private(current)
        if (
            current.st_uid != os.getuid()
            or not current.st_mode & stat.S_IWUSR
            or current.st_mode & 0o7000
            or current.st_nlink != 1
        ):
            raise Stop(
                "expected a writable file owned by you without special mode bits"
            )
        data = stream.read(LIMIT + 2)
        if len(data) > LIMIT + int(private):
            raise Stop("file exceeds 1 MiB")
        return (
            current.st_dev,
            current.st_ino,
            current.st_mtime_ns,
            current.st_ctime_ns,
            current.st_gid,
            stat.S_IMODE(current.st_mode),
            data,
        )


def decode(data):
    text = data.decode("utf-8-sig")
    if any(ord(c) < 32 and c not in "\r\n\t" or ord(c) == 127 for c in text):
        raise Stop("binary or unsupported text")
    return text


def record(path, state, create=False):
    # Key by the *new* inode and contents. A failed publish leaves an older
    # edit's undo record intact. Rename changes ctime, so omit it from this key.
    dev, ino, mtime, _, gid, mode, data = state
    identity = (str(path.absolute()), dev, ino, mtime, gid, mode)
    key = hashlib.sha256(os.fsencode(repr(identity)) + data).hexdigest()
    parent = settings.path().parent
    if parent.parent.is_symlink():
        raise Stop("unsafe settings path")
    for folder in (parent, parent / "undo"):
        if create:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        settings.private(folder.lstat(), True)
    return parent / "undo" / key


def preview(source, target, before, after, count):
    say(f"{str(source)!r} -> {str(target)!r}, matches: {count}")
    if after is None:
        say("Undo will remove the newly saved file.")
    old, new = decode(before), decode(after or b"")
    # Bound both latency and terminal output, even on repetitive single lines.
    pos = next(
        (i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new))
    )
    say(
        f"First change at character {pos + 1}, {len(before)} -> {len(after or b'')} bytes"
    )
    for sign, text in (("-", old), ("+", new)):
        say(
            sign,
            repr(text[max(pos - 40, 0) : pos + 120]),
            "…" if len(text) > pos + 120 else "",
        )


def write(path, data, mode=0o600, group=None):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as f:
        f.write(data)
        f.flush()
        if group is not None and os.fstat(f.fileno()).st_gid != group:
            os.fchown(f.fileno(), -1, group)
        os.fchmod(f.fileno(), mode)
        os.fsync(f.fileno())


def working_directory():
    folder = os.stat(".")
    if folder.st_uid != os.getuid() or folder.st_mode & 0o022:
        raise Stop("use a private working directory owned by you")
    return os.getcwd(), folder.st_dev, folder.st_ino, folder.st_mode


def copy_metadata(source, staged):
    # macOS copyfile.h. Carry ACLs and extended attributes across replacement
    # without copying the old data fork or timestamps.
    if sys.platform == "darwin":
        import ctypes

        copy = ctypes.CDLL(None, use_errno=True).fcopyfile
        copy.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint)
        flags = (1 << 0) | (1 << 2)  # COPYFILE_ACL | COPYFILE_XATTR
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            with staged.open("r+b") as out:
                if copy(fd, out.fileno(), None, flags):
                    raise Stop("cannot preserve file metadata")
                os.fsync(out.fileno())
        finally:
            os.close(fd)


def publish(source, target, original, after, undo, deadline, cwd):
    def check():
        if enabled() or time.monotonic() >= deadline:
            raise Stop("settings changed or timed out")
        if working_directory() != cwd or snapshot(source) != original:
            raise Stop("file or directory changed")
        if source != target and os.path.lexists(target):
            raise Stop("destination exists, choose another name")

    check()
    if after is None:
        target.unlink()
    else:
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            staged = Path(tmp) / "new"
            write(staged, after, original[-2], original[-3])
            copy_metadata(source, staged)
            backup = None
            if not undo:
                backup = record(target, snapshot(staged), create=True)
                with tempfile.TemporaryDirectory(dir=backup.parent) as tmp_backup:
                    recovery = Path(tmp_backup) / "recovery"
                    write(recovery, b"R" + original[-1] if source == target else b"D")
                    os.link(recovery, backup)
            try:
                check()
                if source == target:
                    os.replace(staged, target)
                else:
                    # Exclusive create even when another writer races the check.
                    os.link(staged, target)
            except BaseException:
                if backup and staged.exists():
                    backup.unlink(missing_ok=True)
                raise
    if source == target:
        try:
            record(target, original).unlink(missing_ok=True)
        except OSError:
            say("Could not clean up prior recovery data.")


def transform(action, args, choice, original):
    data = original[-1]
    text = decode(data)
    if action == "append":
        ending = "\r\n" if "\r\n" in text else ("\r" if "\r" in text else "\n")
        result = data + (args[1] + (ending if choice == "yes" else "")).encode()
        count = 0
    else:
        old, new = args[1:3]
        count = text.count(old)
        if not count:
            raise Stop("no matches")
        changes = 1 if choice == "first" else count
        if len(data) + changes * (len(new.encode()) - len(old.encode())) > LIMIT:
            raise Stop("result exceeds 1 MiB")
        bom = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
        result = bom + text.replace(old, new, changes).encode()
    if result == data or len(result) > LIMIT:
        raise Stop("unchanged or result exceeds 1 MiB")
    return result, count


def run(args):
    completed = 0
    total = 0
    deadline = time.monotonic() + 120
    try:
        action = args[0] if args else ""
        if (action == "save" and len(args) == 5) or (
            action == "replace" and len(args) >= 4
        ):
            names = args[3:]
        elif action == "append" and len(args) >= 3:
            names = args[2:]
        elif action == "undo" and len(args) == 2:
            names = args[1:]
        else:
            raise Stop(
                "use replace OLD NEW FILE..., append TEXT FILE..., save OLD NEW SOURCE DEST or undo FILE"
            )
        if not args[1] or any(not a.isprintable() or len(a) > 4096 for a in args):
            raise Stop("use printable literals and a nonempty search or append string")
        if (
            len(set(names)) != len(names)
            or len(names) > 8
            or any(n in ("", ".", "..") or "/" in n for n in names)
        ):
            raise Stop("use up to eight distinct literal filenames in this directory")
        cwd = working_directory()
        suggestions = enabled()
        sources = [Path(n) for n in (names[:1] if action == "save" else names)]
        total = len(sources)
        if action == "save" and os.path.lexists(names[1]):
            raise Stop("destination exists, choose another name")
        states = []
        for path in sources:
            say("Checking", repr(str(path)))
            states.append(snapshot(path))
            decode(states[-1][-1])
        choice = None
        if action in ("replace", "save"):
            choice = prompt("Replace [first/all]", deadline)
            if choice not in ("first", "all"):
                raise Stop("cancelled")
        elif action == "append":
            choice = prompt("Append trailing newline [yes/no]", deadline)
            if choice not in ("yes", "no"):
                raise Stop("cancelled")
        undo = action == "undo"
        for source, state in zip(sources, states):
            target = Path(names[1]) if action == "save" else source
            say("Editing", repr(str(source)))
            if undo:
                try:
                    backup = snapshot(record(source, state), private=True)[-1]
                except FileNotFoundError:
                    raise Stop("no matching undo record or file changed") from None
                if backup != b"D" and not backup.startswith(b"R"):
                    raise Stop("invalid recovery data")
                after, count = (None if backup == b"D" else backup[1:]), 0
            else:
                after, count = transform(action, args, choice, state)
            preview(source, target, state[-1], after, count)
            if suggestions:
                continue
            if (
                enabled()
                or prompt("Undo [y/N]" if undo else "Apply [y/N]", deadline) != "y"
            ):
                raise Stop("cancelled")
            publish(source, target, state, after, undo, deadline, cwd)
            completed += 1
        if suggestions:
            raise Stop("suggestions only")
        say(f"Applied {completed}/{total} edits.")
        return 0
    except KeyboardInterrupt:
        say(f"Interrupted after {completed}/{total} edits.")
        return 130
    except (Stop, OSError, ValueError) as exc:
        reason = (
            str(exc)
            if isinstance(exc, Stop)
            else "unsafe or inaccessible file, encoding or settings"
        )
        say(f"Stopped after {completed}/{total} edits. {reason}.")
        return 127
