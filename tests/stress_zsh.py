"""Run 500 interactive recovery cases. No live provider or user startup files."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shlex
import socket
import tempfile
import venv
import pexpect

ROOT = Path(__file__).resolve().parents[1]
# Replies exercise policy branches, not model accuracy. Never execute corpus text.
GROUPS = {
    "files": (
        "notes.txt|report.csv|my draft.md|Résumé.txt|missing.log",
        """
show me {}|ls -l
does {} exist|stat
what kind of file is {}|file
copy {} to backup|cp
delete {}|rm
rename {} to final.txt|mv
how large is {}|wc -c
make {} read only|chmod 444
who owns {}|ls -l
display the contents of {}|cat
""",
    ),
    "directories": (
        "docs|project files|archive|.cache|src",
        """
go into {}|cd
list everything under {}|ls -a
make a folder called {}|mkdir
show hidden files in {}|ls -la
how much disk space does {} use|du -sh
remove empty directory {}|rmdir
where is {}|ls
print a tree of {}|tree
count subfolders inside {}|find
open the folder {} in Finder|open
""",
    ),
    "text": (
        "notes.txt|report.csv|my draft.md|empty.txt|Résumé.txt",
        """
read the first ten lines of {}|head
show last 20 lines of {}|tail -20
count words in {}|wc -w
number every line of {}|cat -n
sort {} alphabetically|sort
remove duplicate lines from {}|uniq
replace apple with pear in {}|sed -i
extract column two from {}|awk
convert {} to uppercase|tr
append hello to {}|echo hello >>
""",
    ),
    "search": (
        "home|gpg|ERROR|invoice|TODO",
        """
find files with word {}|grep
find files with the word {} in them in current dir|grep
search recursively for {}|grep -r
show matching lines for {}|grep -n
look for {} ignoring case|grep -i
which folders contain {}|find
count occurrences of {}|grep -c
exclude lines containing {}|grep -v
look for whole word {}|grep -w
find files named {}|find
""",
    ),
    "processes": (
        "python|Safari|node|postgres|worker",
        """
is {} running|pgrep
show processes named {}|ps
how much CPU is {} using|top
show memory usage for {}|ps
stop {}|pkill
restart {}|sudo killall
list open files for {}|lsof
what ports does {} listen on|lsof
show parent process of {}|ps -p
watch {} in real time|top
""",
    ),
    "running programs": (
        "server.py|build.sh|test suite|app.js|daily backup",
        """
run {}|python3
start {} in the background|nohup
launch {} and log errors|sh
execute {} with sudo|sudo sh
make {} executable|chmod +x
schedule {} for tomorrow|at
run {} every hour|cron
stop running {}|kill
debug {}|lldb
run {} with a timeout|timeout
""",
    ),
    "time zones": (
        "Tokyo|London|Chicago|Sydney|UTC",
        """
what time is it in {}|date
show today's date in {}|date +%F
convert noon to {} time|TZ=UTC date
what is the UTC offset for {}|date +%z
show the day of week in {}|date +%A
give me a timestamp for {}|date +%s
display a 24 hour clock for {}|date +%T
how far ahead is {}|date
show current month in {}|date +%B
what year is it in {}|date +%Y
""",
    ),
    "archives": (
        "backup.zip|photos.tar|project.tar.gz|old data.zip|logs.gz",
        """
unpack {}|tar xf
list contents of {}|unzip -l
verify integrity of {}|gzip -t
compress files into {}|zip
move {} into archive|mv
copy {} to Downloads|cp
calculate checksum of {}|shasum
get file size for {}|stat
extract one file from {}|tar
remove {} after extraction|tar xf a && rm
""",
    ),
    "permissions": (
        "docs|notes.txt|my draft.md|.cache|server.py",
        """
make {} writable by owner|chmod u+w
change group of {} to staff|chgrp staff
change owner of {} to root|sudo chown root
show permissions on {}|ls -ld
let everyone read {}|chmod a+r
remove execute permission from {}|chmod -x
lock down {}|chmod 600
show extended attributes of {}|xattr
set owner of {} to me|chown me
check if I can write to {}|test -w
""",
    ),
}
SPECIAL = """lss -l|ls -l
show files|ls
list files|ls
current time|date
what time id it|date
what time is it|date
go to RAIDS volume|cd
find RAIDS Volume and go there|cd
search for the RAIDS volume and go there|cd
go to MissingXYZ volume|cd
go to ../bad volume|cd
where is logs|ls logs
where are my files|find
what is my current directory|pwd
what is my username|whoami
what is my operating system|uname -s
what are my options|help
not quite|ls
try again|pwd
wrong command|ls
sl -la|ls -la
catt notes.txt|cat notes.txt
pwdd|pwd
grepp home notes.txt|grep home notes.txt
whomai|whoami
how long has this mac been up|uptime
show disk usage|df -h
which shell am I using|echo $SHELL
list environment variables|env
show my IP address|ifconfig
what processes use port 8080|lsof -i :8080
run tests and save output|pytest > results
show git status|git status
undo last commit|git reset
find recent downloads|find ~/Downloads
open .env|cat .env
print API_KEY=fake|echo fake
set DEMO=1|export DEMO=1
list *.txt files|ls *.txt
read file called -n|cat -- -n
display $HOME|echo $HOME
show a filename with spaces|cat 'my draft.md'
read an unfinished quote|cat 'broken
tell me the date please|date
list files then delete them|ls ; rm notes.txt
run a subshell|echo $(pwd)
show me hidden files|ls -a
list files by size|ls -S
what architecture is this|uname -m
show my groups|id"""


def cases():
    for group, (targets, rows) in GROUPS.items():
        for row in rows.strip().splitlines():
            template, cmd = row.split("|")
            for name in targets.split("|"):
                yield group, template.format(name), cmd + " " + shlex.quote(name)
    for row in SPECIAL.splitlines():
        yield "mixed", *row.split("|")


# Commands with shell syntax or real program names are passed as a single
# quoted argument to the extension's explicit entry point.
def line(q):
    words = q.split()
    if words[0] in {
        "what",
        "where",
        "go",
        "search",
        "find",
        "lss",
        "catt",
        "pwdd",
        "grepp",
        "whomai",
        "current",
        "show",
        "list",
        "not",
        "try",
        "wrong",
        "sl",
    }:
        return shlex.join(words)
    return shlex.join(["zshart-ask", q])


FAKE = """
from pathlib import Path
class InferenceClient:
    def __init__(self,*args,**kwargs): pass
    async def models(self):
        return [dict(name='v3',runtime='mlx',path=str(Path.cwd()))]
    async def submit(self,model,context):
        Path('submitted').touch()
        return self
    async def result(self):
        return dict(output=Path('reply').read_text())
"""
BAD = re.compile(
    r"traceback|segmentation fault|bus error|abort trap|fatal python|killed:|zshart unavailable|zshart: provider unavailable|command not found|bad substitution|parse error|zshart: check ownership|zshart\.zsh:\d+",
    re.I,
)
PROMPT = r"__READY_([0-9]+)__ "


def batch(rows):
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as sock:
        home = Path(tmp)
        addr = home / "test.sock"
        sock.bind(str(addr))
        addr.chmod(0o600)
        venv.EnvBuilder(symlinks=True).create(home / "venv")
        site = next(home.glob("venv/lib/python*/site-packages"))
        (site / "gpu_pipeline.py").write_text(FAKE)
        for name in ["docs", "src", "archive", "project files", ".cache"]:
            (home / name).mkdir()
        for name in [
            "notes.txt",
            "my draft.md",
            "Résumé.txt",
            "report.csv",
            "empty.txt",
        ]:
            (home / name).write_text("home apple\n" if name != "empty.txt" else "")
        env = dict(
            HOME=tmp,
            PATH="/usr/bin:/bin",
            TERM="dumb",
            LANG="en_US.UTF-8",
            PS1="__READY_%?__ ",
            GPU_PYTHON=str(home / "venv/bin/python"),
            ZSHART_SOCKET=str(addr),
            ZSHART_PROVIDER="gpupipeline",
            ZSHART_FALLBACK="off",
            ZSHART_MODEL="v3",
        )
        z = pexpect.spawn(
            "/bin/zsh",
            ["-if"],
            cwd=tmp,
            env=env,
            encoding="utf8",
            timeout=10,
            echo=False,
        )
        z.delaybeforesend = 0
        results = []
        try:
            z.expect(PROMPT)
            # Remove external PATH resolution after startup. Fixed native
            # utilities invoked by the policy use absolute paths.
            z.sendline(
                "source "
                + shlex.quote(str(ROOT / "zshart.zsh"))
                + " && unsetopt zle promptsp && PATH=/nonexistent && rehash"
            )
            z.expect(PROMPT)
            if z.match[1] != "0":
                raise RuntimeError(z.before)
            for group, q, reply in rows:
                (home / "reply").write_text(reply)
                marker = home / "submitted"
                marker.unlink(missing_ok=True)
                typed = line(q)
                z.sendline(typed)
                i = z.expect(
                    [PROMPT, r"\[(?:[^\r\n]*n cancel[^\r\n]*|first/all|yes/no|y/N)\] "]
                )
                out = z.before
                if i:
                    out += z.after
                    z.sendline("n")
                    z.expect(PROMPT)
                    out += z.before
                status = int(z.match[1])
                # Check a second command in the same shell, including after declines.
                z.sendline("[[ $PWD -ef $HOME ]] && print -r -- __ALI''VE__")
                z.expect_exact("__ALIVE__")
                z.expect(PROMPT)
                error = bool(
                    BAD.search(out)
                    or status not in (0, 127)
                    or not out.strip()
                    or z.match[1] != "0"
                    or (status == 127 and not i and "zshart" not in out)
                )
                results.append(
                    dict(
                        group=group,
                        request=q,
                        typed=typed,
                        reply=reply,
                        provider=marker.exists(),
                        status=status,
                        cancelled=bool(i),
                        error=error,
                        output=out.strip().replace(tmp, "<HOME>"),
                    )
                )
        except Exception as exc:
            raise RuntimeError(
                f"Failed after {len(results)} cases near {rows[len(results)][1]!r}"
            ) from exc
        finally:
            z.close(force=True)
        return results


if __name__ == "__main__":
    rows = list(cases())
    if len(rows) != 500 or len({r[1] for r in rows}) != 500:
        raise ValueError("Expected 500 distinct requests")
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = sum(
            pool.map(batch, [rows[i : i + 50] for i in range(0, 500, 50)]), []
        )
    dest = ROOT / "artifacts" / "stress-500.jsonl"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results))
    failures = [r for r in results if r["error"]]
    print(
        len(results),
        "cases,",
        sum(r["provider"] for r in results),
        "simulated inferences,",
        sum(r["cancelled"] for r in results),
        "cancelled,",
        len(failures),
        "failures",
        dest,
    )
    for r in failures[:5]:
        print(r)
    raise SystemExit(bool(failures))
