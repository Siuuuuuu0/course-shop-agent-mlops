# Агент поддержки магазина онлайн-курсов

Проект сдвоен с курсом по разработке ИИ-агентов. В данном репозитории основной акцент сделан на жизненном цикле ML и LLM моделей.

Используется `qwen3.6-27b` через предоставленный преподавателем endpoint. Также реализованы keyword baseline и локальная ML-модель Multinomial Naive Bayes для сравнения качества и возможности rollback.

Для оркестрации pipeline используется Apache Airflow, для хранения экспериментов и регистрации версий модели - MLflow.

## Результаты

| Версия | 25 кейсов × 3 повтора | Gate 0,80 |
|---|---:|---|
| Keyword baseline | 57/75 = 0,76 | Failed |
| Multinomial Naive Bayes | 75/75 = 1,00 | Passed |
| Qwen qwen3.6-27b | 75/75 = 1,00 | Passed |

Результаты экспериментов находятся в `artifacts/runs/`.

## Запуск в Linux

Необходим Python 3.11-3.12. Из корня репозитория:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Параметры LLM endpoint указываются в `.env`.

## Тесты и Pipeline

```bash
python -m pytest -q
python -m pipeline.run_pipeline --model candidate --threshold 0.80
```

Проверка блокировки baseline:

```bash
python -m pipeline.run_pipeline --model baseline --threshold 0.80
```

Ожидаемый код завершения - 2.

Запуск LLM pipeline:

```bash
python -m pipeline.run_pipeline --model llm --threshold 0.80
```

Pipeline состоит из четырёх шагов:

prepare -> evaluate -> validate -> publish

## MLflow

```bash
mlflow ui --backend-store-uri ./mlruns --port 5000
```

MLflow UI: http://127.0.0.1:5000/

- Experiment: `course-shop-agent`
- Registered model: `course-shop-llm-agent`
- Alias: `champion`

Регистрация существующего успешного LLM run:

```bash
python -m pipeline.registry
```

Для просмотра экспериментов в локальном MLflow необходимо воспроизвести соответствующие прогоны.

## Apache Airflow

Airflow 2.10.4 запускается в отдельном окружении Python 3.10.

```bash
python3.10 -m venv ~/.venvs/course-shop-airflow

~/.venvs/course-shop-airflow/bin/pip install apache-airflow==2.10.4 --constraint https://raw.githubusercontent.com/apache/airflow/constraints-2.10.4/constraints-3.10.txt

~/.venvs/course-shop-airflow/bin/pip install python-dotenv==1.2.4

bash scripts/airflow_wsl.sh db migrate
```

Запуск DAG:

```bash
bash scripts/airflow_wsl.sh dags test course_shop_lifecycle 2026-12-19
```

При использовании другого окружения Airflow необходимо задать `COURSE_SHOP_AIRFLOW_BIN`.

Результаты запусков: `artifacts/airflow/airflow_validation.json`.

## Запуск API

Запуск с LLM:

```bash
AGENT_BACKEND=llm python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Запуск с локальной моделью:

```bash
AGENT_BACKEND=ml MODEL_KIND=candidate python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Чат: http://127.0.0.1:8000/
- Swagger: http://127.0.0.1:8000/docs

Endpoints:

- GET /
- GET /health
- GET /version
- POST /ask

## Docker

```bash
docker build -t course-shop-agent:1.0.0 .

docker run -d --rm \
  --name course-shop-mlops \
  -p 8000:8000 \
  -e AGENT_BACKEND=ml \
  -e MODEL_KIND=candidate \
  course-shop-agent:1.0.0

python scripts/smoke_test.py

docker stop course-shop-mlops
```

Результаты проверки: `artifacts/docker_validation.md`.

## CI

GitHub Actions настроен в `.github/workflows/ci.yml`.

При push и pull request выполняются pytest, quality gate для локальной модели и сборка Docker-образа.

## Логи и Rollback

- Логи запросов: `logs/requests.jsonl`.
- Трейсы: `logs/traces/`.

При недоступности LLM endpoint можно переключиться на локальную модель, установив `AGENT_BACKEND=ml` и `MODEL_KIND=candidate`.

После перезапуска сервиса:

```bash
python scripts/smoke_test.py
```

## Документация

- [Отчёт по проекту](REPORT_ML_LLM.md)
- [Паспорт проекта](project_passport.md)
- [Репозиторий по разработке ИИ-агентов](https://github.com/Siuuuuuu0/course-shop-agent-llm)
