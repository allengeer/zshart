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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("gpupipeline", "apple"))
    parser.add_argument(
        "--strict", action="store_true", help="Request JSON even for V3"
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
    for question, op, fields in CASES:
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
    print(f"{correct}/{len(CASES)} exact")


if __name__ == "__main__":
    main()
