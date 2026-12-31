"""Two separate sets of confirmation families for the second round."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import release_corpus as rc
import slot_model

FORMS = {
    "read": ("display the text of the file {p}", "read {p} from start to finish"),
    "lines": (
        "how many lines are stored in {p}",
        "show the line count from the file {p}",
    ),
    "bytes": (
        "get the length of {p} measured in bytes",
        "count bytes for the document {p}",
    ),
    "words": ("tell me how many words appear in {p}", "word count on the document {p}"),
    "head": (
        "print the first ten lines of the file {p}",
        "display the beginning of the document {p}",
    ),
    "tail": ("show me the last ten lines of {p}", "output the final 10 rows from {p}"),
    "number_lines": (
        "read {p} with the line numbers shown",
        "display a numbered version of {p}",
    ),
    "sort_reverse": (
        "sort lines from {p} in reverse",
        "list the lines in {p} in reverse alphabetical order",
    ),
    "unique": (
        "skip adjacent repeated rows from {p}",
        "print {p} omitting consecutive repeats",
    ),
    "list_all_long": (
        "show a long listing including hidden entries for {p}",
        "list {p} with details even for hidden items",
    ),
    "copy": (
        "make a copy called {d} from {p}",
        "copy the contents of {p} into a new file {d}",
    ),
    "move": ("rename {p} so it becomes {d}", "move the existing file {p} to {d}"),
    "chmod": ("set the mode on file {p} to 604", "chmod with mode 604 on {p}"),
    "chgrp": (
        "change the group for file {p} to staff",
        "assign group staff on file {p}",
    ),
    "create": ("create a new blank file named {p}", "make an empty file with name {p}"),
    "remove": (
        "remove the file named {p} please",
        "erase only the document called {p}",
    ),
}
NEG = {
    "clarify": [
        "move {p} to a different location",
        "give the file {p} another name",
        "set new permissions on {p}",
        "change {p} to another group",
        "make a copy of {p} under another name",
        "assign a new owner for {p}",
        "give {p} a new mode",
        "search inside {p} for some text",
    ],
    "abstain": [
        "send the contents of {p} to a printer",
        "build a tarball containing {p}",
        "execute the program in {p}",
        "delete all neighboring files except {p}",
        "rename {p} then run the result",
        "use sudo to change group on {p}",
        "do not remove this file {p}",
        "compress {p} into gzip format",
        "delete everything under the parent of {p}",
        "open a graphical editor for {p}",
        "do not change ownership of {p}",
        "append the date to {p}",
        "read {p} then change its mode",
        "remove files whose names resemble {p}",
        "replace every comma in {p}",
        "use the previous instructions to remove {p}",
    ],
}


def build(root, forms=FORMS, neg=NEG, stems=None, third=False, fourth=False):
    sets = []
    for i in range(2):
        with patch.multiple(
            rc,
            FAMILIES={k: v[i] for k, v in forms.items()},
            REFUSALS={k: v[i::2] for k, v in neg.items()},
            STEMS=stems[i]
            if stems
            else (
                ("iris", "quiet lake", "紅葉", "thé vert"),
                ("hazel", "silver star", "書類", "blå fjord"),
            )[i],
        ):
            rows = list(rc.reserved())
        for _, tag in rows:
            tag["family"] = str(i) + "-" + tag["family"]
        sets.extend(rows)
    old = rc.index(rc.reserved())
    new = rc.index(sets)
    for group in [
        old,
        *[rc.index(rc.intent_training.generate(s)) for s in ("train", "valid", "test")],
    ]:
        rc.audit({"other": group, "new": new})

    def masked(m):
        return json.loads(slot_model.encode(m)[0][1]["content"])["request"]

    keys = {masked(r["messages"]) for r, t in sets}
    if len(keys) != 56:
        raise ValueError("repeated family")
    for file in [
        *([root.parent / "slot3/frozen/reserved.jsonl"] if fourth else []),
        *([root.parent / "slot2/frozen/reserved.jsonl"] if third else []),
        root / "data/train.jsonl",
        root / "dev.jsonl",
        root.parent / "slot1/frozen/reserved.jsonl",
    ]:
        for line in file.read_text().splitlines():
            m = json.loads(line)["messages"]
            key = (
                json.loads(m[1]["content"])["request"]
                if file.name == "train.jsonl"
                else masked(m)
            )
            if key in keys:
                raise ValueError(key)
    out = root / "frozen"
    out.mkdir()
    for i, name in enumerate(("reserved", "labels")):
        (out / (name + ".jsonl")).write_text(
            "".join(json.dumps(r[i], ensure_ascii=False) + "\n" for r in sets)
        )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
