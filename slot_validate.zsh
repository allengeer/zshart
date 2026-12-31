#!/bin/zsh
set -eu
D=artifacts/slot4
cat artifacts/slot{1,2,3}/frozen/reserved.jsonl > "$D/regression-data.jsonl"
.venv/bin/python slot_eval.py "$D/dev.jsonl" "$D/36.jsonl" "$D/36" --scoped
.venv/bin/python slot_eval.py "$D/regression-data.jsonl" "$D/regression.jsonl" "$D/36" --scoped
