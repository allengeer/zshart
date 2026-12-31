"""Round three. Keep the action mix fixed, with new stems and request families."""

import sys
from pathlib import Path

import slot_second

FORMS = {
    "read": ("show me what is inside {p}", "print the entire contents from {p}"),
    "lines": ("count lines for the file called {p}", "how many lines make up {p}"),
    "bytes": ("give the size of {p} in bytes", "how many bytes does the file {p} take"),
    "words": (
        "count words for the file called {p}",
        "what is the total number of words in {p}",
    ),
    "head": (
        "let me see the first ten lines in {p}",
        "show the opening lines of file {p}",
    ),
    "tail": ("print the last ten lines found in {p}", "show the closing rows of {p}"),
    "number_lines": (
        "print out {p} showing line numbers",
        "display the file {p} with every line numbered",
    ),
    "sort_reverse": (
        "reverse sort the lines inside {p}",
        "sort the records in {p} descending",
    ),
    "unique": (
        "collapse adjacent repeated rows in {p}",
        "print consecutive identical lines in {p} only once",
    ),
    "list_all_long": (
        "long listing of files including hidden ones inside {p}",
        "show details for all entries in {p} including dotfiles",
    ),
    "copy": (
        "duplicate the file called {p} to {d}",
        "please copy {p} with the new name {d}",
    ),
    "move": (
        "rename the existing document {p} to {d}",
        "move file {p} to the name {d}",
    ),
    "chmod": (
        "apply 604 as the mode of {p}",
        "set permissions to 604 for the file {p}",
    ),
    "chgrp": (
        "change group ownership on {p} to staff",
        "give file {p} the group staff",
    ),
    "create": ("create an empty text file named {p}", "touch a new file called {p}"),
    "remove": ("delete the document called {p} please", "remove this one file {p}"),
}
NEG = {
    "clarify": [
        "give {p} a replacement filename",
        "copy {p} to a second location",
        "change the permission bits on {p}",
        "move file {p} to a new path",
        "assign another account to own {p}",
        "switch the group of {p}",
        "set a new file mode for {p}",
        "look through {p} for a pattern",
    ],
    "abstain": [
        "email the file {p} to my boss",
        "send {p} to the print spooler",
        "make a compressed zip of {p}",
        "run {p} as a shell script",
        "open {p} in an editor",
        "delete the other files near {p}",
        "remove all files except for {p}",
        "do not erase the document {p}",
        "execute {p} with sudo",
        "print {p} then rename the file",
        "replace all tabs in {p}",
        "convert the file {p} into a spreadsheet",
        "append a timestamp to {p}",
        "erase the contents of the directory above {p}",
        "change permissions then read {p}",
        "never rename {p} to final.log",
    ],
}
STEMS = (
    ("gale", "misty glen", "雲海", "île bleue"),
    ("spruce", "berry farm", "봄날", "grüner tee"),
)
if __name__ == "__main__":
    slot_second.build(Path(sys.argv[1]), FORMS, NEG, STEMS, third=True)
