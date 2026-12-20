from __future__ import annotations

import argparse
import json
import os
import tempfile
from dataclasses import replace
from pathlib import Path

import mlflow
import mlflow.pyfunc
from mlflow.tracking import MlflowClient

from app.config import Settings
from app.llm_agent import LLMSupportAgent

MODEL_NAME = "course-shop-llm-agent"


class CourseShopLLMModel(mlflow.pyfunc.PythonModel):
    def __init__(self, model_id: str, max_steps: int, max_tokens: int):
        self.model_id = model_id
        self.max_steps = max_steps
        self.max_tokens = max_tokens

    def load_context(self, context) -> None:
        self._temporary_directory = tempfile.TemporaryDirectory(prefix="course-shop-registry-")
        work_dir = Path(self._temporary_directory.name)
        settings = replace(
            Settings(),
            llm_model=self.model_id,
            max_agent_steps=self.max_steps,
            max_agent_tokens=self.max_tokens,
            database_path=work_dir / "shop.db",
            log_path=work_dir / "requests.jsonl",
            trace_dir=work_dir / "traces",
            shop_sql_path=Path(context.artifacts["shop_sql"]),
            rules_path=Path(context.artifacts["rules"]),
            courses_path=Path(context.artifacts["courses"]),
        )
        self.agent = LLMSupportAgent(settings)

    def predict(self, context, model_input):
        rows = model_input.to_dict(orient="records")
        results = []
        for row in rows:
            value = row.get("email")
            email = value if isinstance(value, str) and value else None
            token = row.get("confirmation_token")
            token = token if isinstance(token, str) and token else None
            result = self.agent.run(
                message=str(row.get("message") or ""),
                email=email,
                confirm=row.get("confirm") is True,
                confirmation_token=token,
            )
            results.append(json.dumps(result.to_dict(), ensure_ascii=False))
        return results


def register_selected(summary_path: Path, model_name: str = MODEL_NAME) -> dict:
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if not summary["validation"]["passed"] or summary["evaluation"]["model_kind"] != "llm":
        raise ValueError("Only a validated LLM run can be registered")
    run_id = summary["mlflow_run_id"]
    if run_id == "mlflow-not-installed":
        raise ValueError("MLflow run is required for Registry")
    lineage = summary["lineage"]
    settings = Settings()
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "./mlruns"))
    client = MlflowClient()
    client.get_run(run_id)
    versions = client.search_model_versions(f"name='{model_name}'")
    existing = next((version for version in versions if version.run_id == run_id), None)
    if existing is None:
        wrapper = CourseShopLLMModel(
            lineage["model_id"], settings.max_agent_steps, settings.max_agent_tokens,
        )
        with mlflow.start_run(run_id=run_id):
            mlflow.pyfunc.log_model(
                artifact_path="agent_wrapper",
                python_model=wrapper,
                artifacts={
                    "shop_sql": str(Path("shop.sql").resolve()),
                    "rules": str(Path("rules.md").resolve()),
                    "courses": str(Path("courses.md").resolve()),
                },
                code_paths=["app", "pipeline"],
                pip_requirements=["mlflow==2.19.0", "python-dotenv==1.2.4"],
                registered_model_name=model_name,
                metadata={"model_id": lineage["model_id"], "prompt_version": lineage["prompt_version"]},
            )
        versions = client.search_model_versions(f"name='{model_name}'")
        existing = next(version for version in versions if version.run_id == run_id)
    version = existing.version
    client.set_registered_model_alias(model_name, "champion", version)
    client.set_model_version_tag(model_name, version, "eval_sha256", lineage["eval_sha256"])
    client.set_model_version_tag(model_name, version, "prompt_sha256", lineage["prompt_sha256"])
    client.set_model_version_tag(model_name, version, "success_rate", str(summary["evaluation"]["success_rate"]))
    return {"name": model_name, "version": version, "alias": "champion", "run_id": run_id,
            "uri": f"models:/{model_name}@champion"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, default=Path("artifacts/runs/llm/summary.json"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/runs/llm/registry.json"))
    args = parser.parse_args()
    result = register_selected(args.summary)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    summary["registry"] = result
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest_path = Path(summary.get("manifest", "artifacts/published/llm/manifest.json"))
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["registry"] = result
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
