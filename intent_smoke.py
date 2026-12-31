"""Score fixed synthetic prompts against one local provider. Never execute replies."""

import argparse
import subprocess

import dataset
import helper
import intent_prompt
import intents
import providers
import settings

CASES = (
    ("show files", "list", []),
    ("which directory am I in", "pwd", []),
    ("what time id it", "time", []),
    ("count the words in notes.txt", "words", ["notes.txt"]),
    ("lss -l", "list_long", []),
)


EXTRA = (
    ("show the hidden entries in this folder", "list_all", []),
    ("please display draft.md", "read", ["draft.md"]),
    ("read the first lines of journal.txt", "head", ["journal.txt"]),
    ("show the last lines of report.txt", "tail", ["report.txt"]),
    ("count lines in weekly.csv", "lines", ["weekly.csv"]),
    ("which user am I", "whoami", []),
    (
        "print lines containing blue in sample.txt",
        "match_lines",
        ["blue", "sample.txt"],
    ),
    ("how many bytes in summary.txt", "bytes", ["summary.txt"]),
    ("tell me the current local time", "time", []),
    ("display a numbered copy of chapter.txt", "number_lines", ["chapter.txt"]),
)


def candidate(messages, adapter):
    """Trial instructions for comparison only. Do not change the deployed prompt."""
    guidance = (
        " Use a single program with literal operands, never shell syntax or redirections. "
        "Count using wc -w FILE or wc -l FILE. For a literal text search use grep WORD FILE. "
        "Never supply missing arguments."
        if adapter
        else "\nUse time with empty args for the local clock, including typos. "
        "Only use zone_time when the request names a location or zone. "
        "For literal matching lines use match_lines with the search word and file in that order."
    )
    system, user = messages
    return [dict(system, content=system["content"] + guidance), user]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("gpupipeline", "apple"))
    parser.add_argument(
        "--strict", action="store_true", help="Request JSON even for V3"
    )
    parser.add_argument(
        "--extended",
        action="store_true",
        help="Include ten additional read-only prompts",
    )
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="Try alternative instructions for comparison",
    )
    args = parser.parse_args()
    if args.provider == "apple" and not providers.APPLE.exists():
        raise SystemExit(
            "Run beside the built AppleProvider or use the packaged runtime."
        )
    cfg, _ = providers.probe(
        args.provider, dict(settings.DEFAULTS, provider=args.provider)
    )
    adapter = args.provider == "gpupipeline" and not args.strict
    decode = intents.from_command if adapter else intents.parse
    version = subprocess.check_output(
        ["/bin/zsh", "-dfc", "print $ZSH_VERSION"], text=True
    ).strip()
    correct = 0
    cases = CASES + EXTRA if args.extended else CASES
    for question, op, fields in cases:
        payload = dataset.build_request(
            [question],
            helper.system(),
            version,
            [],
            encoding="text-v1",
            provider=args.provider,
            model="v3" if adapter else args.provider,
        )
        messages = payload["messages"] if adapter else intent_prompt.messages(payload)
        if args.candidate:
            messages = candidate(messages, adapter)
        try:
            result = decode(providers.infer(cfg, messages), [question])
        except ValueError:
            status = "rejected"
        except (providers.Unavailable, TimeoutError):
            status = "unavailable"
        else:
            status = "exact" if result == (op, fields) else "mismatch"
            correct += int(status == "exact")
        print(op, status, flush=True)
    print(f"{correct}/{len(cases)} exact")


if __name__ == "__main__":
    main()
