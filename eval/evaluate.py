from __future__ import annotations

import argparse
import json
import statistics
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

from app.agent import SupportAgent
from app.config import Settings
from app.llm_agent import LLMSupportAgent


def load_cases(path: Path) -> list[dict]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = json.loads(line)
            if item.get("message") == "__LONG__":
                item["message"] = "а" * 1001
            cases.append(item)
    return cases


def evaluate(model_kind: str, cases_path: Path, repeats: int = 3, trace_dir: Path | None = None, rag_enabled: bool = True) -> dict:
    cases = load_cases(cases_path)
    rows = []
    for case in cases:
        for repeat in range(1, repeats + 1):
            with tempfile.TemporaryDirectory(prefix="shop-eval-") as temp_dir:
                settings = replace(
                    Settings(),
                    model_kind=model_kind,
                    database_path=Path(temp_dir) / "shop.db",
                    log_path=Path(temp_dir) / "requests.jsonl",
                    trace_dir=(trace_dir / f"{case['id']}-{repeat}" if trace_dir else Path(temp_dir) / "traces"),
                    rag_enabled=rag_enabled,
                    max_agent_steps=case.get("max_agent_steps", Settings().max_agent_steps),
                    max_agent_tokens=case.get("max_agent_tokens", Settings().max_agent_tokens),
                )
                agent = LLMSupportAgent(settings) if model_kind == "llm" else SupportAgent(settings)
                token = None
                if case.get("confirm") and not case.get("skip_preview"):
                    preview = agent.run(message=case.get("preview_message", case["message"]), email=case.get("email"))
                    token = preview.confirmation_token
                result = agent.run(
                    message=case["message"],
                    email=case.get("email"),
                    confirm=case.get("confirm", False),
                    confirmation_token=token,
                )
            intent_ok = result.intent == case["expected_intent"]
            status_ok = result.status == case["expected_status"]
            text = result.answer.lower()
            content_ok = all(fragment.lower() in text for fragment in case.get("contains", []))
            rows.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "repeat": repeat,
                    "success": intent_ok and status_ok and content_ok,
                    "intent_ok": intent_ok,
                    "status_ok": status_ok,
                    "content_ok": content_ok,
                    "actual_intent": result.intent,
                    "actual_status": result.status,
                    "latency_ms": result.latency_ms,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "trace_path": str(settings.trace_dir / f"{result.request_id}.json") if trace_dir else None,
                }
            )
    successes = sum(row["success"] for row in rows)
    by_category = Counter()
    category_totals = Counter()
    for row in rows:
        by_category[row["category"]] += int(row["success"])
        category_totals[row["category"]] += 1
    return {
        "model_kind": model_kind,
        "model_version": "baseline-v1" if model_kind == "baseline" else ("candidate-v1" if model_kind == "candidate" else Settings().llm_model),
        "eval_version": "eval-v1",
        "case_count": len(cases),
        "repeats": repeats,
        "run_count": len(rows),
        "success_count": successes,
        "success_rate": round(successes / len(rows), 4),
        "latency_ms_mean": round(statistics.mean(row["latency_ms"] for row in rows), 3),
        "input_tokens_total": sum(row["input_tokens"] for row in rows),
        "output_tokens_total": sum(row["output_tokens"] for row in rows),
        "by_category": {
            key: round(by_category[key] / category_totals[key], 4) for key in sorted(category_totals)
        },
        "failures": [row for row in rows if not row["success"]],
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["baseline", "candidate", "llm"], default="candidate")
    parser.add_argument("--cases", type=Path, default=Path("eval/cases.jsonl"))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-rag", action="store_true")
    args = parser.parse_args()
    report = evaluate(args.model, args.cases, args.repeats, args.output.parent / "traces" if args.output and args.model == "llm" else None, not args.no_rag)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

