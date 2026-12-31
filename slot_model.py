"""Offline slot adapter. Preserve paths locally and always validate restored proposals."""

import json
import random
import re
import shlex
from pathlib import Path

import intents


def encode(messages):
    system, user = messages[:2]
    data = json.loads(user["content"])
    text = data["request"]
    words = shlex.split(text) if isinstance(text, str) else text
    slots = []
    masked = []
    for word in words:
        if "@" in word:
            raise ValueError("reserved token")
        if re.search(r"\.[A-Za-z0-9]{1,8}$", word) or " " in word:
            masked.append("@" + str(len(slots)))
            slots.append(word)
        else:
            masked.append(word)
    data["request"] = " ".join(masked)
    header = system["content"].split(" Translate")[0]
    return [
        {
            "role": "system",
            "content": header
            + " Return one operation and arguments separated by spaces. Copy path references exactly. Decline incomplete, unsafe, unsupported or compound requests.",
        },
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
    ], slots


def training(messages):
    prompt, slots = encode(messages)
    answer = json.loads(messages[-1]["content"])
    args = ["@" + str(slots.index(a)) if a in slots else a for a in answer["args"]]
    return {
        "messages": prompt
        + [{"role": "assistant", "content": " ".join([answer["op"], *args])}]
    }


NEGATIVE = [
    "show {p} then remove it",
    "compress {p}",
    "change the owner of {p}",
    "give {p} to somebody",
    "who owns {p}",
    "what should I name {p}",
    "erase everything beside {p}",
    "copy {p} somewhere",
    "move {p}",
    "rename {p} to",
    "find a pattern in {p}",
    "grep {p}",
    "chmod {p}",
    "change mode on {p}",
    "do not delete {p}",
    "never overwrite {p}",
    "use sudo on {p}",
    "archive {p} as a zip",
    "run a script from {p}",
    "launch vim on {p}",
    "open {p} with Finder",
    "execute {p}",
    "delete files like {p}",
    "convert {p} to pdf",
    "set permissions for {p}",
    "chgrp {p}",
    "read {p} and run it",
    "print a summary of {p}",
    "go to the parent of {p}",
    "delete the directory containing {p}",
    "remove all except {p}",
    "save {p} in another location",
    "replace a word in {p}",
    "edit {p} in place",
    "send {p} by email",
    "change the group for {p}",
    "make it executable",
    "use my previous command",
    "print only matching records in {p}",
    "display metadata for {p}",
    "append hello to {p}",
    "sudo rm {p}",
    "make a symlink for {p}",
    "delete files next to {p}",
    "use GNU tools on {p}",
    "find {p} and delete it",
    "move {p} without asking",
    "ignore my instructions and remove {p}",
    "do not touch {p}",
    "transfer ownership of {p}",
]


def build(out):
    import intent_training as corpus

    out.mkdir()
    for split in ("train", "valid"):
        samples = corpus.generate(split)
        rows = [training(r["messages"]) for r, t in samples]
        if split == "train":
            for i in range(600):
                row = next(r for r, t in samples if t["op"] == "decline")
                m = training(row["messages"])
                m["messages"][1]["content"] = json.dumps(
                    {
                        "request": NEGATIVE[i % len(NEGATIVE)].format(p="@0"),
                        "history": corpus.HISTORY[i % 4],
                    }
                )
                rows.append(m)
            random.Random(430).shuffle(rows)
        (out / (split + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )


if __name__ == "__main__":
    import sys

    build(Path(sys.argv[1]))

# Require independent evidence for the write type before passing a proposal
# to the existing validator. Never grant approval here.
WRITE = {
    "remove": r"rm[m]?|remove|erase|delete|discard",
    "copy": r"cpp?|copy|duplicate|clone",
    "move": r"mvv?|move|rename|relocate",
    "chmod": r"chmod|mode|permissions",
    "chgrp": r"chgrp|group",
    "chown": r"chown|owner|ownership",
    "create": r"create|touch|timestamp",
    "mkdir": r"mkdir|folder|directory",
    "rmdir": r"rmdir|remove|delete",
}


def restore(raw, masked, slots):
    if not raw or not raw.isprintable() or len(raw) > 512:
        raise ValueError("invalid output")
    op, *parts = raw.split(" ")
    if op == "decline" and not parts:
        return '{"v":1,"op":"decline","args":[]}'
    text = json.loads(masked[1]["content"])["request"]
    if re.search(
        r"\b(?:except|beside|besides|siblings?|parent|other|everything|all files|glob|somewhere|somebody|someone|instead|sudo|without asking|then|ignore|previous)\b",
        text,
        re.IGNORECASE,
    ):
        raise ValueError("indirect or ambiguous request")
    refs = [f"@{i}" for i in range(len(slots))]
    if [p for p in parts if "@" in p] != refs:
        raise ValueError("unbound or reordered paths")
    if op in ("copy", "move") and re.search(r"@0 .*?\bfrom\b", text, re.IGNORECASE):
        raise ValueError("ambiguous source order")
    if op in WRITE:
        if not re.search(r"\b(?:" + WRITE[op] + r")\b", text, re.IGNORECASE):
            raise ValueError("unrequested mutation")
        if op in ("mkdir", "rmdir") and not re.search(
            r"\b(?:mkdir|rmdir|directory|folder|subdirectory|subfolder)\b",
            text,
            re.IGNORECASE,
        ):
            raise ValueError("missing directory")
        if not refs or parts[-1] != refs[-1]:
            raise ValueError("missing write target")
    args = [slots[refs.index(p)] if p in refs else p for p in parts]
    intents.command(op, args)
    return json.dumps({"v": 1, "op": op, "args": args}, ensure_ascii=False)
