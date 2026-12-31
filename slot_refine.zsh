#!/bin/zsh
set -eu
D=artifacts/slot3
mkdir "$D"
.venv/bin/python slot_transfer.py "$D"
cp artifacts/slot1/dev.jsonl "$D/dev.jsonl"
HF_HUB_OFFLINE=1 .venv/bin/mlx_lm.lora --model "$(cat artifacts/base)" --train --data "$D/data" --adapter-path "$D/adapter" --num-layers 8 --batch-size 8 --iters 36 --learning-rate .000025 --seed 432 --mask-prompt --max-seq-length 512 --steps-per-report 6 --steps-per-eval 36 --val-batches 4 --save-every 36 --resume-adapter-file artifacts/slot2/120/adapters.safetensors
mkdir "$D/36"
cp "$D/adapter/adapters.safetensors" "$D/adapter/adapter_config.json" "$D/36/"
.venv/bin/python slot_eval.py "$D/dev.jsonl" "$D/36.jsonl" "$D/36"
.venv/bin/python slot_eval.py artifacts/slot2/frozen/reserved.jsonl "$D/regression.jsonl" "$D/36"
.venv/bin/python slot_third.py "$D"
/bin/zsh slot_confirm.zsh "$D"
.venv/bin/python slot_report.py "$D" --third > "$D/report.json"
