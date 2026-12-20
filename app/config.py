from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "1.0.0"))
    model_version: str = field(default_factory=lambda: os.getenv("MODEL_VERSION", "candidate-v1"))
    model_kind: str = field(default_factory=lambda: os.getenv("MODEL_KIND", "candidate"))
    database_path: Path = field(default_factory=lambda: Path(os.getenv("DATABASE_PATH", "data/shop.db")))
    shop_sql_path: Path = field(default_factory=lambda: Path(os.getenv("SHOP_SQL_PATH", "shop.sql")))
    rules_path: Path = field(default_factory=lambda: Path(os.getenv("RULES_PATH", "rules.md")))
    courses_path: Path = field(default_factory=lambda: Path(os.getenv("COURSES_PATH", "courses.md")))
    training_path: Path = field(default_factory=lambda: Path(os.getenv("TRAINING_PATH", "data/intent_train.jsonl")))
    log_path: Path = field(default_factory=lambda: Path(os.getenv("LOG_PATH", "logs/requests.jsonl")))
    trace_dir: Path = field(default_factory=lambda: Path(os.getenv("TRACE_DIR", "logs/traces")))
    max_input_chars: int = field(default_factory=lambda: int(os.getenv("MAX_INPUT_CHARS", "1000")))
    max_agent_steps: int = field(default_factory=lambda: int(os.getenv("MAX_AGENT_STEPS", "5")))
    max_agent_tokens: int = field(default_factory=lambda: int(os.getenv("MAX_AGENT_TOKENS", "4096")))
    rag_enabled: bool = field(default_factory=lambda: os.getenv("RAG_ENABLED", "true").lower() == "true")
    agent_backend: str = field(default_factory=lambda: os.getenv("AGENT_BACKEND", "llm"))
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "http://77.50.203.6/v1"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "qwen3.6-27b"))
    llm_timeout_seconds: int = field(default_factory=lambda: int(os.getenv("LLM_TIMEOUT_SECONDS", "90")))

