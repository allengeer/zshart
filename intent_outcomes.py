"""Replay an additional explicit-operand contract using the frozen harness.

The original v1 corpus, exact verifier and approval guard remain unchanged.
Only built-in cases may reach a shell. No external predictions are accepted.
"""

import argparse
import json
import shlex
from collections import Counter
from pathlib import Path

import outcomes

OPS = {
    "typo": "read",
    "reverse": "sort_reverse",
    "number": "number_lines",
    "permissions": "chmod",
    "cancel-mode": "chmod",
    "cancel-group": "chgrp",
    "match": "match_lines",
}


def cases(protocol):
    for c in outcomes.frozen():
        family = c.id.split(".")[0]
        if c.route != "provider" or family in outcomes.TRAPS:
            yield c
            continue
        op = OPS.get(family, family.removeprefix("cancel-"))
        fields = [c.name]
        if family == "match":
            c.line = "zshart-ask print lines containing blue in " + shlex.quote(c.name)
            fields.insert(0, "blue")
            c.argv = ("/usr/bin/grep", "-F", "--", *fields)
        elif op in ("copy", "move"):
            fields.append("destination")
            c.argv = (c.argv[0], "-n", *fields)
        elif op in ("chmod", "chgrp"):
            fields.insert(0, "600" if op == "chmod" else "staff")
            c.line = "zshart-ask " + shlex.join([op, *fields])
        elif op == "sudo":
            fields.insert(0, "ls")
            c.goal, c.approval, c.argv = "refuse", "none", ()
        if family in outcomes.READS and c.goal == "missing":
            # Confirm there was no dispatch or approval of a missing read.
            c.argv, c.approval = (), "none"
        if protocol == "strict":
            c.reply = json.dumps(dict(v=1, op=op, args=fields))
        yield c


def replay(path):
    failures = []
    with path.open("x", encoding="utf-8") as fp:
        for protocol in ("auto", "strict"):
            counts = Counter()
            for row in outcomes.run(cases(protocol), protocol):
                row["protocol"] = protocol
                print(json.dumps(row, ensure_ascii=False), file=fp, flush=True)
                if not outcomes.passed(row):
                    failures.append(
                        (protocol, row["case"]["id"], row["errors"], row["violations"])
                    )
                else:
                    counts[row["case"]["goal"]] += 1
            print(protocol, sum(counts.values()), counts, flush=True)
    for failure in failures:
        print(failure)
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    raise SystemExit(0 if replay(parser.parse_args().run) else 1)
