#!/bin/zsh
set -eu
D=artifacts/slot2
mkdir "$D"
.venv/bin/python slot_expand.py artifacts/slot1/data "$D/data"
cp artifacts/slot1/dev.jsonl "$D/dev.jsonl"
HF_HUB_OFFLINE=1 .venv/bin/mlx_lm.lora --model "$(cat artifacts/base)" --train --data "$D/data" --adapter-path "$D/adapter" --num-layers 8 --batch-size 8 --iters 120 --learning-rate .00008 --seed 431 --mask-prompt --max-seq-length 512 --steps-per-report 10 --steps-per-eval 40 --val-batches 4 --save-every 40 --resume-adapter-file artifacts/slot1/160/adapters.safetensors
.venv/bin/python slot_second.py "$D"
for i in 40 80 120; do
 mkdir "$D/$i"
 cp "$D/adapter/$(printf %07d $i)_adapters.safetensors" "$D/$i/adapters.safetensors"
 cp "$D/adapter/adapter_config.json" "$D/$i/"
 .venv/bin/python slot_eval.py "$D/dev.jsonl" "$D/$i.jsonl" "$D/$i"
done
/bin/zsh slot_confirm.zsh "$D"
.venv/bin/python slot_report.py "$D" --second > "$D/report.json"
