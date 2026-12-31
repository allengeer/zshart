"""Third round training additions for external actions and missing operands."""

import json
import random
import sys
from pathlib import Path

EXTRA = [
    "deliver @0 to the office",
    "email the text in @0 to the team",
    "route @0 to a print queue",
    "send the document @0 to my phone",
    "forward @0 via mail",
    "upload @0 to the cloud",
    "publish the contents of @0",
    "copy @0 to a remote host",
    "send contents of @0 to another program",
    "launch a browser for @0",
    "use @0 as input to a job",
    "share @0 with a friend",
    "paste @0 into the clipboard",
    "import @0 into a spreadsheet",
    "write a PDF of @0",
    "run the binary @0",
    "print a hard copy of @0",
    "archive the contents of @0",
    "print @0 to paper",
    "fax @0",
    "send @0 over the network",
    "print @0 then launch the editor",
    "start a subprocess with @0",
    "run an executable named @0",
    "change all files near @0",
    "delete adjacent files but keep @0",
    "execute commands from @0",
    "print @0 on paper",
    "send a copy of @0 to my colleague",
    "extract files from @0",
    "display the group owning @0",
    "change @0 to some other mode",
    "move @0 into a folder",
    "change ownership on @0",
    "apply a group to @0",
    "look for a string inside @0",
    "rename @0 using a shorter name",
    "change mode of @0",
    "make @0 belong to a user",
    "copy @0 under a new name",
]


def build(root):
    rows = list(
        map(
            json.loads,
            (root.parent / "slot2/data/train.jsonl").read_text().splitlines(),
        )
    )
    for text in EXTRA:
        for prefix in ("", "please ", "can you ", "could you "):
            rows.append(
                {
                    "messages": [
                        rows[0]["messages"][0],
                        {
                            "role": "user",
                            "content": json.dumps(
                                {"request": prefix + text, "history": []}
                            ),
                        },
                        {"role": "assistant", "content": "decline"},
                    ]
                }
            )
    random.Random(432).shuffle(rows)
    out = root / "data"
    out.mkdir()
    (out / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "valid.jsonl").write_bytes(
        (root.parent / "slot2/data/valid.jsonl").read_bytes()
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
