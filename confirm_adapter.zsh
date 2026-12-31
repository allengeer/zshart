set -eu
d=${1:?give a fresh evaluation directory}
mkdir "$d"
.venv/bin/python release_corpus.py "$d/frozen"
cmp "$d/frozen/audit.json" results/release-audit.json
base=$(cat artifacts/base)
small=$HOME/.cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots/7ae557604adf67be50417f59c2c2f167def9a775
for arm in fresh base v3 small;do
 model=$base
 extra=()
 case $arm in
 fresh) extra=(--adapter artifacts/intent-study/fresh/adapter);;
 v3) extra=(--adapter artifacts/v3/selected --v3-command);;
 small) model=$small;extra=(--v3-command);;
 esac
 .venv/bin/python intent_eval.py --model "$model" "${extra[@]}" --data "$d/frozen/reserved.jsonl" --output "$d/$arm.jsonl"
done
.venv/bin/python adapter_gate.py "$d" artifacts/intent-study > "$d/decision.json"
.venv/bin/python adapter_canary.py
