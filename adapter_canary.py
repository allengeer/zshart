"""Rehearse alias replacement on disk using isolated MLX loads. No service changes."""

import json
import os
import tempfile
from pathlib import Path

import dataset
import intent_prompt
import intents
import providers
from intent_study import sha


def rehearse(base, folders, hashes, predict):
    with tempfile.TemporaryDirectory() as home:
        alias = Path(home) / "canary"

        def select(name):
            target = folders[name].resolve(strict=True)
            if sha(target / "adapters.safetensors") != hashes[name]:
                raise ValueError("unverified weights")
            pending = alias.with_suffix(".next")
            pending.symlink_to(target, target_is_directory=True)
            pending.replace(alias)
            resolved = alias.resolve(strict=True)
            providers.verify_identity({"model_path": str(resolved)}, alias.name, target)
            if resolved != target:
                raise ValueError("alias mismatch")
            return predict(base, resolved, name)

        before = select("v3")
        try:
            trial = select("fresh")
        finally:
            after = select("v3")
            if before != after:
                raise ValueError("rollback changed the canary response")
        return {
            "restored": True,
            "v3_pwd": before == "pwd",
            "candidate_pwd": trial == "pwd",
        }


def predict(base, folder, name):
    from mlx_lm import generate, load

    model, tokenizer = load(
        str(base), adapter_path=str(folder), trust_remote_code=False
    )
    request = "print working directory"
    payload = dataset.build_request(
        [request],
        "macOS 26.2",
        "5.9",
        [],
        encoding="text-v1",
        provider="gpupipeline",
        model="v3",
    )
    messages = payload["messages"] if name == "v3" else intent_prompt.messages(payload)
    tokens = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True
    )
    raw = generate(model, tokenizer, prompt=tokens, max_tokens=96)
    decoder = intents.from_command if name == "v3" else intents.parse
    try:
        return decoder(raw, request)[0]
    except ValueError:
        return "rejected"


if __name__ == "__main__":
    os.environ["HF_HUB_OFFLINE"] = "1"
    base = Path(Path("artifacts/base").read_text().strip())
    hashes = json.loads(Path("results/intent-pilot-manifest.json").read_text())[
        "weights_sha256"
    ]
    if sha(base / "model.safetensors") != hashes["base"]:
        raise ValueError("wrong base")
    folders = {
        "fresh": Path("artifacts/intent-study/fresh/adapter"),
        "v3": Path("artifacts/v3/selected"),
    }
    result = rehearse(base, folders, hashes, predict)
    print(json.dumps(result))
    if not result["v3_pwd"]:
        raise SystemExit("V3 failed the pwd canary")
