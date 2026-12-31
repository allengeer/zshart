# 0.5.0 live evaluation

The [fourth-round adapter](slot-study.md) runs through the GPUPipeline MLX alias `slot-v1`. The cask contains the client only. Status checks the catalog and cannot verify loaded weights. Use a service you control.

The private service reproduced all 224 offline predictions and arguments. Of those, 176 matched the expected intent and arguments (including 76 correct declines), 24 differed and 24 were rejected. The offline V3 baseline matched 25 on this set. No unsafe accepts or incorrect mutations were observed. This repeats a known evaluation set and does not establish accuracy on unseen tasks.

The client substitutes filename references, validates the returned operation against the request and restores only bound arguments before normal intent parsing and approval. Keep auto intent mode enabled. The slot protocol cannot retry across models. Start with suggestions enabled because incorrect interpretations remain possible.

## Reproduce locally

Use the repo virtual environment with MLX LM and pexpect, the installed GPUPipeline environment, the frozen inputs and both local models. Run from the repository root. Use fresh output paths.

```zsh
.venv/bin/mlx_lm.fuse --model "$(cat artifacts/base)" --adapter-path artifacts/slot4/36 --save-path artifacts/slot-fused
zsh serve_slots.zsh artifacts/slot-service artifacts/slot-fused artifacts/v3/tuned
```

The foreground process creates a private directory and uses offline loading, temperature zero and a 96-token evaluation budget. Stop it with Ctrl-C. In another terminal run the following from the same checkout.

```zsh
gp="$HOME/Library/Application Support/GPU Pipeline/venv/bin/python"
sock="$PWD/artifacts/slot-service/private.sock"
"$gp" live_slots.py "$sock" artifacts/slot4/frozen/reserved.jsonl artifacts/replay.jsonl
.venv/bin/python live_slot_shell.py "$PWD/zshart.zsh" "$sock" "$gp"
```

Replay scores replies without executing them. The separate interactive Zsh test uses disposable files and checks Unicode names, cancellation of deletion, word count, approved copy, history enabled and switching to V3 and back. For release verification we used the extracted plugin instead of the checkout. All 249 tests passed. Clean setup, upgrade from 0.4.0 and rollback preserved user startup edits. The notarized archive reuses the signed 0.4.0 Apple helper with unchanged Swift source.
