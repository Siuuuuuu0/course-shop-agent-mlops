from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.evaluate import evaluate
from pipeline.prepare import prepare
from pipeline.publish import publish
from pipeline.validate import validate


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_step(step: str, model: str, threshold: float, run_dir: Path) -> dict:
    lineage_path = run_dir / "lineage.json"
    evaluation_path = run_dir / "evaluation.json"
    validation_path = run_dir / "validation.json"
    if step == "prepare":
        result = prepare(Path("eval/cases.jsonl"), Path("data/intent_train.jsonl"), model)
        write_json(lineage_path, result)
    elif step == "evaluate":
        result = evaluate(model, Path("eval/cases.jsonl"), repeats=3, trace_dir=run_dir / "traces")
        write_json(evaluation_path, result)
    elif step == "validate":
        result = validate(json.loads(evaluation_path.read_text(encoding="utf-8")), threshold)
        write_json(validation_path, result)
        if not result["passed"]:
            raise SystemExit(2)
    elif step == "publish":
        report = json.loads(evaluation_path.read_text(encoding="utf-8"))
        lineage = json.loads(lineage_path.read_text(encoding="utf-8"))
        validation = json.loads(validation_path.read_text(encoding="utf-8"))
        manifest_path = publish(report, lineage, validation, run_dir / "published")
        result = {"manifest": str(manifest_path), "model": model, "success_rate": report["success_rate"]}
        write_json(run_dir / "summary.json", result)
    else:
        raise ValueError(f"Unknown step: {step}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["prepare", "evaluate", "validate", "publish"])
    parser.add_argument("--model", choices=["baseline", "candidate", "llm"], required=True)
    parser.add_argument("--threshold", type=float, default=0.80)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run_step(args.step, args.model, args.threshold, args.run_dir), ensure_ascii=False))


if __name__ == "__main__":
    main()
