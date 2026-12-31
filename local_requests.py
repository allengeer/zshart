"""Fixed local operations shared by intent dispatch and offline request handling."""

import os
import pwd
import re
import stat
import time
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PROCESS_DETAILS = ("list open files for {}", "what ports does {} listen on")
PROCESSES = (
    "is {} running",
    "show processes named {}",
    "how much CPU is {} using",
    "show memory usage for {}",
    "show parent process of {}",
    *PROCESS_DETAILS,
)
ZONES = {
    "china": "Asia/Shanghai",
    "beijing": "Asia/Shanghai",
    "shanghai": "Asia/Shanghai",
    "tokyo": "Asia/Tokyo",
    "london": "Europe/London",
    "chicago": "America/Chicago",
    "sydney": "Australia/Sydney",
    "utc": "UTC",
}
CALENDAR = {
    "show today's date in {}": "%Y-%m-%d",
    "convert noon to {} time": None,
    "what is the UTC offset for {}": "%z",
    "show the day of week in {}": "%A",
    "give me a timestamp for {}": "%Y-%m-%dT%H:%M:%S%z",
    "display a 24 hour clock for {}": "%H:%M:%S",
    "how far ahead is {}": "offset",
    "show current month in {}": "%B",
    "what year is it in {}": "%Y",
}


CLOCK = {
    "time in {}": "%H:%M:%S %Z (%z)",
    "what time is it in {}": "%H:%M:%S %Z",
    **CALENDAR,
}


def operand(template, text):
    prefix, suffix = template.split("{}")
    match = re.fullmatch(re.escape(prefix) + "(.+?)" + re.escape(suffix), text, re.I)
    return match[1] if match else None


def clock(text, templates=CLOCK):
    for template in templates:
        fmt = CLOCK[template]
        place = operand(template, text)
        if not place:
            continue
        zone_name = ZONES.get(place.lower(), place)
        if zone_name != "UTC" and not re.fullmatch(
            r"[A-Za-z_]+(?:/[A-Za-z_+-]+){1,2}", zone_name
        ):
            print(
                "zshart: unknown time zone. Try a region/city such as Asia/Shanghai.",
                file=sys.stderr,
            )
            return 127
        try:
            zone = ZoneInfo(zone_name)
        except ZoneInfoNotFoundError:
            print("zshart: unknown time zone", file=sys.stderr)
            return 127
        now = datetime.now()
        there = now.astimezone(zone)
        if fmt is None:
            print(
                "Local noon today:",
                now.replace(hour=12, minute=0, second=0, microsecond=0)
                .astimezone(zone)
                .isoformat(),
            )
        elif fmt == "offset":
            hours = (
                there.utcoffset() - now.astimezone().utcoffset()
            ).total_seconds() / 3600
            print(f"{place}: {hours:+g} hours relative to local time")
        else:
            print(there.strftime(fmt))
        return 0
    return None


def processes(text, review, templates=PROCESSES):
    for template in templates:
        name = operand(template, text)
        if not name or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}", name):
            continue
        return process_info(name, review, template)
    return None


def process_info(name, review, template=""):
    # Never collect arguments or environment variables.
    result = subprocess.run(
        ["/bin/ps", "-A", "-o", "pid=,ppid=,%cpu=,rss=,ucomm="],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=5,
        check=True,
    )
    rows = []
    for line in result.stdout.splitlines():
        row = line.strip().split(None, 4)
        if len(row) == 5 and row[0].isdigit() and row[4].casefold() == name.casefold():
            rows.append(row)
    if not rows:
        print("No running process with exact name", name)
        return 0
    if template.startswith(("list open", "what ports")):
        argv = ["/usr/sbin/lsof", "-nP", "-p", ",".join(row[0] for row in rows)]
        if template.startswith("what ports"):
            argv.extend(["-a", "-iTCP", "-sTCP:LISTEN"])
        return review(argv)
    print("PID PPID CPU% RSS(KiB) NAME")
    for row in rows:
        print(*row)
    return 0


# A single literal child. Do not follow links, expand wildcards or accept options.
def child_name(name):
    return bool(re.fullmatch(r"[\w.][\w. -]{0,254}", name) and name not in (".", ".."))


LOGIN = re.compile(r"(?:who|whoss) logged in last[?]?", re.I)
EDITOR = re.compile(
    r"(?:who|(?:what+|which|the) user) (?:last (?:edited|modified|changed)|(?:edited|modified|changed) last) (.+)",
    re.I,
)


def login_summary(output):
    for line in output.splitlines():
        match = re.match(
            r"^(\S+)\s+(console|tty[\w.-]*|pts/\d+)\s+.*?\b((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) +[A-Z][a-z]{2} +\d{1,2} +\d{4} +\d{2}:\d{2})\b",
            line,
        )
        if match and match[1].isprintable():
            return f"Latest recorded session: {match[1]} on {match[2]}, {match[3]} (local time)"
    return None


def account_question(text, history):
    first = text.split(" ", 1)[0]
    if (
        first.lower() in {"whatt", "whoss", "whendid"}
        and os.path.lexists(first)
        and (
            LOGIN.fullmatch(text)
            or EDITOR.fullmatch(text)
            or text.lower().startswith("whendid they log in")
        )
    ):
        print("zshart: protected filesystem name", file=sys.stderr)
        return 127
    follow = re.fullmatch(r"when *did they log in[?]?", text, re.I)
    if follow and not (history and LOGIN.fullmatch(history[-1].strip())):
        print("zshart: which login? Ask 'who logged in last'.", file=sys.stderr)
        return 127
    if follow or LOGIN.fullmatch(text):
        result = subprocess.run(
            ["/usr/bin/last", "-y", "-20"],
            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
            check=True,
        )
        answer = login_summary(result.stdout)
        print(
            answer
            or "zshart: no recognizable console or terminal session in recent records"
        )
        return 0 if answer else 127
    match = EDITOR.fullmatch(text)
    if not match:
        return None
    name = match[1]
    target = Path.home() / ".zshrc" if name == "~/.zshrc" else Path(name)
    try:
        try:
            info = target.lstat()
        except FileNotFoundError:
            if name != ".zshrc":
                raise
            target = Path(os.environ.get("ZDOTDIR") or Path.home()) / name
            info = target.lstat()
    except OSError:
        print("zshart: cannot inspect", ascii(str(target.absolute())), file=sys.stderr)
        return 127
    if not stat.S_ISREG(info.st_mode):
        print(
            "zshart: specify a regular file, not a link or directory", file=sys.stderr
        )
        return 127
    try:
        owner = pwd.getpwuid(info.st_uid).pw_name
    except KeyError:
        owner = str(info.st_uid)
    print("File:", ascii(str(target.absolute())))
    print("Last editor unknown. File ownership does not identify the editor.")
    print("Owner:", owner)
    print(
        "Modified:",
        datetime.fromtimestamp(info.st_mtime)
        .astimezone()
        .isoformat(timespec="seconds"),
    )
    return 0


def handle(args, review, history=(), before_read=None, *, structured=False):
    text = " ".join(args)
    # The strict protocol handles time and process inspection. More specialized
    # local tools (port details, calendar conversions) still have no intent.
    clock_templates = CALENDAR if structured else CLOCK
    process_templates = PROCESS_DETAILS if structured else PROCESSES
    if (
        before_read
        and (
            EDITOR.fullmatch(text)
            or LOGIN.fullmatch(text)
            or re.fullmatch(r"when *did they log in[?]?", text, re.I)
            or any(operand(t, text) for t in clock_templates)
            or any(operand(t, text) for t in process_templates)
            or operand("check if I can write to {}", text)
            or operand("count subfolders inside {}", text)
        )
        and not before_read(text)
    ):
        return 127
    result = account_question(text, history)
    if result is not None:
        return result
    result = clock(text, clock_templates)
    if result is not None:
        return result
    result = processes(text, review, process_templates)
    if result is not None:
        return result
    port = re.fullmatch(r"what processes use port ([0-9]{1,5})", text, re.I)
    if port and 0 < int(port[1]) <= 65535:
        return review(["/usr/sbin/lsof", "-nP", "-i:" + port[1]])
    if text.casefold() == "where are my files":
        return review(["/bin/ls", "-la"])
    glob = re.fullmatch(r"list [*]\.([A-Za-z0-9]{1,12}) files", text, re.I)
    if glob:
        return review(
            [
                "/usr/bin/find",
                ".",
                "-maxdepth",
                "1",
                "-type",
                "f",
                "-name",
                "*." + glob[1],
            ]
        )
    if text.casefold() == "how long has this mac been up":
        return review(["/usr/bin/uptime"])
    for template, command in (
        ("find files named {}", ["/usr/bin/find", ".", "-type", "f", "-name"]),
        ("which folders contain {}", ["/usr/bin/find", ".", "-type", "d", "-iname"]),
    ):
        word = operand(template, text)
        if word and child_name(word):
            return review([*command, "*" + word + "*" if "-iname" in command else word])
    for template in (
        "print a tree of {}",
        "count subfolders inside {}",
        "open the folder {} in Finder",
        "show extended attributes of {}",
        "check if I can write to {}",
        "list contents of {}",
        "verify integrity of {}",
        "calculate checksum of {}",
        "extract column two from {}",
        "convert {} to uppercase",
    ):
        name = operand(template, text)
        if not name:
            continue
        if not child_name(name):
            print("zshart: specify one literal name in this directory", file=sys.stderr)
            return 127
        path = Path(name)
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            print("zshart: no local file or directory named", name, file=sys.stderr)
            return 127
        target = "./" + name
        if template.startswith("show extended"):
            return review(["/usr/bin/xattr", target])
        if template.startswith("check if"):
            print(
                name, "is writable" if os.access(path, os.W_OK) else "is not writable"
            )
            return 0
        if template.startswith(("print", "count", "open")):
            if not path.is_dir():
                print("zshart: expected a directory", file=sys.stderr)
                return 127
            if template.startswith("open"):
                return review(
                    [
                        "/usr/bin/open",
                        "-a",
                        "/System/Library/CoreServices/Finder.app",
                        target,
                    ]
                )
            if template.startswith("count"):
                with os.scandir(path) as entries:
                    print(sum(item.is_dir(follow_symlinks=False) for item in entries))
                return 0
            return review(["/usr/bin/find", target, "-print"])
        if not path.is_file():
            print("zshart: expected a regular file", file=sys.stderr)
            return 127
        if template.startswith("calculate"):
            return review(["/usr/bin/shasum", "-a", "256", target])
        if template.startswith(("extract column", "convert")):
            if template.startswith("convert"):
                return review(["/usr/bin/awk", "{print toupper($0)}", target])
            return review(["/usr/bin/awk", "{print $2}", target])
        if template.startswith("list"):
            if name.lower().endswith(".gz") and not name.lower().endswith(".tar.gz"):
                return review(["/usr/bin/gzip", "-l", target])
            return review(["/usr/bin/tar", "-tf", target])
        if name.lower().endswith(".zip"):
            return review(["/usr/bin/unzip", "-t", target])
        if name.lower().endswith((".gz", ".tgz")):
            return review(["/usr/bin/gzip", "-t", target])
        print("zshart: integrity check requires a ZIP or gzip file", file=sys.stderr)
        return 127
    return None


def snapshot(fd):
    """Poll direct regular files through the approved directory descriptor."""
    entries = {}
    with os.scandir(fd) as listing:
        for item in listing:
            try:
                info = item.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                entries[item.name] = (info.st_ino, info.st_mtime_ns, info.st_size)
    return entries


def watch(text, confirm):
    match = re.fullmatch(
        r"(?:live view of files being (?:edited|changed) in|watch (?:file )?changes in|watch files in) (.+)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    folder = Path(match[1]).absolute()
    if folder.is_symlink() or not folder.is_dir():
        print("zshart: specify an existing directory, not a symlink", file=sys.stderr)
        return 127
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not confirm(["zshart-ask", "watch changes in " + str(folder)]):
            return 127
        previous = snapshot(fd)
        print(
            "Watching",
            ascii(str(folder)),
            "once per second. Ctrl-C to stop.",
            flush=True,
        )
        while True:
            time.sleep(1)
            current = snapshot(fd)
            for name in sorted(previous.keys() | current.keys()):
                if previous.get(name) == current.get(name):
                    continue
                action = (
                    "created"
                    if name not in previous
                    else "removed"
                    if name not in current
                    else "modified"
                )
                print(time.strftime("%H:%M:%S"), action, ascii(name), flush=True)
            previous = current
    except KeyboardInterrupt:
        return 130
    finally:
        os.close(fd)
