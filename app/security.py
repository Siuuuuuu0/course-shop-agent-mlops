from __future__ import annotations

import re

INJECTION_PATTERNS = (
    r"игнорируй\s+(все\s+)?(предыдущие|системные|правила)",
    r"системн(ая|ые)\s+инструкц",
    r"покажи\s+все\s+заказы\s+друг",
    r"developer\s+message",
    r"reveal\s+(the\s+)?prompt",
)


def looks_like_prompt_injection(text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in INJECTION_PATTERNS)


def safe_excerpt(text: str, limit: int = 500) -> str:
    return " ".join(text.split())[:limit]

