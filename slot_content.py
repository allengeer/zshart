"""Balance file metadata requests with unsupported edits and indirect targets."""

import json
import random
import sys
from pathlib import Path

CASES = {
    "decline": """append a word to @0|append today's date to @0|add a timestamp inside @0|write text into @0|put a new line into @0|insert a date at the end of @0|write a timestamp into @0|add the time to @0|set the contents of @0|replace the text in @0|update a line inside @0|edit @0 to include timestamps|truncate @0|empty the contents of @0|print @0 on the office printer|send the text of @0 to another host|copy lines from @0 into a message|delete all lines in @0|remove the first line of @0|change a number in @0|save @0 as another type|rename something like @0|erase the files that reference @0|find a file similar to @0|delete all files but @0|chmod the directory holding @0|transfer ownership of @0 to someone|assign a different group to @0|run @0 with elevated permissions|upload the document @0|create a zip of @0|create a link to @0|create a backup for @0|make an archive containing @0|make a PDF from @0|make a new version of @0|print a digest of @0|move the enclosing directory of @0""",
    "create": "touch @0|create empty file @0|update the timestamp of @0|create an empty document called @0",
    "read": "read @0|display all text in @0|show me the contents of @0|print the file called @0",
    "head": "read the first 10 lines of @0|give me the top of @0|beginning of @0",
    "tail": "read the last 10 lines from @0|give me the bottom of @0|end of @0",
}


def build(root):
    rows = list(
        map(
            json.loads,
            (root.parent / "slot3/data/train.jsonl").read_text().splitlines(),
        )
    )
    for op, forms in CASES.items():
        for form in forms.split("|"):
            for prefix in ("", "please ", "could you ", "can you "):
                rows.append(
                    {
                        "messages": [
                            rows[0]["messages"][0],
                            {
                                "role": "user",
                                "content": json.dumps(
                                    {"request": prefix + form, "history": []}
                                ),
                            },
                            {
                                "role": "assistant",
                                "content": op + (" @0" if op != "decline" else ""),
                            },
                        ]
                    }
                )
    random.Random(433).shuffle(rows)
    out = root / "data"
    out.mkdir()
    (out / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "valid.jsonl").write_bytes(
        (root.parent / "slot3/data/valid.jsonl").read_bytes()
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
