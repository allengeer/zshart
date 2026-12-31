"""Fixed read-only operations selected by the user's words, never by model output."""

import os
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PROCESSES = (
    "is {} running",
    "show processes named {}",
    "how much CPU is {} using",
    "show memory usage for {}",
    "show parent process of {}",
    "list open files for {}",
    "what ports does {} listen on",
)
ZONES = {
    "tokyo": "Asia/Tokyo",
    "london": "Europe/London",
    "chicago": "America/Chicago",
    "sydney": "Australia/Sydney",
    "utc": "UTC",
}
CLOCK = {
    "what time is it in {}": "%H:%M:%S %Z",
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


def operand(template, text):
    prefix, suffix = template.split("{}")
    match = re.fullmatch(re.escape(prefix) + "(.+?)" + re.escape(suffix), text, re.I)
    return match[1] if match else None


def clock(text):
    for template, fmt in CLOCK.items():
        place = operand(template, text)
        if not place:
            continue
        zone_name = ZONES.get(place.lower(), place)
        if zone_name != "UTC" and not re.fullmatch(
            r"[A-Za-z_]+(?:/[A-Za-z_+-]+){1,2}", zone_name
        ):
            continue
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


def processes(text, review):
    for template in PROCESSES:
        name = operand(template, text)
        if not name or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}", name):
            continue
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
            if (
                len(row) == 5
                and row[0].isdigit()
                and row[4].casefold() == name.casefold()
            ):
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
    return None


# A single literal child. Do not follow links, expand wildcards or accept options.
def child_name(name):
    return bool(re.fullmatch(r"[\w.][\w. -]{0,254}", name) and name not in (".", ".."))


def handle(args, review):
    text = " ".join(args)
    result = clock(text)
    if result is not None:
        return result
    result = processes(text, review)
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
