# Start an isolated GPUPipeline evaluation server from the repository root.
set -eu
umask 077
(( $# == 3 )) && [[ -d $2 && -d $3 ]] || {
  print -u2 'Usage: zsh serve_slots.zsh NEW_DIRECTORY SLOT_MODEL V3_MODEL'
  exit 2
}
root=${1:a}
mkdir "$root"
export HF_HUB_OFFLINE=1 MLX_LM_SERVER=$PWD/.venv/bin/mlx_lm.server HF_HOME=$root/hf
mkdir -p "$HF_HOME/hub"
.venv/bin/python - "$root" "${2:A}" "${3:A}" <<'PY'
from pathlib import Path
import json, sys
root, slot, v3 = sys.argv[1:]
models = [dict(name=name, runtime="mlx", path=path, memory_bytes=4000000000,
               temperature=0, max_tokens=96)
          for name, path in [('slot-v1', slot), ('v3', v3)]]
(Path(root)/'config.json').write_text(json.dumps(dict(memory_budget_bytes=6500000000, models=models)))
PY
exec "${GPU_PYTHON:-$HOME/Library/Application Support/GPU Pipeline/venv/bin/python}" -m gpu_pipeline --config "$root/config.json" --socket "$root/private.sock" serve
