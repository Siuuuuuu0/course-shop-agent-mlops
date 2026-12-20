from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
from pathlib import Path

from eval.evaluate import evaluate
from pipeline.prepare import prepare
from pipeline.publish import publish
from pipeline.validate import validate


def git_revision() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "uncommitted"


def log_mlflow(model: str, lineage: dict, report: dict, validation: dict, report_path: Path) -> str:
    try:
        import mlflow
    except ImportError:
        return "mlflow-not-installed"
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "./mlruns"))
    mlflow.set_experiment("course-shop-agent")
    with mlflow.start_run(run_name=model) as run:
        mlflow.log_params(
            {
                "model_kind": model,
                "model_version": report["model_version"],
                "eval_version": lineage["eval_version"],
                "logic_version": lineage.get("features_version", lineage.get("prompt_version", "")),
                "quality_threshold": validation["threshold"],
                "python": platform.python_version(),
                "git_revision": git_revision(),
            }
        )
        mlflow.log_metrics(
            {
                "success_rate": report["success_rate"],
                "latency_ms_mean": report["latency_ms_mean"],
                "quality_gate_passed": float(validation["passed"]),
                "input_tokens_total": report.get("input_tokens_total", 0),
                "output_tokens_total": report.get("output_tokens_total", 0),
            }
        )
        mlflow.set_tags({"eval_sha256": lineage["eval_sha256"], "logic_sha256": lineage.get("training_sha256", lineage.get("prompt_sha256", ""))})
        mlflow.log_artifact(str(report_path), artifact_path="evaluation")
        return run.info.run_id


def run(model: str, threshold: float, output_root: Path) -> dict:
    lineage = prepare(Path("eval/cases.jsonl"), Path("data/intent_train.jsonl"), model)
    run_dir = output_root / "runs" / model
    run_dir.mkdir(parents=True, exist_ok=True)
    report = evaluate(model, Path("eval/cases.jsonl"), repeats=3, trace_dir=run_dir / "traces")
    validation = validate(report, threshold)
    report_path = run_dir / "evaluation.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    run_id = log_mlflow(model, lineage, report, validation, report_path)
    summary = {"lineage": lineage, "evaluation": report, "validation": validation, "mlflow_run_id": run_id}
    if validation["passed"]:
        summary["manifest"] = str(publish(report, lineage, validation, output_root / "published" / model))
    summary_path = run_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if model == "llm" and validation["passed"] and run_id != "mlflow-not-installed":
        from pipeline.registry import register_selected

        summary["registry"] = register_selected(summary_path)
        manifest_path = Path(summary["manifest"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["registry"] = summary["registry"]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="prepare -> evaluate -> validate -> publish")
    parser.add_argument("--model", choices=["baseline", "candidate", "llm"], required=True)
    parser.add_argument("--threshold", type=float, default=float(os.getenv("QUALITY_THRESHOLD", "0.80")))
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    summary = run(args.model, args.threshold, args.output)
    print(json.dumps({
        "model": args.model,
        "success_rate": summary["evaluation"]["success_rate"],
        "passed": summary["validation"]["passed"],
        "mlflow_run_id": summary["mlflow_run_id"],
        "manifest": summary.get("manifest"),
    }, ensure_ascii=False, indent=2))
    return 0 if summary["validation"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

