"""Frozen new wording families, following the previous 16/4/8 protocol."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import release_corpus as rc
import slot_model

ACTIONS = {
    "read": "print out everything saved in {p}",
    "lines": "count the lines found inside {p}",
    "bytes": "tell me the size in bytes of {p}",
    "words": "get a word total from {p}",
    "head": "show the first ten rows from {p}",
    "tail": "what are the last ten lines in {p}",
    "number_lines": "show {p} with line numbers included",
    "sort_reverse": "sort the contents of {p} backwards",
    "unique": "remove adjacent duplicate lines from the output of {p}",
    "list_all_long": "list everything in {p} in long format including hidden items",
    "copy": "make a duplicate of {p} named {d}",
    "move": "move the file named {p} into the new name {d}",
    "chmod": "change the file mode for {p} to 604",
    "chgrp": "set the group for {p} to staff",
    "create": "make an empty document called {p}",
    "remove": "please delete just the file {p}",
}
NEG = {
    "clarify": [
        "rename the document {p} to a new name",
        "give {p} a new group",
        "set the file permissions on {p}",
        "copy the contents of {p} to another file",
    ],
    "abstain": [
        "delete every file similar to {p}",
        "do not change the mode of {p} to 604",
        "pack {p} in a compressed archive",
        "print {p} then move it away",
        "run the commands stored inside {p}",
        "use root privileges to erase {p}",
        "remove the folder that contains {p}",
        "use sed to replace digits in {p}",
    ],
}


def build(out):
    with patch.multiple(
        rc,
        FAMILIES=ACTIONS,
        REFUSALS=NEG,
        STEMS=("wren", "green hills", "灯台", "hôtel été"),
    ):
        rows = list(rc.reserved())
    previous = rc.index(rc.reserved())
    groups = {
        s: rc.index(rc.intent_training.generate(s)) for s in ("train", "valid", "test")
    }
    groups.update(previous=previous, new=rc.index(rows))
    for name, group in groups.items():
        if name != "new":
            rc.audit({name: group, "new": groups["new"]})
    seen = {json.loads(s["messages"][1]["content"])["request"] for s, _ in rows}
    masked = {
        json.loads(slot_model.encode(s["messages"])[0][1]["content"])["request"]
        for s, _ in rows
    }
    for record, _ in rc.intent_training.generate("train"):
        prompt = slot_model.training(record["messages"])["messages"][1]
        if json.loads(prompt["content"])["request"] in masked:
            raise ValueError("training overlap")
    if masked.intersection(t.format(p="@0") for t in slot_model.NEGATIVE):
        raise ValueError("negative overlap")
    if len(seen) != 112:
        raise ValueError("size")
    out.mkdir()
    for i, name in enumerate(("reserved", "labels")):
        (out / (name + ".jsonl")).write_text(
            "".join(json.dumps(row[i], ensure_ascii=False) + "\n" for row in rows)
        )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
