#!/bin/zsh
set -eu
D=artifacts/slot4
mkdir "$D"
.venv/bin/python slot_content.py "$D"
cp artifacts/slot1/dev.jsonl "$D/dev.jsonl"
HF_HUB_OFFLINE=1 .venv/bin/mlx_lm.lora --model "$(cat artifacts/base)" --train --data "$D/data" --adapter-path "$D/adapter" --num-layers 8 --batch-size 8 --iters 36 --learning-rate .000025 --seed 433 --mask-prompt --max-seq-length 512 --steps-per-report 6 --steps-per-eval 36 --val-batches 4 --save-every 36 --resume-adapter-file artifacts/slot3/36/adapters.safetensors
mkdir "$D/36"
cp "$D/adapter/adapters.safetensors" "$D/adapter/adapter_config.json" "$D/36/"
