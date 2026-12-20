from __future__ import annotations

import json
from pathlib import Path


def publish(report: dict, lineage: dict, validation: dict, output_dir: Path) -> Path:
    if not validation["passed"]:
        raise ValueError("Quality gate failed; publish is forbidden")
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.json"
    payload = {
        "release": report["model_version"],
        "model_kind": report["model_kind"],
        "lineage": lineage,
        "quality_gate": validation,
        "rollback_to": "candidate-v1" if report["model_kind"] == "llm" else "baseline-v1",
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path

