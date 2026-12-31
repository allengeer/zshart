#!/bin/zsh
# Use a new study directory. The previous confirmation now serves as regression data.
set -eu
D=${1:?new study directory}
mkdir "$D"
.venv/bin/python intent_training.py "$D/pilot"
.venv/bin/python release_corpus.py "$D/previous"
.venv/bin/python intent_challenges.py "$D/challenges.jsonl"
cat "$D/pilot/valid.jsonl" "$D/previous/reserved.jsonl" "$D/challenges.jsonl" > "$D/dev.jsonl"
.venv/bin/python slot_holdout.py "$D/frozen"
.venv/bin/python slot_model.py "$D/data"
HF_HUB_OFFLINE=1 .venv/bin/mlx_lm.lora --model "$(cat artifacts/base)" --train --data "$D/data" --adapter-path "$D/adapter" --num-layers 8 --batch-size 8 --iters 240 --learning-rate .00015 --seed 430 --mask-prompt --max-seq-length 512 --steps-per-report 10 --steps-per-eval 80 --val-batches 4 --save-every 80
for i in 80 160 240; do
 mkdir "$D/$i"
 cp "$D/adapter/$(printf %07d $i)_adapters.safetensors" "$D/$i/adapters.safetensors"
 cp "$D/adapter/adapter_config.json" "$D/$i/"
 .venv/bin/python slot_eval.py "$D/dev.jsonl" "$D/$i.jsonl" "$D/$i"
done
/bin/zsh slot_confirm.zsh "$D"
.venv/bin/python slot_report.py "$D" > "$D/report.json"
