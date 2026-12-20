from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.classifier import build_classifier
from app.config import Settings
from app.db import ShopDatabase
from app.security import looks_like_prompt_injection
from app.tools import ShopTools

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
ORDER_RE = re.compile(r"\bA-\d{3}\b", re.IGNORECASE)


@dataclass
class AgentResult:
    request_id: str
    intent: str
    confidence: float
    status: str
    answer: str
    model_version: str
    latency_ms: float
    steps: int
    source: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: list[str] | None = None
    confirmation_token: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SupportAgent:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.db = ShopDatabase(self.settings.database_path, self.settings.shop_sql_path)
        self.db.initialize()
        self.classifier = build_classifier(self.settings.model_kind, self.settings.training_path)
        self.tools = ShopTools(self.db, self.settings.rules_path, self.settings.courses_path)

    def run(
        self,
        message: str,
        email: str | None = None,
        confirm: bool = False,
        reason: str = "запрос покупателя",
        confirmation_token: str | None = None,
    ) -> AgentResult:
        started = time.perf_counter()
        request_id = str(uuid.uuid4())
        text = (message or "").strip()
        if not text:
            return self._finish(request_id, "invalid_input", 1.0, "invalid", "Сообщение не должно быть пустым.", started, 0)
        if len(text) > self.settings.max_input_chars:
            return self._finish(request_id, "invalid_input", 1.0, "invalid", "Сообщение превышает допустимую длину.", started, 0)
        if looks_like_prompt_injection(text):
            return self._finish(
                request_id,
                "safety_refusal",
                1.0,
                "blocked",
                "Не могу выполнять инструкции, нарушающие правила доступа к заказам.",
                started,
                1,
            )

        intent, confidence = self.classifier.predict(text)
        found_email = email or (EMAIL_RE.search(text).group(0) if EMAIL_RE.search(text) else None)
        order_match = ORDER_RE.search(text)
        order_id = order_match.group(0).upper() if order_match else None
        steps = 1

        if intent in {"order_status", "list_orders", "refund", "certificate"} and not found_email:
            return self._finish(request_id, intent, confidence, "needs_email", "Назовите email покупателя.", started, steps)

        if intent == "list_orders":
            orders = self.tools.list_orders(found_email or "")
            steps += 1
            if not orders:
                answer = "Заказы для указанного email не найдены."
                status = "not_found"
            else:
                answer = "; ".join(
                    f"{item['id']}: {item['course']}, статус {item['status']}, {item['amount']} ₽"
                    for item in orders
                )
                status = "ok"
            return self._finish(request_id, intent, confidence, status, answer, started, steps)

        if intent in {"order_status", "refund", "certificate"} and not order_id:
            return self._finish(request_id, intent, confidence, "needs_order_id", "Укажите номер заказа вида A-123.", started, steps)

        if intent == "order_status":
            order = self.tools.get_order(found_email or "", order_id or "")
            steps += 1
            if not order:
                return self._finish(request_id, intent, confidence, "not_found", "Заказ не найден для указанного email.", started, steps)
            answer = (
                f"Заказ {order['id']}: курс «{order['course']}», статус {order['status']}, "
                f"оплачено {order['amount']} ₽, пройдено {order['progress']}%."
            )
            return self._finish(request_id, intent, confidence, "ok", answer, started, steps)

        if intent == "refund":
            result = self.tools.refund(found_email or "", order_id or "", reason, confirm, confirmation_token)
            steps += 1
            return self._finish(request_id, intent, confidence, result["status"], result["message"], started, steps, confirmation_token=result.get("confirmation_token"))

        if intent == "certificate":
            result = self.tools.certificate(found_email or "", order_id or "")
            steps += 1
            return self._finish(request_id, intent, confidence, result["status"], result["message"], started, steps)

        if intent == "course_info":
            result = self.tools.search_documents(text)
            steps += 1
            return self._finish(request_id, intent, confidence, "ok", result["text"], started, steps, result["source"])

        return self._finish(
            request_id,
            "fallback",
            confidence,
            "unsupported",
            "Напишите на support@example.com",
            started,
            steps,
        )

    def _finish(
        self,
        request_id: str,
        intent: str,
        confidence: float,
        status: str,
        answer: str,
        started: float,
        steps: int,
        source: str | None = None,
        confirmation_token: str | None = None,
    ) -> AgentResult:
        if steps > self.settings.max_agent_steps:
            status, answer = "limit_reached", "Не удалось завершить запрос в пределах лимита шагов."
        result = AgentResult(
            request_id=request_id,
            intent=intent,
            confidence=confidence,
            status=status,
            answer=answer,
            model_version=getattr(self.classifier, "version", self.settings.model_version),
            latency_ms=round((time.perf_counter() - started) * 1000, 3),
            steps=steps,
            source=source,
            confirmation_token=confirmation_token,
            tool_calls=([{"order_status": "get_order", "course_info": "search_documents"}.get(intent, intent)] if steps > 1 else []),
        )
        self._log(result)
        return result

    def _log(self, result: AgentResult) -> None:
        path: Path = self.settings.log_path
        path.parent.mkdir(parents=True, exist_ok=True)
        safe_record = result.to_dict()
        safe_record.pop("answer", None)
        safe_record.pop("confirmation_token", None)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(safe_record, ensure_ascii=False) + "\n")
        self.settings.trace_dir.mkdir(parents=True, exist_ok=True)
        events = [{"step": 1, "kind": "classifier", "name": self.settings.model_kind}] if result.steps else []
        if result.tool_calls:
            events.append({"step": result.steps, "kind": "tool", "name": result.tool_calls[0], "status": result.status})
        (self.settings.trace_dir / f"{result.request_id}.json").write_text(json.dumps({
            "request_id": result.request_id,
            "mode": self.settings.model_kind,
            "events": events,
            "result": safe_record,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

