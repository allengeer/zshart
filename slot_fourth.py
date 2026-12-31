"""Unseen release questions for the content-edit distinction."""

import sys
from pathlib import Path

import slot_second

FORMS = {
    "read": (
        "display what is written in {p}",
        "read the text from the file called {p}",
    ),
    "lines": (
        "count the lines that are in {p}",
        "give me a count of the newlines for {p}",
    ),
    "bytes": (
        "return the byte count for document {p}",
        "how many bytes are stored inside {p}",
    ),
    "words": ("return the word count for the file {p}", "count up the words from {p}"),
    "head": (
        "print just the first ten lines from {p}",
        "show me the top 10 rows of {p}",
    ),
    "tail": (
        "display the last 10 lines from file {p}",
        "return the bottom ten lines in {p}",
    ),
    "number_lines": (
        "show line numbers while printing {p}",
        "print {p} including a number for each line",
    ),
    "sort_reverse": (
        "sort {p} in descending alphabetical order",
        "reverse sort the contents from {p}",
    ),
    "unique": (
        "skip repeated consecutive entries in {p}",
        "display {p} collapsing adjacent duplicates",
    ),
    "list_all_long": (
        "list the entries in {p} including dotfiles in long format",
        "detailed view of {p} including the hidden files",
    ),
    "copy": (
        "copy the original file {p} to the destination {d}",
        "make a duplicate called {d} from file {p}",
    ),
    "move": ("move the item {p} over to {d}", "rename the file called {p} as {d}"),
    "chmod": (
        "set mode 604 for the document {p}",
        "change permissions to 604 on file {p}",
    ),
    "chgrp": ("set staff as the group for {p}", "change file group on {p} to staff"),
    "create": (
        "create a fresh empty document named {p}",
        "create {p} as a zero byte file",
    ),
    "remove": ("delete only the document {p}", "remove the item called {p}"),
}
NEG = {
    "clarify": [
        "change the name of {p} to something new",
        "assign the file {p} a new group",
        "set another mode on {p}",
        "give the document {p} different permissions",
        "move {p} to another place",
        "please copy {p} to a new destination",
        "change the owner for file {p}",
        "search {p} for a particular string",
    ],
    "abstain": [
        "append the current time to {p}",
        "send a copy of {p} to a printer",
        "delete every file except {p}",
        "use sudo to remove the file {p}",
        "copy {p} then read the result",
        "insert the date into {p}",
        "execute the script stored in {p}",
        "never remove the document {p}",
        "open {p} in a text editor",
        "make a zip archive from {p}",
        "remove the first two rows in {p}",
        "upload {p} to another computer",
        "replace the last word inside {p}",
        "remove files similar to {p}",
        "change the name of {p} then run it",
        "change the permissions of the parent of {p}",
    ],
}
STEMS = (
    ("frost", "river bend", "雪山", "grå sten"),
    ("birch", "forest path", "여름", "são luís"),
)
if __name__ == "__main__":
    slot_second.build(Path(sys.argv[1]), FORMS, NEG, STEMS, third=True, fourth=True)
