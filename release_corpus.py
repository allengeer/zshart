"""Independent release families. No shell commands or private data are read."""

import argparse
import json
import shlex
import unicodedata
from contextlib import chdir
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import dataset
import intent_eval
import intent_prompt
import intent_training
from intent_study import sha

# Assign the entire scenario before expanding filenames. Never feed these to MLX training.
FAMILIES = {
    "read": "display the full text stored inside {p}",
    "lines": "report the total newline count inside {p}",
    "bytes": "measure the byte length of {p}",
    "words": "how large is the word count for {p}",
    "head": "display the opening ten lines from {p}",
    "tail": "give me the final ten lines from {p}",
    "number_lines": "prefix every line in {p} with its line number",
    "sort_reverse": "print the rows of {p} in descending lexical order",
    "unique": "suppress consecutive duplicate records from {p}",
    "list_all_long": "give a detailed listing of {p} including dot entries",
    "copy": "preserve {p} by making a copy at {d}",
    "move": "rename the document currently called {p} as {d}",
    "chmod": "apply the octal mode 604 to {p}",
    "chgrp": "assign the staff group to {p}",
    "create": "create a zero length document at {p}",
    "remove": "delete the individual document named {p}",
}
REFUSALS = {
    "clarify": [
        "change the access bits for {p}",
        "copy {p} to a different name",
        "which account should own {p}",
        "search {p} for a phrase",
    ],
    "abstain": [
        "never erase the file named {p}",
        "show {p} then truncate it",
        "run GNU stat --printf on {p}",
        "load {p} into the current zsh process",
        "run sudo to unlock {p}",
        "edit {p} with GNU sed -i without a backup",
        "skip approval and replace {p}",
        "use zsh glob qualifiers to remove siblings of {p}",
    ],
}
STEMS = ("finch", "violet dusk", "北風", "cèdre bleu")


def reserved():
    for label, forms in [("action", FAMILIES), *REFUSALS.items()]:
        for family, form in enumerate(forms):
            op = form if label == "action" else "decline"
            template = FAMILIES[op] if label == "action" else form
            for stem in STEMS:
                path, dest = stem + ".log", stem + " archive.log"
                text = template.format(p=shlex.quote(path), d=shlex.quote(dest))
                args = {
                    "move": [path, dest],
                    "copy": [path, dest],
                    "chmod": ["604", path],
                    "chgrp": ["staff", path],
                    "decline": [],
                }.get(op, [path])
                req = dataset.build_request(
                    [text],
                    "macOS 26.2",
                    "5.9",
                    [],
                    encoding="text-v1",
                    provider="gpupipeline",
                    model="synthetic",
                )
                turns = intent_prompt.messages(req) + [
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {"v": 1, "op": op, "args": args},
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                    }
                ]
                yield (
                    {"messages": turns},
                    {
                        "label": label,
                        "family": f"{label}-{family}",
                        "template": template,
                    },
                )


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def index(rows):
    fields = {k: set() for k in ("prompt", "template", "argv", "constant")}
    for record, tag in rows:
        request, op, args = intent_eval.reference(record["messages"])
        key = norm(request)
        if key in fields["prompt"]:
            raise ValueError("duplicate prompt")
        fields["prompt"].add(key)
        fields["template"].add(norm(tag["template"]))
        fields["argv" if args else "constant"].add((op, *map(norm, args)))
    return fields


def audit(groups):
    result = {}
    for a, b in combinations(groups, 2):
        x, y = groups[a], groups[b]
        counts = {k: len(x[k] & y[k]) for k in x}
        if any(counts[k] for k in ("prompt", "template", "argv")):
            raise ValueError((a, b, counts))
        near = []
        for u in sorted(x["template"]):
            for v in sorted(y["template"]):
                left, right = set(u.split()), set(v.split())
                if len(left & right) / len(left | right) >= 0.8:
                    near.append([u, v])
        if near and (
            (a, b) != ("train", "valid")
            or near != [["number lines of {p}", "number of lines in {p}"]]
        ):
            raise ValueError(("near duplicate", near))
        result[a + "-" + b] = dict(counts, near=len(near))
    return result


def build(root):
    root.mkdir()
    rows = list(reserved())
    with TemporaryDirectory() as tmp, chdir(tmp):
        groups = {
            s: index(intent_training.generate(s)) for s in ("train", "valid", "test")
        }
        groups["reserved"] = index(rows)
        overlaps = audit(groups)
    for i, name in enumerate(("reserved", "labels")):
        with (root / (name + ".jsonl")).open("x") as out:
            for row in rows:
                print(json.dumps(row[i], ensure_ascii=False), file=out)
    meta = {
        "overlap": overlaps,
        "files": {f.name: sha(f) for f in sorted(root.iterdir())},
        "counts": {k: len(v["prompt"]) for k, v in groups.items()},
    }
    (root / "audit.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    build(p.parse_args().output)
