"""Score the local GPUPipeline alias as data without executing any replies."""

import argparse
import asyncio
import json
import tempfile
import time
from contextlib import chdir
from pathlib import Path

import intent_eval
import providers
import slot_model
import slot_scope


async def replay(socket, data, out):
    socket = socket.resolve()
    if not providers.trusted_socket(socket):
        raise ValueError("private socket required")
    rows = []
    start = time.monotonic()
    samples = data.read_text().splitlines()
    with out.open("x") as fp, tempfile.TemporaryDirectory() as tmp, chdir(tmp):
        for i, line in enumerate(samples):
            messages = json.loads(line)["messages"]
            masked, slots = slot_model.encode(messages)
            raw = await asyncio.wait_for(
                providers.gpu_worker(
                    {"socket": str(socket), "model": "slot-v1", "messages": masked}
                ),
                30,
            )
            try:
                restored = slot_scope.restore(raw, masked, slots)
            except ValueError:
                restored = ""
            row = intent_eval.score(messages, restored)
            row.update(index=i, wire=raw)
            rows.append(row)
            print(json.dumps(row), file=fp, flush=True)
    print(json.dumps(dict(intent_eval.totals(rows), elapsed=time.monotonic() - start)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("socket", "data", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    asyncio.run(replay(args.socket, args.data, args.out))
