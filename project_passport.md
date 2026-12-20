# Паспорт проекта

## Идентификация

- Проект: агент поддержки магазина онлайн-курсов.
- Пользователь: покупатель онлайн-курсов.
- Задача: определение намерения пользователя и вызов соответствующего инструмента.
- Вариант реализации: Б, endpoint преподавателя.
- Версия приложения: 1.0.0.
- Репозиторий: https://github.com/Siuuuuuu0/course-shop-agent-mlops
- Основная модель: qwen3.6-27b.
- Версия промпта: router-v3.
- Версия eval: eval-v1.
- Резервная модель: Multinomial Naive Bayes, candidate-v1.

## Оценка качества

Основная метрика - success_rate, доля полностью успешных прогонов.

Порог quality gate - 0,80.

Eval состоит из 25 сценариев, каждый из которых выполняется три раза на новой SQLite-базе.

| Версия | Результат | Quality gate |
|---|---:|---|
| Baseline-v1 | 57/75 = 0,76 | Failed |
| Candidate-v1 | 75/75 = 1,00 | Passed |
| Qwen3.6-27b | 75/75 = 1,00 | Passed |

Основные ошибки baseline:

- orders-list: запрос списка заказов воспринимался как запрос статуса одного заказа.
- refund-rules: справочный вопрос о возврате воспринимался как запрос на осуществление возврата.
- status-email-inline: не определялось намерение пользователя.

После обучения ML-классификатора все три сценария проходят успешно.

Результаты: `artifacts/runs/`.

## Lineage и воспроизводимость

- Python приложения: 3.11-3.12.
- Python Airflow: 3.10.
- Зависимости: `requirements.txt`, `requirements-airflow.txt`, `requirements-service.txt`.
- Обучающие данные: `data/intent_train.jsonl`.
- Eval: `eval/cases.jsonl`.
- Рубрика: `eval/rubric.md`.
- Версия признаков ML-модели: tokens-v1.
- ML-модель: Multinomial Naive Bayes, alpha=1.0.
- LLM: qwen3.6-27b, OpenAI-совместимый API.
- Температура генерации: 0.
- SHA256-хеши данных, eval и промпта фиксируются на этапе prepare в зависимости от выбранной модели.
- Git commit и версия Python фиксируются в MLflow при запуске эксперимента.

Воспроизводимость LLM ограничена доступностью endpoint и возможным изменением весов модели.

Команда запуска LLM pipeline:

`python -m pipeline.run_pipeline --model llm --threshold 0.80`

## MLflow и Registry

Experiment: `course-shop-agent`.

| Версия | Run ID |
|---|---|
| Baseline | d98b5f5c4227459095abb873406fb384 |
| Candidate | 96b194286fc6446996dfb3605c5b1cd8 |
| LLM | 50035becc13342a4a699dc2b0689ecc7 |

В MLflow сохраняются параметры, метрики, версии компонентов и артефакты оценки.

Registry:

- Model name: course-shop-llm-agent.
- Alias: champion.
- URI: models:/course-shop-llm-agent@champion.
- Зарегистрированный артефакт: Python-обёртка над LLM-агентом.
- Выбранный run: 50035becc13342a4a699dc2b0689ecc7.
- Версия по сохранённому summary.json: 2.

Артефакты: `artifacts/runs/llm/summary.json`.

## Pipeline и Airflow

Pipeline:

prepare -> evaluate -> validate -> publish

Airflow: 2.10.4.

DAG: `course_shop_lifecycle`.

Расписание: ручной запуск.

| Дата | Модель | Результат |
|---|---|---|
| 17.12.2026 | Candidate | Success |
| 18.12.2026 | Baseline | Failed |
| 19.12.2026 | Candidate | Success |

При провале quality gate шаг publish не выполняется.

Повторный запуск кандидата сохранил результат 1,00 и тот же lineage.

Артефакты: `artifacts/airflow/airflow_validation.json`.

## Сервис и выпуск

- Framework: FastAPI.
- GET /
- GET /health
- GET /version
- POST /ask
- Docker tag: course-shop-agent:1.0.0.
- Автоматические тесты: 17/17 локально.
- CI: GitHub Actions, pytest, локальный quality gate, Docker build.
- Smoke-test: `python scripts/smoke_test.py`.
- Конфигурация: `.env.example`.
- Результаты проверки Docker: `artifacts/docker_validation.md`.

## Эксплуатация

Результаты LLM eval:

- Success rate: 1,00.
- Средняя задержка: 1,62 секунды.
- Входные токены: 15 741.
- Выходные токены: 7 371.

Inference LLM выполняется на стороне endpoint преподавателя. Локальная ML-модель работает на CPU.

Логи: `logs/requests.jsonl`.

Трейсы: `logs/traces/`.

Сигналы для диагностики:

- Технические ошибки >5% за 100 запросов.
- p95 >15 секунд.
- Размеченное качество <0,80.

Rollback:

1. Установить AGENT_BACKEND=ml.
2. Установить MODEL_KIND=candidate.
3. Перезапустить сервис.
4. Выполнить smoke-test.

## Безопасность и ограничения

- Проверка prompt injection.
- Проверка соответствия email и заказа.
- Исключение комментариев заказа из контекста LLM.
- Одноразовый токен подтверждения возврата, TTL 10 минут.
- Проверка повторного возврата.
- Ограничение длины ввода до 1000 символов.
- Ограничение количества шагов и токенов.
- Текст запроса, email, ответ модели и токен подтверждения не записываются в трейсы.
- Полноценная аутентификация не реализована.
- Основная LLM зависит от доступности endpoint преподавателя.
