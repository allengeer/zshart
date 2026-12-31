"""Only admit a narrow argv grammar. Model output is always untrusted."""

import fcntl
import hashlib
import json
import os
import re
import shlex
import stat
import tempfile
from pathlib import Path

MANDATORY = {"mv", "rm", "chmod", "chgrp", "sudo"}
# No interpreter, wrapper, editor, pager, plugin or arbitrary program execution.
REVIEW = MANDATORY | set(
    "cp mkdir rmdir touch chown ln cat head tail wc sort uniq du df grep stat file ls pwd date whoami uname id".split()
)
FLAGS = {
    "ls": set("alhitrSAdF1"),
    "pwd": set("LP"),
    "uname": set("asmnrpv"),
    "whoami": set(),
    "wc": set("clwm"),
    "cat": set("nbsvET"),
    "head": set(),
    "tail": set(),
}
SECRET = re.compile(
    r"(?P<auth>\bcurl\b.*?\s-[a-z]*[ub]|\b(?:set-)?cookie\s*:|(?:^|\s)--(?:proxy-)?user(?:\s|=)|(?:^|\s)--cookie(?:\s|=))"
    r"|(?P<keyword>pass(?:word|wd|phrase)?|secret|token|authorization|credential|api.?key|bearer|private.?key|ssh|\.env)"
    r"|(?P<url>[a-z]+://[^ ]*@)"
    r"|(?P<identifier>[\w+/=-]{28,})"
    r"|(?P<assignment>\b\w+=)"
    r"|(?P<option>(?:^|\s)-(?:u|p)\s)",
    re.IGNORECASE,
)

# Only fixed descriptions may reach the terminal. Never include matched text.
_REASONS = {
    "auth": "a cookie or authentication option matched the privacy filter.",
    "keyword": "a word or filename matched a protected credential or SSH pattern.",
    "url": "a URL may contain login details.",
    "identifier": "a sequence of 28 or more characters resembles a token. Long paths can also match.",
    "assignment": "the request contains an assignment-like expression.",
    "option": "a short option may carry login details.",
}


class PrivateRequest(ValueError):
    pass


def privacy_reason(s):
    if len(s) > 1024:
        return "the request exceeds 1,024 characters. Shorten it and retry."
    if not s.isprintable():
        return "the request contains a nonprinting character. Retype it on one line with plain spaces."
    match = SECRET.search(s)
    return _REASONS[match.lastgroup] if match else None


def sensitive(s):
    return privacy_reason(s) is not None


def context(args, history, depth):
    reason = privacy_reason(" ".join(args)) if args else "the request is empty."
    if reason:
        raise PrivateRequest(reason)
    clean = [
        s
        for s in history
        if s
        and not s.startswith(" ")
        and not sensitive(s)
        and not re.search(r"\b(?:zshart-edit|append|replace)\b", s)
    ]
    return clean[-min(50, depth) :] if depth > 0 else []


def low_risk(name, argv, request):
    if name not in FLAGS:
        return False
    operands = []
    for a in argv:
        if a.startswith("-"):
            if len(a) < 2 or not set(a[1:]) <= FLAGS[name]:
                return False
        else:
            operands.append(a)
    if name in {"uname", "whoami", "pwd"}:
        return not operands
    if not operands:
        return name == "ls"
    for arg in operands:
        if arg not in request or not os.path.lexists(arg):
            return False
        if name != "ls":
            p = Path(arg)
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 65536:
                return False
    return True


def classify(answer, request):
    if not answer or len(answer) > 1024 or not answer.isprintable():
        raise ValueError("invalid output")
    if any(c in answer for c in "|;&<>$`\\(){}*?!~[]#"):
        return "display", []
    a = shlex.split(answer)
    if not a or not a[0]:
        raise ValueError("empty command")
    if any(os.path.lexists(s) and s not in a[1:] for s in request):
        raise ValueError("changed filesystem name")
    if request and os.path.lexists(request[0]):
        return "display", []
    name = os.path.basename(a[0])
    if name not in REVIEW:
        return "display", []
    exe = next(
        (p for p in ("/usr/bin/" + name, "/bin/" + name) if os.access(p, os.X_OK)), None
    )
    if not exe or a[0] not in {exe, name, "/bin/" + name, "/usr/bin/" + name}:
        return "display", []
    a[0] = exe
    if name == "sudo":
        # Never approve an opaque shell, wrapper, editor or arbitrary executable.
        if len(a) < 2 or a[1] not in REVIEW - {"sudo"}:
            return "display", []
        target = next(
            (d + a[1] for d in ("/usr/bin/", "/bin/") if os.access(d + a[1], os.X_OK)),
            None,
        )
        if not target:
            return "display", []
        a[1] = target
    command = a[1:] if name == "sudo" else a
    # Long options may be abbreviated, including sort's external compressor.
    if os.path.basename(command[0]) == "sort" and any(
        x.startswith("--") and x != "--" for x in command[1:]
    ):
        return "display", []
    if name in MANDATORY or any(os.path.basename(x) == "sudo" for x in a):
        return "ask", a
    if name == "date" and len(a) == 1:
        return "safe", a
    if name in {"sort", "file", "stat", "grep", "du", "date", "chown", "ln"}:
        return "ask", a
    return ("safe" if low_risk(name, a[1:], request) else "grant"), a


def grant_key(argv):
    return hashlib.sha256(json.dumps([os.getcwd(), argv]).encode()).hexdigest()


def store():
    return Path.home() / ".config/zshart/grants.json"


def check_directory(directory):
    st = directory.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError("unsafe grant directory")


def grants():
    p = store()
    try:
        check_directory(p.parent)
        st = p.lstat()
    except FileNotFoundError:
        return set()
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError("unsafe grant store")
    data = json.loads(p.read_text())
    if not isinstance(data, list) or not all(
        isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s) for s in data
    ):
        raise ValueError("invalid grant store")
    return set(data)


def update_grant(key, *, revoke=False, clear=False):
    if not clear and not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("invalid grant key")
    p = store()
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_directory(p.parent)
    # Lock a stable sibling because replace changes the data file inode.
    fd = os.open(
        p.with_suffix(".lock"),
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    try:
        st = os.fstat(fd)
        if (
            not stat.S_ISREG(st.st_mode)
            or st.st_uid != os.getuid()
            or st.st_mode & 0o077
        ):
            raise PermissionError("unsafe grant lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        keys = grants()
        if clear:
            import settings

            settings.invalidate("grants")
            keys.clear()
        elif revoke:
            keys.discard(key)
        else:
            keys.add(key)
        with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
            staged = Path(tmp) / "grants.json"
            with os.fdopen(
                os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
            ) as f:
                json.dump(sorted(keys), f)
            os.replace(staged, p)
    finally:
        os.close(fd)


def correct_typo(args, answer):
    """Repair a single adjacent swap or doubled letter in a known command."""
    word = args[0]
    if not word.isalpha() or os.path.lexists(word) or word in REVIEW:
        return answer
    variants = {
        word[:i] + word[i + 1] + word[i] + word[i + 2 :] for i in range(len(word) - 1)
    }
    variants.update(
        word[:i] + word[i + 1 :] for i in range(len(word) - 1) if word[i] == word[i + 1]
    )
    choices = variants & REVIEW
    if len(choices) != 1:
        return answer
    choice = choices.pop()
    # Validate the prediction before restoring the user's original operands.
    kind, predicted = classify(answer, [])
    if kind == "display" or os.path.basename(predicted[0]) != choice:
        raise ValueError("unconfirmed typo")
    return shlex.join([choice, *args[1:]])


def fingerprint(paths):
    """Compare identity and metadata across a human approval pause."""

    def info(path, follow):
        try:
            st = os.stat(path, follow_symlinks=follow)
        except (FileNotFoundError, NotADirectoryError):
            return None
        return (
            st.st_dev,
            st.st_ino,
            st.st_mode,
            st.st_size,
            st.st_mtime_ns,
            st.st_ctime_ns,
        )

    state = []
    for name in paths:
        if not name or len(os.fsencode(name)) > 4096:
            continue
        path = Path(name)
        try:
            parent = info(path.parent, True)
            state.append(
                (
                    str(path.resolve(strict=False)),
                    parent[:2] if parent else None,
                    info(path, False),
                    info(path, True),
                )
            )
        except (OSError, RuntimeError):
            # Literal command arguments need not be valid path names.
            state.append(("unresolved", name))
    return os.getcwd(), state
