from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


class KeywordBaseline:
    version = "baseline-v1"

    def predict(self, text: str) -> tuple[str, float]:
        value = text.lower()
        rules = (
            ("refund", ("возврат", "вернуть", "деньги")),
            ("certificate", ("сертификат",)),
            ("order_status", ("статус", "заказ")),
            ("list_orders", ("мои заказы", "все заказы")),
            ("course_info", ("курс", "обучение", "программа", "старт")),
        )
        for label, words in rules:
            if any(word in value for word in words):
                return label, 0.60
        return "fallback", 0.35


class MultinomialNBIntentClassifier:
    version = "candidate-v1"

    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha
        self.class_docs: Counter[str] = Counter()
        self.class_tokens: dict[str, Counter[str]] = defaultdict(Counter)
        self.vocabulary: set[str] = set()
        self.total_docs = 0

    def fit(self, examples: list[dict[str, str]]) -> "MultinomialNBIntentClassifier":
        for item in examples:
            label = item["intent"]
            tokens = tokenize(item["text"])
            self.class_docs[label] += 1
            self.class_tokens[label].update(tokens)
            self.vocabulary.update(tokens)
            self.total_docs += 1
        if not self.total_docs:
            raise ValueError("Training set is empty")
        return self

    def predict(self, text: str) -> tuple[str, float]:
        tokens = tokenize(text)
        scores: dict[str, float] = {}
        vocabulary_size = max(len(self.vocabulary), 1)
        for label, doc_count in self.class_docs.items():
            score = math.log(doc_count / self.total_docs)
            counts = self.class_tokens[label]
            denominator = sum(counts.values()) + self.alpha * vocabulary_size
            for token in tokens:
                score += math.log((counts[token] + self.alpha) / denominator)
            scores[label] = score
        best = max(scores, key=scores.get)
        ceiling = max(scores.values())
        probabilities = {key: math.exp(value - ceiling) for key, value in scores.items()}
        confidence = probabilities[best] / sum(probabilities.values())
        return best, round(confidence, 4)


def load_examples(path: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_classifier(kind: str, training_path: Path):
    if kind == "baseline":
        return KeywordBaseline()
    return MultinomialNBIntentClassifier(alpha=1.0).fit(load_examples(training_path))

