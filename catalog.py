import json
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
a = root / "artifacts"
os.umask(0o077)
os.environ["HF_HOME"] = str(a / "hf")
os.environ["HF_HUB_CACHE"] = str(a / "hf/hub")
os.environ["HF_HUB_OFFLINE"] = "1"
(a / "hf/hub").mkdir(parents=True, exist_ok=True)
a.mkdir(exist_ok=True)
a.chmod(0o700)
paths = {"base": (a / "base").read_text().strip()}
if (a / "coder-raw/base").exists():
    paths["coder-raw"] = (a / "coder-raw/base").read_text().strip()
if (a / "small/base").exists():
    paths["small-base"] = (a / "small/base").read_text().strip()
for alias in (
    "v2",
    "v3",
    *(f"v{i}" for i in range(4, 10)),
    "fresh",
    "from-v3",
    "small",
):
    if (a / alias / "tuned/model.safetensors").is_file() and (
        alias in {"v2", "v3"} or (a / alias / ".fused").exists()
    ):
        paths[alias] = a / alias / "tuned"
if "fresh" in paths:
    paths["large-control"] = paths["fresh"]
paths["tuned"] = a / "tuned" if (a / "tuned").exists() else a / "v3/tuned"
models = [
    dict(
        name=name,
        runtime="mlx",
        path=str(path),
        memory_bytes=4000000000,
        temperature=0,
        max_tokens=json.loads((Path(path) / "config.json").read_text())[
            "max_position_embeddings"
        ],
    )
    for name, path in paths.items()
]
if gguf := os.getenv("ZSHART_SHELLPER"):
    if not Path(gguf).is_file():
        raise FileNotFoundError(gguf)
    # Keep the system and user messages intact and prefill an empty reasoning block.
    template = a / "shellper/no-think.jinja"
    template.parent.mkdir(exist_ok=True)
    template.write_text(
        "{%- for m in messages -%}\n{{- '<|im_start|>' + m['role'] + '\\n' + m['content'] + '<|im_end|>\\n' -}}\n{%- endfor -%}\n{%- if add_generation_prompt -%}\n{{- '<|im_start|>assistant\\n<think>\\n\\n</think>\\n\\n' -}}\n{%- endif -%}\n"
    )
    default = os.getenv("ZSHART_SHELLPER_DEFAULT") == "1"
    if not default:
        os.environ.update(
            LLAMA_ARG_CHAT_TEMPLATE_FILE=str(template),
            LLAMA_ARG_REASONING="off",
        )
    models.append(
        dict(
            name="shellper-default" if default else "shellper",
            runtime="llama.cpp",
            path=gguf,
            memory_bytes=1000000000,
            temperature=0,
            max_tokens=-1,
            context_size=0,
            gpu_layers=99,
            chat_template_kwargs=None if default else {"enable_thinking": False},
        )
    )
config = a / "config.json"
config.write_text(json.dumps(dict(models=models, memory_budget_bytes=6500000000)))
os.environ["MLX_LM_SERVER"] = str(root / ".venv/bin/mlx_lm.server")
python = os.environ.get(
    "GPU_PYTHON",
    str(Path.home() / "Library/Application Support/GPU Pipeline/venv/bin/python"),
)
if os.getenv("ZSHART_BENCHMARK_TIMEOUT") == "1":
    if sys.argv[1:] != ["--benchmark-worker"]:
        os.execv(python, [python, str(Path(__file__).resolve()), "--benchmark-worker"])
    import asyncio

    from gpu_pipeline import service

    if os.getenv("ZSHART_LINE_STOP") == "1":
        # Process-local option for the single-line benchmark, never the shared service.
        from gpu_pipeline import runtimes

        original_http = runtimes._http_json

        def line_http(url, payload=None, token=None, timeout=3.0):
            if url.endswith("/chat/completions") and payload:
                payload = dict(payload, stop=["\n"])
            return original_http(url, payload, token, timeout)

        runtimes._http_json = line_http

    class TimedBackend(service.LocalRuntimeBackend):
        """Release only this private runtime when the interactive deadline expires."""

        async def infer(self, model, context):
            try:
                return await asyncio.wait_for(super().infer(model, context), 20)
            except asyncio.TimeoutError:
                await self.unload_model(model)
                raise TimeoutError(
                    "Interactive inference timeout (20 seconds)"
                ) from None

    service.LocalRuntimeBackend = TimedBackend
    asyncio.run(service.run_service(config, a / "pipeline.sock"))
    sys.exit()

os.execv(
    python,
    [
        python,
        "-m",
        "gpu_pipeline",
        "--config",
        str(config),
        "--socket",
        str(a / "pipeline.sock"),
        "serve",
    ],
)
