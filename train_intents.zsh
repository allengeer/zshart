#!/bin/zsh
# Run from the checkout. All model inputs are local, all outputs are new.
set -eu
set -o pipefail
export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
root=${1:-artifacts/intent-study}
base=$(<artifacts/base)
prior=artifacts/v3/selected/adapters.safetensors
[[ -s "$root/data/train.jsonl" && -s "$root/data/valid.jsonl" ]]
print -r -- "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee  $base/model.safetensors" | shasum -a 256 -c -
print -r -- "d82e2ed0f07bcc1a0674a1096f1230212ef129e07ab881c180176d7efed0fc11  $prior" | shasum -a 256 -c -
for arm in fresh continued; do
  out="$root/$arm"
  mkdir "$out"
  extra=()
  if [[ $arm == continued ]]; then
    extra=(--resume-adapter-file "$prior")
  fi
  .venv/bin/mlx_lm.lora --model "$base" --train --data "$root/data" \
    --adapter-path "$out/adapter" --num-layers 8 --batch-size 4 --iters 48 \
    --learning-rate 0.00008 --seed 430 --mask-prompt --max-seq-length 768 \
    --steps-per-report 4 --steps-per-eval 48 --val-batches 2 --save-every 48 \
    "${extra[@]}" 2>&1 | tee "$out/train.log"
  test -s "$out/adapter/0000048_adapters.safetensors"
  shasum -a 256 "$out/adapter/adapters.safetensors" > "$out/weights.sha256"
done
