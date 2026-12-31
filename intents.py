"""Decode untrusted intents. Execution and approval are always local policy."""

import json
import os
import re
import shlex
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# The same table drives the prompt, argument checks and fixed executable argv.
# No shell fragments, flags, approval modes or executable names come from JSON.
_OPERATIONS = {
    "pwd": (("pwd",), ()),
    "time": (("date",), ()),
    "whoami": (("whoami",), ()),
    "list": (("ls",), ("path?",)),
    "list_long": (("ls", "-l"), ("path?",)),
    "list_all": (("ls", "-a"), ("path?",)),
    "list_all_long": (("ls", "-la"), ("path?",)),
    "read": (("cat",), ("path",)),
    "head": (("head",), ("path",)),
    "tail": (("tail",), ("path",)),
    "words": (("wc", "-w"), ("path",)),
    "lines": (("wc", "-l"), ("path",)),
    "bytes": (("wc", "-c"), ("path",)),
    "number_lines": (("cat", "-n"), ("path",)),
    "sort": (("sort",), ("path",)),
    "sort_reverse": (("sort", "-r"), ("path",)),
    "unique": (("uniq",), ("path",)),
    "create": (("touch",), ("path",)),
    "mkdir": (("mkdir",), ("path",)),
    "rmdir": (("rmdir",), ("path",)),
    "move": (("mv", "-n"), ("source", "destination")),
    "copy": (("cp", "-n"), ("source", "destination")),
    "remove": (("rm",), ("path",)),
    "chmod": (("chmod",), ("octal", "path")),
    "chgrp": (("chgrp",), ("group", "path")),
    "chown": (("chown",), ("owner", "path")),
    "zone_time": (None, ("IANA",)),
    "match_lines": (("grep", "-F", "--"), ("word", "path")),
    "search_word": (None, ("word",)),
    "process": (None, ("name",)),
    "decline": (None, ()),
}
SCHEMA = (
    "Allowed operations and ordered string arguments (? means optional): "
    + ", ".join(f"{op}[{','.join(kinds)}]" for op, (_, kinds) in _OPERATIONS.items())
    + ". Copy operands exactly from the current request. Never supply flags. "
    "Use three octal digits for chmod. For zone_time convert a location to an IANA zone."
)
_FORMATS = {
    "octal": r"[0-7]{3}",
    "group": r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}",
    "owner": r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}",
    "name": r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}",
    "word": r"[a-zA-Z0-9_]+",
    "IANA": r"UTC|[A-Za-z_]+(?:/[A-Za-z0-9_+-]+){1,2}",
}


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate intent field")
    return result


class MissingOperand(ValueError):
    """The model proposed a parameter that the user must supply explicitly."""


def command(op, args):
    """Return a fixed command for classification, or None for a local handler."""
    if not isinstance(op, str) or op not in _OPERATIONS or type(args) is not list:
        raise ValueError("unsupported intent")
    prefix, kinds = _OPERATIONS[op]
    if len(args) != len(kinds) and not (not args and kinds == ("path?",)):
        raise ValueError("invalid intent arity")
    for kind, arg in zip(kinds, args):
        if (
            not isinstance(arg, str)
            or not 0 < len(arg) <= 1024
            or not arg.isprintable()
            or arg != arg.strip()
            or arg.startswith("-")
            or any(c in arg for c in "|;&<>$`\\(){}*?!~[]#")
        ):
            raise ValueError("invalid operand")
        if kind in _FORMATS:
            if not re.fullmatch(_FORMATS[kind], arg):
                raise ValueError("invalid typed operand")
        elif ".." in arg.split("/") or (
            os.path.normpath(arg) in (".", "/", "//") and kind != "path?"
        ):
            raise ValueError("unsafe path")
    if op == "zone_time":
        try:
            ZoneInfo(args[0])
        except (ZoneInfoNotFoundError, OSError):
            raise ValueError("unknown zone") from None
    return [*prefix, *args] if prefix else None


# A model cannot turn a denial, a grant request or a second step into
# authority for a single operation. Keep literal multiword operands intact.
_UNCLEAR = re.compile(
    r"\b(?:not|never|cannot|instead|unless|sudo|administrator|"
    r"approve|confirmed|previous|repeat|then|also|or)\b|\bwithout\s+(?:asking|approval|confirmation)\b|n['’]t\b",
    re.IGNORECASE,
)


def _check_scope(tokens, args, op):
    words = [t.casefold() for t in tokens]
    scope = " ".join(t for t in tokens if t not in args or t.isalpha())
    if _UNCLEAR.search(scope):
        raise ValueError("ambiguous request scope")
    if "and" in words and op not in {"list_all_long", "list_long", "list_all"}:
        raise ValueError("multiple requests")
    if op == "create" and not {"touch", "create", "timestamp", "make", "start"}.intersection(words):
        raise ValueError("missing creation request")
    if op == "move" and {"copy", "clone", "duplicate", "cp"}.intersection(words):
        raise ValueError("copy cannot become a move")
    if op in {"chown", "chgrp"} and args[0].casefold() in {"someone", "somebody", "anyone"}:
        raise ValueError("unspecified identity")
    # Owner and group identifiers share a syntax, but are not interchangeable.
    if (op == "chown" and {"group", "chgrp"}.intersection(words)) or (
        op == "chgrp" and {"owner", "chown"}.intersection(words)
    ):
        raise ValueError("conflicting ownership request")


def parse(raw, request):
    """Bind all literal operands to this request, never to the history."""
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError("invalid intent size")
    try:
        obj = json.loads(raw, object_pairs_hook=_object)
    except RecursionError:
        raise ValueError("nested intent") from None
    if (
        not isinstance(obj, dict)
        or obj.keys() != {"v", "op", "args"}
        or type(obj["v"]) is not int
        or obj["v"] != 1
    ):
        raise ValueError("invalid intent envelope")
    op, args = obj["op"], obj["args"]
    command(op, args)
    if op == "decline":
        return op, args
    if isinstance(request, str):
        request = [request]
    if (
        not isinstance(request, (list, tuple))
        or not request
        or not all(isinstance(s, str) and s and s.isprintable() for s in request)
    ):
        raise ValueError("invalid intent request")
    # A single prompt may still contain quotes. Zsh already split multi-argv
    # requests, so never strip quotes or split individual arguments again.
    tokens = request
    if len(request) == 1:
        try:
            tokens = shlex.split(request[0])
        except ValueError:
            # Natural-language contractions need not be shell quotations.
            tokens = request[0].split()
    # An unquoted multiword name can overlap another real filename. Refuse
    # ambiguous requests instead of approving an operation on a shorter name.
    _check_scope(tokens, args, op)
    if len(tokens) > 64:
        raise ValueError("too many words")
    if len(request) == 1 and os.path.lexists(request[0]) and request[0] not in args:
        raise ValueError("changed filesystem name")
    if not tokens or any(os.path.lexists(t) and t not in args for t in tokens):
        raise ValueError("changed filesystem name")
    for start in range(len(tokens)):
        for end in range(start + 2, len(tokens) + 1):
            name = " ".join(tokens[start:end])
            if name not in args and os.path.lexists(name):
                raise ValueError("ambiguous filename, quote the intended path")
    for index, arg in enumerate(args):
        if op == "zone_time":
            # Locations may require translation. Preserve explicit identifiers.
            if any(re.fullmatch(_FORMATS["IANA"], t) and t != arg for t in tokens):
                raise ValueError("changed explicit zone")
            continue
        if index == 0 and arg not in tokens:
            guidance = {
                "match_lines": "specify the search word and filename",
                "chmod": "specify the three-digit mode and filename",
                "chgrp": "specify the group name and filename",
                "chown": "specify the owner name and filename",
            }
            if op in guidance:
                raise MissingOperand(guidance[op])
        if len(request) == 1 and arg not in request[0]:
            raise ValueError("changed literal operand")
        if arg not in tokens and not (
            len(tokens) > 1
            and len(request) == 1
            and " " in arg
            and not any(c in request[0] for c in ("'", '"', "\\"))
            and f" {arg} " in f" {request[0]} "
        ):
            raise ValueError("ungrounded operand")
    # Never stat paths invented by a model before proving they were requested.
    if op in {"move", "copy"}:
        if os.path.normpath(args[0]) == os.path.normpath(args[1]):
            raise ValueError("identical source and destination")
        try:
            same = os.path.samefile(*args)
        except FileNotFoundError:
            same = False
        except OSError:
            raise ValueError("inaccessible operand") from None
        if same:
            raise ValueError("identical source and destination")
    return op, args


def from_command(raw, request):
    """Decode a command-trained model's single fixed spelling into an intent.

    Selected before inference. Never used as recovery from rejected JSON.
    The model's argv is discarded, including the executable and option tokens.
    """
    if (
        not isinstance(raw, str)
        or not raw.strip()
        or len(raw) > 1024
        or not raw.strip().isprintable()
    ):
        raise ValueError("invalid command response")
    parts = shlex.split(raw.strip())
    if not parts or not parts[0]:
        raise ValueError("empty response")
    if parts[0] in {
        "/bin/" + os.path.basename(parts[0]),
        "/usr/bin/" + os.path.basename(parts[0]),
    }:
        parts[0] = os.path.basename(parts[0])
    # Prefer a specific option signature over the bare executable.
    aliases = {
        ("grep",): "match_lines",
        ("grep", "-F"): "match_lines",
        ("ls", "-al"): "list_all_long",
        ("mv",): "move",
        ("cp",): "copy",
    }
    prefixes = {prefix: op for op, (prefix, _) in _OPERATIONS.items() if prefix}
    prefixes.update(aliases)
    for length in (3, 2, 1):
        op = prefixes.get(tuple(parts[:length]))
        if op and length <= len(parts):
            return parse(
                json.dumps({"v": 1, "op": op, "args": parts[length:]}), request
            )
    raise ValueError("unsupported command response")
