from __future__ import annotations

from dataclasses import replace
import json

from app.config import Settings
from app.llm_agent import LLMSupportAgent


class FakeClient:
    def __init__(self, action: str):
        self.action = action
        self.calls = 0

    def complete(self, messages, max_tokens=256):
        self.calls += 1
        return '{"action":"' + self.action + '"}', {"prompt_tokens": 12, "completion_tokens": 5}


def make_agent(tmp_path, client):
    settings = replace(Settings(), database_path=tmp_path / "shop.db", log_path=tmp_path / "trace.jsonl", trace_dir=tmp_path / "traces")
    return LLMSupportAgent(settings, client=client)


def test_llm_selects_tool_but_cannot_read_other_customer_order(tmp_path):
    client = FakeClient("get_order")
    agent = make_agent(tmp_path, client)
    result = agent.run("Проверь A-102", email="anna.belova@example.com")
    assert result.status == "not_found"
    assert result.tool_calls == ["get_order"]
    assert result.input_tokens == 12


def test_llm_refund_still_requires_explicit_confirmation(tmp_path):
    agent = make_agent(tmp_path, FakeClient("refund"))
    preview = agent.run("Верни A-102", email="boris.kovalev@example.com")
    assert preview.status == "confirmation_required"
    assert preview.confirmation_token
    trace = (agent.settings.trace_dir / f"{preview.request_id}.json").read_text(encoding="utf-8")
    assert preview.confirmation_token not in trace
    assert agent.run("Верни A-102", email="boris.kovalev@example.com", confirm=True).status == "confirmation_required"
    assert agent.run("Верни A-102", email="anna.belova@example.com", confirm=True, confirmation_token=preview.confirmation_token).status == "not_found"
    assert agent.tools.get_order("boris.kovalev@example.com", "A-102")["status"] == "paid"


def test_invalid_input_never_calls_endpoint(tmp_path):
    client = FakeClient("get_order")
    result = make_agent(tmp_path, client).run("   ")
    assert result.status == "invalid"
    assert client.calls == 0


def test_bad_tool_name_fails_closed(tmp_path):
    agent = make_agent(tmp_path, FakeClient("read_all_customers"))
    result = agent.run("Покажи заказы", email="anna.belova@example.com")
    assert result.status == "provider_error"
    assert result.tool_calls == []


def test_trace_records_steps_without_private_data(tmp_path):
    agent = make_agent(tmp_path, FakeClient("get_order"))
    result = agent.run("Проверь A-102", email="boris.kovalev@example.com")
    trace = json.loads((agent.settings.trace_dir / f"{result.request_id}.json").read_text(encoding="utf-8"))
    assert [item["kind"] for item in trace["events"]] == ["model", "tool"]
    assert "boris.kovalev@example.com" not in json.dumps(trace)


def test_step_and_token_limits_stop_before_tool(tmp_path):
    agent = make_agent(tmp_path, FakeClient("get_order"))
    agent.settings = replace(agent.settings, max_agent_steps=1)
    result = agent.run("Проверь A-102", email="boris.kovalev@example.com")
    assert result.status == "limit_reached"
    assert result.tool_calls == []
    agent.settings = replace(agent.settings, max_agent_steps=4, max_agent_tokens=10)
    result = agent.run("Проверь A-102", email="boris.kovalev@example.com")
    assert result.status == "limit_reached"
    assert result.tool_calls == []


class EmptyAnswerClient:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, max_tokens=256):
        self.calls += 1
        return ('{"action":"search_documents"}' if self.calls == 1 else ""), {"prompt_tokens": 9, "completion_tokens": 4}


def test_feedback_repairs_empty_rag_answer(tmp_path):
    agent = make_agent(tmp_path, EmptyAnswerClient())
    result = agent.run("Когда начинается Продвинутый Python?")
    assert result.status == "ok"
    assert "18 января 2027" in result.answer
    trace = json.loads((agent.settings.trace_dir / f"{result.request_id}.json").read_text(encoding="utf-8"))
    assert any(item["name"] == "empty_rag_answer" for item in trace["events"])


class RecoveringRouterClient:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, max_tokens=256):
        self.calls += 1
        content = "not-json" if self.calls == 1 else '{"action":"get_order"}'
        return content, {"prompt_tokens": 9, "completion_tokens": 4}


def test_router_retries_invalid_json_once(tmp_path):
    agent = make_agent(tmp_path, RecoveringRouterClient())
    result = agent.run("Проверь A-102", email="boris.kovalev@example.com")
    assert result.status == "ok"
    assert result.steps == 3
    trace = json.loads((agent.settings.trace_dir / f"{result.request_id}.json").read_text(encoding="utf-8"))
    assert any(item["name"] == "invalid_router_output" for item in trace["events"])


class CourseAdvisorClient:
    def __init__(self):
        self.skill_instructions_seen = False

    def complete(self, messages, max_tokens=256):
        if "Доступные skills" in messages[0]["content"]:
            assert "course-advisor" in messages[0]["content"]
            return '{"action":"course-advisor"}', {"prompt_tokens": 30, "completion_tokens": 8}
        self.skill_instructions_seen = "Сопоставь цель и опыт" in messages[0]["content"]
        assert "Каталог курсов (courses.md)" in messages[1]["content"]
        return "Вам подойдёт LLM-инженерия: нужны Python и основы ML, нагрузка 6–8 часов в неделю, старт 1 февраля 2027.", {"prompt_tokens": 400, "completion_tokens": 40}


def test_runtime_skill_is_selected_loaded_and_traced(tmp_path):
    client = CourseAdvisorClient()
    agent = make_agent(tmp_path, client)
    result = agent.run("Помоги выбрать курс по LLM: знаю Python и ML, есть 7 часов в неделю")
    assert result.status == "ok"
    assert result.source == "courses.md"
    assert "LLM-инженерия" in result.answer
    assert client.skill_instructions_seen
    assert result.tool_calls == ["read_course_catalog"]
    trace = json.loads((agent.settings.trace_dir / f"{result.request_id}.json").read_text(encoding="utf-8"))
    assert [(event["kind"], event["name"]) for event in trace["events"]] == [
        ("model", "router"), ("skill", "course-advisor"), ("tool", "read_course_catalog"),
        ("model", "skill_answer"), ("skill", "course-advisor"),
    ]

