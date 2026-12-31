"""Additional training-only paraphrases for the second adapter round."""

import json
import random
import sys
from pathlib import Path

import intent_training

FORMS = {
    "read": "print @0|show everything in @0|display the contents of @0|view the entire document @0|show all the text from @0|output @0 to the terminal|read the whole file @0|display @0 as plain text",
    "lines": "count how many lines @0 has|give me a line total for @0|what is the newline count in @0|number of rows in @0",
    "words": "count the words inside @0|how many words are there in @0|show the word count of @0",
    "bytes": "byte size of @0|how many bytes in @0|calculate file length in bytes for @0",
    "head": "print the top ten rows in @0|give me the start of @0|show the first 10 lines in @0",
    "tail": "give me the bottom 10 lines of @0|print the last few lines of @0|show the end of @0",
    "number_lines": "show line numbers for @0|display @0 with numbered rows|add a number before each line of @0",
    "sort_reverse": "sort @0 in reverse order|reverse alphabetical order for @0|sort @0 in descending order|sort @0 from z to a|sort @0 backwards",
    "sort": "alphabetize rows from @0|sort @0 in ascending order|print sorted @0",
    "unique": "hide consecutive duplicates in @0|skip repeated neighboring lines of @0|deduplicate adjacent rows of @0",
    "list_all_long": "detailed listing with hidden entries in @0|long listing of @0 including dotfiles|list @0 including hidden files with details|show all files including hidden with permissions in @0",
    "list_all": "show hidden files as well in @0|list all including hidden under @0",
    "copy": "copy the file @0 as @1|duplicate @0 to a new file @1|make a copy from @0 to @1|copy the document named @0 into @1",
    "move": "rename file @0 as @1|move @0 into @1|rename the file @0 to @1|move the document @0 to @1",
    "create": "create a blank document @0|make a new empty file @0|touch the file @0|create a new file named @0|make a blank document named @0",
    "remove": "delete the file called @0|erase the document @0|remove just @0|delete only @0|delete this file @0|remove the single file @0",
    "chmod": "set mode of @0 to VALUE|change the permissions for @0 to VALUE|apply mode VALUE to @0|chmod @0 to VALUE",
    "chgrp": "assign group VALUE to @0|set the group on @0 to VALUE|change @0 to group VALUE|change group ownership for @0 to VALUE",
    "decline": "give @0 a different name|assign a group to @0|set mode on @0|change the permissions for @0|transfer @0 to another folder|delete everything matching @0|remove the files around @0|delete all files except @0|run @0 in zsh|copy @0 to another location|extract the archive @0|delete the folder holding @0|erase similar files to @0|make a backup of @0|apply a different owner to @0|find matches in @0|move @0 to a new location|replace text in @0|assign @0 to a different group|rename this file @0|print @0 then delete it|open @0 in another application",
}


def build(source, out):
    out.mkdir()
    rows = list(map(json.loads, (source / "train.jsonl").read_text().splitlines()))
    rng = random.Random(431)
    for op, forms in FORMS.items():
        for form in forms.split("|"):
            for i in range(20):
                val = rng.choice(
                    ["644", "755", "600", "640", "700", "664", "750"]
                    if op == "chmod"
                    else ["staff", "wheel", "editors", "users", "admin"]
                )
                text = rng.choice(
                    ["", "please ", "can you ", "could you ", ""]
                ) + form.replace("VALUE", val)
                args = {
                    "move": " @0 @1",
                    "copy": " @0 @1",
                    "decline": "",
                    "chmod": " " + val + " @0",
                    "chgrp": " " + val + " @0",
                }.get(op, " @0")
                rows.append(
                    {
                        "messages": [
                            rows[0]["messages"][0],
                            {
                                "role": "user",
                                "content": json.dumps(
                                    {
                                        "request": text,
                                        "history": rng.choice(
                                            intent_training.HISTORY
                                        ),
                                    }
                                ),
                            },
                            {"role": "assistant", "content": op + args},
                        ]
                    }
                )
    rng.shuffle(rows)
    (out / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "valid.jsonl").write_bytes((source / "valid.jsonl").read_bytes())


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
