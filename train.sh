#!/bin/zsh
set -eu
set -o pipefail
source .venv/bin/activate
mkdir -p artifacts/v3
if [[ ${1:-} == small ]]; then
  mkdir -p artifacts/{small,small-base}
  base=$(python -c 'from huggingface_hub import snapshot_download; print(snapshot_download("Qwen/Qwen2.5-0.5B-Instruct",revision="7ae557604adf67be50417f59c2c2f167def9a775",allow_patterns=["*.json","*.txt","model.safetensors","LICENSE"]))')
  echo "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe  $base/model.safetensors" | shasum -a 256 -c -
  echo "$base" > artifacts/small/base
  variants=(small)
else
  base=$(python -c 'from huggingface_hub import snapshot_download; print(snapshot_download("Qwen/Qwen2.5-1.5B-Instruct",revision="989aa7980e4cf806f80c7fef2b1adb7bc71aa306",allow_patterns=["*.json","*.txt","model.safetensors"],local_files_only=True))')
  echo "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee  $base/model.safetensors" | shasum -a 256 -c -
echo "$base" > artifacts/base
  variants=(from-v3 fresh)
fi
if [[ ${1:-} == external || ${1:-} == small ]]; then
  if [[ ${1:-} == external || ! -f artifacts/external/train.jsonl ]]; then
    python -c 'from dataset import external_data; external_data()'
  fi
  echo '4c82a5bbb7f8e5954b9ecd258db31f4397ba3844f8644467e145783f064e288b  artifacts/external/train.jsonl' | shasum -a 256 -c -
  rows=$(wc -l < artifacts/external/train.jsonl)
  (( rows == 1392 )) || exit 1
  for variant in "${variants[@]}"; do
    run=artifacts/$variant
    mkdir -p "$run"
    [[ -f "$run/.fused" ]] && continue
    extra=()
    if [[ $variant == from-v3 ]]; then
      extra=(--resume-adapter-file artifacts/v3/selected/adapters.safetensors)
    fi
    if [[ ! -f "$run/.trained" ]]; then
      mlx_lm.lora --model "$base" --train --data artifacts/external --adapter-path "$run/selected" \
        "${extra[@]}" --num-layers 8 --batch-size 8 --iters 174 --learning-rate 0.00002 \
        --seed 1042 --mask-prompt --steps-per-report 10 --steps-per-eval 87 \
        --val-batches 14 --save-every 87 2>&1 | tee "$run/train.log"
      test -s "$run/selected/0000174_adapters.safetensors"
      touch "$run/.trained"
    fi
    mlx_lm.fuse --model "$base" --adapter-path "$run/selected" --save-path "$run/tuned"
    touch "$run/.fused"
  done
  exit 0
fi
if [[ ${1:-} == rounds ]]; then
  python -c 'from dataset import round_data; round_data()'
  for n in {4..9}; do
    run=artifacts/v$n
    prior=artifacts/v$((n-1))/selected/adapters.safetensors
    [[ -f "$run/.fused" ]] && continue
    if [[ ! -f "$run/.trained" ]]; then
      mlx_lm.lora --model "$base" --train --data "$run/data" --adapter-path "$run/selected" \
        --resume-adapter-file "$prior" --num-layers 8 --batch-size 16 --iters 64 \
        --learning-rate 0.00001 --seed "$((420+n))" --mask-prompt --steps-per-report 8 \
        --steps-per-eval 64 --val-batches 7 --save-every 32 2>&1 | tee "$run/train.log"
      test -s "$run/selected/0000064_adapters.safetensors"
      touch "$run/.trained"
    fi
    mlx_lm.fuse --model "$base" --adapter-path "$run/selected" --save-path "$run/tuned"
    touch "$run/.fused"
  done
  exit 0
fi
mlx_lm.lora --model "$base" --train --data data --adapter-path artifacts/v3/adapter --num-layers 8 --batch-size 8 --iters 240 --learning-rate 0.00002 --seed 42 --mask-prompt --steps-per-report 10 --steps-per-eval 60 --val-batches 14 --save-every 60 2>&1 | tee artifacts/v3/train.log
python - <<'PY'
from pathlib import Path
import re, shutil
run=Path('artifacts/v3')
log=re.sub(r'\x1b\[[0-9;]*m','',(run/'train.log').read_text())
losses={int(step):float(loss) for step,loss in re.findall(r'^\s*(\d+)\s+val\s+([0-9.]+)',log,re.M)}
steps=[60,120,180,240]
if not set(steps)<=losses.keys():
    raise SystemExit("Incomplete checkpoint metrics in artifacts/v3/train.log")
step=min(steps,key=losses.get)
selected=run/'selected'
selected.mkdir(exist_ok=True)
shutil.copyfile(run/'adapter/adapter_config.json',selected/'adapter_config.json')
shutil.copyfile(run/f'adapter/{step:07d}_adapters.safetensors',selected/'adapters.safetensors')
(selected/'step.txt').write_text(str(step)+'\n')
print(f'Selected step {step}, validation loss {losses[step]}')
PY
mlx_lm.fuse --model "$base" --adapter-path artifacts/v3/selected --save-path artifacts/v3/tuned
