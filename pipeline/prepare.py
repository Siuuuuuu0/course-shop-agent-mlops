from __future__ import annotations

import hashlib
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def prepare(cases_path: Path, training_path: Path, model: str = "candidate") -> dict[str, str]:
    if not cases_path.exists() or not training_path.exists():
        raise FileNotFoundError("Training or eval data is missing")
    lineage = {
        "eval_sha256": sha256(cases_path),
        "eval_version": "eval-v1",
    }
    if model == "llm":
        from app.config import Settings
        from app.llm_agent import ROUTER_PROMPT

        lineage["model_id"] = Settings().llm_model
        lineage["prompt_sha256"] = hashlib.sha256(ROUTER_PROMPT.encode("utf-8")).hexdigest()
        lineage["prompt_version"] = "router-v3"
    else:
        lineage["training_sha256"] = sha256(training_path)
        lineage["features_version"] = "tokens-v1"
    return lineage

