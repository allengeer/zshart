"""Replay a stratified subset of generated plans through real interactive Zsh."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import shlex
import tempfile
import unicodedata

import pexpect

from multistage import cases

ROOT = Path(__file__).resolve().parent
PROMPT = r"__READY_([0-9]+)__ "
QUESTION = r"(?:\[y run / e edit / n cancel\]|Destination name \[blank cancels\]|Replacement step[^\r\n]*\]) "


def run(row):
    with tempfile.TemporaryDirectory() as home:
        root = Path(home) / "work"
        root.mkdir()
        for name, text in row["initial"].items():
            (root / name).write_bytes(text.encode())
        if row["symlink"]:
            (root / "link.txt").symlink_to(row["symlink"])
        env = dict(
            HOME=home,
            ZDOTDIR=home,
            PS1="__READY_%?__ ",
            TERM="dumb",
            PATH="/usr/bin:/bin",
            LANG="en_US.UTF-8",
            ZSHART_FALLBACK="off",
            ZSHART_SUGGESTIONS="on" if row["family"] == "suggestions" else "off",
        )
        with pexpect.spawn(
            "/bin/zsh",
            ["-dfi"],
            env=env,
            cwd=str(root),
            echo=False,
            encoding="utf8",
            timeout=8,
        ) as z:
            z.delaybeforesend = 0
            z.expect(PROMPT)
            z.sendline(
                "source "
                + shlex.quote(str(ROOT / "zshart.zsh"))
                + " && unsetopt zle promptsp"
            )
            z.expect(PROMPT)
            if z.match[1] != "0":
                raise RuntimeError(z.before)
            z.sendline("zshart-plan " + shlex.quote(row["plan"]))
            log = ""
            for i, reply in enumerate(row["replies"]):
                if z.expect([QUESTION, PROMPT]) != 0:
                    raise AssertionError((row["id"], z.before))
                log += z.before
                if i == len(row["replies"]) - 1 and row["change_on_last_reply"]:
                    (root / row["change_on_last_reply"]).write_text("concurrent edit")
                z.sendline(reply)
            z.expect([PROMPT, QUESTION])
            log += z.before
            want = row["expected"]
            files, links = {}, {}
            for item in root.iterdir():
                name = unicodedata.normalize("NFC", item.name)
                if item.is_symlink():
                    links[name] = os.readlink(item)
                else:
                    files[name] = item.read_bytes().decode()
            if (
                z.match_index
                or int(z.match[1]) != want["status"]
                or log.count("Completed ") != want["completed"]
                or want["reason"] not in log
                or files != want["files"]
                or links != ({"link.txt": row["symlink"]} if row["symlink"] else {})
            ):
                raise AssertionError((row["id"], log, files))
            z.sendline("exit")
            z.expect(pexpect.EOF)
        return row["family"]


if __name__ == "__main__":
    # Fault injection stays in the in-process suite.
    rows = [
        row
        for i, row in enumerate(cases())
        if i < 500
        and row["family"] not in {"timeout", "failure", "disabled", "interrupt"}
    ]
    with ThreadPoolExecutor(max_workers=4) as workers:
        counts = Counter(workers.map(run, rows))
    print(sum(counts.values()), "live plans passed", counts)
