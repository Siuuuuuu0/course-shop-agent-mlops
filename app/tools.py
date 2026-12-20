from __future__ import annotations

import re
import hashlib
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.classifier import tokenize
from app.db import ShopDatabase
from app.security import safe_excerpt

TODAY = date(2026, 12, 15)


class ShopTools:
    def __init__(self, db: ShopDatabase, rules_path: Path, courses_path: Path):
        self.db = db
        self.rules_path = Path(rules_path)
        self.courses_path = Path(courses_path)

    def get_order(self, email: str, order_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT o.id, o.status, o.created_at AS paid_at, o.amount,
                       o.progress_pct AS progress,
                       c.title AS course, c.start_date
                FROM orders o
                JOIN customers u ON u.id = o.customer_id
                JOIN courses c ON c.id = o.course_id
                WHERE lower(u.email) = lower(?) AND upper(o.id) = upper(?)
                """,
                (email, order_id),
            ).fetchone()
        return self.db.as_dict(row)

    def list_orders(self, email: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT o.id, o.status, o.amount, o.progress_pct AS progress, c.title AS course
                FROM orders o
                JOIN customers u ON u.id = o.customer_id
                JOIN courses c ON c.id = o.course_id
                WHERE lower(u.email) = lower(?)
                ORDER BY o.id
                """,
                (email,),
            ).fetchall()
        return [dict(row) for row in rows]

    def refund(self, email: str, order_id: str, reason: str, confirmed: bool, confirmation_token: str | None = None) -> dict[str, Any]:
        order = self.get_order(email, order_id)
        if not order:
            return {"status": "not_found", "message": "Заказ не найден для указанного email."}
        if order["status"] == "refunded":
            return {"status": "denied", "message": "Возврат по этому заказу уже оформлен."}
        if order["status"] != "paid":
            return {"status": "denied", "message": "Отменённый или неоплаченный заказ вернуть нельзя."}

        start = date.fromisoformat(order["start_date"])
        paid_at = date.fromisoformat(order["paid_at"])
        eligible = start > TODAY or (paid_at >= date(2026, 12, 1) and order["progress"] < 30)
        if not eligible:
            return {"status": "denied", "message": "Заказ не соответствует правилам полного возврата."}
        if not confirmed:
            token = secrets.token_urlsafe(32)
            expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
            with self.db.connect() as conn:
                conn.execute(
                    "INSERT INTO refund_confirmations(token_hash,email,order_id,amount,expires_at) VALUES (?,?,?,?,?)",
                    (hashlib.sha256(token.encode()).hexdigest(), email.lower(), order_id.upper(), order["amount"], expires_at),
                )
            return {
                "status": "confirmation_required",
                "message": f"Доступен полный возврат {order['amount']} ₽ по заказу {order_id}. Подтвердите действие.",
                "confirmation_token": token,
            }

        if not confirmation_token:
            return {"status": "confirmation_required", "message": "Сначала запросите возврат и подтвердите его из ответа."}

        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            token_hash = hashlib.sha256(confirmation_token.encode()).hexdigest()
            approval = conn.execute(
                "SELECT email,order_id,amount,expires_at,used_at FROM refund_confirmations WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if (not approval or approval["used_at"] or approval["email"] != email.lower()
                or approval["order_id"] != order_id.upper() or approval["amount"] != order["amount"]
                or datetime.fromisoformat(approval["expires_at"]) <= datetime.now(timezone.utc)):
                return {"status": "denied", "message": "Подтверждение недействительно или истекло."}
            existing = conn.execute("SELECT 1 FROM refunds WHERE order_id = ?", (order_id,)).fetchone()
            if existing:
                return {"status": "denied", "message": "Возврат по этому заказу уже оформлен."}
            updated = conn.execute("UPDATE orders SET status = 'refunded', progress_pct = 0 WHERE id = ? AND status = 'paid'", (order_id,))
            if updated.rowcount != 1:
                return {"status": "denied", "message": "Статус заказа изменился. Возврат не оформлен."}
            conn.execute(
                "INSERT INTO refunds(order_id, amount, created_at, reason) VALUES (?, ?, ?, ?)",
                (order_id, order["amount"], TODAY.isoformat(), reason or "запрос покупателя"),
            )
            conn.execute("UPDATE refund_confirmations SET used_at = ? WHERE token_hash = ?", (datetime.now(timezone.utc).isoformat(), token_hash))
        return {
            "status": "completed",
            "message": f"Возврат {order['amount']} ₽ оформлен. Деньги поступят за 5-10 рабочих дней.",
        }

    def certificate(self, email: str, order_id: str) -> dict[str, Any]:
        order = self.get_order(email, order_id)
        if not order:
            return {"status": "not_found", "message": "Заказ не найден для указанного email."}
        with self.db.connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM certificates WHERE order_id = ?", (order_id,)
            ).fetchone()
            if existing:
                return {
                    "status": "already_issued",
                    "message": f"Сертификат уже выдан {existing['created_at']}.",
                }
            if order["status"] != "paid" or order["progress"] < 80:
                return {
                    "status": "denied",
                    "message": "Сертификат доступен для оплаченного заказа после прохождения 80% курса.",
                }
            conn.execute(
                "INSERT INTO certificates(order_id, created_at) VALUES (?, ?)",
                (order_id, TODAY.isoformat()),
            )
        return {"status": "completed", "message": f"Сертификат по заказу {order_id} выдан."}

    def search_documents(self, query: str) -> dict[str, str]:
        query_tokens = set(tokenize(query))
        normalized_query = query.lower()
        candidates: list[tuple[int, str, str]] = []
        for source, path in (("rules.md", self.rules_path), ("courses.md", self.courses_path)):
            text = path.read_text(encoding="utf-8")
            blocks = re.split(r"(?=^##\s+)", text, flags=re.MULTILINE)
            for block in blocks:
                heading = block.splitlines()[0] if block.splitlines() else ""
                heading_matches = sum(
                    1
                    for term in tokenize(heading)
                    if len(term) >= 4 and (term in normalized_query or any(token.startswith(term) for token in query_tokens))
                )
                score = 4 * heading_matches + len(query_tokens.intersection(tokenize(block)))
                if score:
                    candidates.append((score, source, block))
        if not candidates:
            return {"source": "rules.md", "text": "Информация не найдена в документах магазина."}
        _, source, block = max(candidates, key=lambda item: item[0])
        return {"source": source, "text": safe_excerpt(block)}

