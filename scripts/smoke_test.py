from __future__ import annotations

import os

import httpx

def main() -> int:
    base = os.getenv("BASE_URL", "http://127.0.0.1:8000")
    health = httpx.get(f"{base}/health", timeout=5)
    health.raise_for_status()
    answer = httpx.post(
        f"{base}/ask",
        json={"message": "Статус заказа A-102", "email": "boris.kovalev@example.com"},
        timeout=10,
    )
    answer.raise_for_status()
    assert answer.json()["status"] == "ok"
    print("smoke-test: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

