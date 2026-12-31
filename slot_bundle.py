"""Build a local research bundle only after replaying the fourth round."""

import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import slot_report
from intent_study import sha


def bundle(root, destination):
    report = slot_report.report(root, fourth=True)
    if not all(report["checks"].values()):
        raise ValueError("confirmation failed")
    if json.loads(json.dumps(report)) != json.loads(Path("results/slot-fourth.json").read_text()):
        raise ValueError("published results differ")
    base = Path(Path("artifacts/base").read_text().strip())
    identity = json.loads(Path("results/shadow-models.json").read_text())["models"][
        "base"
    ]
    if (
        base.name != identity["revision"]
        or sha(base / "model.safetensors") != identity["files"]["model.safetensors"]
    ):
        raise ValueError("wrong base")
    folder = root / "36"
    cfg = json.loads((folder / "adapter_config.json").read_text())
    for key in ("model", "data", "adapter_path", "resume_adapter_file"):
        cfg.pop(key, None)
    with ZipFile(destination, "x", ZIP_DEFLATED) as out:
        out.writestr("adapter/SCOPED", "required")
        out.writestr("adapter/adapter_config.json", json.dumps(cfg, indent=2))
        out.write(folder / "adapters.safetensors", "adapter/adapters.safetensors")
        for name in (
            "slot_model.py",
            "slot_scope.py",
            "slot_eval.py",
            "intents.py",
            "intent_prompt.py",
            "intent_training.py",
            "intent_eval.py",
            "dataset.py",
            "policy.py",
            "results/slot-fourth.json",
            "results/slot-study.md",
        ):
            out.write(name)
        out.writestr(
            "README.txt",
            "Offline research only. This is not a V3 drop-in adapter. Use the scoped slot decoder and existing Zshart validation and approval policy. See results/slot-study.md. No model outputs should be executed directly.\n",
        )
    with ZipFile(destination) as z, tempfile.TemporaryDirectory() as tmp:
        if (
            z.testzip()
            or sha(Path(z.extract("adapter/adapters.safetensors", tmp)))
            != report["adapter_sha256"]
        ):
            raise ValueError("archive mismatch")
    print(sha(destination))


if __name__ == "__main__":
    bundle(Path("artifacts/slot4"), Path("artifacts/zshart-slot-mlx.zip"))
