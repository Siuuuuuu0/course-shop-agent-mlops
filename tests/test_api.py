from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.agent import SupportAgent
from app.config import Settings
import app.main as main


def test_health_version_and_successful_request(tmp_path, monkeypatch):
    settings = replace(Settings(), database_path=tmp_path / "shop.db", log_path=tmp_path / "log.jsonl", trace_dir=tmp_path / "traces")
    test_agent = SupportAgent(settings)
    monkeypatch.setattr(main, "get_agent", lambda: test_agent)
    assert main.health() == {"status": "ok"}
    assert "model_version" in main.version()
    response = main.ask(
        main.ChatRequest(message="Статус заказа A-102", email="boris.kovalev@example.com")
    )
    assert response["status"] == "ok"


def test_empty_request_is_rejected_by_schema():
    with pytest.raises(ValidationError):
        main.ChatRequest(message="")


def test_refund_api_requires_preview_token(tmp_path, monkeypatch):
    settings = replace(Settings(), database_path=tmp_path / "shop.db", log_path=tmp_path / "log.jsonl", trace_dir=tmp_path / "traces")
    monkeypatch.setattr(main, "get_agent", lambda: SupportAgent(settings))
    request = {"message": "Верни деньги за A-102", "email": "boris.kovalev@example.com"}
    assert main.ask(main.ChatRequest(**request, confirm=True))["status"] == "confirmation_required"
    preview = main.ask(main.ChatRequest(**request))
    assert preview["confirmation_token"]
    completed = main.ask(main.ChatRequest(**request, confirm=True, confirmation_token=preview["confirmation_token"]))
    assert completed["status"] == "completed"

