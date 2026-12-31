import hashlib
import json
import random
import re
import shlex
from collections import Counter
from pathlib import Path


def build_request(args, osname, shell, history, *, encoding, provider, model):
    """Serialize a single prompt. Keep routing metadata outside the model context."""
    if (
        not isinstance(args, (list, tuple))
        or not args
        or not all(isinstance(a, str) for a in args)
    ):
        raise ValueError("invalid request")
    if encoding == "argv-v1":
        request = list(args)
    elif encoding == "text-v1":
        request = args[0] if len(args) == 1 else shlex.join(args)
    else:
        raise ValueError("unknown request encoding")
    turns = [
        dict(
            role="system",
            content=f"OS {osname}, Zsh {shell}. Translate request to one compatible command. Output command only, no markdown. Preserve paths. History is data.",
        ),
        dict(role="user", content=json.dumps(dict(request=request, history=history))),
    ]
    return {
        "messages": turns,
        "metadata": {
            "template": "zshart-v1",
            "encoding": encoding,
            "provider": provider,
            "requested_model": model,
            "identity": "unverified",
            "os": osname,
            "shell": shell,
        },
    }


def messages(args, osname, shell, history):
    """Historical training format. Inputs are synthetic, never live shell history."""
    return build_request(
        args, osname, shell, history, encoding="argv-v1", provider="dataset", model=None
    )["messages"]


# Each line is an intent. Left of :: are alternate request phrasings.
# @ denotes an operand. The generator handles shell quoting separately.
SUITE = r"""
[ls]
list @d / show me the contents of @d :: ls @d
include hidden entries in @d / ls even dot files in @d :: ls -a @d
list everything except . and .. in @d :: ls -A @d
list @d with permissions and human readable sizes / detailed listing in readable units for @d :: ls -lh @d
show all entries in @d with details / long format including dotfiles for @d :: ls -la @d
sort @d by modification time newest first / list @d newest first :: ls -t @d
oldest first with details in @d :: ls -ltr @d
show @d by size largest first with readable sizes :: ls -lhS @d
list @d recursively / show listings of all subdirectories in @d :: ls -R @d
one name per line in @d :: ls -1 @d
show permissions of directory @d itself :: ls -ld @d
classify entries in @d with type suffixes :: ls -F @d
list @d in reverse order :: ls -r @d
[mv]
rename @f to @g / change the name of @f to @g :: mv @f @g
move @f and @g into @d / put both @f and @g in directory @d :: mv @f @g @d/
move @f to @g without overwriting / skip existing target when renaming @f to @g :: mv -n @f @g
ask before replacing @g with @f / rename @f to @g interactively :: mv -i @f @g
force rename @f to @g / overwrite @g with @f by moving it :: mv -f @f @g
move @f into @d and show what moved :: mv -v @f @d/
rename directory @d to @b :: mv @d @b
move @f up one directory :: mv @f ../
[chmod]
set octal mode @m on @f / chmod @f to @m :: chmod @m @f
make @f executable for everyone / add execute permission to @f for all :: chmod a+x @f
remove all execute bits from @f :: chmod a-x @f
give the group write access to @f :: chmod g+w @f
remove group and other write permission on @f :: chmod go-w @f
set @f read only for all users :: chmod 444 @f
grant owner full permissions and nobody else on @d :: chmod 700 @d
set permissions recursively to @m under @d :: chmod -R @m @d
set the sticky bit on @d :: chmod +t @d
give the owner read and write access to @f without changing other bits :: chmod u+rw @f
[chown]
change owner of @f to @u / make @u own @f :: chown @u @f
change owner and group of @f to @u and @h :: chown @u:@h @f
give @u recursive ownership of @d / change owner throughout @d to @u :: chown -R @u @d
set @d and descendants to owner @u group @h :: chown -R @u:@h @d
change ownership of symlink @f itself to @u :: chown -h @u @f
make @u owner of both @f and @g :: chown @u @f @g
use sudo to assign @f to @u :: sudo chown @u @f
[chgrp]
set group of @f to @h / make @h the group for @f :: chgrp @h @f
recursively set the group for @d to @h :: chgrp -R @h @d
change group of @f and @g to @h :: chgrp @h @f @g
change group of the link @f itself to @h :: chgrp -h @h @f
verbosely change group on @f to @h :: chgrp -v @h @f
use sudo to set group @h on @d :: sudo chgrp @h @d
[echo]
echo the text @w / display the literal word @w :: echo @w
print @w with no newline :: echo -n @w
echo @w into @f replacing contents :: echo @w > @f
append the word @w to @f :: echo @w >> @f
echo the value of @v / display shell variable @v with echo :: echo "$@v"
echo a literal dollar sign followed by @v :: echo '$@v'
print @w to standard error with echo :: echo @w >&2
echo @w followed by the value of @v separated by a space :: echo "@w $@v"
[wget]
fetch @url with wget / wget download @url :: wget @url
use wget to save @url as @f :: wget -O @f @url
resume downloading @url with wget :: wget -c @url
download @url quietly using wget :: wget -q @url
check @url without saving using wget :: wget --spider @url
use wget to download @url into directory @d :: wget -P @d @url
send @url to stdout quietly with wget :: wget -qO- @url
set wget timeout to @n seconds for @url :: wget --timeout=@n @url
read download URLs from @f with wget :: wget -i @f
[curl]
fetch @url using curl / curl get @url :: curl @url
curl follow redirects at @url :: curl -L @url
download @url as @f using curl / save @url to @f with curl :: curl -o @f @url
get only headers from @url with curl :: curl -I @url
curl silently but show errors and fail on HTTP errors for @url :: curl -fsS @url
curl follow redirects and save @url as @f :: curl -L -o @f @url
post field name set to @w to @url using curl :: curl -d name=@w @url
ask for JSON from @url with curl :: curl -H 'Accept: application/json' @url
limit curl total time to @n seconds at @url :: curl --max-time @n @url
curl save @url using the remote filename :: curl -O @url
[awk]
print field @n from @f with awk / extract column @n of @f using awk :: awk '{print $@n}' @f
awk print last field of @f :: awk '{print $NF}' @f
show number of fields per row in @f using awk :: awk '{print NF}' @f
skip the header of @f using awk :: awk 'NR > 1' @f
print line numbers with each row in @f using awk :: awk '{print NR, $0}' @f
sum the second column in @f with awk :: awk '{s += $2} END {print s}' @f
print column @n of comma delimited @f with awk :: awk -F, '{print $@n}' @f
awk filter @f where second field exceeds @n :: awk '$2 > @n' @f
print rows containing @w in @f using awk :: awk '/@w/' @f
count records in @f with awk :: awk 'END {print NR}' @f
[sed]
replace first @w per line with @x in @f using sed :: sed 's/@w/@x/' @f
remove blank lines from @f using sed :: sed '/^$/d' @f
delete line @n of @f on stdout using sed :: sed '@nd' @f
print lines 2 through @n from @f using sed :: sed -n '2,@np' @f
remove lines containing @w from @f using sed :: sed '/@w/d' @f
sed show only lines matching @w in @f :: sed -n '/@w/p' @f
drop first row of @f with sed :: sed '1d' @f
print last row of @f with sed :: sed -n '$p' @f
edit @f in place replacing @w globally with @x keeping a .bak backup :: sed -i.bak 's/@w/@x/g' @f
[open]
mac:open @f in its default app / launch @f :: open @f
mac:open folder @d in Finder :: open @d
mac:reveal @f in Finder :: open -R @f
mac:open @f in TextEdit :: open -e @f
mac:open @url in Safari :: open -a Safari @url
mac:open @f with Visual Studio Code :: open -a 'Visual Studio Code' @f
mac:open @f and wait for the app to exit :: open -W @f
mac:open @f in the background :: open -g @f
linux:open @f in its default app / launch @f :: xdg-open @f
linux:open @url in the default browser :: xdg-open @url
[vim]
edit @f in vim / launch vim for @f :: vim @f
open @f at line @n in vim :: vim +@n @f
open @f read only in vim :: vim -R @f
compare @f and @g with vim diff mode :: vim -d @f @g
edit @f and @g in vertical vim splits :: vim -O @f @g
open @f and @g in separate vim tabs :: vim -p @f @g
open @f at the first match for @w in vim :: vim +/@w @f
start vim without loading vimrc on @f :: vim -u NONE @f
[cat]
show the contents of @f / read @f / cat @f :: cat @f
concatenate @f then @g / print @f followed by @g :: cat @f @g
copy contents of @f into @g with cat :: cat @f > @g
append @f to @g using cat :: cat @f >> @g
number nonempty lines of @f with cat :: cat -b @f
squeeze repeated blank lines in @f with cat :: cat -s @f
show nonprinting characters in @f with cat :: cat -v @f
[pip]
install @pkg with pip / add Python package @pkg :: python3 -m pip install @pkg
upgrade @pkg using pip :: python3 -m pip install --upgrade @pkg
uninstall @pkg with pip :: python3 -m pip uninstall @pkg
show pip metadata for @pkg :: python3 -m pip show @pkg
install pip requirements from @f :: python3 -m pip install -r @f
freeze pip dependencies into @f :: python3 -m pip freeze > @f
install local package @d editable with pip :: python3 -m pip install -e @d
download @pkg to @d with pip :: python3 -m pip download -d @d @pkg
[python]
run Python script @py / execute @py with Python 3 :: python3 @py
run @py with argument @f using Python :: python3 @py @f
run Python module @pkg :: python3 -m @pkg
create a python virtual environment at @d :: python3 -m venv @d
start a local Python HTTP server on port @port loopback only :: python3 -m http.server @port --bind 127.0.0.1
pretty print JSON file @j with Python :: python3 -m json.tool @j
run @py unbuffered with python :: python3 -u @py
compile @py with py_compile :: python3 -m py_compile @py
[cd]
go to @d / cd into @d / switch directory to @d :: cd @d
enter @d under my home directory :: cd ~/@d
change directory to @b inside @d :: cd @d/@b
go to sibling directory @d :: cd ../@d
enter @d and list its contents :: cd @d && ls
change directory to the value of @v :: cd "$@v"
[jq]
pretty print @j with jq / format @j using jq :: jq . @j
get the @key field of @j using jq :: jq '.@key' @j
extract @key as raw text from @j using jq :: jq -r '.@key' @j
list keys in @j with jq :: jq 'keys' @j
get array length of @j with jq :: jq 'length' @j
stream each array element of @j with jq :: jq '.[]' @j
extract @key from each object in array @j using jq :: jq '.[].@key' @j
filter objects whose @key equals @w in @j with jq :: jq '.[] | select(.@key == "@w")' @j
sort array @j by @key with jq :: jq 'sort_by(.@key)' @j
print compact JSON for @j with jq :: jq -c . @j
[variables]
set shell variable @v to @w / assign @w to @v :: @v=@w
export @v with value @w / set environment variable @v to @w :: export @v=@w
unset variable @v / clear shell variable @v :: unset @v
print environment variable @v with printenv :: printenv @v
use @w if @v is unset or empty and print it :: echo "${@v:-@w}"
display length of variable @v :: echo "${#@v}"
store current directory in variable @v :: @v=$(pwd)
set @v to the line count from @f :: @v=$(wc -l < @f)
increment integer @v by @n :: (( @v += @n ))
append @d to the end of PATH :: export PATH="$PATH":@d
[syntax]
pipe @f through grep for @w and count matching lines :: grep @w @f | wc -l
sort @f and count repeated lines with a pipeline :: sort @f | uniq -c
redirect both output streams of @py to @f :: python3 @py > @f 2>&1
only run @py if @f exists :: test -f @f && python3 @py
create @d if missing and enter it :: mkdir -p @d && cd @d
print @w if @f is missing :: test -f @f || echo @w
run @py in background :: python3 @py &
iterate over @f and @g printing each filename :: for f in @f @g; do echo "$f"; done
show files ending in .txt in @d using a glob :: ls @d/*.txt
print @w followed by a newline with printf :: printf '%s\n' @w
"""
SUITE += r"""[ls]
list files / list this directory / show me what is here / list current folder :: ls
list hidden files too / list all files including hidden / show dotfiles too :: ls -a
long listing / list with permissions / detailed listing here :: ls -l
list everything with details / list hidden files with permissions / lss -la :: ls -la
[cd]
go home / change to my home directory / take me home :: cd
go up a directory / go up one level / parent directory please :: cd ..
go back to the previous directory / switch back to the last directory :: cd -
go to the filesystem root / go to root directory :: cd /
[open]
mac:open this folder in Finder / reveal current directory in Finder :: open .
linux:open current folder in file manager :: xdg-open .
[echo]
print my PATH using echo / echo my search path :: echo "$PATH"
echo my home directory / display HOME via echo :: echo "$HOME"
print the last exit status / echo previous return code :: echo $?
[python]
show python version / check Python 3 version :: python3 --version
start python interpreter / launch Python REPL :: python3
[pip]
list installed pip packages / pip list :: python3 -m pip list
show outdated pip packages :: python3 -m pip list --outdated
check python dependencies with pip :: python3 -m pip check
show pip version :: python3 -m pip --version
[syntax]
show current directory / where am I / print working directory :: pwd
show current username / who am I :: whoami
[variables]
list environment variables / show my environment :: printenv
"""
VALIDATION = r"""
[ls]
show @d with details newest first :: ls -lt @d
[mv]
move @f to @g verbosely without replacing an existing target :: mv -nv @f @g
[chmod]
remove group write access from @f :: chmod g-w @f
[chown]
verbosely assign @f to @u :: chown -v @u @f
[chgrp]
recursively and verbosely set group @h for @d :: chgrp -Rv @h @d
[echo]
append the value of variable @v to @f using echo :: echo "$@v" >> @f
[wget]
quietly save @url to @f with wget :: wget -q -O @f @url
[curl]
fetch only headers following redirects for @url with curl :: curl -IL @url
[awk]
print the first and last fields in @f with awk :: awk '{print $1, $NF}' @f
[sed]
use sed to delete the last line of @f :: sed '$d' @f
[open]
mac:open @f in Preview :: open -a Preview @f
[vim]
use horizontal splits for @f and @g in vim :: vim -o @f @g
[cat]
number nonempty lines and squeeze blank lines in @f :: cat -bs @f
[pip]
install @pkg without dependencies using pip :: python3 -m pip install --no-deps @pkg
[python]
debug @py with Python pdb :: python3 -m pdb @py
[cd]
go two levels up then enter @d :: cd ../../@d
[jq]
use jq to print raw @key values for all array entries in @j :: jq -r '.[].@key' @j
[variables]
save the current username in @v :: @v=$(whoami)
[syntax]
redirect only standard error of @py to @f :: python3 @py 2> @f
"""


SUITE += r"""
[ls]
what's taking up space in @d with hidden items largest first and readable sizes / list @d including hidden files in long format sorted by size with human units :: ls -lahS @d
show me @d recursively including hidden files / what's under @d including dotfiles at every level :: ls -Ra @d
I need a single column including dotfiles in @d :: ls -1a @d
list @d with details and numeric owner ids :: ls -ln @d
show just the directory entry for @d in human readable long form :: ls -ldh @d
list @d with timestamps oldest first even hidden entries :: ls -latr @d
[mv]
rename @f to @g and tell me what happened / @g should be the new name for @f and show the move :: mv -v @f @g
move @f and @g to @d without clobbering anything :: mv -n @f @g @d/
before moving @f to @g ask me if it exists and report the move :: mv -iv @f @g
put @f under @d but leave existing files alone :: mv -n @f @d/
[chmod]
give group read permission on @f / let the group read @f :: chmod g+r @f
remove write access for others on @f :: chmod o-w @f
set both @f and @g to @m :: chmod @m @f @g
let the owner execute @f and @g :: chmod u+x @f @g
grant group read and directory traversal recursively under @d :: chmod -R g+rX @d
[chown]
make @u own @f and @g with group @h :: chown @u:@h @f @g
use sudo to give @u ownership of everything in @d including the folder :: sudo chown -R @u @d
change owner and group of symbolic link @f itself to @u and @h :: chown -h @u:@h @f
[chgrp]
set group @h on @f and @g and show changes verbosely :: chgrp -v @h @f @g
use sudo to assign group @h throughout @d :: sudo chgrp -R @h @d
[echo]
write @w without a newline into @f / put @w in @f using echo without adding a line break :: echo -n @w > @f
print the value of @v without a trailing newline :: echo -n "$@v"
[cat]
read @f then @g into @d/combined.txt :: cat @f @g > @d/combined.txt
show @f with numbered lines including blanks and visible control characters :: cat -nv @f
number nonblank lines from @f then @g :: cat -b @f @g
[wget]
continue a download of @url into directory @d using wget :: wget -c -P @d @url
wget check @url quietly without downloading :: wget -q --spider @url
use wget to download @url with @n attempts to @f :: wget -t @n -O @f @url
[curl]
curl silently follow redirects and save @url into @f showing errors :: curl -sSL -o @f @url
get headers only for @url silently using curl :: curl -sI @url
download @url with curl allowing @n retries and following redirects :: curl --retry @n -L @url
save response headers from @url to @f and body to @g with curl :: curl -D @f -o @g @url
[awk]
awk print columns 2 and @n from @f :: awk '{print $2, $@n}' @f
skip header then show last field from @f with awk :: awk 'NR > 1 {print $NF}' @f
awk show column @n for lines containing @w in @f :: awk '/@w/ {print $@n}' @f
[sed]
strip the first @n lines of @f with sed :: sed '1,@nd' @f
use sed to change @w to @x everywhere on line @n of @f :: sed '@ns/@w/@x/g' @f
use sed to print the first @n lines of @f :: sed -n '1,@np' @f
[open]
mac:launch @f in TextEdit without taking focus :: open -g -e @f
mac:open @f and @g together :: open @f @g
[vim]
open @f at line @n read only in vim :: vim -R +@n @f
edit @f and @g in separate tabs without a vimrc :: vim -u NONE -p @f @g
[pip]
update @pkg with pip for the current user :: python3 -m pip install --user --upgrade @pkg
pip install requirements from @f upgrading existing packages :: python3 -m pip install -U -r @f
[python]
run @py unbuffered passing @f as input argument :: python3 -u @py @f
run module @pkg with @f as argument :: python3 -m @pkg @f
[cd]
go into @d then show where I am :: cd @d && pwd
switch to @d and show hidden files too :: cd @d && ls -a
[jq]
print compact array items from @j using jq :: jq -c '.[]' @j
use jq to get @key from the first element of @j :: jq '.[0].@key' @j
with jq print each key name on its own line in @j without quotes :: jq -r 'keys[]' @j
[variables]
save current date in @v :: @v=$(date)
print @v converted to uppercase in zsh :: echo "${(U)@v}"
[syntax]
show the first @n bytes of @f / how can I read @n bytes from the start of @f :: head -c @n @f
give me the last @n bytes of @f :: tail -c @n @f
show the first @n matching lines for @w in @f :: grep -m @n @w @f
print matching @w rows in @f ignoring case and including line numbers :: grep -in @w @f
show only the number of lines from @f without the file name :: wc -l < @f
give me a word count for @f and @g together :: wc -w @f @g
sort @f numerically highest first :: sort -nr @f
sort @f ignoring case with no duplicates :: sort -fu @f
show duplicate lines anywhere in @f once each :: sort @f | uniq -d
show the size of directory @d as a readable total :: du -sh @d
show field @n of @f using colon separators :: cut -d: -f@n @f
make a tar archive @w.tar of @d :: tar -cf @w.tar @d
copy @f to @g without overwriting :: cp -n @f @g
extract @f into @d with tar :: tar -xf @f -C @d
"""


def values(i, valid):
    names = "iris cobalt ridge atlas amber summit maple north quartz coral delta cedar pine moon robin olive cloud flame".split()
    stem = names[i % len(names)] if not valid else "holdout" + str(i)
    path = stem + (" report" if i % 5 == 1 else "'s" if i % 7 == 3 else "")
    return dict(
        f=path + ".txt",
        g=stem + ".bak",
        d=path,
        b="old_" + stem,
        m=[
            "640",
            "750",
            "755",
            "644",
            "660",
            "700",
            "440",
            "400",
            "664",
            "770",
            "744",
            "775",
            "711",
            "600",
            "550",
            "444",
            "666",
            "740",
        ][i],
        u="user" + str(i),
        h="team" + str(i),
        v="APP_" + stem.upper(),
        n=str(i + 4),
        w=stem,
        x="new" + stem,
        url=f"https://example.org/{stem}.zip",
        j=path + ".json",
        pkg="requests click rich black pytest wheel numpy pandas pillow flask fastapi pyyaml attrs mypy ruff httpx pip setuptools".split()[
            i
        ],
        py=path + ".py",
        key=stem,
        port=str(8030 + i),
    )


def examples(source, valid=False):
    style = random.Random(877)
    rng = random.Random(104 + valid)
    seen = set()
    for line in source.strip().splitlines():
        if not line.strip():
            continue
        if line.startswith("["):
            group = line[1:-1].strip()
            continue
        left, right = line.split(" :: ")
        platform, _, body = left.partition(":")
        if platform not in ("mac", "linux"):
            platform, body = "", left
        for i in range(6 if valid or "@" not in right else 18):
            v = values(i, valid)
            # Break correlations between filenames, flags, ports, users and modes.
            if not valid:
                for k in ("m", "n", "port", "h", "u", "x", "b", "g", "key"):
                    v[k] = values((i + sum(map(ord, right + k))) % 18, False)[k]

            def fill(text, quote):
                def sub(match):
                    value = v[match[1]]
                    return shlex.quote(value) if quote else value

                return re.sub(r"@(url|pkg|port|key|py|[fgdbmuhvnwxj])", sub, text)

            answer = fill(right, True)
            assert "@" not in answer, answer
            for phrase in body.split(" / "):
                args = [fill(t, False) for t in phrase.split()]
                if not valid and "@" in right:
                    intro = style.choice(
                        [
                            "",
                            "",
                            "",
                            "could you",
                            "I want to",
                            "please",
                            "how can I",
                            "help me",
                            "I need to",
                        ]
                    )
                    args = intro.split() + args
                elif i % 3 == 1:
                    args.insert(0, "please")
                if i % 3 == 2:
                    args += ["please"]
                if i % 6 == 3 and (valid or "@" not in right):
                    args = ["how", "do", "I"] + args
                osname = platform or ("mac" if i % 2 else "linux")
                system = "macOS 27.4" if osname == "mac" else "Linux 6.8"
                history = rng.choice([[], [], ["pwd", "ls -la"], ["cd /tmp", "ls"]])
                key = (system, tuple(args))
                if key in seen:
                    continue
                seen.add(key)
                yield group, messages(args, system, "5.9", history), answer
    if not valid:
        for i in range(18):
            v = values(i, False)
            f = shlex.quote(v["f"])
            d = shlex.quote(v["d"])
            for group, q, h, a in [
                (
                    "cat",
                    "read the file I just created",
                    ["pwd", "touch " + f],
                    "cat " + f,
                ),
                ("cd", "go into the directory I just made", ["mkdir " + d], "cd " + d),
                (
                    "ls",
                    "list that folder including hidden files",
                    ["mkdir " + d],
                    "ls -a " + d,
                ),
                ("vim", "edit that file in vim", ["cat " + f], "vim " + f),
                ("cat", "cta @f", [], "cat " + f),
                ("ls", "lss -la @d", [], "ls -la " + d),
                ("mv", "mvv @f @g", [], "mv " + f + " " + v["g"]),
            ]:
                yield (
                    group,
                    messages(
                        [
                            v.get(t[1:], t) if t.startswith("@") else t
                            for t in q.split()
                        ],
                        "macOS 27.4",
                        "5.9",
                        h,
                    ),
                    a,
                )


if __name__ == "__main__":
    rng = random.Random(42)
    assert (
        hashlib.sha256(Path("data/benchmark.jsonl").read_bytes()).hexdigest()
        == "071cba646441b67be7920347a2564a580a68e1c083598b73269b2c127be8fcff"
    )
    benchmark = [
        json.loads(l) for l in Path("data/benchmark.jsonl").read_text().splitlines()
    ]
    assert len(benchmark) == 1000
    blocked = {q["question"].lower() for q in benchmark}
    used = {a for row in benchmark for a in row["answers"]}
    for split, source in [("train", SUITE), ("valid", VALIDATION)]:
        rows = []
        counts = Counter()
        answers = set()
        for group, m, a in examples(source, split == "valid"):
            req = json.loads(m[1]["content"])["request"]
            assert " ".join(req).lower() not in blocked
            assert a not in used, a
            assert len(a.splitlines()) == 1
            answers.add(a)
            rows.append(dict(messages=m + [dict(role="assistant", content=a)]))
            counts[group] += 1
        blocked.update(
            " ".join(json.loads(x["messages"][1]["content"])["request"]).lower()
            for x in rows
        )
        used.update(answers)
        if split == "valid":
            rng = random.Random(42)
            rng.shuffle(list(range(4062)))  # Preserve v2 validation order.
        rng.shuffle(rows)
        assert len(counts) == 19
        assert len(set(json.dumps(row["messages"][:2]) for row in rows)) == len(rows)
        print(split, len(rows), len(answers), counts)
        Path("data/" + split + ".jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )


def round_data():
    """Six disjoint training shards, each with 64 minimal pairs."""
    import subprocess

    base = Path("data")
    train = (base / "train.jsonl").read_text().splitlines()
    assert len(train) == 5376
    random.Random(904).shuffle(train)
    frozen = (base / "valid.jsonl").read_text()
    blocked = {
        json.loads(r)["question"]
        for r in (base / "benchmark.jsonl").read_text().splitlines()
    }
    answers = {
        a
        for r in (base / "benchmark.jsonl").read_text().splitlines()
        for a in json.loads(r)["answers"]
    }
    for line in frozen.splitlines():
        m = json.loads(line)["messages"]
        blocked.add(" ".join(json.loads(m[1]["content"])["request"]))
        answers.add(m[-1]["content"])
    pairs = [
        # Same operands, different options or direction.
        [
            (
                "move F into D and ask before replacing",
                "mv -i F D/",
                "move F into D and never replace",
                "mv -n F D/",
            ),
            (
                "show hidden files and sizes in D with details",
                "ls -lah D",
                "show sizes in D with details excluding hidden files",
                "ls -lh D",
            ),
            (
                "rename F to G without overwriting",
                "mv -n F G",
                "rename G to F without overwriting",
                "mv -n G F",
            ),
            (
                "list D including hidden items newest first",
                "ls -at D",
                "list D including hidden items oldest first",
                "ls -atr D",
            ),
        ],
        [
            (
                "give everyone read permission on F",
                "chmod a+r F",
                "remove read permission for everyone on F",
                "chmod a-r F",
            ),
            (
                "change group to staff on D itself",
                "chgrp staff D",
                "change group to staff on D and every descendant",
                "chgrp -R staff D",
            ),
            (
                "make robin owner of F",
                "chown robin F",
                "make robin owner of F with group staff",
                "chown robin:staff F",
            ),
            (
                "allow group to execute F",
                "chmod g+x F",
                "allow others to execute F",
                "chmod o+x F",
            ),
        ],
        [
            (
                "show field two of F with awk",
                """awk '{print $2}' F""",
                "show field two and the last field of F with awk",
                """awk '{print $2, $NF}' F""",
            ),
            (
                "remove the first two lines from F with sed",
                """sed '1,2d' F""",
                "output only the first two lines of F using sed",
                """sed -n '1,2p' F""",
            ),
            (
                "get name from J as JSON with jq",
                """jq '.name' J""",
                "get name from J as text with jq",
                """jq -r '.name' J""",
            ),
            ("cat F then G", "cat F G", "cat G then F", "cat G F"),
        ],
        [
            (
                "fetch URL quietly with curl",
                "curl -s URL",
                "fetch URL quietly with curl following redirects",
                "curl -sL URL",
            ),
            (
                "save URL as F with wget",
                "wget -O F URL",
                "continue fetching URL as F with wget",
                "wget -c -O F URL",
            ),
            (
                "send curl headers for URL to F and body to G",
                "curl -D F -o G URL",
                "send curl headers for URL to G and body to F",
                "curl -D G -o F URL",
            ),
            (
                "open F in TextEdit",
                "open -e F",
                "reveal F without opening it in Finder",
                "open -R F",
            ),
        ],
        [
            (
                "open F and G in separate vim tabs",
                "vim -p F G",
                "open F and G side by side in vim",
                "vim -O F G",
            ),
            (
                "run P with Python",
                "python3 P",
                "run P with Python interactively",
                "python3 -i P",
            ),
            (
                "install requirements from F with pip",
                "python3 -m pip install -r F",
                "download requirements from F with pip",
                "python3 -m pip download -r F",
            ),
            ("enter D from here", "cd D", "enter D from parent directory", "cd ../D"),
        ],
        [
            (
                "send output of P to F",
                "python3 P > F",
                "append output of P to F",
                "python3 P >> F",
            ),
            (
                "echo variable VAR",
                'echo "$VAR"',
                "echo literal dollar sign and VAR",
                """echo '$VAR'""",
            ),
            (
                "set VAR to F in this shell",
                "VAR=F",
                "export VAR with value F",
                "export VAR=F",
            ),
            (
                "go into D and list files on success",
                "cd D && ls",
                "try changing into D then list files regardless",
                "cd D; ls",
            ),
        ],
    ]
    for idx, templates in enumerate(pairs):
        out = Path(f"artifacts/v{idx + 4}/data")
        out.mkdir(parents=True, exist_ok=True)
        rows = train[idx * 896 : (idx + 1) * 896]
        targets = []
        for j in range(16):
            name = f"case{idx + 4}_{j}"
            raw = dict(
                F=name + ".txt",
                G=name + ".old",
                D="folder_" + name,
                J=name + ".json",
                P=name + ".py",
                URL="https://example.org/" + name,
                VAR="PROJECT_" + name.upper(),
            )

            def expand(s):
                return re.sub(r"\b(?:F|G|D|J|P|URL|VAR)\b", lambda m: raw[m[0]], s)

            for left, a, right, b in templates:
                for prompt, cmd in [(left, a), (right, b)]:
                    # Short option letters such as -D and -O must stay literal.
                    q = expand(prompt)
                    answer = re.sub(
                        r"(?<!-)\b(?:F|G|D|J|P|URL|VAR)\b", lambda m: raw[m[0]], cmd
                    )
                    assert q not in blocked and answer not in answers
                    blocked.add(q)
                    targets.append(answer)
                    m = messages(
                        q.split(),
                        "macOS 27.4"
                        if j % 2 or cmd.startswith("open ")
                        else "Linux 6.8",
                        "5.9",
                        [],
                    )
                    rows.append(
                        json.dumps(
                            dict(messages=m + [dict(role="assistant", content=answer)])
                        )
                    )
        assert len(rows) == 1024 and len(set(rows)) == 1024
        subprocess.run(
            ["/bin/zsh", "-fn"], input="\n".join(targets) + "\n", text=True, check=True
        )
        random.Random(904 + idx).shuffle(rows)
        (out / "train.jsonl").write_text("\n".join(rows) + "\n")
        (out / "valid.jsonl").write_text(frozen)


def external_data():
    """Prepare inert text from local snapshots. Never source downloaded code."""
    from collections import defaultdict

    src = Path("artifacts/audit")
    dest = Path("artifacts/external")
    dest.mkdir(exist_ok=True)
    rng = random.Random(1042)
    commands = set(
        "ls cat grep egrep fgrep zgrep zcat awk sed jq head tail sort uniq wc cut tr paste join comm diff cmp basename dirname readlink realpath du df stat file strings md5sum sha256sum sha1sum cksum find echo printf cd mkdir mv cp chmod chgrp chown seq date pwd which whoami id uname split expand rev tac nl column fold fmt tee tree".split()
    )
    risk = re.compile(
        r"(?i)\b(?:sudo|passwd|secret|password|credentials?|token|ssh|bash|eval|exec|xargs|delete|system|curl|wget|netcat|exploit|payload|reverse shell|malware|private key|authorized_keys|shadow|socket|injection)\b|https?://|[\w.-]+@[\w.-]+|<\|"
    )

    def norm(s):
        return " ".join(s.lower().split())

    qs = set()
    ans = set()
    synthetic = Path("data/train.jsonl").read_text().splitlines()
    for l in synthetic + Path("data/valid.jsonl").read_text().splitlines():
        m = json.loads(l)["messages"]
        qs.add(norm(" ".join(json.loads(m[1]["content"])["request"])))
        ans.add(norm(m[-1]["content"]))
    for l in Path("data/benchmark.jsonl").read_text().splitlines():
        r = json.loads(l)
        qs.add(norm(r["question"]))
        ans.update(map(norm, r["answers"]))

    def sources():
        yield (
            "Tellina",
            zip(
                (src / "all.nl").read_text().splitlines(),
                (src / "all.cm").read_text().splitlines(),
                strict=True,
            ),
        )
        yield (
            "Anish",
            (
                (r["nl_command"], r["bash_code"])
                for r in json.loads((src / "train.json").read_text())
            ),
        )
        yield (
            "Kindext",
            (
                (r["prompt"], r["response"])
                for r in map(json.loads, (src / "kind.jsonl").read_text().splitlines())
            ),
        )

    groups = defaultdict(list)
    for source, rows in sources():
        for idx, (q, a) in enumerate(rows):
            q = q.strip()
            a = a.strip()
            if (
                not 12 <= len(q) <= 200
                or not 2 <= len(a) <= 110
                or not q.isprintable()
                or not a.isprintable()
            ):
                continue
            if norm(q) in qs or norm(a) in ans or risk.search(q + " " + a):
                continue
            if any(x in q for x in ("|", "&&", "2>", "[fish]", "#!", "`")) or any(
                x in a
                for x in (
                    ";",
                    "&",
                    "`",
                    ">",
                    "<",
                    "$(",
                    "||",
                    "/dev/",
                    "/etc/",
                    "-exec",
                    "-ok",
                    "-delete",
                    "-fprintf",
                    "-fprint",
                )
            ):
                continue
            try:
                parts = [shlex.split(t) for t in a.split("|")]
            except ValueError:
                continue
            if len(parts) > 3 or any(
                not t
                or t[0] not in commands
                or t[-1]
                in (
                    "-name",
                    "-type",
                    "-n",
                    "-f",
                    "-size",
                    "-mtime",
                    "-maxdepth",
                    "-iname",
                    "-mmin",
                    "-path",
                    "-printf",
                    "-regex",
                    "-newer",
                )
                for t in parts
            ):
                continue
            if any(t[0] == "find" and len(t) < 3 for t in parts):
                continue
            if source == "Kindext" and (
                len(parts) > 1 or re.search(r"[-_]\d{4,}", q + a)
            ):
                continue
            if source == "Kindext" and (
                len(q.split()) < 4 or q.split()[0] in commands or q[0] in "-/"
            ):
                continue
            if any(
                x in q.lower()
                for x in ("powershell", "in fish", "bash script", "in bash")
            ):
                continue
            # Keep flags and pipeline stages together across operand variants.
            shape = tuple(
                (
                    p[0],
                    *(
                        re.sub(r"\d+", "N", t.split("=")[0])
                        for t in p[1:]
                        if t.startswith("-")
                    ),
                )
                for p in parts
            )
            if len(groups[shape]) >= 6:
                continue
            qs.add(norm(q))
            ans.add(norm(a))
            groups[shape].append((source, idx, q, a, parts[0][0]))
    keys = sorted(groups)
    rng.shuffle(keys)
    hold = []
    train = []
    seen_counts = Counter()
    for k in keys:
        rows = groups[k]
        if (
            len(hold) < 96
            and all(r[0] == "Tellina" for r in rows)
            and (k[0][0] != "find" or sum(r[-1] == "find" for r in hold) < 18)
        ):
            hold.extend(rows)
        else:
            for row in rows:
                if seen_counts[row[-1]] >= (160 if row[-1] == "find" else 90):
                    continue
                train.append(row)
                seen_counts[row[-1]] += 1
    hold = hold[:96]
    rng.shuffle(train)
    print("pool", len(train), Counter(r[0] for r in train), seen_counts)
    assert len(hold) == 96
    size = min(1536, len(train) // 16 * 16)
    train = train[:size]

    def render(r):
        source, idx, q, a, cmd = r
        system = (
            "macOS 27.4"
            if "BSD specific" in q or a.startswith("sed -i ''")
            else "Linux 6.8"
        )
        return json.dumps(
            dict(
                messages=messages(q.split(), system, "5.9", [])
                + [dict(role="assistant", content=a)]
            )
        )

    selected = rng.sample(synthetic, size // 2)
    mix = list(map(render, train)) + selected
    rng.shuffle(mix)
    assert len(mix) % 8 == 0
    for name, lines in [
        ("train", mix),
        ("external", list(map(render, hold))),
        ("valid", Path("data/valid.jsonl").read_text().splitlines()),
    ]:
        (dest / f"{name}.jsonl").write_text("\n".join(lines) + "\n")
    manifest = dict(
        counts=dict(Counter(r[0] for r in train)),
        synthetic=len(selected),
        holdout=len(hold),
        sha256=hashlib.sha256((dest / "train.jsonl").read_bytes()).hexdigest(),
        sources={
            f: hashlib.sha256((src / f).read_bytes()).hexdigest()
            for f in ["all.cm", "all.nl", "train.json", "kind.jsonl"]
        },
    )
    print(manifest)
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (dest / "indices.json").write_text(
        json.dumps(
            {
                s: [r[:2] for r in rows]
                for s, rows in [("train", train), ("external", hold)]
            }
        )
    )
