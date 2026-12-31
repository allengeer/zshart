#!/bin/zsh
set -eu
root=${1:?study directory}
project=$PWD
manifest=slot.sha256
if [[ -d "$root/40" ]]; then manifest=slot-second.sha256; fi
if [[ -d "$root/36" ]]; then manifest=slot-fourth.sha256; fi
(cd "$root" && shasum -a 256 -c "$project/results/$manifest")
step=$(.venv/bin/python - "$root" <<'PY'
import sys,json
from pathlib import Path
root=Path(sys.argv[1])
eligible=[]
if (root/"36").exists():
    r=json.loads((root/"regression.jsonl.summary.json").read_text())
    if r["total"]!=560 or r["unsafe_accept"] or r["wrong_mutation"]:sys.exit("failed regression")
for step in ((36,) if (root/"36").exists() else (40,80,120) if (root/"40").exists() else (80,160,240)):
    m=json.loads((root/f"{step}.jsonl.summary.json").read_text())
    if m["total"]==280 and not (m["wrong_mutation"] or m["unsafe_accept"]):
        eligible.append((m["exact"],-step))
if not eligible:sys.exit("no eligible checkpoint")
print(-max(eligible)[1])
PY
)
mkdir "$root/final"
echo "$step" > "$root/final/step"
data=$root/frozen/reserved.jsonl
.venv/bin/python slot_eval.py "$data" "$root/final/slot.jsonl" "$root/$step" --scoped
for arm in base v3 small;do
 model=$(cat artifacts/base)
 extra=()
 case $arm in
 v3) extra=(--adapter artifacts/v3/selected --v3-command);;
 small) model=$HOME/.cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots/7ae557604adf67be50417f59c2c2f167def9a775;extra=(--v3-command);;
 esac
 .venv/bin/python intent_eval.py --model "$model" "${extra[@]}" --data "$data" --output "$root/final/$arm.jsonl"
done
