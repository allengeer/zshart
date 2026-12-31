"""Local-only inference. Probes receive settings, never request messages."""

import asyncio
from contextvars import ContextVar
import time
import http.client
import json
import os
import platform
import re
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GPU = Path.home() / "Library/Application Support/GPU Pipeline"
APPLE = ROOT / "AppleProvider"


deadline = ContextVar("inference_deadline", default=None)


def remaining():
    limit = deadline.get()
    return float("inf") if limit is None else limit - time.monotonic()


class Unavailable(Exception):
    pass


def child(command, payload=None, timeout=3):
    timeout = min(timeout, remaining())
    if timeout <= 0:
        raise Unavailable("timed out")
    try:
        return subprocess.run(
            command,
            input=json.dumps(payload) if payload is not None else "",
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=timeout,
        ).stdout.strip()
    except subprocess.TimeoutExpired:
        raise Unavailable("timed out") from None
    except subprocess.CalledProcessError as exc:
        if command[0] == str(APPLE) and exc.returncode < 0:
            raise Unavailable(
                "helper terminated by macOS. Check crash reports."
            ) from None
        if exc.returncode == 42:
            raise Unavailable("reported model mismatch") from None
        raise Unavailable("runtime or model unavailable") from None
    except OSError:
        raise Unavailable("runtime or model unavailable") from None


def trusted_socket(path):
    st = path.lstat()
    return (
        stat.S_ISSOCK(st.st_mode)
        and st.st_uid == os.getuid()
        and not st.st_mode & 0o077
    )


class ModelMismatch(Unavailable):
    pass


def verify_identity(metadata, model, location):
    allowed = {model, str(location), str(location.resolve())}
    for field in (
        "model",
        "resolved_model",
        "loaded_model",
        "runtime_model",
        "model_path",
    ):
        if metadata.get(field) and metadata[field] not in allowed:
            raise ModelMismatch("reported model mismatch")


async def gpu_worker(payload):
    from gpu_pipeline import InferenceClient

    path = Path(payload["socket"])
    if not trusted_socket(path):
        raise Unavailable("unsafe socket")
    client = InferenceClient(path, client_name="zshart")
    model = payload["model"]
    for item in await client.models():
        if item["name"] != model or remote(item):
            continue
        location = Path(item["path"])
        if (
            item["runtime"] not in ("mlx", "llama.cpp")
            or not location.is_absolute()
            or not location.exists()
        ):
            break
        verify_identity(item, model, location)
        if "messages" not in payload:
            return "ready"
        job = await client.submit(model, dict(messages=payload["messages"]))
        result = await job.result()
        verify_identity(result, model, location)
        if result.get("error") or not isinstance(result.get("output"), str):
            break
        return result["output"]
    raise Unavailable("local model unavailable")


def gpu(cfg, messages=None):
    interpreter = Path(os.getenv("GPU_PYTHON") or GPU / "venv/bin/python")
    if not interpreter.is_absolute() or not interpreter.is_file():
        raise Unavailable("GPUPipeline Python missing")
    payload = dict(socket=cfg["socket"], model=cfg["model"])
    if messages is not None:
        payload["messages"] = messages
    return child(
        [str(interpreter), "-I", str(ROOT / "providers.py"), "gpu"],
        payload,
        20 if messages else 3,
    )


def api(port, method, data=None):
    # Literal IPv4 loopback. No environment proxies, redirect handling or URL input.
    conn = http.client.HTTPConnection(
        "127.0.0.1", int(port), timeout=2 if method != "chat" else 20
    )
    try:
        conn.request(
            "GET" if data is None else "POST",
            "/api/" + method,
            body=None if data is None else json.dumps(data),
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise Unavailable("local API unavailable")
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise Unavailable("oversized API response")
        return json.loads(raw)
    finally:
        conn.close()


def remote(item):
    return (
        any(k.startswith("remote") or k == "cloud" for k in item)
        or "cloud" in item.get("name", "").lower()
    )


def local_ollama(port, name):
    info = api(port, "show", {"model": name})
    if remote(info) or "completion" not in info.get("capabilities", []):
        return False
    # Require an actual local weight blob, not a cloud alias on localhost.
    source = re.search(
        r"^FROM (/.*/blobs/sha256-[0-9a-f]{64})$", info.get("modelfile", ""), re.M
    )
    if not source:
        return False
    path = Path(source[1])
    return path.is_file() and not path.is_symlink() and path.stat().st_size > 0


def ollama_worker(payload):
    port = payload["port"]
    wanted = payload["model"]
    rows = api(port, "tags")["models"]
    names = []
    for row in rows:
        name = row["name"]
        if (
            (wanted and name != wanted)
            or remote(row)
            or not re.fullmatch(r"[a-zA-Z0-9._:/-]{1,200}", name)
        ):
            continue
        if local_ollama(port, name):
            names.append(name)
    if "messages" not in payload:
        return json.dumps(names)
    if not wanted or names != [wanted]:
        raise Unavailable("model no longer local")
    result = api(
        port, "chat", dict(model=wanted, messages=payload["messages"], stream=False)
    )
    if result.get("model") and result["model"] != wanted:
        raise ModelMismatch("reported model mismatch")
    if result.get("error") or result.get("done") is not True:
        raise Unavailable("incomplete response")
    return result["message"]["content"]


def ollama(cfg, messages=None):
    payload = dict(port=cfg["ollama_port"], model=cfg["ollama_model"])
    if messages is not None:
        payload["messages"] = messages
    return child(
        [sys.executable, "-I", str(ROOT / "providers.py"), "ollama"],
        payload,
        20 if messages else 4,
    )


def probe(name, cfg):
    if name == "gpupipeline":
        paths = (
            [Path(cfg["socket"])]
            if cfg["socket"]
            else [ROOT / "artifacts/pipeline.sock", GPU / "pipeline.sock"]
        )
        reason = "no private socket"
        for path in paths:
            try:
                if not trusted_socket(path):
                    continue
                candidate = dict(cfg, socket=str(path))
                if gpu(candidate) == "ready":
                    return candidate, []
            except OSError:
                continue
            except Unavailable as exc:
                reason = str(exc)
        raise Unavailable(reason)
    if name == "apple":
        if platform.machine() != "arm64" or platform.system() != "Darwin":
            raise Unavailable("unsupported platform")
        if not APPLE.is_file():
            raise Unavailable("helper missing. Reinstall the Zshart cask.")
        if not os.access(APPLE, os.X_OK):
            raise Unavailable("helper is not executable")
        if child([str(APPLE), "probe"]) != "ready":
            raise Unavailable("Apple Intelligence unavailable")
        return cfg, []
    if name != "ollama":
        raise Unavailable("unknown provider")
    names = json.loads(ollama(cfg))
    if not names:
        raise Unavailable("no verified local completion model")
    return cfg, names


def discover(cfg):
    reasons = []
    order = (
        ("gpupipeline", "apple", "ollama")
        if cfg["provider"] == "auto"
        else (cfg["provider"],)
    )
    for name in order:
        try:
            candidate, choices = probe(name, cfg)
            return dict(candidate, provider=name), choices, reasons
        except Unavailable as exc:
            reasons.append(f"{name}: {exc}")
    return None, [], reasons


def infer(cfg, messages):
    if cfg["provider"] == "gpupipeline":
        return gpu(cfg, messages)
    if cfg["provider"] == "apple":
        return child([str(APPLE), "infer"], messages, 20)
    if cfg["provider"] == "ollama":
        return ollama(cfg, messages)
    raise Unavailable("no provider")


if __name__ == "__main__":
    request = json.load(sys.stdin)
    try:
        answer = (
            asyncio.run(gpu_worker(request))
            if sys.argv[1] == "gpu"
            else ollama_worker(request)
        )
    except ModelMismatch:
        sys.exit(42)
    if not isinstance(answer, str):
        sys.exit(1)
    print(answer)
